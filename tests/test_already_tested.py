"""Offline tests for .github/actions/already-tested/check.py."""
import contextlib
import datetime as dt
import importlib.util
import io
import os
import pathlib
import tempfile
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / ".github/actions/already-tested/check.py"
spec = importlib.util.spec_from_file_location("already_tested_check", SCRIPT)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

NOW = dt.datetime(2026, 1, 2, 12, 0, tzinfo=dt.timezone.utc)
REPO, TREE = "org/repo", "a" * 40
GREEN = [{"name": "Tests", "conclusion": "success"}, {"name": "Gate", "conclusion": "success"}]
ENV = {"GITHUB_REPOSITORY": REPO, "GH_TOKEN": "x",
       "GITHUB_WORKFLOW_REF": "org/repo/.github/workflows/validate.yml@refs/heads/main"}


def run(**over):
    base = {"id": 7, "event": "pull_request", "conclusion": "success",
            "updated_at": "2026-01-02T11:00:00Z",
            "head_repository": {"full_name": REPO}, "head_commit": {"tree_id": TREE}}
    return {**base, **over}


def ask(runs, jobs=GREEN):
    def get(path):
        return {"jobs": jobs} if "/jobs" in path else {"workflow_runs": runs}
    return bool(check.already_tested(get, "validate.yml", TREE, REPO, NOW, dt.timedelta(hours=24)))


class Decision(unittest.TestCase):
    def test_same_tree_counts(self):
        self.assertTrue(ask([run()]))

    def test_everything_else_does_not(self):
        cases = {
            "no run": [],
            "other tree": [run(head_commit={"tree_id": "b" * 40})],
            "no commit": [run(head_commit=None)],
            "red": [run(conclusion="failure")],
            "draft, all skipped": [run(conclusion="skipped")],
            "push run": [run(event="push")],
            "foreign fork": [run(head_repository={"full_name": "other/repo"})],
            "deleted fork": [run(head_repository=None)],
            "too old": [run(updated_at="2026-01-01T11:59:59Z")],
            "in the future": [run(updated_at="2026-01-02T12:00:01Z")],
        }
        for name, runs in cases.items():
            with self.subTest(name):
                self.assertFalse(ask(runs))

    def test_gate_must_have_run(self):
        self.assertFalse(ask([run()], []))
        self.assertFalse(ask([run()], [{"name": "Gate", "conclusion": "skipped"}]))
        self.assertFalse(ask([run()], [{"name": "Tests", "conclusion": "success"}]))


class WorkflowFile(unittest.TestCase):
    def test_name(self):
        self.assertEqual(check.workflow_file(ENV["GITHUB_WORKFLOW_REF"]), "validate.yml")

    def test_odd_reference(self):
        for ref in ("", "validate.yml", "o/r/.github/workflows/../x.yml@main", "o/r/.github/workflows/a b.yml@m"):
            with self.subTest(ref), self.assertRaises(ValueError):
                check.workflow_file(ref)


class Main(unittest.TestCase):
    def call(self, get, **env):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "out"
            with mock.patch.dict(os.environ, {**ENV, **env, "GITHUB_OUTPUT": str(out)}), \
                    mock.patch.object(check.subprocess, "run", return_value=mock.Mock(stdout=TREE + "\n")), \
                    mock.patch.object(check, "github", return_value=get), \
                    contextlib.redirect_stdout(io.StringIO()) as log:
                code = check.main()
            return code, out.read_text(encoding="utf-8"), log.getvalue()

    def test_match(self):
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        def get(path):
            return {"jobs": GREEN} if "/jobs" in path else {"workflow_runs": [run(updated_at=now)]}
        self.assertEqual(self.call(get)[:2], (0, "same=true\n"))

    def test_api_down(self):
        def get(_):
            raise OSError("secret detail")
        code, out, log = self.call(get)
        self.assertEqual((code, out), (0, "same=false\n"))
        self.assertNotIn("secret", log)

    def test_bad_input(self):
        for env in ({"GITHUB_REPOSITORY": "org/repo/../x"}, {"MAX_AGE_HOURS": "x"}, {"GITHUB_WORKFLOW_REF": "x"}):
            with self.subTest(env):
                self.assertEqual(self.call(lambda _: {}, **env)[:2], (0, "same=false\n"))


if __name__ == "__main__":
    unittest.main()
