"""
Step "apn_compare": compare the base and the new APN PDFs on Draftable.
Ported from APN_Comparison.py. Runs only with --compare.

Input:  "apn_compare_base" link (exported here, only needed for this step)
        new APN PDFs (fetch)
Output: Draftable comparison links, one per language, in
        <output_dir>/apn_comparison_results.json and run_report.json

 1. resolve the apn_compare_base revision and export the folder
 2. in it, find exactly one English and one Japanese APN PDF of this module
    (any version code: the base is usually the previous version)
 3. upload base + new PDF per language to Draftable and keep the result URL.
    Browser visible by default; --compare-headless hides it.

Change from the old script: one folder link + revision instead of four file
links; each base PDF's own last-changed revision is recorded in the report.
"""

import json
from pathlib import Path

from fit_release import naming
from fit_release.steps import fetch

STEP = "apn_compare"
RESULT_FILE = "apn_comparison_results.json"
DRAFTABLE_URL = "https://www.draftable.com/compare"
LANGS = ("english", "japan")


class ApnCompareError(RuntimeError):
    """The base APN PDFs are missing, or the Draftable comparison failed."""


# --------------------------------------------------------------------------- #
# 1-2. base PDFs
# --------------------------------------------------------------------------- #
def _export_base(ctx, out: Path) -> tuple[int, dict]:
    cfg = ctx.config
    source = cfg.apn_compare_base
    revision = ctx.svn.resolve_revision(source)
    ctx.report.add("revisions", "apn_compare_base", {
        "svn_link": source.svn_link, "configured": source.svn_revision, "revision": revision})
    print(f"  export apn_compare_base @r{revision}")
    base_dir = ctx.svn.export(source.svn_link, revision, out / "base")

    pdfs = {}
    for lang in LANGS:
        found = naming.find_apn_pdfs(base_dir, cfg.module.serial, lang)   # any version
        if len(found) != 1:
            codes = "/".join(naming.APN_LANG_CODES[lang])
            raise ApnCompareError(
                f"expected exactly one {lang} APN PDF r01an{cfg.module.serial}<{codes}><vvvv>-*.pdf "
                f"in {source.svn_link}@{revision}, found: {[p.name for p in found] or 'none'}")
        pdfs[lang] = found[0]
    return revision, pdfs


# --------------------------------------------------------------------------- #
# 3. Draftable (replaceable in tests: no upload)
# --------------------------------------------------------------------------- #
def _compare_one(page, expect, base_pdf: Path, new_pdf: Path) -> str:
    page.goto(DRAFTABLE_URL, wait_until="networkidle")
    iframe_locator = page.locator('iframe[title="Draftable Document Comparison Tool"]')
    expect(iframe_locator).to_be_visible(timeout=10000)
    iframe = iframe_locator.content_frame
    iframe.locator('input[type="file"]').first.set_input_files(str(base_pdf))
    iframe.locator('input[type="file"]').first.set_input_files(str(new_pdf))
    compare_button = iframe.locator("button.compare-button")
    expect(compare_button).not_to_have_attribute("disabled", timeout=15000)
    compare_button.click()
    page.locator('div[data-testid="workspace"]').wait_for(state="visible", timeout=60000)
    return page.url


def compare_on_draftable(pairs: dict, headless: bool) -> dict:
    """pairs: lang -> (base_pdf, new_pdf). Returns lang -> comparison URL."""
    from playwright.sync_api import expect, sync_playwright   # imported only when comparing

    links = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context()
        try:
            page = context.new_page()
            for lang, (base_pdf, new_pdf) in pairs.items():
                print(f"  Draftable  {lang}: {base_pdf.name} -> {new_pdf.name}")
                try:
                    links[lang] = _compare_one(page, expect, base_pdf, new_pdf)
                except Exception as exc:   # Playwright raises its own error types
                    raise ApnCompareError(f"Draftable comparison failed for the {lang} APN: "
                                          f"{exc}") from None
                print(f"             {links[lang]}")
        finally:
            context.close()
            browser.close()
    return links


# --------------------------------------------------------------------------- #
def run(ctx) -> None:
    cfg = ctx.config
    fetched = fetch.load_result(ctx)
    out = ctx.step_dir(STEP)

    base_rev, base_pdfs = _export_base(ctx, out)
    pairs = {}
    details = {}
    for lang in LANGS:
        base_pdf, new_pdf = base_pdfs[lang], fetched.apn_pdfs[lang]
        pairs[lang] = (base_pdf, new_pdf)
        base_link = f"{cfg.apn_compare_base.svn_link}/{base_pdf.name}"
        details[lang] = {
            "base": base_pdf.name,
            "base_revision": ctx.svn.last_changed_revision(base_link, at_revision=base_rev),
            "new": new_pdf.name,
            "new_revision": fetched.revisions["apn"],
            "identical": base_pdf.read_bytes() == new_pdf.read_bytes(),
        }
        d = details[lang]
        print(f"  {lang:8} base {d['base']} (r{d['base_revision']})  new {d['new']} (r{d['new_revision']})"
              + ("  [identical files]" if d["identical"] else ""))
        if d["identical"]:
            ctx.report.warn(f"apn_compare: the {lang} base and new APN PDFs are identical")

    headless = ctx.options.compare_headless
    print(f"  browser    {'hidden (--compare-headless)' if headless else 'visible'}")
    links = compare_on_draftable(pairs, headless)

    for lang in LANGS:
        details[lang]["comparison_link"] = links[lang]
    result = {f"{lang}_comparison_link": links[lang] for lang in LANGS}   # old script's format
    result["details"] = details
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    (cfg.output_dir / RESULT_FILE).write_text(json.dumps(result, indent=4), encoding="utf-8")
    print(f"  saved      {cfg.output_dir / RESULT_FILE}")
    ctx.report.add("apn_compare", "comparisons", details)
