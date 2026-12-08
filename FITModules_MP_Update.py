#!/usr/bin/env python3
"""
FITModules_MP_Update.py

Update a FITModules_MP package (e.g. reference_material/20270129_1819_DTC_v4_70)
using the information provided in a JSON configuration file.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #
# FITModules_MP folder name: <release_date>_<serial>_<NAME>_v<major>_<minor>
#   e.g. 20270129_1819_DTC_v4_70
MP_FOLDER_PATTERN = re.compile(
    r"^(?P<release_date>\d{8})_(?P<serial>\d{4})_(?P<name>[A-Za-z0-9]+)_v(?P<version>\d+_\d+)$"
)
# Zip package name: r01an<serial>xx<version>-rx-...zip
#   e.g. r01an1819xx0470-rx-dtc-dmac2.zip
ZIP_SERIAL_PATTERN = re.compile(r"^r01an(?P<serial>\d{4})", re.IGNORECASE)

REQUIRED_TOP_KEYS = (
    "module_info",
    "dir_FITModules",
    "path_zip_package",
    "readme_info",
    "dir_output",
)
REQUIRED_MODULE_INFO_KEYS = ("dir_FITModules_MP", "name", "version", "release_date")
README_SVN_SECTIONS = ("FITModule", "APN", "Demos", "Doxygen")
REQUIRED_SVN_KEYS = ("svn_link", "svn_revision")

# readme_info section -> header line in Readme.txt
README_HEADERS = {
    "FITModule": "SVN:",
    "APN": "APN:",
    "Demos": "Demos:",
    "Doxygen": "Doxygen:",
}
README_PEER_REVIEW_HEADER = "Link to Peer Review for MP Package:"
README_REVISION_PREFIX = "Revision:"
SVN_TIMEOUT_SEC = 60


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Update a FITModules_MP package (FITModules folder, zip package, "
                    "Readme.txt and folder name) based on a JSON configuration file.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Example:\n"
            "  python FITModules_MP_Update.py DTC_Config/FITModules_MP_Update_DTC.json\n"
            "  python FITModules_MP_Update.py DTC_Config/FITModules_MP_Update_DTC.json --debug\n"
            "  python FITModules_MP_Update.py DTC_Config/FITModules_MP_Update_DTC.json --overwrite\n"
        ),
    )
    parser.add_argument(
        "config",
        type=Path,
        help="Path to the .json configuration file (module_info, dir_FITModules, "
             "path_zip_package, readme_info, dir_output).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Open the temp working directory in the file explorer and wait for "
             "Enter before it is removed (Step 8).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace the package folder in dir_output if it already exists "
             "(Step 7). Without this flag the script stops instead.",
    )
    return parser.parse_args()


# --------------------------------------------------------------------------- #
# Configuration & Validation
# --------------------------------------------------------------------------- #
def load_config(config_path: Path) -> dict:
    if config_path.suffix.lower() != ".json":
        raise ValueError(f"Config file must be a .json file: {config_path}")
    if not config_path.is_file():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as f:
        config = json.load(f)

    missing = [k for k in REQUIRED_TOP_KEYS if k not in config]
    if missing:
        raise KeyError(f"Missing top-level key(s) in config: {', '.join(missing)}")

    module_info = config["module_info"]
    missing = [k for k in REQUIRED_MODULE_INFO_KEYS if k not in module_info]
    if missing:
        raise KeyError(f"Missing key(s) in 'module_info': {', '.join(missing)}")

    readme_info = config["readme_info"]
    for section in README_SVN_SECTIONS:
        if section not in readme_info:
            raise KeyError(f"Missing section '{section}' in 'readme_info'")
        missing = [k for k in REQUIRED_SVN_KEYS if k not in readme_info[section]]
        if missing:
            raise KeyError(
                f"Missing key(s) in 'readme_info.{section}': {', '.join(missing)}"
            )
    if "Peer_Review_Link" not in readme_info:
        raise KeyError("Missing key 'Peer_Review_Link' in 'readme_info'")

    return config


# --------------------------------------------------------------------------- #
# Step 1: Check FITModules_MP folder matches module info
# --------------------------------------------------------------------------- #
def step1_check_mp_folder(config: dict) -> dict:
    """
    Check that the source FITModules_MP folder name matches module_info.name
    and the module serial (taken from the input zip package name).

    Returns the parsed parts of the current folder name.
    """
    print("[Step 1] Checking FITModules_MP folder against module info...")

    module_info = config["module_info"]
    mp_dir = Path(module_info["dir_FITModules_MP"])
    if not mp_dir.is_dir():
        raise FileNotFoundError(f"FITModules_MP folder not found: {mp_dir}")

    match = MP_FOLDER_PATTERN.match(mp_dir.name)
    if not match:
        raise ValueError(
            f"FITModules_MP folder name '{mp_dir.name}' does not match pattern "
            f"<release_date>_<serial>_<NAME>_v<major>_<minor>"
        )
    folder_parts = match.groupdict()

    # Module serial comes from the input zip package name (r01an<serial>...)
    zip_name = Path(config["path_zip_package"]).name
    zip_match = ZIP_SERIAL_PATTERN.match(zip_name)
    if not zip_match:
        raise ValueError(
            f"Cannot extract module serial from zip package name '{zip_name}' "
            f"(expected 'r01an<serial>...')"
        )
    module_serial = zip_match.group("serial")

    expected_name = module_info["name"].upper()
    errors = []
    if folder_parts["name"] != expected_name:
        errors.append(
            f"name mismatch: folder '{folder_parts['name']}' vs "
            f"module_info.name '{module_info['name']}' (expected '{expected_name}')"
        )
    if folder_parts["serial"] != module_serial:
        errors.append(
            f"serial mismatch: folder '{folder_parts['serial']}' vs "
            f"zip package '{module_serial}'"
        )
    if errors:
        raise ValueError("Step 1 check failed:\n  - " + "\n  - ".join(errors))

    folder_parts["module_serial"] = module_serial
    print(f"  Folder : {mp_dir.name}")
    print(f"  Name   : {folder_parts['name']} == {expected_name}  [OK]")
    print(f"  Serial : {folder_parts['serial']} == {module_serial}  [OK]")
    return folder_parts


# --------------------------------------------------------------------------- #
# Step 2: Copy FITModules_MP to a temp working directory
# --------------------------------------------------------------------------- #
def step2_copy_to_temp(config: dict) -> tuple[Path, Path]:
    """
    Copy the source FITModules_MP folder into a new temp directory.
    The .svn metadata folder is not copied.

    Returns (tmp_dir, tmp_mp_dir). All later steps modify tmp_mp_dir only.
    """
    print("[Step 2] Copying FITModules_MP to temp directory...")

    module_info = config["module_info"]
    src_mp_dir = Path(module_info["dir_FITModules_MP"])
    prefix = f"fitmodules_mp_{module_info['name']}_v{module_info['version']}_"

    tmp_dir = Path(tempfile.mkdtemp(prefix=prefix))
    tmp_mp_dir = tmp_dir / src_mp_dir.name
    shutil.copytree(src_mp_dir, tmp_mp_dir, ignore=shutil.ignore_patterns(".svn"))

    print(f"  Source : {src_mp_dir.resolve()}")
    print(f"  Temp   : {tmp_mp_dir}")
    return tmp_dir, tmp_mp_dir


# --------------------------------------------------------------------------- #
# Step 3: Replace FITModules folder in temp FITModules_MP
# --------------------------------------------------------------------------- #
def step3_replace_fitmodules(config: dict, tmp_mp_dir: Path) -> None:
    """
    Replace <tmp_mp_dir>/FITModules with the FITModules folder given by
    config["dir_FITModules"]. The .svn metadata folder is not copied.
    """
    print("[Step 3] Replacing FITModules folder...")

    src_fitmodules = Path(config["dir_FITModules"])
    if not src_fitmodules.is_dir():
        raise FileNotFoundError(f"Source FITModules folder not found: {src_fitmodules}")

    # Sanity check: the new FITModules should contain r_<name>_rx_v<version>
    module_info = config["module_info"]
    expected_module = f"r_{module_info['name']}_rx_v{module_info['version']}"
    if not (src_fitmodules / expected_module).is_dir():
        print(
            f"  WARNING: '{expected_module}' not found in source FITModules "
            f"({src_fitmodules.resolve()})",
            file=sys.stderr,
        )

    dst_fitmodules = tmp_mp_dir / "FITModules"
    if dst_fitmodules.is_dir():
        shutil.rmtree(dst_fitmodules)
        print(f"  Removed : {dst_fitmodules}")
    else:
        print(
            f"  WARNING: no existing FITModules folder in {tmp_mp_dir}, creating new one",
            file=sys.stderr,
        )

    shutil.copytree(src_fitmodules, dst_fitmodules, ignore=shutil.ignore_patterns(".svn"))
    print(f"  Copied  : {src_fitmodules.resolve()}")
    print(f"       -> : {dst_fitmodules}")


# --------------------------------------------------------------------------- #
# Step 4: Replace zip package in temp FITModules_MP
# --------------------------------------------------------------------------- #
def step4_replace_zip_package(config: dict, tmp_mp_dir: Path) -> None:
    """
    Remove the existing .zip package at the top level of tmp_mp_dir and copy
    in the zip package given by config["path_zip_package"].
    """
    print("[Step 4] Replacing zip package...")

    src_zip = Path(config["path_zip_package"])
    if src_zip.suffix.lower() != ".zip":
        raise ValueError(f"path_zip_package must be a .zip file: {src_zip}")
    if not src_zip.is_file():
        raise FileNotFoundError(f"Zip package not found: {src_zip}")

    old_zips = sorted(tmp_mp_dir.glob("*.zip"))
    if len(old_zips) > 1:
        names = ", ".join(z.name for z in old_zips)
        raise ValueError(
            f"Expected one .zip package in {tmp_mp_dir.name}, found {len(old_zips)}: {names}"
        )
    if not old_zips:
        print(
            f"  WARNING: no existing .zip package in {tmp_mp_dir.name}, adding new one",
            file=sys.stderr,
        )
    for old_zip in old_zips:
        old_zip.unlink()
        print(f"  Removed : {old_zip.name}")

    dst_zip = tmp_mp_dir / src_zip.name
    shutil.copy2(src_zip, dst_zip)
    print(f"  Copied  : {src_zip.resolve()}")
    print(f"       -> : {dst_zip}")


# --------------------------------------------------------------------------- #
# Step 5: Update Readme.txt
# --------------------------------------------------------------------------- #
def get_svn_last_changed_revision(svn_link: str) -> str:
    """Return the last-changed-revision of an SVN URL using the svn CLI."""
    if shutil.which("svn") is None:
        raise FileNotFoundError(
            "'svn' command not found in PATH (needed for svn_revision = \"latest\")"
        )
    cmd = [
        "svn", "info", "--non-interactive",
        "--show-item", "last-changed-revision",
        svn_link,
    ]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=SVN_TIMEOUT_SEC
        )
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"svn info timed out after {SVN_TIMEOUT_SEC}s: {svn_link}")
    revision = result.stdout.strip()
    if result.returncode != 0 or not revision.isdigit():
        raise RuntimeError(
            f"svn info failed for {svn_link}:\n  {result.stderr.strip() or revision}"
        )
    return revision


def resolve_svn_revision(section: str, svn_revision, svn_link: str) -> str:
    """svn_revision may be a number, a numeric string, or "latest"."""
    if isinstance(svn_revision, int) and not isinstance(svn_revision, bool):
        return str(svn_revision)
    if isinstance(svn_revision, str):
        value = svn_revision.strip()
        if value.isdigit():
            return value
        if value.lower() == "latest":
            revision = get_svn_last_changed_revision(svn_link)
            print(f"  {section}: latest -> r{revision}")
            return revision
    raise ValueError(
        f"readme_info.{section}.svn_revision must be a number or \"latest\", "
        f"got {svn_revision!r}"
    )


def _find_header(lines: list[str], header: str) -> int:
    for i, line in enumerate(lines):
        if line.strip() == header:
            return i
    raise ValueError(f"Header '{header}' not found in Readme.txt")


def _next_non_empty(lines: list[str], start: int, header: str) -> int:
    for i in range(start, len(lines)):
        if lines[i].strip():
            return i
    raise ValueError(f"No value line found after '{header}' in Readme.txt")


def _set_line(lines: list[str], index: int, new_value: str) -> None:
    old_value = lines[index].strip()
    lines[index] = new_value
    status = "unchanged" if old_value == new_value else "updated"
    print(f"    [{status}] {old_value}")
    if status == "updated":
        print(f"           -> {new_value}")


def step5_update_readme(config: dict, tmp_mp_dir: Path) -> None:
    """
    Update the SVN links, revisions and Peer Review link in Readme.txt.

    Expected Readme.txt layout for each section:
        <Header>:
        <svn_link>
        Revision: <number>
    and at the end:
        Link to Peer Review for MP Package:
        <link>
    """
    print("[Step 5] Updating Readme.txt...")

    readme_path = tmp_mp_dir / "Readme.txt"
    if not readme_path.is_file():
        candidates = [p for p in tmp_mp_dir.iterdir()
                      if p.is_file() and p.name.lower() == "readme.txt"]
        if not candidates:
            raise FileNotFoundError(f"Readme.txt not found in {tmp_mp_dir}")
        readme_path = candidates[0]

    readme_info = config["readme_info"]

    # Resolve all revisions first so svn errors are raised before editing
    revisions = {
        section: resolve_svn_revision(
            section,
            readme_info[section]["svn_revision"],
            readme_info[section]["svn_link"],
        )
        for section in README_SVN_SECTIONS
    }

    # Keep the original line endings (Readme.txt uses CRLF)
    with readme_path.open("r", encoding="utf-8", newline="") as f:
        text = f.read()
    newline = "\r\n" if "\r\n" in text else "\n"
    ends_with_newline = text.endswith(("\r\n", "\n"))
    lines = text.splitlines()

    for section in README_SVN_SECTIONS:
        header = README_HEADERS[section]
        print(f"  {header}")
        header_idx = _find_header(lines, header)

        link_idx = _next_non_empty(lines, header_idx + 1, header)
        _set_line(lines, link_idx, readme_info[section]["svn_link"])

        rev_idx = _next_non_empty(lines, link_idx + 1, header)
        if not lines[rev_idx].strip().startswith(README_REVISION_PREFIX):
            raise ValueError(
                f"Expected '{README_REVISION_PREFIX} ...' after the link of "
                f"'{header}' in Readme.txt, found: {lines[rev_idx].strip()!r}"
            )
        _set_line(lines, rev_idx, f"{README_REVISION_PREFIX} {revisions[section]}")

    print(f"  {README_PEER_REVIEW_HEADER}")
    header_idx = _find_header(lines, README_PEER_REVIEW_HEADER)
    link_idx = _next_non_empty(lines, header_idx + 1, README_PEER_REVIEW_HEADER)
    _set_line(lines, link_idx, readme_info["Peer_Review_Link"])

    new_text = newline.join(lines) + (newline if ends_with_newline else "")
    with readme_path.open("w", encoding="utf-8", newline="") as f:
        f.write(new_text)
    print(f"  Saved   : {readme_path}")


# --------------------------------------------------------------------------- #
# Step 6: Rename temp FITModules_MP folder
# --------------------------------------------------------------------------- #
def build_mp_folder_name(module_info: dict, module_serial: str) -> str:
    """
    Build <release_date>_<serial>_<NAME>_v<major>_<minor>
    e.g. release_date "20270129", serial "1819", name "dtc", version "4.70"
         -> 20270129_1819_DTC_v4_70
    """
    release_date = str(module_info["release_date"]).strip()
    try:
        datetime.strptime(release_date, "%Y%m%d")
    except ValueError:
        raise ValueError(
            f"module_info.release_date must be a valid date in YYYYMMDD format, "
            f"got {release_date!r}"
        )

    version = str(module_info["version"]).strip()
    if not re.fullmatch(r"\d+\.\d+", version):
        raise ValueError(
            f"module_info.version must look like <major>.<minor> (e.g. \"4.70\"), "
            f"got {version!r}"
        )

    name = module_info["name"].strip().upper()
    return f"{release_date}_{module_serial}_{name}_v{version.replace('.', '_')}"


def step6_rename_mp_folder(config: dict, tmp_mp_dir: Path, module_serial: str) -> Path:
    """Rename tmp_mp_dir to the new name built from module_info. Returns new path."""
    print("[Step 6] Renaming FITModules_MP folder...")

    new_name = build_mp_folder_name(config["module_info"], module_serial)
    if not MP_FOLDER_PATTERN.match(new_name):
        raise ValueError(f"Built folder name '{new_name}' does not match the expected pattern")

    if new_name == tmp_mp_dir.name:
        print(f"  [unchanged] {new_name}")
        return tmp_mp_dir

    new_mp_dir = tmp_mp_dir.with_name(new_name)
    if new_mp_dir.exists():
        raise FileExistsError(f"Target folder already exists: {new_mp_dir}")
    tmp_mp_dir.rename(new_mp_dir)
    print(f"  [updated] {tmp_mp_dir.name}")
    print(f"         -> {new_name}")
    return new_mp_dir


# --------------------------------------------------------------------------- #
# Step 7: Copy updated FITModules_MP to output dir
# --------------------------------------------------------------------------- #
def _is_same_or_inside(path: Path, other: Path) -> bool:
    """True if path is other, or path is inside other."""
    try:
        path.resolve().relative_to(other.resolve())
        return True
    except ValueError:
        return False


def step7_copy_to_output(config: dict, tmp_mp_dir: Path, overwrite: bool) -> Path:
    """
    Copy tmp_mp_dir to <dir_output>/<FITModules_MP folder name>.
    Returns the output package path.
    """
    print("[Step 7] Copying updated FITModules_MP to output dir...")

    output_dir = Path(config["dir_output"])
    dst_mp_dir = output_dir / tmp_mp_dir.name

    # Never overwrite or delete the inputs of this run
    inputs = {
        "module_info.dir_FITModules_MP": Path(config["module_info"]["dir_FITModules_MP"]),
        "dir_FITModules": Path(config["dir_FITModules"]),
        "path_zip_package": Path(config["path_zip_package"]),
    }
    for key, input_path in inputs.items():
        if _is_same_or_inside(input_path, dst_mp_dir):
            raise ValueError(
                f"Output folder {dst_mp_dir.resolve()} would overwrite the input "
                f"'{key}' ({input_path.resolve()}). Choose another dir_output."
            )

    if dst_mp_dir.exists():
        if not overwrite:
            raise FileExistsError(
                f"Output folder already exists: {dst_mp_dir.resolve()}\n"
                f"  Remove it, or run again with --overwrite to replace it."
            )
        shutil.rmtree(dst_mp_dir)
        print(f"  Removed : {dst_mp_dir.resolve()} (--overwrite)")

    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(tmp_mp_dir, dst_mp_dir)
    print(f"  Copied  : {tmp_mp_dir}")
    print(f"       -> : {dst_mp_dir.resolve()}")
    return dst_mp_dir


# --------------------------------------------------------------------------- #
# Step 8: (debug) Open temp dir in file explorer and wait for Enter
# --------------------------------------------------------------------------- #
def step8_open_temp_for_review(tmp_dir: Path) -> None:
    print(f"[Step 8] Opening temp directory for review: {tmp_dir}")
    if sys.platform.startswith("win"):
        os.startfile(tmp_dir)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.run(["open", str(tmp_dir)], check=False)
    else:
        subprocess.run(["xdg-open", str(tmp_dir)], check=False)
    input("  Press Enter to continue (temp directory will be removed)...")


# --------------------------------------------------------------------------- #
# Step 9: Remove temp dir
# --------------------------------------------------------------------------- #
def step9_remove_temp(tmp_dir: Path) -> None:
    print(f"[Step 9] Removing temp directory: {tmp_dir}")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    if tmp_dir.exists():
        print(f"  WARNING: could not fully remove {tmp_dir}", file=sys.stderr)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    args = parse_args()
    tmp_dir = None
    try:
        config = load_config(args.config)
        folder_parts = step1_check_mp_folder(config)
        tmp_dir, tmp_mp_dir = step2_copy_to_temp(config)
        step3_replace_fitmodules(config, tmp_mp_dir)
        step4_replace_zip_package(config, tmp_mp_dir)
        step5_update_readme(config, tmp_mp_dir)
        tmp_mp_dir = step6_rename_mp_folder(
            config, tmp_mp_dir, folder_parts["module_serial"]
        )
        step7_copy_to_output(config, tmp_mp_dir, args.overwrite)
        if args.debug:
            step8_open_temp_for_review(tmp_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if tmp_dir is not None:
            step9_remove_temp(tmp_dir)


if __name__ == "__main__":
    main()
