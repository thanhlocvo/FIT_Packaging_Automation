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
FITModules_MP_Update.json file contain path to:
* module_info:
  * source FITModules_MP folder, see in `./reference_material/20270129_1819_DTC_v4_70`
  * name: //ex: "dtc"
  * version: //ex: "4.70"
  * release_date: //ex: "20270129"
* source FITModule folder
* source Zip package, example: r01an1819xx0470-rx-dtc-dmac2.zip
* readme_info:
  * FITModule:
    * svn_link
    * svn_revision
  * APN:
    * svn_link
    * svn_revision
  * Demos:
    * svn_link
    * svn_revision
  * Doxygen:
    * svn_link
    * svn_revision
  * Peer_Review_Link
* output_dir
## Script task:
1. Check if FITModules_MP match module info:
   1. FITModules_MP name have pattern, for example dtc module 20270129_1819_DTC_v4_70:
      1. module_info.release_date =  20270129
      2. module_serial = 1819
      3. module_info.name = DTC
      4. module_info.version = v4_70
   2. At this step, only check module_info.name and module_serial match this, note that module name of the folder is cap, in the input file is not cap.
2. If step 1 check passed Copy FITModules_MP from input source to temp folder (apply requirement 3), from now on modify on tmp FITModules_MP only
3. update FITModules folder in source FITModules_MP folder (temp version) by replacing FITModules folder in FITModules_MP folder by FITModule folder in input file.
4. update zip package. In FITModules_MP, there are one .zip file, the r01an1819xx0470-rx-dtc-dmac2.zip in current example, remove this module and replace with the zip package in input json.
5. Update Readme.txt: Update every fields in readme.txt follow information provided in json info, note svn_revision in readme_info can accept number value or accept latest, if receive a number, take that number, if receive "latest", get last-changed-revision of the svn link and use that number.
6. Update FITModule_MP folder name, refer step 1.
7. Copy updated FITModules_MP from temp folder to output dir.
8. Open tmp dir in system explorer for review, this step only for debug, in this step python script open Open tmp dir in system explorer and stop there, waiting for user input (enter) to do next step.
9. Remove tmp dir after done