"""
Tests for fit_release/svn.py with a fake svn command (no server needed).
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

from fit_release.config import LATEST, SvnSource
from fit_release.svn import SvnClient, SvnError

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


if __name__ == "__main__":
    unittest.main()
