import argparse
import json
import os
import shutil
import sys
import zipfile
from pathlib import Path

from fit_release.workspace import temp_workspace


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "FITModules Creation Tool: Reads a JSON configuration file containing "
            "module info, APN paths, and output directory, stages module files, "
            "cleans up zip, updates documentation PDFs, recreates the module zip archive, "
            "and exports the final results to the output directory."
        ),
        epilog=(
            "Example usage:\n"
            "  python create_fitmodules.py config.json\n"
            "  python create_fitmodules.py -h"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "config_file",
        type=str,
        help=(
            "Path to the input .json configuration file containing 'module_info' "
            "(with 'name' and 'version'), 'APN' (with 'english' and 'japan'), "
            "'source_module_path', and 'output_dir'."
        ),
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Open the temporary work folder in the file explorer and wait for "
             "Enter before it is removed (also after an error).",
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

    # Validate top-level keys (now including 'output_dir')
    required_top_keys = ["source_module_path", "module_info", "APN", "output_dir"]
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


def copy_fitmodules_to_temp(config: dict, temp_dir: Path) -> Path:
    """
    Step 1: Dynamically copy all files and folders from source_module_path
    to the temporary work folder to handle varying module contents.
    """
    source_dir = Path(config["source_module_path"])

    if not source_dir.is_dir():
        raise NotADirectoryError(f"Source module path does not exist or is not a directory: {source_dir}")

    # Copy all items present in the source directory
    items_copied = 0
    for src_item in source_dir.iterdir():
        # Skip hidden system files if any (e.g., .DS_Store, Thumbs.db)
        if src_item.name.startswith('.'):
            continue

        dst_item = temp_dir / src_item.name

        if src_item.is_dir():
            shutil.copytree(src_item, dst_item)
            print(f"[COPY DIR]  {src_item.name} -> {dst_item}")
        else:
            shutil.copy2(src_item, dst_item)
            print(f"[COPY FILE] {src_item.name} -> {dst_item}")
        
        items_copied += 1

    if items_copied == 0:
        print(f"[WARNING] Source directory is empty: {source_dir}")
    else:
        print(f"[INFO] Successfully copied {items_copied} item(s) to temp directory.")

    return temp_dir

def remove_zip_file(temp_dir: Path, config: dict) -> None:
    """
    Step 2: Remove the module .zip file from the temporary directory.
    Target file format: r_<name>_rx_v<version>.zip
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()
    
    zip_filename = f"r_{module_name}_rx_v{module_version}.zip"
    zip_path = temp_dir / zip_filename

    if zip_path.exists() and zip_path.is_file():
        zip_path.unlink()
        print(f"[REMOVE] Deleted zip file: {zip_filename}")
    else:
        print(f"[INFO] Zip file not found in temp directory (skipping removal): {zip_filename}")

def update_pdfs(temp_dir: Path, config: dict) -> None:
    """
    Step 3: Update documentation PDFs.
    - Deletes current .pdf file(s) in doc/en/ and doc/ja/
    - Copies the new PDF file from the input APN paths.
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    base_name = f"r_{module_name}_rx_v{module_version}"
    inner_folder_name = f"r_{module_name}_rx"
    
    doc_base_dir = temp_dir / base_name / inner_folder_name / "doc"

    language_mapping = {
        "English": {
            "dir": doc_base_dir / "en",
            "input_path": Path(config["APN"]["english"])
        },
        "Japanese": {
            "dir": doc_base_dir / "ja",
            "input_path": Path(config["APN"]["japan"])
        }
    }

    for lang_name, info in language_mapping.items():
        target_dir = info["dir"]
        src_input = info["input_path"]

        if not target_dir.exists():
            print(f"[WARNING] Target doc directory for {lang_name} not found: {target_dir}")
            continue

        # 1. Delete current pdf file(s) in target directory
        for old_pdf in target_dir.glob("*.pdf"):
            old_pdf.unlink()
            print(f"[DELETE PDF] Removed old {lang_name} PDF: {old_pdf.name}")

        # 2. Resolve source PDF (handles if input is direct file path or directory)
        src_pdf = None
        if src_input.is_file() and src_input.suffix.lower() == ".pdf":
            src_pdf = src_input
        elif src_input.is_dir():
            pdf_files = list(src_input.glob("*.pdf"))
            if pdf_files:
                src_pdf = pdf_files[0]  # Take the first matching PDF in the directory

        # 3. Copy new PDF file into target directory
        if src_pdf and src_pdf.exists():
            dest_pdf = target_dir / src_pdf.name
            shutil.copy2(src_pdf, dest_pdf)
            print(f"[COPY PDF] {src_pdf.name} -> {dest_pdf}")
        else:
            print(f"[WARNING] Could not find a valid source PDF for {lang_name} from: {src_input}")

def zip_module_contents(temp_dir: Path, config: dict) -> None:
    """
    Step 4: Zip everything inside the r_<name>_rx_v<version> folder into 
    r_<name>_rx_v<version>.zip placed directly in the temporary working directory.
    """
    module_name = str(config["module_info"]["name"]).strip()
    module_version = str(config["module_info"]["version"]).strip()

    base_name = f"r_{module_name}_rx_v{module_version}"
    source_folder = temp_dir / base_name
    zip_path = temp_dir / f"{base_name}.zip"

    if not source_folder.is_dir():
        raise NotADirectoryError(f"Target directory to zip does not exist: {source_folder}")

    print(f"[ZIP] Creating archive: {zip_path.name}")
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Iterate over all items inside the source folder and add them with relative paths
        for file_path in source_folder.rglob('*'):
            if file_path.is_file():
                # Compute path relative to source_folder so the folder name itself isn't a root in the zip
                arcname = file_path.relative_to(source_folder)
                zipf.write(file_path, arcname)
                #print(f"[ZIP ADD] {arcname}")

def export_to_output_dir(temp_dir: Path, config: dict) -> Path:
    """
    Step 5: Copy everything from the temporary directory into output_dir/FITModules.
    """
    output_base = Path(config["output_dir"])
    final_dest_dir = output_base / "FITModules"

    # Create destination directory if it doesn't exist (clean or overwrite if needed)
    if final_dest_dir.exists():
        print(f"[INFO] Output FITModules directory already exists. Cleaning/overwriting: {final_dest_dir}")
        shutil.rmtree(final_dest_dir)
    
    final_dest_dir.mkdir(parents=True, exist_ok=True)

    print(f"[EXPORT] Copying temporary contents to: {final_dest_dir}")
    
    # Copy all items from temp_dir to final_dest_dir
    for item in temp_dir.iterdir():
        dest_item = final_dest_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest_item)
            print(f"[COPY DIR]  {item.name} -> {dest_item}")
        else:
            shutil.copy2(item, dest_item)
            print(f"[COPY FILE] {item.name} -> {dest_item}")

    return final_dest_dir

