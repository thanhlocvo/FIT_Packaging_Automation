#!/usr/bin/env python3
"""
FITModules_MP_Update.py

Update a FITModules_MP package (e.g. reference_material/20270129_1819_DTC_v4_70)
using the information provided in a JSON configuration file.
"""

import argparse
import json
import re
import sys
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
        ),
    )
    parser.add_argument(
        "config",
        type=Path,
        help="Path to the .json configuration file (module_info, dir_FITModules, "
             "path_zip_package, readme_info, dir_output).",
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
# Main
# --------------------------------------------------------------------------- #
def main() -> None:
    args = parse_args()
    try:
        config = load_config(args.config)
        step1_check_mp_folder(config)
        # TODO: Steps 2-9
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
