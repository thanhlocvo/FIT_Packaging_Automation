import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from fit_release.config import load_config
from fit_release.runner import STATE_FILE, Options, RunError, run, select_steps
from tests.test_config import VALID

PREFIX = "fit_release_test_run_"


class FakeSteps(dict):
    """Step functions that record the order they ran in and write a marker file."""

    def __init__(self, fail_on=None):
        super().__init__()
        self.ran = []
        for name in ("fetch", "apn_compare", "fitmodules_apn", "zip_package", "mp_update", "svn_commit"):
            self[name] = self._make(name, fail_on)

    def _make(self, name, fail_on):
        def step(ctx):
            self.ran.append(name)
            (ctx.step_dir(name) / "done.txt").write_text(name)
            if name == fail_on:
                raise RuntimeError(f"{name} broke")
        return step


class SelectStepsTests(unittest.TestCase):
    def test_default_skips_optional_steps(self):
        self.assertEqual(select_steps(Options()),
                         ["fetch", "fitmodules_apn", "zip_package", "mp_update"])

    def test_compare_adds_apn_compare(self):
        self.assertEqual(select_steps(Options(compare=True)),
                         ["fetch", "apn_compare", "fitmodules_apn", "zip_package", "mp_update"])

    def test_commit_adds_svn_commit(self):
        self.assertEqual(select_steps(Options(commit=True)),
                         ["fetch", "fitmodules_apn", "zip_package", "mp_update", "svn_commit"])
        self.assertEqual(select_steps(Options(commit=True, compare=True))[-1], "svn_commit")

    def test_only_and_from(self):
        self.assertEqual(select_steps(Options(only="zip_package")), ["zip_package"])
        self.assertEqual(select_steps(Options(from_step="zip_package")), ["zip_package", "mp_update"])
        self.assertEqual(select_steps(Options(from_step="zip_package", commit=True)),
                         ["zip_package", "mp_update", "svn_commit"])
        # --only svn_commit without --commit: the step runs as a dry run
        self.assertEqual(select_steps(Options(only="svn_commit")), ["svn_commit"])

    def test_invalid_combinations(self):
        for opts in (Options(only="fetch", from_step="fetch"),
                     Options(yes=True),
                     Options(compare_headless=True),
                     Options(from_step="apn_compare"),
                     Options(from_step="svn_commit"),
                     Options(only="nope")):
            with self.subTest(opts=opts), self.assertRaises(RunError):
                select_steps(opts)

    def test_compare_headless_ok_with_only_apn_compare(self):
        self.assertEqual(select_steps(Options(only="apn_compare", compare_headless=True)), ["apn_compare"])


class RunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix=PREFIX)
        self.tmp = Path(self._tmp.name)
        data = copy.deepcopy(VALID)
        data["output_dir"] = str(self.tmp / "out")
        self.config_path = self.tmp / "release.json"
        self.config_path.write_text(json.dumps(data), encoding="utf-8")
        self.config = load_config(self.config_path)
        self._out = redirect_stdout(io.StringIO())
        self._err = redirect_stderr(io.StringIO())
        self._out.__enter__()
        self._err.__enter__()

    def tearDown(self):
        self._err.__exit__(None, None, None)
        self._out.__exit__(None, None, None)
        self._tmp.cleanup()

    def report(self) -> dict:
        return json.loads((self.tmp / "out" / "run_report.json").read_text(encoding="utf-8"))

    def test_full_run_in_temp_workspace(self):
        steps = FakeSteps()
        run(self.config, Options(), steps=steps, svn=object())
        self.assertEqual(steps.ran, ["fetch", "fitmodules_apn", "zip_package", "mp_update"])
        rep = self.report()
        self.assertEqual(rep["status"], "ok")
        self.assertEqual([s["status"] for s in rep["steps"]], ["ok"] * 4)
        self.assertFalse(rep["workspace"]["kept"])
        self.assertFalse(Path(rep["workspace"]["path"]).exists())  # temp workspace removed

    def test_failure_writes_report_and_stops(self):
        steps = FakeSteps(fail_on="zip_package")
        with self.assertRaises(RuntimeError):
            run(self.config, Options(), steps=steps, svn=object())
        self.assertEqual(steps.ran, ["fetch", "fitmodules_apn", "zip_package"])
        rep = self.report()
        self.assertEqual(rep["status"], "failed")
        self.assertIn("zip_package broke", rep["error"])
        self.assertEqual([s["status"] for s in rep["steps"]], ["ok", "ok", "failed"])

    def test_only_fetch_needs_no_workspace(self):
        steps = FakeSteps()
        run(self.config, Options(only="fetch"), steps=steps, svn=object())
        self.assertEqual(steps.ran, ["fetch"])

    def test_from_without_workspace_is_refused(self):
        steps = FakeSteps()
        with self.assertRaises(RunError) as ctx:
            run(self.config, Options(from_step="zip_package"), steps=steps, svn=object())
        self.assertIn("fetch, fitmodules_apn", str(ctx.exception))
        self.assertEqual(steps.ran, [])
        # a usage mistake does not overwrite the report of the last real run
        self.assertFalse((self.tmp / "out" / "run_report.json").exists())

    def test_resume_from_kept_workspace(self):
        ws = self.tmp / "ws"
        first = FakeSteps(fail_on="zip_package")
        with self.assertRaises(RuntimeError):
            run(self.config, Options(workspace=ws), steps=first, svn=object())
        state = json.loads((ws / STATE_FILE).read_text())
        self.assertEqual(state["completed"], ["fetch", "fitmodules_apn"])

        second = FakeSteps()
        run(self.config, Options(workspace=ws, from_step="zip_package"), steps=second, svn=object())
        self.assertEqual(second.ran, ["zip_package", "mp_update"])
        self.assertTrue((ws / "fetch" / "done.txt").exists())  # earlier result kept

    def test_rerun_clears_step_folder_and_later_steps(self):
        ws = self.tmp / "ws"
        run(self.config, Options(workspace=ws), steps=FakeSteps(), svn=object())
        (ws / "fitmodules_apn" / "stale.txt").write_text("old")
        steps = FakeSteps(fail_on="fitmodules_apn")
        with self.assertRaises(RuntimeError):
            run(self.config, Options(workspace=ws, only="fitmodules_apn"), steps=steps, svn=object())
        self.assertFalse((ws / "fitmodules_apn" / "stale.txt").exists())
        state = json.loads((ws / STATE_FILE).read_text())
        self.assertEqual(state["completed"], ["fetch"])  # later steps no longer done
        with self.assertRaises(RunError):
            run(self.config, Options(workspace=ws, only="mp_update"), steps=FakeSteps(), svn=object())

    def test_changed_config_is_refused(self):
        ws = self.tmp / "ws"
        run(self.config, Options(workspace=ws, only="fetch"), steps=FakeSteps(), svn=object())
        data = json.loads(self.config_path.read_text())
        data["peer_review_link"] = "https://jira.example/other"
        self.config_path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(RunError) as ctx:
            run(load_config(self.config_path), Options(workspace=ws, only="fitmodules_apn"),
                steps=FakeSteps(), svn=object())
        self.assertIn("different config", str(ctx.exception))

    def test_foreign_folder_is_not_used_as_workspace(self):
        ws = self.tmp / "my_files"
        ws.mkdir()
        (ws / "important.txt").write_text("keep me")
        with self.assertRaises(RunError):
            run(self.config, Options(workspace=ws), steps=FakeSteps(), svn=object())
        self.assertTrue((ws / "important.txt").exists())


if __name__ == "__main__":
    unittest.main()
