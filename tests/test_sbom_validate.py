"""
Tests for fit_release/sbom_validate.py. A fake Playwright replaces the real browser,
so nothing is uploaded to the SPDX website.
"""

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from fit_release import sbom_validate as SBOM_Validate
from fit_release.sbom_validate import SbomValidationError, conformance_check_sbom, validate_sbom


# --------------------------------------------------------------------------- #
# Fake Playwright: only the calls sbom_validate.py makes
# --------------------------------------------------------------------------- #
class FakeLocator:
    def __init__(self, page, selector):
        self.page, self.selector = page, selector

    # chaining
    def filter(self, **_):
        return self

    @property
    def first(self):
        return self

    def nth(self, i):
        loc = FakeLocator(self.page, self.selector)
        loc.row = getattr(self, "row", None)  # keep the row when picking a cell
        loc.index = i
        return loc

    def locator(self, selector):  # row.locator("td")
        loc = FakeLocator(self.page, selector)
        loc.row = getattr(self, "index", None)
        return loc

    # actions
    def wait_for(self, **_):
        pass

    def click(self):
        pass

    def set_input_files(self, path):
        self.page.uploaded.append(path)

    def screenshot(self, path):
        self.page.screenshots.append(path)

    def count(self):
        return len(self.page.rows)

    def inner_text(self):
        if self.selector == "#result-title":
            return self.page.result_title
        if self.selector == "td":  # cell `index` of row `row`
            return self.page.rows[self.row][self.index]
        return ""


class FakePage:
    def __init__(self, browser):
        self.result_title = browser.result_title
        self.rows = browser.rows
        self.uploaded = browser.uploaded
        self.screenshots = browser.screenshots

    def goto(self, url):
        pass

    def locator(self, selector):
        return FakeLocator(self, selector)

    get_by_label = locator

    def get_by_role(self, role, name):
        return FakeLocator(self, f"{role}:{name}")

    def close(self):
        pass


class FakeBrowser:
    def __init__(self, result_title="Valid", rows=None):
        self.result_title = result_title
        self.rows = rows if rows is not None else []
        self.uploaded, self.screenshots = [], []
        self.launched = 0
        self.closed = False

    # playwright.chromium.launch(...) -> browser
    def launch(self, headless):
        self.launched += 1
        self.headless = headless
        return self

    def new_context(self):
        return self

    def new_page(self):
        return FakePage(self)

    def close(self):
        self.closed = True


class FakePlaywrightCM:
    def __init__(self, browser):
        self.chromium = browser

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


ALL_TRUE = [["All component names provided?", "true"], ["SBOM author name provided?", "true"]]


class SbomValidateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_sbom_")
        tmp = Path(self._tmp.name)
        self.json_path = tmp / "r_dtc_rx_v4.70_sbom.json"
        self.spdx_path = tmp / "r_dtc_rx_v4.70_sbom.spdx"
        self.json_path.write_text("{}")
        self.spdx_path.write_text("SPDXVersion: SPDX-2.3")
        self.image_dir = tmp / "images"
        self._out = redirect_stdout(io.StringIO())
        self._out.__enter__()

    def tearDown(self):
        self._out.__exit__(None, None, None)
        self._tmp.cleanup()

    def run_with(self, func, browser, json_path=None):
        with mock.patch.object(SBOM_Validate, "sync_playwright", lambda: FakePlaywrightCM(browser)):
            func(str(json_path or self.json_path), str(self.spdx_path), str(self.image_dir), debug=False)

    # ---- validate_sbom ----
    def test_validate_pass_saves_two_snapshots(self):
        browser = FakeBrowser(result_title="Valid")
        self.run_with(validate_sbom, browser)
        self.assertEqual(len(browser.uploaded), 2)
        self.assertEqual([Path(p).name for p in browser.screenshots],
                         ["validate_sbom_json.png", "validate_sbom_spdx.png"])
        self.assertTrue(browser.headless)  # debug=False -> no window
        self.assertTrue(browser.closed)

    def test_validate_invalid_raises_and_keeps_failure_screenshot(self):
        browser = FakeBrowser(result_title="Invalid")
        with self.assertRaises(SbomValidationError) as ctx:
            self.run_with(validate_sbom, browser)
        self.assertIn("Validation FAILED for JSON SBOM", str(ctx.exception))
        self.assertIn("failed_validate_sbom_json.png", str(ctx.exception))
        self.assertEqual([Path(p).name for p in browser.screenshots], ["failed_validate_sbom_json.png"])
        self.assertTrue(browser.closed)  # browser still closed after the error

    # ---- conformance_check_sbom ----
    def test_conformance_pass(self):
        browser = FakeBrowser(rows=ALL_TRUE)
        self.run_with(conformance_check_sbom, browser)
        self.assertEqual([Path(p).name for p in browser.screenshots],
                         ["ntia_sbom_json.png", "ntia_sbom_spdx.png"])

    def test_conformance_false_row_raises(self):
        browser = FakeBrowser(rows=[ALL_TRUE[0], ["SBOM author name provided?", "false"]])
        with self.assertRaises(SbomValidationError) as ctx:
            self.run_with(conformance_check_sbom, browser)
        self.assertIn("not all requirements", str(ctx.exception))
        self.assertTrue(browser.closed)

    def test_conformance_no_table_raises(self):
        browser = FakeBrowser(rows=[])
        with self.assertRaises(SbomValidationError) as ctx:
            self.run_with(conformance_check_sbom, browser)
        self.assertIn("no results table", str(ctx.exception))

    # ---- missing files ----
    def test_missing_file_fails_before_browser_starts(self):
        for func in (validate_sbom, conformance_check_sbom):
            browser = FakeBrowser()
            with self.assertRaises(FileNotFoundError):
                self.run_with(func, browser, json_path=self.json_path.with_name("missing.json"))
            self.assertEqual(browser.launched, 0, func.__name__)

    def test_output_works_on_windows_cp1252_stream(self):
        # Redirected output on Windows uses cp1252; emoji used to crash here
        raw = io.BytesIO()
        cp1252_out = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        with redirect_stdout(cp1252_out):
            self.run_with(validate_sbom, FakeBrowser(result_title="Valid"))
            self.run_with(conformance_check_sbom, FakeBrowser(rows=ALL_TRUE))
        cp1252_out.flush()
        self.assertIn(b"[OK] Snapshot saved as", raw.getvalue())

    def test_errors_are_exceptions_not_system_exit(self):
        # SbomValidationError must be caught by `except Exception` in callers
        self.assertTrue(issubclass(SbomValidationError, Exception))


if __name__ == "__main__":
    unittest.main()
