"""
Step "mp_update": build the new FITModules_MP folder. Ported from
FITModules_MP_Update.py, plus Refactor_Proposal.md §3.3 (Readme sources) and
§4.3 (Doxygen replaced when linked, folder named from the new version).

Input:  exported source FITModules_MP, Doxygen link export, Readme sources (fetch)
        FITModules with the new APN (fitmodules_apn)
        new demo zip (zip_package)
Output: <workspace>/mp_update/<YYYYMMDD>_<serial>_<NAME>_v<maj>_<min>
        and a copy in <output_dir>/<same name>

 1. copy the source FITModules_MP under the new folder name
 2. FITModules: replace with the fitmodules_apn output
 3. Doxygen: replace with the "doxygen" link export, if there is one
 4. demo zip: remove the source one, add the new one
 5. Readme.txt: link + revision of FITModule / APN / Demos / Doxygen (§3.3),
    peer review link; line endings and the last newline kept as they are
 6. copy the folder to output_dir (a previous output of the same name is replaced)
"""

import shutil
from pathlib import Path

from fit_release import naming
from fit_release.steps import fetch, fitmodules_apn, zip_package

STEP = "mp_update"

# Readme section -> header line written to Readme.txt
README_HEADERS = {
    "FITModule": "FITModules:",
    "APN": "APN:",
    "Demos": "Demos:",
    "Doxygen": "Doxygen:",
}
# Header names also recognised in older Readme files (compared without the ":").
# A recognised header is rewritten to the README_HEADERS form.
README_HEADER_ALIASES = {
    "FITModule": ("FITModules", "FITModule", "SVN"),   # "SVN:" in older packages (e.g. DTC v4.70)
    "APN": ("APN",),
    "Demos": ("Demos",),
    "Doxygen": ("Doxygen",),                           # "Doxygen" without ":" in RIIC v3.12
}
README_PEER_REVIEW_HEADER = "Link to Peer Review for MP Package:"
README_REVISION_PREFIX = "Revision:"


class MpUpdateError(RuntimeError):
    """The FITModules_MP folder or its Readme.txt is not as expected."""


def mp_folder_name(ctx) -> str:
    m = ctx.config.module
    return naming.mp_folder_name(m.release_date, m.serial, m.name, m.version)


def mp_dir(ctx) -> Path:
    """The FITModules_MP folder this step builds (read by svn_commit)."""
    return ctx.work_dir / STEP / mp_folder_name(ctx)


# --------------------------------------------------------------------------- #
# 2-4. content
# --------------------------------------------------------------------------- #
def _replace_dir(target: Path, source: Path, label: str) -> None:
    if not source.is_dir():
        raise MpUpdateError(f"{label} source folder not found: {source}")
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(".svn"))
    print(f"  {label:10} replaced from {source}")


def _replace_demo_zip(mp: Path, old_name: str, new_zip: Path) -> None:
    if not new_zip.is_file():
        raise MpUpdateError(f"new demo zip not found (run zip_package first): {new_zip}")
    old = mp / old_name
    if not old.is_file():
        raise MpUpdateError(f"source demo zip {old_name} not found in {mp}")
    old.unlink()
    shutil.copy2(new_zip, mp / new_zip.name)
    if old_name == new_zip.name:
        print(f"  demo zip   replaced {new_zip.name}")
    else:
        print(f"  demo zip   {old_name} -> {new_zip.name}")


# --------------------------------------------------------------------------- #
# 5. Readme.txt
# --------------------------------------------------------------------------- #
def _find_header(lines: list[str], header: str, aliases: tuple[str, ...] = ()) -> int:
    names = {header.rstrip(":"), *aliases}
    found = [i for i, line in enumerate(lines) if line.strip().removesuffix(":").rstrip() in names]
    if len(found) != 1:
        accepted = " / ".join(f"'{n}:'" for n in sorted(names))
        raise MpUpdateError(f"Readme.txt: expected one {accepted} line, found {len(found)}")
    return found[0]


def _next_non_empty(lines: list[str], start: int, header: str) -> int:
    for i in range(start, len(lines)):
        if lines[i].strip():
            return i
    raise MpUpdateError(f"Readme.txt: no value line after '{header}'")


