"""
Step "fitmodules_apn": put the new APN PDFs into the FIT module and rebuild
its zip. Ported from FITModules_APN_Update.py.

Input  (from fetch): the FITModules folder to use, the new APN PDFs
Output: <workspace>/fitmodules_apn/FITModules
          r_<name>_rx_v<ver>/            module folder, new PDFs in doc/en and doc/ja
          r_<name>_rx_v<ver>.zip         rebuilt from that folder (no root folder in the zip)
          r_<name>_rx_v<ver>.xml, ...    copied unchanged

Change from the old script: a missing doc/en or doc/ja folder stops the run
(the old script only warned, and the module would ship without the new APN).
"""

import shutil
import zipfile
from pathlib import Path

from fit_release import naming
from fit_release.steps import fetch

STEP = "fitmodules_apn"
DOC_LANG_DIRS = {"english": "en", "japan": "ja"}


class FitModulesApnError(RuntimeError):
    """The module folder does not have the expected layout."""


def output_dir(ctx) -> Path:
    """FITModules produced by this step (read by zip_package and mp_update)."""
    return ctx.work_dir / STEP / "FITModules"


def _copy_fitmodules(src: Path, dst: Path) -> None:
    """Copy everything except hidden entries (.svn, .DS_Store, ...)."""
    dst.mkdir(parents=True)
    for item in sorted(src.iterdir()):
        if item.name.startswith("."):
            continue
        if item.is_dir():
            shutil.copytree(item, dst / item.name, ignore=shutil.ignore_patterns(".*"))
        else:
            shutil.copy2(item, dst / item.name)
    print(f"  copied FITModules from {src}")


def _replace_pdfs(module_dir: Path, inner: str, apn_pdfs: dict) -> list[str]:
    """Replace the PDF in <module>/<inner>/doc/en and doc/ja with the new APN PDFs."""
    replaced = []
    for lang, sub in DOC_LANG_DIRS.items():
        doc_dir = module_dir / inner / "doc" / sub
        if not doc_dir.is_dir():
            raise FitModulesApnError(f"module has no {inner}/doc/{sub} folder for the "
                                     f"{lang} APN: {doc_dir}")
        for old_pdf in sorted(doc_dir.glob("*.pdf")):
            old_pdf.unlink()
            print(f"  removed  {inner}/doc/{sub}/{old_pdf.name}")
        new_pdf = apn_pdfs[lang]
        shutil.copy2(new_pdf, doc_dir / new_pdf.name)
        print(f"  added    {inner}/doc/{sub}/{new_pdf.name}")
        replaced.append(f"{inner}/doc/{sub}/{new_pdf.name}")
    return replaced


def zip_folder_contents(folder: Path, zip_path: Path) -> int:
    """
    Zip every file inside folder, with paths relative to folder (the folder
    itself is not a root entry), no directory entries, deflate compression.
    Returns the number of files.
    """
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in files:
            zf.write(path, path.relative_to(folder).as_posix())
    return len(files)


def run(ctx) -> None:
    fetched = fetch.load_result(ctx)
    module = ctx.config.module
    base = naming.module_base(module.name, module.version)       # r_dtc_rx_v4.70
    inner = f"r_{module.name}_rx"                                 # r_dtc_rx

    out = output_dir(ctx)
    _copy_fitmodules(fetched.fitmodules_dir, out)

    module_dir = out / base
    if not module_dir.is_dir():  # fetch checked the source; guard anyway
        raise FitModulesApnError(f"module folder {base} not found in {out}")

    zip_path = out / naming.module_zip_name(module.name, module.version)
    zip_path.unlink(missing_ok=True)
    print(f"  removed  {zip_path.name} (rebuilt below)")

    replaced = _replace_pdfs(module_dir, inner, fetched.apn_pdfs)

    count = zip_folder_contents(module_dir, zip_path)
    print(f"  rebuilt  {zip_path.name} ({count} files)")

    ctx.report.add("fitmodules_apn", "module_zip", zip_path.name)
    ctx.report.add("fitmodules_apn", "zip_files", count)
    ctx.report.add("fitmodules_apn", "apn_pdfs", replaced)
