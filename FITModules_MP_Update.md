# Core Script Strategy & Blueprint

### 1. Command-Line Interface (`argparse`)
* **Purpose:** Provides user-friendly CLI execution and documentation.
* **Requirements:**
  * Use Python's built-in `argparse` module.
  * Always include a robust `-h` (help) option with clear script descriptions and usage examples (`formatter_class=argparse.RawDescriptionHelpFormatter`).
  * Require a `.json` configuration file as a positional or flag argument with descriptive help text.

### 2. Configuration & Validation (`json` & `pathlib`)
* **Purpose:** Centralize all paths, names, and parameters into a single configuration file.
* **Requirements:**
  * Accept `.json` input only (validate file suffix).
  * Check that the file exists before reading.
  * Validate both top-level keys and nested objects to fail fast with clear error messages if anything is missing.

### 3. Safe Working Environment (`tempfile`)
* **Purpose:** Isolate file manipulations so original source files are never accidentally modified or corrupted.
* **Requirements:**
  * Use `tempfile.mkdtemp()` with a descriptive prefix based on the inputs (e.g., `fitmodules_<name>_v<version>_`) to generate a unique temporary working directory.
  * Handle dynamic file copying (`shutil.copytree` for directories, `shutil.copy2` for files) to accommodate varying source folder structures.

### 4. Modular Step-by-Step Execution
* **Purpose:** Break complex workflows down into clean, isolated, single-responsibility functions, managed by a central `main()` function wrapped in a `try...except` error block.
* **Requirements:**
  * **Cleanup/Deletion:** Safely locate and remove unwanted legacy files (like old `.zip` archives or old PDFs) using `pathlib.Path.unlink()`.
  * **Transformation/Updates:** Iterate over structured mappings (e.g., language dictionaries) to update files dynamically, handle missing directories gracefully with warnings, and resolve direct file paths vs. folder directories.
  * **Exporting:** Copy final processed assets from the temporary workspace into a structured subfolder (e.g., `output_dir/TargetName`) in the permanent destination.

### 5. Resource Hygiene & Error Handling
* **Purpose:** Ensure robust logging, graceful exits, and zero system bloat.
* **Requirements:**
  * Catch exceptions globally in `main()`, print clean error messages to `sys.stderr`, and exit with code `1`.
  * Optionally clean up temporary directories after successful execution (or leave them intact behind a debug flag/log path if inspection is required).
# Script content:
## Summary: 
This script is used to update a FITModules_MP package, example: `reference_material\20270129_1819_DTC_v4_70`
## Input:
.json file contain path to the source:
* FITModules_MP
* source FITModule, this folder FITModules
* source Zip package, this file: r01an1819xx0470-rx-dtc-dmac2.zip