import json
import unittest
from pathlib import Path

from runtime.urlconf import DECLARATIONS, URLCONF, handle

ROOT = Path(__file__).resolve().parents[1]


def check(files, capability=URLCONF, root="urls"):
    rules = {
        "requires": [capability],
        "bindings": {URLCONF: {"root": root}},
        "checks": [{"id": "read"}],
    }
    return handle(
        {
            "operation": "check",
            "input": {
                "files": [{"path": p, "content": src} for p, src in files.items()],
                "rules": [{"id": "fixture", "rules": rules}],
            },
        }
    )


class UrlconfTests(unittest.TestCase):
    def setUp(self):
        src = ROOT / "examples/catalog"
        self.files = {p.relative_to(src).as_posix(): p.read_text() for p in src.rglob("*.py")}

    def test_literal_and_local_include(self):
        fact = check(self.files)["facts"]["fixture"]["read"]
        self.assertTrue(fact["complete"])
        self.assertEqual(
            fact["routes"],
            [
                {"path": "/welcome", "name": "welcome", "view": "library.views.welcome"},
                {
                    "path": "/shelves/<int:shelf>/",
                    "name": "library:shelf",
                    "view": "library.views.shelf",
                },
            ],
        )

    def test_original_order_and_default_namespace(self):
        self.files["urls.py"] = self.files["urls.py"].replace(', namespace="library"', "")
        fact = check(self.files)["facts"]["fixture"]["read"]
        self.assertEqual(fact["routes"][1]["name"], "books:shelf")

    def test_missing_include_and_conditional_have_explicit_gaps(self):
        del self.files["library/urls.py"]
        self.files["urls.py"] += "\nif flag:\n    urlpatterns += extra()\n"
        self.assertEqual(check(self.files), {"state": "partial", "facts": {}})
        fact = check(self.files, DECLARATIONS)["facts"]["fixture"]["read"]
        self.assertFalse(fact["complete"])
        self.assertEqual(
            fact["gaps"],
            [
                {"kind": "include", "prefix": "/shelves/", "module": "library.urls"},
                {"kind": "conditional-append", "prefix": "/", "module": "urls"},
            ],
        )

    def test_unrecognized_or_ambiguous_code_is_partial(self):
        for src in (
            "urlpatterns = make_patterns()",
            self.files["urls.py"].replace('"welcome", views', "dynamic(), views"),
            self.files["urls.py"].replace("django.urls import", "wrong.api import"),
            self.files["urls.py"] + "\nurlpatterns = []\n",
            'from django.urls import path, include\nurlpatterns = [path("", include("urls"))]',
        ):
            with self.subTest(src=src):
                self.assertEqual(check({"urls.py": src}, DECLARATIONS)["state"], "partial")

    def test_explicit_root_and_import_aliases(self):
        src = 'import django.urls as u\nfrom mod import handler as h\nurlpatterns = [u.path("", h)]'
        fact = check({"service/routes.py": src}, root="service.routes")["facts"]["fixture"]["read"]
        self.assertEqual(fact["routes"], [{"path": "/", "name": None, "view": "mod.handler"}])

    def test_metadata_matches_package(self):
        manifest = json.loads((ROOT / "lekalo.package.json").read_bytes())
        desc = handle({"operation": "describe", "input": {}})
        self.assertEqual((desc["id"], desc["version"]), (manifest["id"], manifest["version"]))


if __name__ == "__main__":
    unittest.main()
