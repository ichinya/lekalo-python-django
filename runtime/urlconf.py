"""Extract literal Django URL declarations from source supplied by the Lekalo host."""

import ast
import json
import sys
from importlib.util import resolve_name

DECLARATIONS = "django.url-declarations/v1"
URLCONF = "django.urlconf/v1"


def literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    raise ValueError("expected a literal string")


def reference(node, names):
    if isinstance(node, ast.Name):
        return names[node.id]
    if isinstance(node, ast.Attribute):
        return reference(node.value, names) + "." + node.attr
    raise ValueError("expected a named reference")


def keyword(call, option):
    if not call.keywords:
        return None
    if len(call.keywords) == 1 and call.keywords[0].arg == option:
        return literal(call.keywords[0].value)
    raise ValueError("unsupported call options")


def conditional_append(stmt):
    return (
        isinstance(stmt, ast.If)
        and not stmt.orelse
        and len(stmt.body) == 1
        and isinstance(stmt.body[0], ast.AugAssign)
        and isinstance(stmt.body[0].op, ast.Add)
        and isinstance(stmt.body[0].target, ast.Name)
        and stmt.body[0].target.id == "urlpatterns"
    )


def read_module(content, module, package):
    names, app_name, patterns, conditional = {}, None, None, False

    def bind(name, target):
        if name in names or name in {"urlpatterns", "app_name", "*"}:
            raise ValueError("ambiguous binding")
        names[name] = target

    for stmt in ast.parse(content).body:
        if (
            isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        if patterns is not None:
            if conditional_append(stmt):
                conditional = True
                continue
            raise ValueError("unsupported statement after urlpatterns")
        if isinstance(stmt, ast.ImportFrom):
            origin = "." * stmt.level + (stmt.module or "")
            origin = resolve_name(origin, package) if stmt.level else origin
            for alias in stmt.names:
                bind(alias.asname or alias.name, origin + "." + alias.name)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                head = alias.name.split(".")[0]
                bind(alias.asname or head, alias.name if alias.asname else head)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bind(stmt.name, module + "." + stmt.name)
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            name = stmt.targets[0].id
            if name == "urlpatterns" and isinstance(stmt.value, (ast.List, ast.Tuple)):
                patterns = stmt.value.elts
            elif name == "app_name" and app_name is None:
                app_name = literal(stmt.value)
            else:
                raise ValueError("unsupported assignment")
        else:
            raise ValueError("unsupported URLconf statement")
    if patterns is None:
        raise ValueError("missing literal urlpatterns")
    return names, app_name, patterns, conditional


def extract(files, root):
    routes, gaps = [], []
    budget = 4096

    def visit(module, prefix, namespaces, active, requested_namespace=None):
        nonlocal budget
        if module in active or len(active) >= 32:
            raise ValueError("recursive or excessively deep URLconf")
        path = module.replace(".", "/")
        candidates = [p for p in (path + ".py", path + "/__init__.py") if p in files]
        if not candidates and active:
            gaps.append({"kind": "include", "prefix": "/" + prefix, "module": module})
            return
        if len(candidates) != 1:
            raise ValueError("missing or ambiguous URLconf")
        filename = candidates[0]
        package = module if filename.endswith("/__init__.py") else module.rpartition(".")[0]
        names, app_name, patterns, conditional = read_module(files[filename], module, package)
        if requested_namespace and not app_name:
            raise ValueError("namespace without app_name")
        if active and (requested_namespace or app_name):
            namespaces = (*namespaces, requested_namespace or app_name)
        for entry in patterns:
            budget -= 1
            if budget < 0:
                raise ValueError("URL pattern limit")
            if (
                not isinstance(entry, ast.Call)
                or reference(entry.func, names) != "django.urls.path"
                or len(entry.args) != 2
            ):
                raise ValueError("unsupported URL pattern")
            route = prefix + literal(entry.args[0])
            view = entry.args[1]
            name = keyword(entry, "name")
            if isinstance(view, ast.Call):
                if (
                    reference(view.func, names) != "django.urls.include"
                    or len(view.args) != 1
                    or name is not None
                ):
                    raise ValueError("unsupported resolver")
                arg = view.args[0]
                target = literal(arg) if isinstance(arg, ast.Constant) else reference(arg, names)
                if not all(part.isidentifier() for part in target.split(".")):
                    raise ValueError("invalid URLconf module")
                visit(target, route, namespaces, (*active, module), keyword(view, "namespace"))
            else:
                routes.append(
                    {
                        "path": "/" + route,
                        "name": ":".join((*namespaces, name)) if name else name,
                        "view": reference(view, names),
                    }
                )
        if conditional:
            gaps.append({"kind": "conditional-append", "prefix": "/" + prefix, "module": module})

    if not all(part.isidentifier() for part in root.split(".")):
        raise ValueError("invalid root URLconf")
    visit(root, "", (), ())
    return {"routes": routes, "gaps": gaps, "complete": not gaps}


def handle(request):
    op, data = request["operation"], request["input"]
    if op == "describe":
        return {
            "id": "lekalo-python-django",
            "version": "0.1.0",
            "rules_api": ["lekalo/contract-rules/v1"],
            "capabilities": [DECLARATIONS, URLCONF],
            "operations": ["check", "target.version"],
        }
    if op == "target.version":
        version = data["version"]
        return {
            "version": version,
            "supported": version in {".".join(map(str, sys.version_info[:n])) for n in (2, 3)},
        }
    if op != "check":
        raise ValueError("unknown operation")
    facts = {}
    try:
        files = {f["path"]: f["content"] for f in data["files"]}
        for pack in data["rules"]:
            rules = pack["rules"]
            if rules["requires"] not in ([DECLARATIONS], [URLCONF]):
                raise ValueError("unsupported capability")
            root = rules.get("bindings", {}).get(URLCONF, {}).get("root", "urls")
            result = extract(files, root)
            if rules["requires"] == [URLCONF] and not result["complete"]:
                raise ValueError("incomplete URLconf")
            facts[pack["id"]] = {check["id"]: result for check in rules["checks"]}
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        ImportError,
        SyntaxError,
        RecursionError,
    ):
        return {"state": "partial", "facts": {}}
    return {"state": "complete", "facts": facts}


if __name__ == "__main__":
    request = json.load(sys.stdin.buffer)
    if request["protocol"] != "lekalo/runtime/v1":
        raise ValueError("unknown protocol")
    json.dump(
        {
            "protocol": request["protocol"],
            "request_id": request["request_id"],
            "result": handle(request),
        },
        sys.stdout,
    )
