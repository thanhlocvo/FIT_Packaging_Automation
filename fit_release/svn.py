"""
SVN access through the svn command line client.

Read (refactor step 8):
    client = SvnClient()
    rev = client.resolve_revision(config.apn)          # "latest" -> 36000
    client.export(config.apn.svn_link, rev, work_dir / "apn")

Write (refactor step 15), used by the svn_commit step (Refactor_Proposal.md §5.2):
    client.exists(url)                                  # True / False
    client.copy(src_url, rev, dst_url, message)         # server-side copy -> new revision
    client.checkout(url, wc_dir)
    mirror_tree(build_dir, wc_dir)                      # wc content = build content
    client.sync(wc_dir)                                 # svn add "?" / svn rm "!"
    client.status(wc_dir)                               # [StatusEntry], for the review
    client.switch(wc_dir, copied_url)                   # (step 16) after copy, keep changes
    client.commit(wc_dir, message)                      # -> new revision

Every call runs with --non-interactive, a timeout and no console input, so a
login or certificate prompt can never hang the run: it fails with SvnError.
Credentials and server certificates come from the svn client's own cache
(log in once with TortoiseSVN or `svn info <url>`).

"latest" means the last-changed revision of that link, the same number
Readme.txt records. Exports are pinned to a revision with url@rev.

Local paths given to svn always end with "@" when they contain "@"
(file@2x.png would otherwise be read as "file" at revision "2x.png").
"""

import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from fit_release.config import LATEST, SvnSource

INFO_TIMEOUT_SEC = 60
EXPORT_TIMEOUT_SEC = 900
CHECKOUT_TIMEOUT_SEC = 900
STATUS_TIMEOUT_SEC = 300
COPY_TIMEOUT_SEC = 300
ADD_RM_TIMEOUT_SEC = 300
COMMIT_TIMEOUT_SEC = 1800

# svn error codes meaning "this URL / path does not exist"
_NOT_FOUND_CODES = ("E170000", "W170000", "E160013", "E200009", "W160013")

# wc-status item -> status letter, as `svn status` prints it
STATUS_LETTERS = {
    "added": "A", "deleted": "D", "modified": "M", "replaced": "R",
    "unversioned": "?", "missing": "!", "ignored": "I", "conflicted": "C",
    "obstructed": "~", "incomplete": "!", "external": "X", "normal": " ", "none": " ",
}
# a working copy in one of these states cannot be committed safely
_BLOCKING_ITEMS = ("conflicted", "obstructed", "incomplete")


@dataclass(frozen=True)
class StatusEntry:
    item: str          # wc-status item: added, modified, unversioned, missing, ...
    props: str         # property status: none, normal, modified, conflicted
    path: str          # relative to the working copy root, "/" separators

    @property
    def letters(self) -> str:
        """Two columns like `svn status`: item letter + property letter."""
        prop = {"modified": "M", "conflicted": "C"}.get(self.props, " ")
        return STATUS_LETTERS.get(self.item, "?") + prop

    def __str__(self) -> str:
        return f"{self.letters}  {self.path}"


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
        result, shown = self._exec(args, timeout)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise SvnError(f"svn failed (exit code {result.returncode}): {shown}\n  {detail}")
        return result.stdout

    def _exec(self, args: list[str], timeout: int):
        """Run svn; return (CompletedProcess, shown command). Raises only if svn cannot run."""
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
        return result, shown

    @staticmethod
    def _pinned(url: str, revision: int | None) -> str:
        """url@rev (peg revision). Without a revision, the URL as it is."""
        return f"{url}@{revision}" if revision is not None else url

    @staticmethod
    def _local(path) -> str:
        """A local path for svn: a trailing '@' stops svn reading '@...' as a revision."""
        text = str(path)
        return text + "@" if "@" in text else text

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

    # ------------------------------------------------------------------ #
    # write part (refactor step 15)
    # ------------------------------------------------------------------ #
    def exists(self, url: str, revision: int | None = None) -> bool:
        """True if url exists (at revision); False if svn says it does not."""
        result, shown = self._exec(["info", "--show-item", "kind", self._pinned(url, revision)],
                                   INFO_TIMEOUT_SEC)
        if result.returncode == 0:
            return True
        detail = (result.stderr or result.stdout or "").strip()
        if any(code in detail for code in _NOT_FOUND_CODES):
            return False
        raise SvnError(f"svn failed (exit code {result.returncode}): {shown}\n  {detail}")

    def copy(self, src_url: str, src_revision: int, dst_url: str, message: str) -> int | None:
        """
        Server-side copy src_url@src_revision -> dst_url (keeps the history).
        This is a commit. Returns the new revision. dst_url must not exist yet
        (svn would copy *into* it); its parent folder must exist.
        """
        if self.exists(dst_url):
            raise SvnError(f"copy target already exists: {dst_url}")
        out = self._run(["copy", self._pinned(src_url, src_revision), dst_url, "-m", message],
                        COPY_TIMEOUT_SEC)
        return committed_revision(out)

    def checkout(self, url: str, dest: Path, revision: int | None = None) -> Path:
        """Check out url (at revision, default HEAD) into dest, which must not exist yet."""
        dest = Path(dest)
        if dest.exists():
            raise SvnError(f"checkout target already exists: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._run(["checkout", "--quiet", self._pinned(url, revision), self._local(dest)],
                  CHECKOUT_TIMEOUT_SEC)
        if not (dest / ".svn").is_dir():
            raise SvnError(f"svn checkout reported success but {dest} is not a working copy")
        return dest

    def switch(self, wc: Path, url: str) -> None:
        """
        Point the working copy at url, keeping local changes. Used after
        `copy`: the copy is identical to what was checked out, so nothing
        comes in from the server and the local changes stay as they are.
        """
        self._run(["switch", "--quiet", url, self._local(wc)], CHECKOUT_TIMEOUT_SEC)

    def url_of(self, wc: Path) -> str:
        """The URL a working copy points at."""
        return self._run(["info", "--show-item", "url", self._local(wc)], INFO_TIMEOUT_SEC).strip()

    def status(self, wc: Path) -> list[StatusEntry]:
        """
        Changed entries of the working copy (svn status --xml --no-ignore),
        sorted by path. Ignored files are listed too: they are part of the build.
        """
        wc = Path(wc)
        out = self._run(["status", "--xml", "--no-ignore", self._local(wc)], STATUS_TIMEOUT_SEC)
        try:
            root = ET.fromstring(out)
        except ET.ParseError as exc:
            raise SvnError(f"cannot read svn status output for {wc}: {exc}") from None
        entries = []
        for entry in root.iter("entry"):
            status = entry.find("wc-status")
            if status is None:
                continue
            path = Path(entry.get("path", ""))
            try:
                rel = path.relative_to(wc).as_posix()
            except ValueError:
                rel = path.as_posix()
            entries.append(StatusEntry(status.get("item", "none"), status.get("props", "none"),
                                       "." if rel in ("", ".") else rel))
        return sorted(entries, key=lambda e: e.path)

    def sync(self, wc: Path) -> tuple[list[str], list[str]]:
        """
        Make svn match the files on disk: `svn add` every unversioned or
        ignored path, `svn delete` every missing one. Stops on a conflicted,
        obstructed or incomplete working copy. Returns (added, deleted).
        """
        wc = Path(wc)
        entries = self.status(wc)
        blocking = [str(e) for e in entries if e.item in _BLOCKING_ITEMS]
        if blocking:
            raise SvnError(f"working copy {wc} cannot be committed:\n  " + "\n  ".join(blocking))
        to_add = [e.path for e in entries if e.item in ("unversioned", "ignored")]
        to_delete = [e.path for e in entries if e.item == "missing"]
        for chunk in _chunks(to_add):
            self._run(["add", "--quiet", "--no-ignore", "--depth", "infinity",
                       *[self._local(wc / p) for p in chunk]], ADD_RM_TIMEOUT_SEC)
        for chunk in _chunks(to_delete):
            self._run(["delete", "--quiet", *[self._local(wc / p) for p in chunk]], ADD_RM_TIMEOUT_SEC)
        return to_add, to_delete

    def commit(self, wc: Path, message: str) -> int | None:
        """
        Commit the working copy. Returns the new revision, or None when there
        was nothing to commit.
        """
        out = self._run(["commit", "-m", message, self._local(wc)], COMMIT_TIMEOUT_SEC)
        if not out.strip():
            return None
        return committed_revision(out)


