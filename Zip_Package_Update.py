import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

# Import the premade validation module for Step 6
import SBOM_Validate
from fit_release import naming
from fit_release.workspace import temp_workspace


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "APN Package Update Tool: Reads a JSON configuration file, extracts the source "
            "package zip, updates FITModules, updates APN PDFs, updates SBOM files, validates them, "
            "re-zips the package, and exports it to the output directory."
        ),
        epilog=(
            "Example usage:\n"
            "  python Zip_Package_Update.py DTC_Config/Zip_Package_Update_DTC.json\n"
            "  python Zip_Package_Update.py DTC_Config/Zip_Package_Update_DTC.json --sbom-show-browser\n"
            "  python Zip_Package_Update.py -h"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "config_file",
        type=str,
        help="Path to the input .json configuration file.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Open the temporary work folder in the file explorer and wait for "
             "Enter before it is removed (also after an error).",
    )
    parser.add_argument(
        "--sbom-show-browser",
        action="store_true",
        help="Show the browser window during SBOM validation and the NTIA "
             "conformance check (step 6). Default: run without a window.",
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


def step_1_and_2_copy_and_unzip(config: dict, temp_dir: Path) -> Path:
    """
    Step 1: Copy path_zip_package source to the temp work dir.
    Step 2: Unzip the zip file directly into the temp work dir.
    Returns the extracted package folder.
    """
    zip_source_path = Path(config["path_zip_package"])

    if not zip_source_path.exists() or not zip_source_path.is_file():
        raise FileNotFoundError(f"Source package zip file not found: {zip_source_path}")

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
    return extracted_folder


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

    APN PDFs are matched exactly: r01an<serial>(ej|es)<vvvv>-*.pdf (English) and
    r01an<serial>(jj|js)<vvvv>-*.pdf (Japanese). The serial comes from the demo
    zip name. Old PDFs are removed whatever their version code is.
    """
    serial = naming.serial_from_demo_zip(Path(config["path_zip_package"]).name)

    language_mapping = {
        "English": ("english", Path(config["APN"]["english"])),
        "Japanese": ("japan", Path(config["APN"]["japan"])),
    }

    print("\n[STEP 4] Updating Application Note (APN) PDFs...")
    for lang_name, (lang, src_path) in language_mapping.items():
        if not src_path.exists() or not src_path.is_file():
            print(f"[WARNING] {lang_name} APN source file not found: {src_path}")
            continue

        # The source must be an APN PDF of this module and language
        if not naming.apn_pdf_regex(serial, lang).match(src_path.name):
            codes = "/".join(naming.APN_LANG_CODES[lang])
            raise ValueError(
                f"{lang_name} APN source '{src_path.name}' is not named "
                f"r01an{serial}<{codes}><vvvv>-*.pdf. Check config['APN']['{lang}']."
            )

        # 1. Delete old APN PDF(s) of this language in the extracted folder root
        for old_pdf in naming.find_apn_pdfs(extracted_folder, serial, lang):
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


def step_5_3_update_sbom_json(extracted_folder: Path, config: dict, timestamp: str, checksum: str) -> None:
    """
    Step 5.3: Update SBOM JSON file located at the root via strict search-and-replace regex.
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    sbom_filename = f"r_{module_name}_rx_v{module_version}_sbom.json"
    sbom_path = extracted_folder / sbom_filename

    if not sbom_path.exists() or not sbom_path.is_file():
        sbom_files = list(extracted_folder.glob("*sbom.json"))
        if sbom_files:
            sbom_path = sbom_files[0]
        else:
            raise FileNotFoundError(f"SBOM JSON file not found: {sbom_filename}")

    print(f"\n[STEP 5.3] Updating SBOM JSON file via search-and-replace: {sbom_path.name}")
    
    with open(sbom_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Update "created" field
    created_pattern = r'("created"\s*:\s*")[^"]*(")'
    content, count = re.subn(created_pattern, rf'\g<1>{timestamp}\g<2>', content)
    print(f"[STEP 5.3.2.1] Updated 'created' field (matches replaced: {count})")

    # 2. Update top-level document "name" field
    expected_doc_name = f"r_{module_name}_rx_v{module_version}_sbom"
    doc_name_pattern = r'("name"\s*:\s*")[^"]*_sbom(")'
    content, count = re.subn(doc_name_pattern, rf'\g<1>{expected_doc_name}\g<2>', content, count=1)
    print(f"[STEP 5.3.2.2] Updated document 'name' field to '{expected_doc_name}' (matches replaced: {count})")

    # 3. Update "documentNamespace" field
    expected_namespace = f"https://www.renesas.com/spdx/r_{module_name}_rx_v{module_version}"
    namespace_pattern = r'("documentNamespace"\s*:\s*")[^"]*(")'
    content, count = re.subn(namespace_pattern, rf'\g<1>{expected_namespace}\g<2>', content)
    print(f"[STEP 5.3.2.3] Updated 'documentNamespace' field to '{expected_namespace}' (matches replaced: {count})")

    # 4. Update package-specific fields
    checksum_pattern = r'("algorithm"\s*:\s*"SHA256"\s*,\s*"checksumValue"\s*:\s*")[^"]*(")'
    content, count = re.subn(checksum_pattern, rf'\g<1>{checksum}\g<2>', content)
    print(f"[STEP 5.3.2.4.1] Updated package 'checksumValue' (matches replaced: {count})")

    expected_pkg_name = f"r_{module_name}_rx_v{module_version}"
    context_pkg_name_pattern = r'("licenseDeclared"\s*:\s*"[^"]*"\s*,\s*"name"\s*:\s*")[^"]*(")'
    content, count = re.subn(context_pkg_name_pattern, rf'\g<1>{expected_pkg_name}\g<2>', content)
    print(f"[STEP 5.3.2.4.2] Updated package 'name' to '{expected_pkg_name}' (matches replaced: {count})")

    expected_filename = f"r_{module_name}_rx_v{module_version}.zip"
    filename_pattern = r'("packageFileName"\s*:\s*")[^"]*(")'
    content, count = re.subn(filename_pattern, rf'\g<1>{expected_filename}\g<2>', content)
    print(f"[STEP 5.3.2.4.3] Updated 'packageFileName' to '{expected_filename}' (matches replaced: {count})")

    expected_version_info = f"v{module_version}"
    version_info_pattern = r'("versionInfo"\s*:\s*")[^"]*(")'
    content, count = re.subn(version_info_pattern, rf'\g<1>{expected_version_info}\g<2>', content)
    print(f"[STEP 5.3.2.4.4] Updated 'versionInfo' to '{expected_version_info}' (matches replaced: {count})")

    with open(sbom_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[INFO] Successfully updated SBOM JSON file: {sbom_path.name}")


def step_5_4_update_sbom_spdx(extracted_folder: Path, config: dict, timestamp: str, checksum: str) -> None:
    """
    Step 5.4: Update SBOM SPDX file located at the root via strict search-and-replace regex.
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    spdx_filename = f"r_{module_name}_rx_v{module_version}_sbom.spdx"
    spdx_path = extracted_folder / spdx_filename

    if not spdx_path.exists() or not spdx_path.is_file():
        spdx_files = list(extracted_folder.glob("*sbom.spdx"))
        if spdx_files:
            spdx_path = spdx_files[0]
        else:
            raise FileNotFoundError(f"SBOM SPDX file not found: {spdx_filename}")

    print(f"\n[STEP 5.4] Updating SBOM SPDX file via search-and-replace: {spdx_path.name}")
    
    with open(spdx_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Update DocumentNamespace
    expected_namespace = f"https://www.renesas.com/spdx/r_{module_name}_rx_v{module_version}"
    content, count = re.subn(r'(DocumentNamespace:\s*)[^\r\n]+', rf'\g<1>{expected_namespace}', content)
    print(f"[STEP 5.4.1] Updated DocumentNamespace to '{expected_namespace}' (matches replaced: {count})")

    # 2. Update DocumentName
    expected_doc_name = f"r_{module_name}_rx_v{module_version}_sbom"
    content, count = re.subn(r'(DocumentName:\s*)[^\r\n]+', rf'\g<1>{expected_doc_name}', content)
    print(f"[STEP 5.4.2] Updated DocumentName to '{expected_doc_name}' (matches replaced: {count})")

    # 3. Update Created timestamp
    content, count = re.subn(r'(Created:\s*)[^\r\n]+', rf'\g<1>{timestamp}', content)
    print(f"[STEP 5.4.3] Updated Created timestamp to '{timestamp}' (matches replaced: {count})")

    # 4. Update PackageName
    expected_pkg_name = f"r_{module_name}_rx_v{module_version}"
    content, count = re.subn(r'(PackageName:\s*)[^\r\n]+', rf'\g<1>{expected_pkg_name}', content)
    print(f"[STEP 5.4.4] Updated PackageName to '{expected_pkg_name}' (matches replaced: {count})")

    # 5. Update PackageVersion
    expected_pkg_version = f"v{module_version}"
    content, count = re.subn(r'(PackageVersion:\s*)[^\r\n]+', rf'\g<1>{expected_pkg_version}', content)
    print(f"[STEP 5.4.5] Updated PackageVersion to '{expected_pkg_version}' (matches replaced: {count})")

    # 6. Update PackageFileName
    expected_pkg_filename = f"r_{module_name}_rx_v{module_version}.zip"
    content, count = re.subn(r'(PackageFileName:\s*)[^\r\n]+', rf'\g<1>{expected_pkg_filename}', content)
    print(f"[STEP 5.4.6] Updated PackageFileName to '{expected_pkg_filename}' (matches replaced: {count})")

    # 7. Update PackageChecksum
    expected_checksum = f"SHA256: {checksum}"
    content, count = re.subn(r'(PackageChecksum:\s*)[^\r\n]+', rf'\g<1>{expected_checksum}', content)
    print(f"[STEP 5.4.7] Updated PackageChecksum to 'SHA256: {checksum}' (matches replaced: {count})")

    with open(spdx_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[INFO] Successfully updated SBOM SPDX file: {spdx_path.name}")


def step_6_check_sbom(extracted_folder: Path, config: dict, show_browser: bool = False) -> None:
    """
    Step 6: Check SBOM files using the imported SBOM_Validate module.
    - Validates both JSON and SPDX Tag-Value SBOM files.
    - Runs NTIA conformance checks.
    - Uses output_dir/SBOM_validate_capture as sbom_result_image_dir.
    - show_browser: show the browser window (--sbom-show-browser).
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    sbom_json_filename = f"r_{module_name}_rx_v{module_version}_sbom.json"
    sbom_spdx_filename = f"r_{module_name}_rx_v{module_version}_sbom.spdx"

    sbom_json_path = str(extracted_folder / sbom_json_filename)
    sbom_spdx_path = str(extracted_folder / sbom_spdx_filename)
    
    # Set sbom_result_image_dir to output_dir/SBOM_validate_capture
    output_dir = Path(config["dir_output"])
    sbom_result_image_dir = str(output_dir / "SBOM_validate_capture")

    print(f"\n[STEP 6] Checking SBOM files using SBOM_Validate module...")
    print(f"  - JSON SBOM Path     : {sbom_json_path}")
    print(f"  - SPDX SBOM Path     : {sbom_spdx_path}")
    print(f"  - Result Image Dir   : {sbom_result_image_dir}")

    # 1. Run validation check
    print("\n--- Running validate_sbom ---")
    SBOM_Validate.validate_sbom(sbom_json_path, sbom_spdx_path, sbom_result_image_dir, debug=show_browser)

    # 2. Run NTIA conformance check
    print("\n--- Running conformance_check_sbom ---")
    SBOM_Validate.conformance_check_sbom(sbom_json_path, sbom_spdx_path, sbom_result_image_dir, debug=show_browser)
    
    print(f"[SUCCESS] Step 6: SBOM validation and conformance checks passed successfully!")


def step_7_and_8_rezip_and_export(temp_dir: Path, extracted_folder: Path, config: dict) -> Path:
    """
    Step 7: Remove old zip package in temp work dir, rezip the package from extracted_folder.
    Step 8: Copy the newly updated zip package to dir_output.
    """
    zip_source_path = Path(config["path_zip_package"])
    output_dir = Path(config["dir_output"])
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n[STEP 7] Re-zipping package from: {extracted_folder.name}")
    
    # 1. Remove old zip package(s) inside temp work dir
    for old_zip in temp_dir.glob("*.zip"):
        print(f"[REMOVE OLD ZIP] Deleting old zip: {old_zip.name}")
        old_zip.unlink()

    # 2. Create the new zip file archive using shutil.make_archive
    # Note: make_archive appends '.zip' automatically to the base_name
    archive_base_path = temp_dir / extracted_folder.name
    shutil.make_archive(
        base_name=str(archive_base_path),
        format='zip',
        root_dir=str(extracted_folder.parent),
        base_dir=str(extracted_folder.name)
    )
    new_zip_path = Path(f"{archive_base_path}.zip")
    print(f"[INFO] Successfully created new zip package: {new_zip_path.name}")

    # Step 8: Copy updated zip package to output_dir
    print(f"\n[STEP 8] Copying updated zip package to output directory: {output_dir}")
    dest_final_zip = output_dir / new_zip_path.name
    shutil.copy2(new_zip_path, dest_final_zip)
    print(f"[SUCCESS] Exported final package to: {dest_final_zip}")

    return dest_final_zip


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

        module_name = str(config["module_info"]["name"]).strip()
        module_version = str(config["module_info"]["version"]).strip()
        prefix = f"apn_update_{module_name}_v{module_version}_"

        # The work folder is always removed at the end, also after an error
        with temp_workspace(prefix, debug=args.debug) as temp_folder:
            # Execute Steps 1 & 2: Copy and Unzip
            extracted_folder = step_1_and_2_copy_and_unzip(config, temp_folder)

            # Execute Step 3: Update FITModules & Delete old version folder
            print("\n[STEP 3] Updating FITModules and cleaning up old version folder...")
            step_3_update_fitmodules(extracted_folder, config)

            # Execute Step 4: Update APN PDFs
            step_4_update_apn(extracted_folder, config)

            # Execute Step 5.1 & 5.2: Calculate SHA256 and get timestamp
            sha256_result = step_5_1_calculate_sha256(extracted_folder, config)
            timestamp_result = step_5_2_get_current_timestamp()

            # Execute Step 5.3: Update SBOM JSON file
            step_5_3_update_sbom_json(extracted_folder, config, timestamp_result, sha256_result)

            # Execute Step 5.4: Update SBOM SPDX file
            step_5_4_update_sbom_spdx(extracted_folder, config, timestamp_result, sha256_result)

            # Execute Step 6: Validate and check conformance of SBOM files
            step_6_check_sbom(extracted_folder, config, show_browser=args.sbom_show_browser)

            # Execute Steps 7 & 8: Re-zip package and copy to output directory
            final_zip_output = step_7_and_8_rezip_and_export(temp_folder, extracted_folder, config)

        print(f"\n[SUCCESS] All steps (1 through 8) completed successfully!")
        print(f"Final Exported Package   : {final_zip_output}")
        print(f"Checksum Result          : {sha256_result}")
        print(f"Timestamp Result         : {timestamp_result}")

    except Exception as e:
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()