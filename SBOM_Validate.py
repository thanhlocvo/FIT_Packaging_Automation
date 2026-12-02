from playwright.sync_api import Playwright, sync_playwright
import os
import re

def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context()
    page = context.new_page()
    
    # 1. Navigate to the validator
    page.goto("https://tools.spdx.org/app/validate/")
    
    # 2. Upload your SPDX file using the exact accessible label
    abs_file_path = os.path.abspath("./tmp_output/r01an1819xx0470-rx-dtc-dmac2/r_dtc_rx_v4.70_sbom.json")
    page.get_by_label("Select SPDX document").set_input_files(abs_file_path)
    
    # 3. Click Validate
    page.get_by_role("button", name="Validate").click()
    
    # 4. Wait for validation results to render in the DOM
    # We can wait for the result section element to be visible
    page.locator("#result-title").filter(has_text=re.compile("Valid|Invalid")).wait_for(state="visible")
    
    # 5. Deterministic selection: Target the exact container div you found in the HTML
    box_locator = page.locator("div.starter-template").first
    
    # 6. Capture the exact screenshot of just that box
    box_locator.screenshot(path="validation_box.png")
    print("✅ Success! Deterministic box screenshot saved as validation_box.png")

    context.close()
    browser.close()

with sync_playwright() as playwright:
    run(playwright)