# --------------------------------------------------------------------------- #
def committed_revision(output: str) -> int | None:
    """
    The revision from 'Committed revision 36050.' A localized svn prints
    another sentence: then the last number of the last line is taken.
    """
    match = re.search(r"Committed revision (\d+)\.", output)
    if match:
        return int(match.group(1))
    lines = [line for line in output.strip().splitlines() if line.strip()]
    numbers = re.findall(r"\d+", lines[-1]) if lines else []
    return int(numbers[-1]) if numbers else None


def _chunks(items: list[str], size: int = 50):
    """Keep each command line well under the Windows limit."""
    for i in range(0, len(items), size):
        yield items[i:i + size]


def _make_writable(path: Path) -> None:
    """svn:needs-lock files are read-only in a working copy."""
    try:
        path.chmod(0o666)
    except OSError:
        pass


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        for child in path.rglob("*"):
            _make_writable(child)
        shutil.rmtree(path)
    else:
        _make_writable(path)
        path.unlink()


def mirror_tree(src: Path, wc: Path) -> tuple[list[str], list[str]]:
    """
    Make the working copy wc hold exactly the files of src (the build):
    remove what src does not have, copy in what is new or different.
    The .svn folder is never touched. Afterwards sync() turns the removed
    files into `svn delete` and the new ones into `svn add`.
    Returns (copied, removed) relative paths.
    """
    src, wc = Path(src), Path(wc)
    if not src.is_dir():
        raise SvnError(f"build folder not found: {src}")
    if not (wc / ".svn").is_dir():
        raise SvnError(f"not an SVN working copy (no .svn): {wc}")

    wanted = {p.relative_to(src): p.is_dir() for p in src.rglob("*")}
    if any(rel.parts[0] == ".svn" for rel in wanted):
        raise SvnError(f"build folder {src} contains a .svn folder")

    removed = []
    for dirpath, dirnames, filenames in os.walk(wc):                  # parents first
        here = Path(dirpath)
        if here == wc and ".svn" in dirnames:
            dirnames.remove(".svn")                                   # never look inside .svn
        for name in sorted(dirnames + filenames):
            path = here / name
            rel = path.relative_to(wc)
            if rel not in wanted or wanted[rel] != path.is_dir():
                _remove(path)
                removed.append(rel.as_posix())
        dirnames[:] = [d for d in dirnames if (here / d).is_dir()]    # not into removed ones

    copied = []
    for rel, is_dir in sorted(wanted.items()):
        target = wc / rel
        if is_dir:
            target.mkdir(exist_ok=True)
            continue
        source = src / rel
        if target.is_file() and target.stat().st_size == source.stat().st_size \
                and target.read_bytes() == source.read_bytes():
            continue                                                  # unchanged
        if target.exists():
            _make_writable(target)
        shutil.copy2(source, target)
        copied.append(rel.as_posix())
    return copied, removed
