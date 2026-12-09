"""
Tests for the svn_commit step against a throw-away local repository
(svnadmin create + file:// URL). Skipped without svn / svnadmin.
"""

import copy
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from fit_release.config import load_config
from fit_release.report import RunReport
from fit_release.runner import Context, Options
from fit_release.steps import svn_commit
from fit_release.steps.svn_commit import SvnCommitError
from fit_release.svn import SvnClient
from fit_release.workspace import remove_dir
from tests.test_config import VALID

SOURCE = "20270129_1819_DTC_v4_70"


def write_files(root: Path, spec: dict) -> Path:
    for name, data in spec.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
    return root


def tree(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*")
            if p.is_file() and ".svn" not in p.relative_to(root).parts}


@unittest.skipUnless(shutil.which("svnadmin") and shutil.which("svn"), "svn / svnadmin not installed")
class SvnCommitStepTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_commit_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.repo = self.tmp / "repo"
        subprocess.run(["svnadmin", "create", str(self.repo)], check=True)
        self.root = self.repo.as_uri()
        seed = write_files(self.tmp / "seed", {
            f"{SOURCE}/Readme.txt": "Revision: 1\n",
            f"{SOURCE}/FITModules/r_dtc_rx_v4.70.zip": "old module",
            f"{SOURCE}/r01an1819xx0470-rx-dtc-dmac2.zip": "old demo",
            f"{SOURCE}/Doxygen/index.html": "doxygen"})
        subprocess.run(["svn", "import", "-q", "--non-interactive", "-m", "seed", str(seed),
                        f"{self.root}/trunk/FITModules_MP"], check=True, capture_output=True)
        subprocess.run(["svn", "mkdir", "--parents", "-q", "--non-interactive", "-m", "sandbox",
                        f"{self.root}/branches/sandbox"], check=True, capture_output=True)
        self.source_url = f"{self.root}/trunk/FITModules_MP/{SOURCE}"
        self.answers = []
        patch = mock.patch.object(svn_commit, "ask", self.fake_ask)
        patch.start()
        self.addCleanup(patch.stop)
        self.out = io.StringIO()
        redirect = redirect_stdout(self.out)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)

    def fake_ask(self, prompt):
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    def youngest(self) -> int:
        return int(subprocess.run(["svnlook", "youngest", str(self.repo)], capture_output=True,
                                  text=True, check=True).stdout)

    def context(self, target_parent=None, release_date="20270129", source_rev=2, **options):
        data = copy.deepcopy(VALID)
        data["module"]["release_date"] = release_date
        data["source_mp"] = {"svn_link": self.source_url, "svn_revision": "latest"}
        data["target_mp_parent"] = target_parent or f"{self.root}/branches/sandbox"
        data["output_dir"] = str(self.tmp / "out")
        (self.tmp / "release.json").write_text(json.dumps(data), encoding="utf-8")
        config = load_config(self.tmp / "release.json")
        ws = self.tmp / "ws"
        remove_dir(ws)                       # .svn files are read-only
        # what fetch and mp_update left in the workspace
        (ws / "fetch").mkdir(parents=True)
        (ws / "fetch" / "fetch_result.json").write_text(json.dumps({
            "revisions": {"source_mp": source_rev, "apn": source_rev},
            "source_mp_dir": "fetch/source_mp", "source_mp_name": SOURCE,
            "source_demo_zip": f"fetch/source_mp/r01an1819xx0470-rx-dtc-dmac2.zip",
            "fitmodules_dir": "fetch/source_mp/FITModules", "demos_dir": None,
            "doxygen_dir": "fetch/source_mp/Doxygen", "apn_pdfs": {}, "module_version": "4.70",
            "readme_sources": {}}))
        name = f"{release_date}_1819_DTC_v4_70"
        self.build = write_files(ws / "mp_update" / name, {
            "Readme.txt": "Revision: 2\n", "FITModules/r_dtc_rx_v4.70.zip": "new module",
            "FITModules/r_dtc_rx_v4.70.xml": "xml", "r01an1819xx0470-rx-dtc-dmac2.zip": "new demo",
            "Doxygen/index.html": "doxygen"})
        opts = Options(**options)
        return Context(config, opts, ws, RunReport(config, {}, ["svn_commit"]), SvnClient()), name

    def report(self, ctx) -> dict:
        ctx.report.write(self.tmp / "out")
        return json.loads((self.tmp / "out" / "run_report.json").read_text())["svn_commit"]

    # ------------------------------------------------------------------ #
    def test_dry_run_writes_nothing(self):
        before = self.youngest()
        ctx, name = self.context(release_date="20270630")
        svn_commit.run(ctx)
        self.assertEqual(self.youngest(), before)
        self.assertFalse(ctx.svn.exists(f"{self.root}/branches/sandbox/{name}"))
        rep = self.report(ctx)
        self.assertEqual(rep["mode"], "dry run")
        self.assertEqual(sorted(rep["status"]), [
            "A   FITModules/r_dtc_rx_v4.70.xml", "M   FITModules/r_dtc_rx_v4.70.zip",
            "M   Readme.txt", "M   r01an1819xx0470-rx-dtc-dmac2.zip"])
        self.assertIn("svn copy", self.out.getvalue())

    def test_commit_new_folder(self):
        ctx, name = self.context(commit=True)
        self.answers = ["yes"]
        svn_commit.run(ctx)
        target = f"{self.root}/branches/sandbox/{name}"
        rep = self.report(ctx)
        self.assertEqual((rep["copy_revision"], rep["commit_revision"]), (3, 4))
        self.assertEqual(tree(ctx.svn.export(target, 4, self.tmp / "check")), tree(self.build))
        log = subprocess.run(["svn", "log", "-v", "--stop-on-copy", "--non-interactive", target],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn(f"(from /trunk/FITModules_MP/{SOURCE}:2)", log)   # history kept
        self.assertIn("DTC v4.70 (20270129): FITModules_MP package update", log)
        # the source is not touched
        self.assertEqual(ctx.svn.last_changed_revision(self.source_url), 1)

    def test_commit_in_place(self):
        ctx, _ = self.context(target_parent=f"{self.root}/trunk/FITModules_MP", source_rev=1,
                              commit=True, yes=True)
        svn_commit.run(ctx)
        rep = self.report(ctx)
        self.assertIsNone(rep["copy_from"])
        self.assertEqual(rep["commit_revision"], 3)
        self.assertEqual(tree(ctx.svn.export(self.source_url, 3, self.tmp / "check")), tree(self.build))

    def test_in_place_stops_when_source_changed_after_fetch(self):
        ctx, _ = self.context(target_parent=f"{self.root}/trunk/FITModules_MP", source_rev=1,
                              commit=True, yes=True)
        subprocess.run(["svn", "mkdir", "-q", "--non-interactive", "-m", "someone else",
                        f"{self.source_url}/new_dir"], check=True, capture_output=True)
        before = self.youngest()
        with self.assertRaises(SvnCommitError) as err:
            svn_commit.run(ctx)
        self.assertIn("changed in SVN after this build fetched it (r1 -> r3)", str(err.exception))
        self.assertEqual(self.youngest(), before)

    def test_cancel_writes_nothing(self):
        for answers in (["no"], []):      # "no", and no console (EOF)
            with self.subTest(answers=answers):
                ctx, _ = self.context(commit=True)
                self.answers = list(answers)
                before = self.youngest()
                with self.assertRaises(SvnCommitError) as err:
                    svn_commit.run(ctx)
                self.assertIn("cancelled", str(err.exception))
                self.assertEqual(self.youngest(), before)

    def test_existing_target_stops_before_checkout(self):
        ctx, name = self.context(commit=True, yes=True)
        subprocess.run(["svn", "mkdir", "-q", "--non-interactive", "-m", "x",
                        f"{self.root}/branches/sandbox/{name}"], check=True, capture_output=True)
        with self.assertRaises(SvnCommitError) as err:
            svn_commit.run(ctx)
        self.assertIn("already exists", str(err.exception))
        self.assertFalse((ctx.work_dir / "svn_commit" / "wc").exists())

    def test_nothing_to_commit(self):
        ctx, _ = self.context(target_parent=f"{self.root}/trunk/FITModules_MP", source_rev=1,
                              commit=True, yes=True)
        shutil.rmtree(self.build)
        ctx.svn.export(self.source_url, 1, self.build)     # build == what SVN has
        before = self.youngest()
        svn_commit.run(ctx)
        self.assertEqual(self.youngest(), before)
        self.assertIsNone(self.report(ctx)["commit_revision"])


if __name__ == "__main__":
    unittest.main()
