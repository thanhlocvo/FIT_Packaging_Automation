"""
Tests for fit_release/svn.py with a fake svn command (no server needed).
"""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fit_release.config import LATEST, SvnSource
from fit_release.svn import SvnClient, SvnError, committed_revision, mirror_tree

URL = "https://svn.example/repo/trunk/FITModules_MP/20270129_1819_DTC_v4_70"


class FakeSvn:
    """Records each call and answers with a prepared result."""

    def __init__(self, stdout="", stderr="", returncode=0, raise_exc=None, create=None):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode
        self.raise_exc = raise_exc
        self.create = create  # for export: "file" or "dir" -> create the target
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        if self.raise_exc:
            raise self.raise_exc
        if self.create and cmd[1] == "export":
            target = Path(cmd[-2])  # [..., url@rev, dest, --non-interactive]
            if self.create == "dir":
                target.mkdir()
            else:
                target.write_text("x")
        return subprocess.CompletedProcess(cmd, self.returncode, self.stdout, self.stderr)


class SvnClientTests(unittest.TestCase):
    def test_every_call_is_non_interactive_with_timeout_and_no_input(self):
        fake = FakeSvn(stdout="35331\n")
        SvnClient(runner=fake).last_changed_revision(URL)
        cmd, kwargs = fake.calls[0]
        self.assertIn("--non-interactive", cmd)
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertGreater(kwargs["timeout"], 0)

    def test_last_changed_revision(self):
        fake = FakeSvn(stdout="35331\n")
        self.assertEqual(SvnClient(runner=fake).last_changed_revision(URL), 35331)
        self.assertEqual(fake.calls[0][0][:4], ["svn", "info", "--show-item", "last-changed-revision"])
        self.assertEqual(fake.calls[0][0][4], URL)

    def test_last_changed_revision_at_pinned_revision(self):
        fake = FakeSvn(stdout="35331\n")
        SvnClient(runner=fake).last_changed_revision(f"{URL}/FITModules", at_revision=36000)
        self.assertEqual(fake.calls[0][0][4], f"{URL}/FITModules@36000")

    def test_resolve_revision(self):
        fake = FakeSvn(stdout="36041\n")
        client = SvnClient(runner=fake)
        self.assertEqual(client.resolve_revision(SvnSource(URL, 35287)), 35287)
        self.assertEqual(fake.calls, [])  # a number needs no svn call
        self.assertEqual(client.resolve_revision(SvnSource(URL, LATEST)), 36041)
        self.assertEqual(len(fake.calls), 1)

    def test_export_folder_pinned_to_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "sub" / "apn"
            fake = FakeSvn(create="dir")
            result = SvnClient(runner=fake).export(URL, 36000, dest)
            self.assertEqual(result, dest)
            self.assertTrue(dest.is_dir())
            cmd = fake.calls[0][0]
            self.assertEqual(cmd[1:3], ["export", "--quiet"])
            self.assertIn(f"{URL}@36000", cmd)

    def test_export_refuses_existing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = FakeSvn(create="dir")
            with self.assertRaises(SvnError) as ctx:
                SvnClient(runner=fake).export(URL, 36000, Path(tmp))
            self.assertIn("already exists", str(ctx.exception))
            self.assertEqual(fake.calls, [])

    def test_export_without_result_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SvnError):
                SvnClient(runner=FakeSvn()).export(URL, 36000, Path(tmp) / "out")

    def test_failure_shows_command_and_svn_message(self):
        fake = FakeSvn(returncode=1, stderr="svn: E170000: URL 'x' doesn't exist\n")
        with self.assertRaises(SvnError) as ctx:
            SvnClient(runner=fake).last_changed_revision(URL)
        msg = str(ctx.exception)
        self.assertIn("exit code 1", msg)
        self.assertIn("E170000", msg)
        self.assertIn(URL, msg)

    def test_timeout_and_start_failure(self):
        for exc, expected in ((subprocess.TimeoutExpired("svn", 60), "timed out"),
                              (FileNotFoundError("svn"), "could not start svn")):
            with self.subTest(expected=expected):
                with self.assertRaises(SvnError) as ctx:
                    SvnClient(runner=FakeSvn(raise_exc=exc)).last_changed_revision(URL)
                self.assertIn(expected, str(ctx.exception))

    def test_unexpected_info_output(self):
        with self.assertRaises(SvnError):
            SvnClient(runner=FakeSvn(stdout="Path: x\n")).last_changed_revision(URL)

    def test_missing_svn_executable(self):
        with self.assertRaises(SvnError) as ctx:
            SvnClient(svn="svn_does_not_exist_12345").last_changed_revision(URL)
        self.assertIn("not found in PATH", str(ctx.exception))