def main() -> None:
    args = parse_arguments()

    try:
        # Step 0: Load inputs from JSON
        print(f"[STEP 0] Loading configuration from: {args.config_file}")
        config = load_config(args.config_file)

        print(f"  - Source Module Path : {config['source_module_path']}")
        print(f"  - Module Name        : {config['module_info']['name']}")
        print(f"  - Module Version     : {config['module_info']['version']}")
        print(f"  - English APN Path   : {config['APN']['english']}")
        print(f"  - Japan APN Path     : {config['APN']['japan']}")

        module_name = str(config["module_info"]["name"]).strip()
        module_version = str(config["module_info"]["version"]).strip()
        prefix = f"fitmodules_{module_name}_v{module_version}_"

        # The work folder is always removed at the end, also after an error
        with temp_workspace(prefix, debug=args.debug) as temp_folder:
            # Step 1: Copy source files to temporary folder
            print("\n[STEP 1] Copying FIT module files to temporary directory...")
            copy_fitmodules_to_temp(config, temp_folder)

            # Step 2: Remove the .zip file from the temporary directory
            print("\n[STEP 2] Removing module .zip file...")
            remove_zip_file(temp_folder, config)

            # Step 3: Update documentation PDFs (English and Japanese)
            print("\n[STEP 3] Updating documentation PDF files...")
            update_pdfs(temp_folder, config)

            # Step 4: Zip contents inside the base version folder into the .zip file
            print("\n[STEP 4] Zipping contents of base version folder...")
            zip_module_contents(temp_folder, config)

            # Step 5: Export everything from temp directory to output_dir/FITModules
            print("\n[STEP 5] Exporting files to output directory...")
            final_output_path = export_to_output_dir(temp_folder, config)

        print(f"\n[SUCCESS] All steps complete! Output located at: {final_output_path}")

    except Exception as e:
        print(f"\n[ERROR] {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()