"""
Temporary workspace for one run.

Usage:
    with temp_workspace("fitmodules_dtc_v4.70_", debug=args.debug) as work_dir:
        ...  # all file changes happen inside work_dir

The folder is always removed when the block ends, whether it succeeded or
raised an error. With debug=True the folder is opened in the file explorer
first, and the script waits for Enter so the contents can be inspected.
"""

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path


def open_in_explorer(path: Path) -> None:
    """Open a folder in the system file explorer (Windows, macOS, Linux)."""
    if sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def _clear_readonly_and_retry(func, path, _exc) -> None:
    """rmtree error handler: Windows refuses to delete read-only files."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_dir(path: Path) -> bool:
    """Remove a folder tree, including read-only files. Returns True if it is gone."""
    if path.exists():
        shutil.rmtree(path, onexc=_clear_readonly_and_retry)
    return not path.exists()


@contextmanager
def temp_workspace(
    prefix: str,
    debug: bool = False,
    opener: Callable[[Path], None] = open_in_explorer,
    wait: Callable[[str], str] = input,
) -> Iterator[Path]:
    """
    Create a temp folder, yield its path, and always remove it afterwards.

    prefix : start of the folder name, e.g. "fitmodules_dtc_v4.70_"
    debug  : open the folder and wait for Enter before removing it
    opener, wait : replaceable for tests
    """
    work_dir = Path(tempfile.mkdtemp(prefix=prefix))
    print(f"[WORKSPACE] Created : {work_dir}")
    interrupted = False
    try:
        yield work_dir
    except KeyboardInterrupt:
        # Ctrl+C: the user wants out, so skip the debug pause
        interrupted = True
        raise
    finally:
        if debug and not interrupted:
            print(f"[WORKSPACE] Debug: opening {work_dir}")
            opener(work_dir)
            try:
                wait("[WORKSPACE] Press Enter to remove the workspace...")
            except (EOFError, KeyboardInterrupt):
                pass  # no console input or Ctrl+C: still clean up
        if remove_dir(work_dir):
            print(f"[WORKSPACE] Removed : {work_dir}")
        else:
            print(f"[WORKSPACE] WARNING: could not fully remove {work_dir}", file=sys.stderr)