# --------------------------------------------------------------------------- #
# write part (refactor step 15)
# --------------------------------------------------------------------------- #
NOT_FOUND = (1, "", "svn: E170000: URL 'x' doesn't exist\n")


class ScriptedSvn:
    """Fake runner: answers per svn sub command with (returncode, stdout, stderr)."""

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        answer = self.answers.get(cmd[1], (0, "", ""))
        if callable(answer):
            answer = answer(cmd)
        code, out, err = answer
        return subprocess.CompletedProcess(cmd, code, out, err)

    def sub(self, name):
        return [c for c in self.calls if c[1] == name]


def status_xml(wc: Path, entries: list[tuple[str, str, str]]) -> str:
    rows = "".join(f'<entry path="{wc / p}"><wc-status item="{i}" props="{pr}" revision="1"/></entry>'
                   for p, i, pr in entries)
    return f'<?xml version="1.0"?><status><target path="{wc}">{rows}</target></status>'


class SvnWriteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_svnw_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_exists(self):
        self.assertTrue(SvnClient(runner=ScriptedSvn(info=(0, "dir\n", ""))).exists(URL))
        self.assertFalse(SvnClient(runner=ScriptedSvn(info=NOT_FOUND)).exists(URL))
        other = ScriptedSvn(info=(1, "", "svn: E170013: Unable to connect\n"))
        with self.assertRaises(SvnError) as ctx:  # a network error is not "does not exist"
            SvnClient(runner=other).exists(URL)
        self.assertIn("E170013", str(ctx.exception))

    def test_copy(self):
        fake = ScriptedSvn(info=NOT_FOUND, copy=(0, "\nCommitted revision 36050.\n", ""))
        rev = SvnClient(runner=fake).copy(URL, 36047, f"{URL}_new", "dtc v4.80: create")
        self.assertEqual(rev, 36050)
        cmd = fake.sub("copy")[0]
        self.assertEqual(cmd[1:6], ["copy", f"{URL}@36047", f"{URL}_new", "-m", "dtc v4.80: create"])
        self.assertIn("--non-interactive", cmd)

    def test_copy_refuses_existing_target(self):
        fake = ScriptedSvn(info=(0, "dir\n", ""))
        with self.assertRaises(SvnError) as ctx:
            SvnClient(runner=fake).copy(URL, 1, f"{URL}_new", "m")
        self.assertIn("already exists", str(ctx.exception))
        self.assertEqual(fake.sub("copy"), [])

    def test_checkout(self):
        dest = self.tmp / "wc@home"
        fake = ScriptedSvn(checkout=lambda cmd: (dest / ".svn").mkdir(parents=True) or (0, "", ""))
        self.assertEqual(SvnClient(runner=fake).checkout(URL, dest), dest)
        self.assertEqual(fake.calls[0][1:5], ["checkout", "--quiet", URL, f"{dest}@"])  # '@' escaped
        with self.assertRaises(SvnError):  # dest exists now
            SvnClient(runner=fake).checkout(URL, dest)
        with self.assertRaises(SvnError) as ctx:  # svn "succeeds" without a working copy
            SvnClient(runner=ScriptedSvn()).checkout(URL, self.tmp / "other")
        self.assertIn("not a working copy", str(ctx.exception))

    def test_status(self):
        wc = self.tmp / "wc"
        fake = ScriptedSvn(status=(0, status_xml(wc, [
            ("Readme.txt", "modified", "none"), ("FITModules/new.zip", "unversioned", "none"),
            ("old.zip", "missing", "none"), ("Doxygen", "normal", "modified")]), ""))
        entries = SvnClient(runner=fake).status(wc)
        self.assertEqual([str(e) for e in entries],
                         [" M  Doxygen", "?   FITModules/new.zip", "M   Readme.txt", "!   old.zip"])
        self.assertIn("--no-ignore", fake.calls[0])
        self.assertIn("--xml", fake.calls[0])

    def test_sync_adds_and_deletes(self):
        wc = self.tmp / "wc"
        fake = ScriptedSvn(status=(0, status_xml(wc, [
            ("a.zip", "unversioned", "none"), ("Thumbs.db", "ignored", "none"),
            ("old.zip", "missing", "none"), ("Readme.txt", "modified", "none")]), ""))
        added, deleted = SvnClient(runner=fake).sync(wc)
        self.assertEqual(added, ["Thumbs.db", "a.zip"])
        self.assertEqual(deleted, ["old.zip"])
        add = fake.sub("add")[0]
        self.assertIn("--no-ignore", add)
        self.assertIn(str(wc / "a.zip"), add)
        self.assertIn(str(wc / "old.zip"), fake.sub("delete")[0])

    def test_sync_stops_on_conflict(self):
        wc = self.tmp / "wc"
        fake = ScriptedSvn(status=(0, status_xml(wc, [
            ("a.zip", "unversioned", "none"), ("Readme.txt", "conflicted", "none")]), ""))
        with self.assertRaises(SvnError) as ctx:
            SvnClient(runner=fake).sync(wc)
        self.assertIn("C   Readme.txt", str(ctx.exception))
        self.assertEqual(fake.sub("add"), [])

    def test_sync_many_files_in_chunks(self):
        wc = self.tmp / "wc"
        files = [(f"f{i:03}.txt", "unversioned", "none") for i in range(120)]
        fake = ScriptedSvn(status=(0, status_xml(wc, files), ""))
        SvnClient(runner=fake).sync(wc)
        self.assertEqual(len(fake.sub("add")), 3)

    def test_commit(self):
        fake = ScriptedSvn(commit=(0, "Sending        Readme.txt\nTransmitting file data .done\n"
                                      "Committing transaction...\nCommitted revision 36051.\n", ""))
        self.assertEqual(SvnClient(runner=fake).commit(self.tmp, "msg"), 36051)
        self.assertEqual(fake.calls[0][1:4], ["commit", "-m", "msg"])
        self.assertIsNone(SvnClient(runner=ScriptedSvn(commit=(0, "", ""))).commit(self.tmp, "m"))

    def test_committed_revision_localized(self):
        self.assertEqual(committed_revision("リビジョン 36052 をコミットしました。\n"), 36052)
        self.assertIsNone(committed_revision("done\n"))


class MirrorTreeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_mirror_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def files(self, root: Path, spec: dict) -> Path:
        for name, data in spec.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data)
        return root

    def tree(self, root: Path) -> dict:
        return {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*")
                if p.is_file() and ".svn" not in p.relative_to(root).parts}

    def test_mirror(self):
        build = self.files(self.tmp / "build", {
            "Readme.txt": "new", "same.txt": "same", "FITModules/a.zip": "a", "new_dir/x.txt": "x",
            "was_file/inside.txt": "now a folder"})
        wc = self.files(self.tmp / "wc", {
            ".svn/wc.db": "db", "Readme.txt": "old", "same.txt": "same",
            "FITModules/a.zip": "a", "FITModules/old.zip": "old", "gone/y.txt": "y", "was_file": "file"})
        (wc / "Readme.txt").chmod(0o444)  # svn:needs-lock files are read-only
        copied, removed = mirror_tree(build, wc)
        self.assertEqual(self.tree(wc), self.tree(build))
        self.assertEqual((wc / ".svn/wc.db").read_text(), "db")
        self.assertEqual(sorted(copied), ["Readme.txt", "new_dir/x.txt", "was_file/inside.txt"])
        self.assertEqual(sorted(removed), ["FITModules/old.zip", "gone", "was_file"])

    def test_refuses_non_working_copy_and_svn_in_build(self):
        build = self.files(self.tmp / "build", {"a.txt": "a"})
        with self.assertRaises(SvnError):
            mirror_tree(build, self.files(self.tmp / "plain", {"a.txt": "a"}))
        self.files(build, {".svn/wc.db": "x"})
        with self.assertRaises(SvnError):
            mirror_tree(build, self.files(self.tmp / "wc", {".svn/wc.db": "db"}))