def _set_line(lines: list[str], index: int, new_value: str, changes: list) -> None:
    old_value = lines[index].strip()
    lines[index] = new_value
    if old_value == new_value:
        print(f"    [unchanged] {new_value}")
    else:
        print(f"    [updated]   {old_value}\n             -> {new_value}")
        changes.append({"old": old_value, "new": new_value})


def update_readme_text(text: str, sources: dict, peer_review_link: str) -> tuple[str, list]:
    """
    Readme layout, per section:   <Header>:    (FITModules: / APN: / Demos: / Doxygen:;
                                                 older headers are rewritten, see
                                                 README_HEADER_ALIASES)
                                  <svn_link>
                                  Revision: <number>
    and at the end:               Link to Peer Review for MP Package:
                                  <link>
    Returns the new text and the list of changed lines.
    """
    newline = "\r\n" if "\r\n" in text else "\n"
    ends_with_newline = text.endswith(("\r\n", "\n"))
    lines = text.splitlines()
    changes = []

    for section, header in README_HEADERS.items():
        print(f"  {header}")
        header_idx = _find_header(lines, header, README_HEADER_ALIASES[section])
        _set_line(lines, header_idx, header, changes)       # e.g. "SVN:" -> "FITModules:"
        link_idx = _next_non_empty(lines, header_idx + 1, header)
        _set_line(lines, link_idx, sources[section]["svn_link"], changes)
        rev_idx = _next_non_empty(lines, link_idx + 1, header)
        if not lines[rev_idx].strip().startswith(README_REVISION_PREFIX):
            raise MpUpdateError(f"Readme.txt: expected '{README_REVISION_PREFIX} ...' after the "
                                f"link of '{header}', found: {lines[rev_idx].strip()!r}")
        _set_line(lines, rev_idx, f"{README_REVISION_PREFIX} {sources[section]['revision']}", changes)

    print(f"  {README_PEER_REVIEW_HEADER}")
    header_idx = _find_header(lines, README_PEER_REVIEW_HEADER)
    link_idx = _next_non_empty(lines, header_idx + 1, README_PEER_REVIEW_HEADER)
    _set_line(lines, link_idx, peer_review_link, changes)

    return newline.join(lines) + (newline if ends_with_newline else ""), changes


def _update_readme(mp: Path, sources: dict, peer_review_link: str) -> list:
    path = mp / "Readme.txt"
    with path.open("r", encoding="utf-8", newline="") as f:
        text = f.read()
    text, changes = update_readme_text(text, sources, peer_review_link)
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(text)
    return changes


# --------------------------------------------------------------------------- #
# 6. output
# --------------------------------------------------------------------------- #
def _copy_to_output(mp: Path, output_dir: Path) -> Path:
    dest = output_dir / mp.name
    if dest.exists():
        if (dest / ".svn").exists():
            raise MpUpdateError(f"{dest} is an SVN working copy; choose another output_dir")
        shutil.rmtree(dest)
        print(f"  output     replaced the previous {dest}")
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(mp, dest)
    return dest


# --------------------------------------------------------------------------- #
def run(ctx) -> None:
    fetched = fetch.load_result(ctx)
    cfg = ctx.config
    out = ctx.step_dir(STEP)
    mp = mp_dir(ctx)

    shutil.copytree(fetched.source_mp_dir, mp, ignore=shutil.ignore_patterns(".svn"))
    if mp.name == fetched.source_mp_name:
        print(f"  folder     {mp.name} (unchanged)")
    else:
        print(f"  folder     {fetched.source_mp_name} -> {mp.name}")

    _replace_dir(mp / "FITModules", fitmodules_apn.output_dir(ctx), "FITModules")
    if cfg.doxygen is not None:
        _replace_dir(mp / "Doxygen", fetched.doxygen_dir, "Doxygen")
    else:
        print("  Doxygen    kept (doxygen: no_update)")
    _replace_demo_zip(mp, fetched.source_demo_zip.name, zip_package.demo_zip_path(ctx))

    print("  Readme.txt (proposal 3.3)")
    changes = _update_readme(mp, fetched.readme_sources, cfg.peer_review_link)

    dest = _copy_to_output(mp, cfg.output_dir)
    print(f"  output     {dest}")

    ctx.report.add("mp_update", "mp_folder", mp.name)
    ctx.report.add("mp_update", "source_mp_folder", fetched.source_mp_name)
    ctx.report.add("mp_update", "readme_changes", changes)
    ctx.report.add("mp_update", "output", str(dest))
