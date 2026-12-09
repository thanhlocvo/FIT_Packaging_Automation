"""
SVN access through the svn command line client (read-only part, refactor step 8).

    client = SvnClient()
    rev = client.resolve_revision(config.apn)          # "latest" -> 36000
    client.export(config.apn.svn_link, rev, work_dir / "apn")

Every call runs with --non-interactive, a timeout and no console input, so a
login or certificate prompt can never hang the run: it fails with SvnError.
Credentials and server certificates come from the svn client's own cache
(log in once with TortoiseSVN or `svn info <url>`).

"latest" means the last-changed revision of that link, the same number
Readme.txt records. Exports are pinned to a revision with url@rev.
"""

import shutil
import subprocess
from pathlib import Path

from fit_release.config import LATEST, SvnSource

INFO_TIMEOUT_SEC = 60
EXPORT_TIMEOUT_SEC = 900


class SvnError(RuntimeError):
    """An svn command failed, timed out, or svn is not installed."""


class SvnClient:
    def __init__(self, svn: str = "svn", runner=subprocess.run):
        """
        svn    : the svn executable (name in PATH or full path)
        runner : replaceable for tests (same signature as subprocess.run)
        """
        self.svn = svn
        self.runner = runner

    # ------------------------------------------------------------------ #
    def _run(self, args: list[str], timeout: int) -> str:
        """Run svn with args; return stdout. Raises SvnError on any failure."""
        if self.runner is subprocess.run and shutil.which(self.svn) is None:
            raise SvnError(
                f"'{self.svn}' command not found in PATH. Install the svn command line "
                f"client (TortoiseSVN: select 'command line client tools' during setup)."
            )
        cmd = [self.svn, *args, "--non-interactive"]
        shown = " ".join(cmd)
        try:
            result = self.runner(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdin=subprocess.DEVNULL,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            raise SvnError(f"svn timed out after {timeout}s: {shown}") from None
        except OSError as exc:
            raise SvnError(f"could not start svn: {exc}") from None
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise SvnError(f"svn failed (exit code {result.returncode}): {shown}\n  {detail}")
        return result.stdout

    @staticmethod
    def _pinned(url: str, revision: int | None) -> str:
        """url@rev (peg revision). Without a revision, the URL as it is."""
        return f"{url}@{revision}" if revision is not None else url

    # ------------------------------------------------------------------ #
    def last_changed_revision(self, url: str, at_revision: int | None = None) -> int:
        """
        Revision at which url last changed (svn info --show-item last-changed-revision).
        at_revision: look at the path as it was in that revision (url@rev);
                     None = as it is now.
        """
        out = self._run(
            ["info", "--show-item", "last-changed-revision", self._pinned(url, at_revision)],
            INFO_TIMEOUT_SEC,
        ).strip()
        if not out.isdigit():
            raise SvnError(f"unexpected svn info output for {url}: {out!r}")
        return int(out)

    def resolve_revision(self, source: SvnSource) -> int:
        """A configured revision as a number: numbers stay, "latest" is looked up."""
        if source.svn_revision == LATEST:
            return self.last_changed_revision(source.svn_link)
        if isinstance(source.svn_revision, int) and not isinstance(source.svn_revision, bool):
            return source.svn_revision
        raise SvnError(f"invalid svn_revision {source.svn_revision!r} for {source.svn_link}")

    def export(self, url: str, revision: int, dest: Path) -> Path:
        """
        Export url at revision into dest (a file or folder, like the URL).
        dest must not exist yet; its parent folder is created if needed.
        """
        dest = Path(dest)
        if dest.exists():
            raise SvnError(f"export target already exists: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._run(
            ["export", "--quiet", self._pinned(url, revision), str(dest)],
            EXPORT_TIMEOUT_SEC,
        )
        if not dest.exists():
            raise SvnError(f"svn export reported success but {dest} was not created")
        return dest
