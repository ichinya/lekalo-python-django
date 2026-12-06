# lekalo-python-django

A Lekalo component runtime for static Django URL contracts, written for Python 3.13. It reads the URLconf source supplied by the host using the standard Python AST. Application modules stay unimported during extraction.

## URL evidence

The reader walks a literal `urlpatterns` list or tuple in declaration order. It supports `django.urls.path`, imported function references and local `include()` targets named by a literal module string or an imported module. Included routes inherit the prefix and namespace. Route templates retain their converters and trailing slash. The `view` field identifies the referenced Python symbol. HTTP methods require separate view-level evidence.

| Required capability | Result |
| --- | --- |
| `django.urlconf/v1` | Returns a complete route table for the supported static subset. A missing include, conditional extension, computed pattern or cycle returns `state: partial`. |
| `django.url-declarations/v1` | Exports unconditional literal declarations. Unavailable include modules and conditional additions of the form `if ...: urlpatterns += ...` appear in `gaps` and set `complete` to false. Other unsupported constructs return `state: partial`. |

Rules can set `bindings["django.urlconf/v1"].root` to a dotted module name. The default is `urls`. Input file paths are relative to the selected component source root. An exported name includes resolved namespaces. An unnamed route has a null name.

## Run the example

From a checkout with a working Lekalo host, create a temporary project containing the following `lekalo.yaml`. Copy the contents of `examples/catalog` into its `src` directory and replace both package paths with absolute paths on your machine.

```yaml
schema: lekalo/runtime-config/v1
components:
  catalog:
    path: src
    runtime: "path:/checkout/lekalo-python-django"
    rules:
      - "path:/checkout/lekalo-python-django/rules/complete-urlconf"
```

With a supported Linux host and `python3` on PATH, run:

```sh
lekalo runtime lock
lekalo runtime check --component catalog
lekalo --json runtime export --component catalog --package django-complete-urlconf --rule has-routes
```

The example exports `/welcome` and `/shelves/<int:shelf>/`. The latter maps to `library.views.shelf` and is named `library:shelf`. Replacing the list with a computed value makes the full-table check fail.

On Windows x64, prepare the embedded interpreter with the [lekalo-python Windows packager](https://github.com/ichinya/lekalo-python/blob/419fc8059b2f99f84d8ffb58a13e5c0dc64cddad/scripts/build-windows-runtime.ps1). Run `python scripts/package_windows.py <python-package> <new-django-package>` and point `runtime` at that generated directory. The script reuses the interpreter and its bundled dependencies for execution in the host AppContainer.

Run the reader tests with `python -m unittest discover -s tests -v`.
