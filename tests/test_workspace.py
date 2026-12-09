import io
import os
import stat
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from fit_release.workspace import remove_dir, temp_workspace

PREFIX = "fit_release_test_ws_"


def leftovers() -> list[Path]:
    return list(Path(tempfile.gettempdir()).glob(f"{PREFIX}*"))


class TempWorkspaceTests(unittest.TestCase):
    def setUp(self):
        # Silence the [WORKSPACE] log lines during tests
        self._out = redirect_stdout(io.StringIO())
        self._err = redirect_stderr(io.StringIO())
        self._out.__enter__()
        self._err.__enter__()
        self.opened = []
        self.waited = []

    def tearDown(self):
        self._err.__exit__(None, None, None)
        self._out.__exit__(None, None, None)
        self.assertEqual(leftovers(), [], "temp folders left behind")

    def _opener(self, path):
        self.opened.append(path)

    def _wait(self, prompt):
        self.waited.append(prompt)
        return ""

    def test_created_with_prefix_and_removed_on_success(self):
        with temp_workspace(PREFIX, opener=self._opener, wait=self._wait) as ws:
            self.assertTrue(ws.is_dir())
            self.assertTrue(ws.name.startswith(PREFIX))
            (ws / "sub").mkdir()
            (ws / "sub" / "file.txt").write_text("x")
        self.assertFalse(ws.exists())
        self.assertEqual(self.opened, [])  # no debug -> no explorer
        self.assertEqual(self.waited, [])

    def test_removed_on_error_and_error_propagates(self):
        with self.assertRaises(ValueError):
            with temp_workspace(PREFIX, opener=self._opener, wait=self._wait) as ws:
                (ws / "file.txt").write_text("x")
                raise ValueError("boom")
        self.assertFalse(ws.exists())

    def test_debug_opens_and_waits_before_removal(self):
        seen_during_wait = []

        def wait(prompt):
            seen_during_wait.append(ws.exists())  # still there while waiting
            return ""

        with temp_workspace(PREFIX, debug=True, opener=self._opener, wait=wait) as ws:
            pass
        self.assertEqual(self.opened, [ws])
        self.assertEqual(seen_during_wait, [True])
        self.assertFalse(ws.exists())

    def test_debug_pauses_on_error_too(self):
        with self.assertRaises(RuntimeError):
            with temp_workspace(PREFIX, debug=True, opener=self._opener, wait=self._wait) as ws:
                raise RuntimeError("boom")
        self.assertEqual(self.opened, [ws])
        self.assertEqual(len(self.waited), 1)
        self.assertFalse(ws.exists())

    def test_ctrl_c_skips_debug_pause_but_cleans_up(self):
        with self.assertRaises(KeyboardInterrupt):
            with temp_workspace(PREFIX, debug=True, opener=self._opener, wait=self._wait) as ws:
                raise KeyboardInterrupt
        self.assertEqual(self.opened, [])
        self.assertEqual(self.waited, [])
        self.assertFalse(ws.exists())

    def test_ctrl_c_or_no_input_at_prompt_still_cleans_up(self):
        for exc in (KeyboardInterrupt, EOFError):
            def wait(prompt, exc=exc):
                raise exc
            with temp_workspace(PREFIX, debug=True, opener=self._opener, wait=wait) as ws:
                pass
            self.assertFalse(ws.exists(), exc.__name__)

    def test_readonly_files_are_removed(self):
        with temp_workspace(PREFIX, opener=self._opener, wait=self._wait) as ws:
            f = ws / "readonly.txt"
            f.write_text("x")
            os.chmod(f, stat.S_IREAD)
        self.assertFalse(ws.exists())


class RemoveDirTests(unittest.TestCase):
    def test_missing_folder_is_ok(self):
        missing = Path(tempfile.gettempdir()) / f"{PREFIX}does_not_exist"
        self.assertTrue(remove_dir(missing))


if __name__ == "__main__":
    unittest.main()
