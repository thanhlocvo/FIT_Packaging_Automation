from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def debug_upload(base_pdf: Path, modified_pdf: Path) -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        
        print("Navigating to Draftable...")
        page.goto("https://www.draftable.com/compare")
        
        # 1. Wait for the main iframe to be attached and visible
        iframe_locator = page.locator("iframe[title=\"Draftable Document Comparison Tool\"]")
        expect(iframe_locator).to_be_visible(timeout=10000)
        iframe = iframe_locator.content_frame
        
        # 2. Ensure both dropzones are loaded and visible in the DOM
        dropzone_older = iframe.locator("#id_dropzone_1")
        dropzone_newer = iframe.locator("#id_dropzone_2")
        expect(dropzone_older).to_be_visible()
        expect(dropzone_newer).to_be_visible()
        
        print("Uploading base (older) PDF...")
        # Playwright automatically handles hidden file inputs attached to dropzones
        iframe.locator("input[type=\"file\"]").nth(0).set_input_files(str(base_pdf))
        
        print("Uploading modified (newer) PDF...")
        iframe.locator("input[type=\"file\"]").nth(1).set_input_files(str(modified_pdf))
        
        # 3. Wait for the Compare button to become enabled (removing the 'disabled' attribute)
        compare_button = iframe.locator("button.compare-button")
        print("Waiting for the Compare button to become active...")
        expect(compare_button).not_to_have_attribute("disabled", timeout=15000)
        
        print("Clicking Compare...")
        compare_button.click()

        # ---------------------
        # Keep browser open briefly or uncomment to close
        # context.close()
        # browser.close()


if __name__ == "__main__":
    base_pdf_path = "C:/Users/loc.vo-thanh/Desktop/SVN/ApplicationNote/10_DTC_Module/RVC_PDF/[2027.01.29]/r01an1819ej0470-rx-dtc-dmac2.pdf"
    modified_pdf_path = "C:/Users/loc.vo-thanh/Desktop/SVN/ApplicationNote/10_DTC_Module/RVC_PDF/[2027.01.29]/r01an1819ej0470-rx-dtc-dmac2.pdf"
    
    debug_upload(Path(base_pdf_path), Path(modified_pdf_path))