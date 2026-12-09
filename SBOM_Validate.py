import os
import re
import sys
from playwright.sync_api import Playwright, sync_playwright

# --- Module Constants / Macros ---
SPDX_VALIDATE_URL = "https://tools.spdx.org/app/validate/"
SPDX_NTIA_CHECKER_URL = "https://tools.spdx.org/app/ntia_checker/"


class SbomValidationError(Exception):
    """Raised when an SBOM file fails SPDX validation or the NTIA conformance check."""


def _check_files_exist(*paths: str) -> None:
    """Fail before the browser starts if an SBOM file is missing."""
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        raise FileNotFoundError(f"SBOM file(s) not found: {', '.join(missing)}")


def validate_sbom(sbom_json_path: str, sbom_spdx_path: str, sbom_result_image_dir: str, debug: bool) -> None:
    """1. Validate function:
    Uploads SPDX JSON and Tag-Value files to the SPDX validator, checks #result-title for 'Valid',
    saves snapshots, and raises SbomValidationError if invalid.
    """
    _check_files_exist(sbom_json_path, sbom_spdx_path)
    os.makedirs(sbom_result_image_dir, exist_ok=True)

    files_to_validate = [
        ("JSON SBOM", sbom_json_path, "validate_sbom_json.png"),
        ("SPDX Tag-Value SBOM", sbom_spdx_path, "validate_sbom_spdx.png")
    ]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless= not debug)
        context = browser.new_context()
        
        try:
            for file_label, file_path, output_filename in files_to_validate:
                print(f"[VALIDATE] Processing {file_label}: {file_path}")

                page = context.new_page()
                
                # 1. Navigate to validator website
                page.goto(SPDX_VALIDATE_URL)
                
                # Upload file via accessible label
                abs_file_path = os.path.abspath(file_path)
                page.get_by_label("Select SPDX document").set_input_files(abs_file_path)
                
                # Click Validate
                page.get_by_role("button", name="Validate").click()
                
                # Wait for result-title
                result_title_locator = page.locator("#result-title")
                result_title_locator.filter(has_text=re.compile("Valid|Invalid")).wait_for(state="visible")
                
                result_text = result_title_locator.inner_text().strip()
                print(f"[INFO] Validation status for {file_label}: '{result_text}'")
                
                # 5. If not pass, print error and force stop
                if result_text != "Valid":
                    fail_path = os.path.join(sbom_result_image_dir, f"failed_{output_filename}")
                    page.locator("div.starter-template").first.screenshot(path=fail_path)
                    raise SbomValidationError(
                        f"Validation FAILED for {file_label}: status '{result_text}' "
                        f"(screenshot: {fail_path})"
                    )
                
                # Save snapshot
                box_locator = page.locator("div.starter-template").first
                output_image_path = os.path.join(sbom_result_image_dir, output_filename)
                box_locator.screenshot(path=output_image_path)
                print(f"[OK] Snapshot saved as {output_image_path}\n")
                
                page.close()

        finally:
            context.close()
            browser.close()


def conformance_check_sbom(sbom_json_path: str, sbom_spdx_path: str, sbom_result_image_dir: str, debug: bool) -> None:
    """2. Conformance checker function:
    Uploads files to the NTIA checker, clicks 'Check conformance', validates 
    every row in the result table to ensure all criteria are 'true', 
    saves snapshots, and raises SbomValidationError if any check fails.
    """
    _check_files_exist(sbom_json_path, sbom_spdx_path)
    os.makedirs(sbom_result_image_dir, exist_ok=True)

    files_to_check = [
        ("JSON SBOM", sbom_json_path, "ntia_sbom_json.png"),
        ("SPDX Tag-Value SBOM", sbom_spdx_path, "ntia_sbom_spdx.png")
    ]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless= not debug)
        context = browser.new_context()
        
        try:
            for file_label, file_path, output_filename in files_to_check:
                print(f"[NTIA] Processing {file_label}: {file_path}")

                page = context.new_page()
                
                # 1. Navigate to NTIA checker website
                page.goto(SPDX_NTIA_CHECKER_URL)
                
                # Upload file via accessible label
                abs_file_path = os.path.abspath(file_path)
                page.get_by_label("Select SPDX document").set_input_files(abs_file_path)
                
                # Click 'Check conformance' button by ID
                page.locator("#checkbutton").click()
                
                # Wait for result section to render ('Check complete')
                result_title_locator = page.locator("#result-title")
                result_title_locator.filter(has_text=re.compile("Check complete|Error|Failed", re.IGNORECASE)).wait_for(state="visible")
                
                # Detailed check: Iterate through all table rows in tbody
                rows = page.locator("#result-body table tbody tr")
                row_count = rows.count()
                
                if row_count == 0:
                    fail_path = os.path.join(sbom_result_image_dir, f"failed_{output_filename}")
                    page.locator("div.starter-template").first.screenshot(path=fail_path)
                    raise SbomValidationError(
                        f"Conformance check FAILED for {file_label}: no results table found "
                        f"(screenshot: {fail_path})"
                    )
                
                all_passed = True
                print(f"[INFO] Detailed NTIA conformance results for {file_label}:")
                for i in range(row_count):
                    row = rows.nth(i)
                    requirement = row.locator("td").nth(0).inner_text().strip()
                    status_text = row.locator("td").nth(1).inner_text().strip().lower()
                    print(f"    - {requirement} -> {status_text}")
                    
                    if status_text != "true":
                        all_passed = False

                if not all_passed:
                    fail_path = os.path.join(sbom_result_image_dir, f"failed_{output_filename}")
                    page.locator("div.starter-template").first.screenshot(path=fail_path)
                    raise SbomValidationError(
                        f"Conformance check FAILED for {file_label}: not all requirements "
                        f"evaluated to true (screenshot: {fail_path})"
                    )
                
                # Save snapshot of starter-template box if all rows passed
                box_locator = page.locator("div.starter-template").first
                output_image_path = os.path.join(sbom_result_image_dir, output_filename)
                box_locator.screenshot(path=output_image_path)
                print(f"[OK] NTIA snapshot saved as {output_image_path}\n")
                
                page.close()

        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    json_path = "./tmp_output/r01an1819xx0470-rx-dtc-dmac2/r_dtc_rx_v4.70_sbom.json"
    spdx_path = "./tmp_output/r01an1819xx0470-rx-dtc-dmac2/r_dtc_rx_v4.70_sbom.spdx"
    output_dir = "./sbom_result_image_dir"

    try:
        # Run Validate function
        validate_sbom(json_path, spdx_path, output_dir, debug=True)

        # Run Conformance Checker function
        conformance_check_sbom(json_path, spdx_path, output_dir, debug=True)
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)