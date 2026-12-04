#!/usr/bin/env python3
"""
APN PDF Comparison Tool - Steps 1 & 2
Automates configuration loading, isolated temp directory setup via tempfile, and SVN file export.
"""

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path
import tempfile

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments using argparse."""
    parser = argparse.ArgumentParser(
        description="Automate PDF comparison of English and Japanese APNs using SVN and Draftable.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  python compare_apns.py config.json
        """
    )
    parser.add_argument(
        "config",
        type=Path,
        help="Path to the JSON configuration file."
    )
    return parser.parse_args()


def load_and_validate_config(config_path: Path) -> dict:
    """Load and validate the JSON configuration file."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    if config_path.suffix.lower() != ".json":
        raise ValueError(f"Invalid file extension '{config_path.suffix}': Expected a .json file.")

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"Malformed JSON in configuration file: {e}")

    # Validate top-level keys
    required_top_keys = ["apn_output_dir", "apn_input_svn"]
    for key in required_top_keys:
        if key not in config:
            raise KeyError(f"Missing required top-level key in config: '{key}'")

    # Validate nested structure for languages
    apn_svn = config["apn_input_svn"]
    for lang in ["english", "japan"]:
        if lang not in apn_svn:
            raise KeyError(f"Missing language block '{lang}' in 'apn_input_svn'")
        for version in ["base", "modified"]:
            if version not in apn_svn[lang]:
                raise KeyError(f"Missing version block '{version}' under '{lang}'")
            node = apn_svn[lang][version]
            if "svn_link" not in node or "svn_revision" not in node:
                raise KeyError(f"Missing 'svn_link' or 'svn_revision' in apn_input_svn -> {lang} -> {version}")

    logger.info("Configuration successfully loaded and validated.")
    return config


def export_svn_file(svn_link: str, revision, output_path: Path) -> Path:
    """
    Export a file from SVN using the svn CLI.
    Supports integer revisions or the keyword 'latest'.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["svn", "export", "--force"]
    
    if str(revision).strip().lower() == "latest":
        logger.info(f"Exporting latest revision for {svn_link} -> {output_path}")
    else:
        try:
            rev_int = int(revision)
            cmd.extend(["-r", str(rev_int)])
            logger.info(f"Exporting revision {rev_int} for {svn_link} -> {output_path}")
        except ValueError:
            raise ValueError(f"Invalid svn_revision value: '{revision}'. Must be an integer or 'latest'.")

    cmd.extend([svn_link, str(output_path)])

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True
        )
        logger.debug(result.stdout)
    except subprocess.CalledProcessError as e:
        logger.error(f"SVN export failed for {svn_link}: {e.stderr.strip()}")
        raise RuntimeError(f"SVN export failed: {e.stderr.strip()}")

    return output_path


def main() -> None:
    temp_dir_path = None
    try:
        args = parse_arguments()
        config = load_and_validate_config(args.config)

        # Ensure the final output directory for the JSON result exists
        final_output_dir = Path(config["apn_output_dir"])
        final_output_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Create a secure, isolated temporary directory using tempfile.mkdtemp()
        temp_dir_path = Path(tempfile.mkdtemp(prefix="apn_comparison_ws_"))
        logger.info(f"Created isolated temporary working directory: {temp_dir_path}")

        # Step 2: Export all files needed for comparison from SVN into the temp directory
        apn_svn = config["apn_input_svn"]
        exported_files = {}

        for lang in ["english", "japan"]:
            exported_files[lang] = {}
            for version in ["base", "modified"]:
                node = apn_svn[lang][version]
                svn_link = node["svn_link"]
                svn_revision = node["svn_revision"]

                file_name = f"{lang}_{version}_{Path(svn_link).name}"
                if not file_name.endswith(".pdf"):
                    file_name += ".pdf"
                
                target_path = temp_dir_path / file_name
                export_svn_file(svn_link, svn_revision, target_path)
                exported_files[lang][version] = target_path

        logger.info("Steps 1 and 2 completed successfully. Exported files:")
        for lang, versions in exported_files.items():
            for ver, path in versions.items():
                logger.info(f"  - {lang} ({ver}): {path}")

        # Note: In the final script, temp_dir_path contents will be passed to Playwright, 
        # and cleaned up (or preserved if debug flag enabled) in Step 5.

    except Exception as e:
        sys.stderr.write(f"Error: {e}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()