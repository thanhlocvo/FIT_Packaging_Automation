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

### 4. Modular Step-by-Step Execution
* **Purpose:** Break complex workflows down into clean, isolated, single-responsibility functions, managed by a central `main()` function wrapped in a `try...except` error block.

### 5. Resource Hygiene & Error Handling
* **Purpose:** Ensure robust logging, graceful exits, and zero system bloat.
* **Requirements:**
  * Catch exceptions globally in `main()`, print clean error messages to `sys.stderr`, and exit with code `1`.
  * Optionally clean up temporary directories after successful execution (or leave them intact behind a debug flag/log path if inspection is required).
# Script content
### 1. Mission:
* Automate pdf comparison of english APN and japanese APN
* comparison tool: https://www.draftable.com/compare
* python lib for web access: playwright
### 2. Input:
* SVN link to pdf file:
  * Base file
  * Modified file
* SVN revision: 
  * Base file
  * Modified file
* Input json:
```json
{
    "apn_output_dir": "./tmp_output/APN",
    "apn_input_svn": {
        "english":
        {
            "base": 
            {
                "svn_link": "svn_link_english",
                "svn_revision": "svn_revision_english"
            },
            "modified": 
            {
                "svn_link": "svn_link_english",
                "svn_revision": "svn_revision_english"
            }            
        },
        "japan":
        {
            "base": 
            {
                "svn_link": "svn_link_english",
                "svn_revision": "svn_revision_english"
            },
            "modified": 
            {
                "svn_link": "svn_link_english",
                "svn_revision": "svn_revision_english"
            } 
        }
    }
  }
```

### 3. Output:
* Content:
  * Web link to comparison of english apn
  * Web link to comparison of japan apn
* Format: json file store in `apn_output_dir` (this variable get from input json file)
### 4. Step of execution:
1. Create a temp dir to export the pdf file for comparison
2. Export all file needed for comparison using the svn link and svn revision provided in input json. **Note**: the svn_revision can take an interger number or take the key word latest, if take latest, export the latest revision of that file.
3. Compare pdf version:
   1. Compare english base and latest and get its link
   2. Compare japanese base and latest and get its link
4. Export to output json.

### Materia for reference: 
1. Playwright codegen for uploading pdf and click compare button
```python
import re
from playwright.sync_api import Playwright, sync_playwright, expect


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://www.draftable.com/compare")
    page.locator("iframe[title=\"Draftable Document Comparison Tool\"]").content_frame.locator("#id_dropzone_1").get_by_role("button", name="Browse device").click()
    page.locator("iframe[title=\"Draftable Document Comparison Tool\"]").content_frame.locator("input[type=\"file\"]").first.set_input_files("r01an1819ej0470-rx-dtc-dmac2.pdf")
    page.locator("iframe[title=\"Draftable Document Comparison Tool\"]").content_frame.get_by_role("button", name="Browse device").click()
    page.locator("iframe[title=\"Draftable Document Comparison Tool\"]").content_frame.locator("input[type=\"file\"]").first.set_input_files("r01an1819ej0470-rx-dtc-dmac2.pdf")
    page.locator("iframe[title=\"Draftable Document Comparison Tool\"]").content_frame.get_by_role("button", name="Compare").click()

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
```