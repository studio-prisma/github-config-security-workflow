"""Unit tests for the new-dependencies check. The registry is a table, no network."""
import datetime as dt
import importlib.util
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("new_deps", ROOT / ".github" / "actions" / "new-deps" / "check.py")
new_deps = importlib.util.module_from_spec(spec)
sys.modules["new_deps"] = new_deps
spec.loader.exec_module(new_deps)

NOW = dt.datetime(2026, 12, 24, tzinfo=dt.timezone.utc)


def registry(table):
    return lambda url: table.get(url, (404, None))


class ParseTests(unittest.TestCase):
    def test_package_json_skips_local_packages(self):
        text = '{"dependencies": {"left-pad": "^1", "@scope/Tool": "1.0.0", "mine": "workspace:*"},' \
               ' "devDependencies": {"vite": "5"}}'
        self.assertEqual(new_deps.parse("web/package.json", text), {"left-pad", "@scope/tool", "vite"})

    def test_composer_json_skips_platform_packages(self):
        text = '{"require": {"php": ">=8.2", "ext-json": "*", "monolog/monolog": "^3"}, "require-dev": {"phpunit/phpunit": "^11"}}'
        self.assertEqual(new_deps.parse("composer.json", text), {"monolog/monolog", "phpunit/phpunit"})

    def test_requirements_and_pyproject(self):
        req = "# comment\nRequests==2.31\nmy_pkg[extra]>=1 ; python_version<'3.12'\n-r other.txt\n--hash=sha256:abc\ngit+https://example.org/x.git\n"
        self.assertEqual(new_deps.parse("requirements-dev.txt", req), {"requests", "my-pkg"})
        toml = '[project]\ndependencies = ["httpx>=0.27"]\n[project.optional-dependencies]\ntest = ["pytest"]\n'
        self.assertEqual(new_deps.parse("pyproject.toml", toml), {"httpx", "pytest"})

    def test_broken_manifest_and_foreign_paths(self):
        self.assertEqual(new_deps.parse("package.json", "{broken"), set())
        self.assertIsNone(new_deps.kind_of("node_modules/x/package.json"))
        self.assertIsNone(new_deps.kind_of("vendor/a/b/composer.json"))
        self.assertIsNone(new_deps.kind_of("README.md"))


class JudgeTests(unittest.TestCase):
    def test_old_package_is_ok(self):
        table = {"https://registry.npmjs.org/left-pad": (200, {"time": {"created": "2014-03-14T00:00:00.000Z"}})}
        self.assertEqual(new_deps.judge("npm", "left-pad", 14, NOW, registry(table))[0], "ok")

    def test_young_package_is_bad(self):
        table = {"https://pypi.org/pypi/shiny-new/json": (200, {"releases": {
            "0.1": [{"upload_time_iso_8601": "2026-12-20T10:00:00.000000Z"}],
            "0.2": [{"upload_time_iso_8601": "2026-12-23T10:00:00.000000Z"}]}})}
        verdict, reason = new_deps.judge("pypi", "shiny-new", 14, NOW, registry(table))
        self.assertEqual((verdict, reason), ("bad", "first published 3 day(s) ago, minimum is 14"))

    def test_unknown_package_is_bad(self):
        self.assertEqual(new_deps.judge("composer", "acme/invented", 14, NOW, registry({})),
                         ("bad", "does not exist in the registry"))

    def test_packagist_uses_the_oldest_version(self):
        url = "https://repo.packagist.org/p2/monolog/monolog.json"
        table = {url: (200, {"packages": {"monolog/monolog": [{"time": "2026-12-01T00:00:00+00:00"},
                                                              {"time": "2011-02-01T00:00:00+00:00"}]}})}
        self.assertEqual(new_deps.judge("composer", "monolog/monolog", 14, NOW, registry(table))[0], "ok")

    def test_registry_outage_is_unknown_not_bad(self):
        self.assertEqual(new_deps.judge("npm", "left-pad", 14, NOW, lambda url: (0, None))[0], "unknown")

    def test_hostile_names_never_reach_the_registry(self):
        calls = []

        def spy(url):
            calls.append(url)
            return 404, None
        for kind, name in (("npm", "../../etc/passwd"), ("pypi", "a/b?x=1"), ("composer", "a/b/../../c")):
            self.assertEqual(new_deps.judge(kind, name, 14, NOW, spy), ("bad", "not a valid package name"))
        self.assertEqual(calls, [])

    def test_composer_name_pattern(self):
        ok = ("monolog/monolog", "a/b", "symfony/polyfill-php80", "my.vendor/my_pkg--x", "a-b_c.d/e1")
        bad = ("a", "/b", "a/", "a//b", "-a/b", "a-/b", "a/b-", "a/b---c", "a__b/c", "A/b", "a/b/c")
        for name in ok:
            self.assertTrue(new_deps.NAME["composer"].match(name), name)
        for name in bad:
            self.assertFalse(new_deps.NAME["composer"].match(name), name)

    def test_composer_name_pattern_is_linear(self):
        # Would take minutes with nested optional separators.
        start = time.perf_counter()
        self.assertFalse(new_deps.NAME["composer"].match("a" * 5000 + "/" + "a" * 5000 + "!"))
        self.assertLess(time.perf_counter() - start, 1.0)

    def test_fetch_refuses_everything_but_the_registries(self):
        for url in ("file:///etc/passwd", "http://registry.npmjs.org/x", "https://example.org/x"):
            with self.assertRaises(ValueError):
                new_deps.fetch(url)

    def test_scoped_npm_name_is_encoded(self):
        self.assertEqual(new_deps.registry_url("npm", "@scope/tool"), "https://registry.npmjs.org/@scope%2Ftool")


if __name__ == "__main__":
    unittest.main()
