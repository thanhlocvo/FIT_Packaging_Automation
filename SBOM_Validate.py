import os
import re
import sys
from playwright.sync_api import Playwright, sync_playwright

# --- Module Constants ---
SPDX_VALIDATE_URL = "https://tools.spdx.org/app/validate/"


def validate_sbom(sbom_json_path: str, sbom_spdx_path: str, sbom_result_image_dir: str) -> None:
    """Validates both SPDX JSON and SPDX tag-value files using the SPDX online validator,
    checks the #result-title element for 'Valid', saves the snapshot, and stops execution if invalid.
    """
    os.makedirs(sbom_result_image_dir, exist_ok=True)

    files_to_validate = [
        ("JSON SBOM", sbom_json_path, "sbom_json.png"),
        ("SPDX Tag-Value SBOM", sbom_spdx_path, "sbom_spdx.png")
    ]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        context = browser.new_context()
        
        try:
            for file_label, file_path, output_filename in files_to_validate:
                print(f"🔄 Processing {file_label}: {file_path}")
                
                if not os.path.exists(file_path):
                    print(f"❌ Error: File not found -> {file_path}")
                    sys.exit(1)

                page = context.new_page()
                
                # 1. Navigate to validator
                page.goto(SPDX_VALIDATE_URL)
                
                # 2. Upload SPDX file via accessible label
                abs_file_path = os.path.abspath(file_path)
                page.get_by_label("Select SPDX document").set_input_files(abs_file_path)
                
                # 3. Click Validate button
                page.get_by_role("button", name="Validate").click()
                
                # 4. Wait for #result-title to become visible and show Valid/Invalid
                result_title_locator = page.locator("#result-title")
                result_title_locator.filter(has_text=re.compile("Valid|Invalid")).wait_for(state="visible")
                
                # Extract text from the specific result-title element
                result_text = result_title_locator.inner_text().strip()
                print(f"ℹ️ Validation result status for {file_label}: '{result_text}'")
                
                # 5. Check if valid
                if result_text != "Valid":
                    print(f"❌ Validation FAILED for {file_label}! Status received: '{result_text}'")
                    fail_screenshot_path = os.path.join(sbom_result_image_dir, f"failed_{output_filename}")
                    page.locator("div.starter-template").first.screenshot(path=fail_screenshot_path)
                    print(f"📸 Failure snapshot saved to {fail_screenshot_path}")
                    sys.exit(1)
                
                # 6. Snapshot validation result container if passed
                box_locator = page.locator("div.starter-template").first
                output_image_path = os.path.join(sbom_result_image_dir, output_filename)
                box_locator.screenshot(path=output_image_path)
                print(f"✅ Success! Snapshot saved as {output_image_path}\n")
                
                page.close()

        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    json_path = "./tmp_output/r01an1819xx0470-rx-dtc-dmac2/r_dtc_rx_v4.70_sbom.json"
    spdx_path = "./tmp_output/r01an1819xx0470-rx-dtc-dmac2/r_dtc_rx_v4.70_sbom.spdx"
    output_dir = "./sbom_result_image_dir"

    validate_sbom(json_path, spdx_path, output_dir)