@unittest.skipUnless(shutil.which("svnadmin") and shutil.which("svn"), "svn / svnadmin not installed")
class LocalRepositoryTests(unittest.TestCase):
    """The whole write flow against a throw-away local repository (file:// URL)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_repo_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        repo = self.tmp / "repo"
        subprocess.run(["svnadmin", "create", str(repo)], check=True)
        self.root = repo.as_uri()
        seed = MirrorTreeTests.files(None, self.tmp / "seed", {
            "20270129_1819_DTC_v4_70/Readme.txt": "Revision: 1\n",
            "20270129_1819_DTC_v4_70/FITModules/r_dtc_rx_v4.70.zip": "module",
            "20270129_1819_DTC_v4_70/old_demo.zip": "demo"})
        subprocess.run(["svn", "import", "--quiet", "--non-interactive", "-m", "seed", str(seed),
                        f"{self.root}/FITModules_MP"], check=True)
        self.svn = SvnClient()

    def test_copy_checkout_mirror_sync_commit(self):
        parent = f"{self.root}/FITModules_MP"
        src, dst = f"{parent}/20270129_1819_DTC_v4_70", f"{parent}/20270630_1819_DTC_v4_80"
        self.assertTrue(self.svn.exists(src))
        self.assertFalse(self.svn.exists(dst))

        self.assertEqual(self.svn.copy(src, 1, dst, "dtc v4.80: create from v4.70"), 2)
        self.assertTrue(self.svn.exists(dst))
        with self.assertRaises(SvnError):
            self.svn.copy(src, 1, dst, "again")

        wc = self.svn.checkout(dst, self.tmp / "ws" / "wc")
        build = MirrorTreeTests.files(None, self.tmp / "build", {
            "Readme.txt": "Revision: 2\n", "FITModules/r_dtc_rx_v4.80.zip": "module 4.80",
            "new@2x.png": "png", "tool.pyc": "in the default global-ignores, still added"})
        mirror_tree(build, wc)
        added, deleted = self.svn.sync(wc)
        self.assertEqual(sorted(added), ["FITModules/r_dtc_rx_v4.80.zip", "new@2x.png", "tool.pyc"])
        self.assertEqual(sorted(deleted), ["FITModules/r_dtc_rx_v4.70.zip", "old_demo.zip"])
        self.assertEqual({str(e) for e in self.svn.status(wc)}, {
            "M   Readme.txt", "A   FITModules/r_dtc_rx_v4.80.zip", "A   tool.pyc",
            "A   new@2x.png", "D   FITModules/r_dtc_rx_v4.70.zip", "D   old_demo.zip"})

        self.assertEqual(self.svn.commit(wc, "dtc v4.80"), 3)
        self.assertEqual(self.svn.status(wc), [])
        self.assertIsNone(self.svn.commit(wc, "nothing"))

        out = self.svn.export(dst, 3, self.tmp / "check")
        self.assertEqual(MirrorTreeTests.tree(None, out), MirrorTreeTests.tree(None, build))
        # history kept: the copy knows where it came from
        log = subprocess.run(["svn", "log", "--stop-on-copy", "-v", "--non-interactive", dst],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("(from /FITModules_MP/20270129_1819_DTC_v4_70:1)", log)


if __name__ == "__main__":
    unittest.main()
