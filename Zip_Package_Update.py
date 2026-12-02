import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "APN Package Update Tool: Reads a JSON configuration file, extracts the source "
            "package zip, updates FITModules, updates APN PDFs, and updates SBOM files."
        ),
        epilog=(
            "Example usage:\n"
            "  python update_apn_package.py config.json\n"
            "  python update_apn_package.py -h"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "config_file",
        type=str,
        help="Path to the input .json configuration file.",
    )

    return parser.parse_args()


def load_config(json_path: str) -> dict:
    """Load and validate the input JSON configuration file."""
    path = Path(json_path)

    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {json_path}")

    if path.suffix.lower() != ".json":
        raise ValueError(f"Expected a .json file, but got: {path.suffix}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate top-level keys
    required_top_keys = ["path_zip_package", "dir_output", "dir_FITModules", "module_info", "APN"]
    for key in required_top_keys:
        if key not in data:
            raise KeyError(f"Missing required top-level key in JSON config: '{key}'")

    # Validate module_info sub-keys
    required_module_keys = ["name", "version"]
    for key in required_module_keys:
        if key not in data["module_info"]:
            raise KeyError(f"Missing required key in 'module_info': '{key}'")

    # Validate APN sub-keys
    required_apn_keys = ["english", "japan"]
    for key in required_apn_keys:
        if key not in data["APN"]:
            raise KeyError(f"Missing required key in 'APN': '{key}'")

    return data


def step_1_and_2_copy_and_unzip(config: dict) -> tuple[Path, Path]:
    """
    Step 1: Copy path_zip_package source to temp work dir.
    Step 2: Unzip the zip file directly into the temp work dir.
    """
    zip_source_path = Path(config["path_zip_package"])
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    if not zip_source_path.exists() or not zip_source_path.is_file():
        raise FileNotFoundError(f"Source package zip file not found: {zip_source_path}")

    # Create temporary working directory
    temp_dir = Path(tempfile.mkdtemp(prefix=f"apn_update_{module_name}_v{module_version}_"))
    print(f"[INFO] Created temporary work directory: {temp_dir}")

    # Step 1: Copy zip source to tmp work dir
    dest_zip_path = temp_dir / zip_source_path.name
    shutil.copy2(zip_source_path, dest_zip_path)
    print(f"[STEP 1] Copied zip package: {zip_source_path.name} -> {dest_zip_path}")

    # Step 2: Unzip directly to temp work dir
    print(f"[STEP 2] Unzipping {dest_zip_path.name} directly into temp work dir")
    with zipfile.ZipFile(dest_zip_path, 'r') as zip_ref:
        zip_ref.extractall(temp_dir)
    
    extracted_folder = temp_dir / zip_source_path.stem
    print(f"[INFO] Successfully extracted. Target folder path: {extracted_folder}")
    return temp_dir, extracted_folder

def step_3_update_fitmodules(extracted_folder: Path, config: dict) -> None:
    """
    Step 3: Update package contents:
    - Update FITModules by copying contents from 'dir_FITModules' to `./FITModules`.
    - Delete the old module version folder: `./FITModules/r_<name>_rx_v<version>`.
    """
    dir_fit_modules_src = config.get("dir_FITModules", "").strip()
    if not dir_fit_modules_src:
        print("[STEP 3] [INFO] 'dir_FITModules' is empty in config, skipping FITModules file copy.")
        return

    src_fit_path = Path(dir_fit_modules_src)
    if not src_fit_path.exists():
        raise NotADirectoryError(f"dir_FITModules path does not exist: {src_fit_path}")

    target_fit_modules_dir = extracted_folder / "FITModules"
    target_fit_modules_dir.mkdir(parents=True, exist_ok=True)

    print(f"[STEP 3] Copying contents from '{src_fit_path}' to '{target_fit_modules_dir}'")
    if src_fit_path.is_dir():
        for item in src_fit_path.iterdir():
            dest_item = target_fit_modules_dir / item.name
            if item.is_dir():
                if dest_item.exists():
                    shutil.rmtree(dest_item)
                shutil.copytree(item, dest_item)
                print(f"[COPY DIR]  {item.name} -> {dest_item}")
            else:
                shutil.copy2(item, dest_item)
                print(f"[COPY FILE] {item.name} -> {dest_item}")
    else:
        dest_item = target_fit_modules_dir / src_fit_path.name
        shutil.copy2(src_fit_path, dest_item)
        print(f"[COPY FILE] {src_fit_path.name} -> {dest_item}")

    # Delete old version folder inside FITModules
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()
    old_module_folder = target_fit_modules_dir / f"r_{module_name}_rx_v{module_version}"

    if old_module_folder.exists() and old_module_folder.is_dir():
        print(f"[STEP 3] Deleting old module folder: {old_module_folder}")
        shutil.rmtree(old_module_folder)
    else:
        print(f"[STEP 3] [INFO] Old module folder not found (skipping deletion): {old_module_folder}")

def step_4_update_apn(extracted_folder: Path, config: dict) -> None:
    """
    Step 4: Update APN documentation PDFs.
    - Removes existing English and Japanese application note PDFs.
    - Copies the new APN PDFs from config['APN']['english'] and config['APN']['japan'].
    """
    en_src = Path(config["APN"]["english"])
    ja_src = Path(config["APN"]["japan"])

    # Supports patterns like ej/es for English and jj/js for Japanese
    language_mapping = {
        "English": {
            "src": en_src,
            "patterns": ["*ej*.pdf", "*es*.pdf"]
        },
        "Japanese": {
            "src": ja_src,
            "patterns": ["*jj*.pdf", "*js*.pdf"]
        }
    }

    print("\n[STEP 4] Updating Application Note (APN) PDFs...")
    for lang_name, info in language_mapping.items():
        src_path = info["src"]
        patterns = info["patterns"]

        if not src_path.exists() or not src_path.is_file():
            print(f"[WARNING] {lang_name} APN source file not found: {src_path}")
            continue

        # 1. Delete old matching PDF(s) in the extracted folder root for any of the patterns
        for pattern in patterns:
            for old_pdf in extracted_folder.glob(pattern):
                print(f"[DELETE PDF] Removing old {lang_name} PDF: {old_pdf.name}")
                old_pdf.unlink()

        # 2. Copy new PDF file into the extracted folder root
        dest_pdf = extracted_folder / src_path.name
        shutil.copy2(src_path, dest_pdf)
        print(f"[COPY PDF] {src_path.name} -> {dest_pdf}")


def step_5_1_calculate_sha256(extracted_folder: Path, config: dict) -> str:
    """
    Step 5.1: Calculate SHA256 checksum of ./FITModules/r_<name>_rx_<version>.zip
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()
    
    target_zip_name = f"r_{module_name}_rx_v{module_version}.zip"
    target_zip_path = extracted_folder / "FITModules" / target_zip_name

    if not target_zip_path.exists() or not target_zip_path.is_file():
        raise FileNotFoundError(f"Module zip file not found for checksum calculation: {target_zip_path}")

    print(f"\n[STEP 5.1] Calculating SHA256 checksum for: {target_zip_path.name}")
    sha256_hash = hashlib.sha256()
    with open(target_zip_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    
    checksum_value = sha256_hash.hexdigest()
    print(f"[INFO] SHA256 Checksum: {checksum_value}")
    return checksum_value


def step_5_2_get_current_timestamp() -> str:
    """
    Step 5.2: Get current UTC timestamp, format: 2026-09-18T03:56:44Z
    """
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[STEP 5.2] Current timestamp generated: {timestamp}")
    return timestamp


def step_5_3_update_sbom(extracted_folder: Path, config: dict, timestamp: str) -> None:
    """
    Step 5.3: Update SBOM files via search and replace.
    - 5.3.2.1: Update "created" field.
    - 5.3.2.2: Update "name" field (`r_<module>_rx_<version>_sbom`).
    - 5.3.2.3: Update "documentNamespace" field (`https://www.renesas.com/spdx/r_<module>_rx_<version>`).
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    sbom_filename = f"r_{module_name}_rx_v{module_version}_sbom.json"
    sbom_path = extracted_folder / sbom_filename

    if not sbom_path.exists() or not sbom_path.is_file():
        # Fallback search if exact name casing/format differs slightly
        sbom_files = list(extracted_folder.glob("*sbom.json"))
        if sbom_files:
            sbom_path = sbom_files[0]
        else:
            raise FileNotFoundError(f"SBOM JSON file not found in extracted folder: {sbom_filename}")

    print(f"\n[STEP 5.3] Updating SBOM file: {sbom_path.name}")
    
    # Read file content as text to preserve strict format via search and replace
    with open(sbom_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Update "created" field (Step 5.3.2.1)
    created_pattern = r'("created"\s*:\s*")[^"]*(")'
    content, count_created = re.subn(created_pattern, rf'\g<1>{timestamp}\g<2>', content)
    if count_created > 0:
        print(f"[STEP 5.3.2.1] Updated 'created' field to: {timestamp}")
    else:
        print(f"[WARNING] Could not find 'created' field pattern.")

    # 2. Update "name" field (Step 5.3.2.2) -> r_<module>_rx_<version>_sbom
    expected_name = f"r_{module_name}_rx_v{module_version}_sbom"
    name_pattern = r'("name"\s*:\s*")[^"]*("_sbom")'
    content, count_name = re.subn(name_pattern, rf'\g<1>{expected_name}\g<2>', content)
    if count_name > 0:
        print(f"[STEP 5.3.2.2] Updated 'name' field to: {expected_name}")
    else:
        # Fallback general name string match if exact pattern differs
        name_pattern_general = r'("name"\s*:\s*")[^"]*(")'
        content, count_name = re.subn(name_pattern_general, rf'\g<1>{expected_name}\g<2>', content, count=1)
        if count_name > 0:
            print(f"[STEP 5.3.2.2] Updated 'name' field (general) to: {expected_name}")
        else:
            print(f"[WARNING] Could not find 'name' field pattern.")

    # 3. Update "documentNamespace" field (Step 5.3.2.3) -> https://www.renesas.com/spdx/r_<module>_rx_<version>
    expected_namespace = f"https://www.renesas.com/spdx/r_{module_name}_rx_v{module_version}"
    namespace_pattern = r'("documentNamespace"\s*:\s*")[^"]*(")'
    content, count_ns = re.subn(namespace_pattern, rf'\g<1>{expected_namespace}\g<2>', content)
    if count_ns > 0:
        print(f"[STEP 5.3.2.3] Updated 'documentNamespace' field to: {expected_namespace}")
    else:
        print(f"[WARNING] Could not find 'documentNamespace' field pattern.")

    # Write updated content back
    with open(sbom_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[INFO] Successfully updated SBOM file: {sbom_path.name}")


def main() -> None:
    args = parse_arguments()

    try:
        # Step 0: Load inputs from JSON
        print(f"[STEP 0] Loading configuration from: {args.config_file}")
        config = load_config(args.config_file)

        print(f"  - Source Zip Package : {config['path_zip_package']}")
        print(f"  - Output Directory   : {config['dir_output']}")
        print(f"  - FITModules Source  : {config['dir_FITModules'] or '(None specified)'}")
        print(f"  - Module Name        : {config['module_info']['name']}")
        print(f"  - Module Version     : {config['module_info']['version']}")
        print(f"  - English APN Path   : {config['APN']['english']}")
        print(f"  - Japan APN Path     : {config['APN']['japan']}")

        # Execute Steps 1 & 2: Copy and Unzip
        temp_folder, extracted_folder = step_1_and_2_copy_and_unzip(config)

        # Execute Step 3: Update FITModules & Delete old version folder
        print("\n[STEP 3] Updating FITModules and cleaning up old version folder...")
        step_3_update_fitmodules(extracted_folder, config)

        # Execute Step 4: Update APN PDFs
        step_4_update_apn(extracted_folder, config)

        # Execute Step 5.1 & 5.2: Calculate SHA256 and get timestamp
        sha256_result = step_5_1_calculate_sha256(extracted_folder, config)
        timestamp_result = step_5_2_get_current_timestamp()

        # Execute Step 5.3: Update SBOM fields ("created", "name", "documentNamespace")
        step_5_3_update_sbom(extracted_folder, config, timestamp_result)

        print(f"\n[SUCCESS] Steps 1 through 5.3.2.3 completed successfully!")
        print(f"Temporary work directory : {temp_folder}")
        print(f"Checksum Result          : {sha256_result}")
        print(f"Timestamp Result         : {timestamp_result}")

    except Exception as e:
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()