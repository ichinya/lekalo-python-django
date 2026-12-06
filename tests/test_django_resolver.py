"""Check the example against Django's resolver when Django is installed."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples/catalog"))

try:
    from django.urls import resolve, reverse
except ModuleNotFoundError:
    resolve = None


@unittest.skipIf(resolve is None, "Install Django 5.2 to compare the example with the resolver")
class ResolverTests(unittest.TestCase):
    def test_expanded_catalog_routes(self):
        from django.conf import settings

        if not settings.configured:
            settings.configure(ROOT_URLCONF="urls", USE_I18N=False)
        from library import views

        match = resolve("/shelves/4/")
        self.assertIs(match.func, views.shelf)
        self.assertEqual(match.view_name, "library:shelf")
        self.assertEqual(match.kwargs, {"shelf": 4})
        self.assertEqual(reverse("welcome"), "/welcome")
