"""
Step "zip_package": rebuild the demo zip. Ported from Zip_Package_Update.py,
plus the version-dependent renames of Refactor_Proposal.md §4.3.

Input:  source demo zip, linked FITDemos and APN PDFs (fetch),
        FITModules with the rebuilt module zip (fitmodules_apn)
Output: <workspace>/zip_package/<new demo zip>, e.g. r01an1819xx0470-rx-dtc-dmac2.zip

 1. extract the source demo zip
 2. rename its top folder to the new demo zip name (version code changes only)
 3. FITDemos: replace with the "demos" link export, if there is one
 4. FITModules: remove r_<name>_rx_v* of every version, copy in the new
    module files (zip, xml, mdf; not the unpacked module folder)
 5. APN PDFs in the package root: remove the old ones (any version), add the new
 6. SBOM: SHA256 of the module zip + current UTC time into the JSON and SPDX
    files (every field must be found exactly once), then rename both files
    to r_<name>_rx_v<ver>_sbom.json/.spdx
 7. validate both SBOM files online (SPDX validator + NTIA conformance);
    screenshots go to <output_dir>/SBOM_validate_capture
 8. zip the package folder (top folder included, like the original)
"""

import hashlib
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fit_release import naming
from fit_release.steps import fetch, fitmodules_apn

STEP = "zip_package"
SBOM_IMAGE_DIR = "SBOM_validate_capture"


class ZipPackageError(RuntimeError):
    """The demo package does not have the expected content."""


def demo_zip_path(ctx) -> Path:
    """The demo zip this step produces (read by mp_update)."""
    fetched = fetch.load_result(ctx)
    module = ctx.config.module
    name = naming.demo_zip_name(fetched.source_demo_zip.name, module.serial, module.version)
    return ctx.work_dir / STEP / name


# --------------------------------------------------------------------------- #
# 1-2. extract and rename
# --------------------------------------------------------------------------- #
def _extract(source_zip: Path, build_dir: Path, new_folder: str) -> Path:
    old_folder = naming.demo_zip_folder(source_zip.name)
    with zipfile.ZipFile(source_zip) as zf:
        tops = {name.split("/", 1)[0] for name in zf.namelist()}
        if tops != {old_folder}:
            raise ZipPackageError(f"{source_zip.name} should contain one top folder "
                                  f"'{old_folder}', found: {sorted(tops)}")
        zf.extractall(build_dir)
    package = build_dir / old_folder
    print(f"  extracted {source_zip.name}")
    if new_folder != old_folder:
        package = package.rename(build_dir / new_folder)
        print(f"  renamed   {old_folder}/ -> {new_folder}/")
    return package


# --------------------------------------------------------------------------- #
# 3-5. content
# --------------------------------------------------------------------------- #
def _replace_demos(package: Path, demos_dir: Path | None) -> None:
    if demos_dir is None:
        print("  FITDemos  kept (demos: no_update)")
        return
    target = package / "FITDemos"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(demos_dir, target)
    print(f"  FITDemos  replaced from the demos link ({sum(1 for _ in target.rglob('*'))} entries)")


def _replace_module_files(package: Path, new_fitmodules: Path, name: str, version: str) -> list[str]:
    target = package / "FITModules"
    if not target.is_dir():
        raise ZipPackageError(f"demo package has no FITModules folder: {target}")
    old_files = naming.module_file_regex(name)
    for item in sorted(target.iterdir()):
        if old_files.match(item.name):
            shutil.rmtree(item) if item.is_dir() else item.unlink()
            print(f"  removed   FITModules/{item.name}")
    module_folder = naming.module_base(name, version)
    added = []
    for item in sorted(new_fitmodules.iterdir()):
        if item.name == module_folder:  # the package ships only the module zip
            continue
        if item.is_dir():
            shutil.copytree(item, target / item.name)
        else:
            shutil.copy2(item, target / item.name)
        added.append(item.name)
        print(f"  added     FITModules/{item.name}")
    if naming.module_zip_name(name, version) not in added:
        raise ZipPackageError(f"{naming.module_zip_name(name, version)} missing in {new_fitmodules}")
    return added


def _replace_apn_pdfs(package: Path, serial: str, apn_pdfs: dict) -> None:
    for lang, new_pdf in apn_pdfs.items():
        for old_pdf in naming.find_apn_pdfs(package, serial, lang):
            old_pdf.unlink()
            print(f"  removed   {old_pdf.name}")
        shutil.copy2(new_pdf, package / new_pdf.name)
        print(f"  added     {new_pdf.name}")


# --------------------------------------------------------------------------- #
# 6. SBOM
# --------------------------------------------------------------------------- #
def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_timestamp() -> str:
    """Current UTC time, format 2026-09-18T03:56:44Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sub_once(pattern: str, value: str, text: str, what: str, file_name: str) -> str:
    """Replace group 2 of pattern ((prefix)(value)(suffix)) exactly once."""
    regex = re.compile(pattern, re.MULTILINE)
    matches = len(regex.findall(text))
    if matches != 1:
        raise ZipPackageError(f"{file_name}: expected exactly one {what}, found {matches}")
    return regex.sub(lambda m: m.group(1) + value + m.group(3), text)


def update_sbom_json(text: str, name: str, version: str, checksum: str, created: str,
                     file_name: str = "SBOM JSON") -> str:
    base = naming.module_base(name, version)
    fields = [
        (r'("created"\s*:\s*")([^"]*)(")', created, '"created"'),
        (r'("name"\s*:\s*")([^"]*_sbom)(")', f"{base}_sbom", 'document "name" (..._sbom)'),
        (r'("documentNamespace"\s*:\s*")([^"]*)(")',
         f"https://www.renesas.com/spdx/{base}", '"documentNamespace"'),
        (r'("algorithm"\s*:\s*"SHA256"\s*,\s*"checksumValue"\s*:\s*")([^"]*)(")',
         checksum, 'SHA256 "checksumValue"'),
        (r'("licenseDeclared"\s*:\s*"[^"]*"\s*,\s*"name"\s*:\s*")([^"]*)(")',
         base, 'package "name" (after "licenseDeclared")'),
        (r'("packageFileName"\s*:\s*")([^"]*)(")', f"{base}.zip", '"packageFileName"'),
        (r'("versionInfo"\s*:\s*")([^"]*)(")', f"v{version}", '"versionInfo"'),
    ]
    for pattern, value, what in fields:
        text = _sub_once(pattern, value, text, what, file_name)
    return text


def update_sbom_spdx(text: str, name: str, version: str, checksum: str, created: str,
                     file_name: str = "SBOM SPDX") -> str:
    base = naming.module_base(name, version)
    fields = [
        ("DocumentNamespace", f"https://www.renesas.com/spdx/{base}"),
        ("DocumentName", f"{base}_sbom"),
        ("Created", created),
        ("PackageName", base),
        ("PackageVersion", f"v{version}"),
        ("PackageFileName", f"{base}.zip"),
        ("PackageChecksum", f"SHA256: {checksum}"),
    ]
    for key, value in fields:
        text = _sub_once(rf"^({key}:[ \t]*)([^\r\n]*)()", value, text, f"'{key}:' line", file_name)
    return text


def _find_sbom(package: Path, name: str, suffix: str) -> Path:
    pattern = re.compile(rf"^r_{re.escape(name)}_rx_v\d{{1,2}}\.\d{{2}}_sbom\.{suffix}$")
    found = sorted(p for p in package.iterdir() if p.is_file() and pattern.match(p.name))
    if len(found) != 1:
        raise ZipPackageError(f"expected exactly one r_{name}_rx_v<X.YY>_sbom.{suffix} in the "
                              f"package root, found: {[p.name for p in found] or 'none'}")
    return found[0]


def _update_sbom(package: Path, name: str, version: str, checksum: str, created: str) -> tuple[Path, Path]:
    new_json, new_spdx = naming.sbom_names(name, version)
    results = []
    for suffix, updater, new_name in (("json", update_sbom_json, new_json),
                                      ("spdx", update_sbom_spdx, new_spdx)):
        path = _find_sbom(package, name, suffix)
        with path.open("r", encoding="utf-8", newline="") as f:   # keep CRLF as is
            text = f.read()
        text = updater(text, name, version, checksum, created, path.name)
        with path.open("w", encoding="utf-8", newline="") as f:
            f.write(text)
        if path.name != new_name:
            path = path.rename(package / new_name)
            print(f"  renamed   SBOM -> {new_name}")
        print(f"  updated   {path.name}")
        results.append(path)
    return results[0], results[1]


# --------------------------------------------------------------------------- #
# 7. validation (replaceable in tests: no upload to the SPDX website)
# --------------------------------------------------------------------------- #
def validate_sbom_files(json_path: Path, spdx_path: Path, image_dir: Path, show_browser: bool) -> None:
    from fit_release import sbom_validate  # needs playwright; imported only when validating
    sbom_validate.validate_sbom(str(json_path), str(spdx_path), str(image_dir), debug=show_browser)
    sbom_validate.conformance_check_sbom(str(json_path), str(spdx_path), str(image_dir), debug=show_browser)


# --------------------------------------------------------------------------- #
# 8. zip
# --------------------------------------------------------------------------- #
def zip_package_folder(package: Path, zip_path: Path) -> int:
    """
    Zip the package folder with the folder itself as the top entry, including
    directory entries, in sorted order (same layout as the original demo zips).
    """
    root = package.parent
    entries = [package] + sorted(package.rglob("*"), key=lambda p: (p.parent.as_posix(), p.is_file(), p.name))
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in entries:  # zipfile adds the "/" to directory entries itself
            zf.write(path, path.relative_to(root).as_posix())
    return len(entries)


# --------------------------------------------------------------------------- #
def run(ctx) -> None:
    fetched = fetch.load_result(ctx)
    module = ctx.config.module
    out = ctx.step_dir(STEP)
    zip_path = demo_zip_path(ctx)

    package = _extract(fetched.source_demo_zip, out / "build", naming.demo_zip_folder(zip_path.name))
    _replace_demos(package, fetched.demos_dir)
    _replace_module_files(package, fitmodules_apn.output_dir(ctx), module.name, module.version)
    _replace_apn_pdfs(package, module.serial, fetched.apn_pdfs)

    module_zip = package / "FITModules" / naming.module_zip_name(module.name, module.version)
    checksum = sha256_of(module_zip)
    created = utc_timestamp()
    print(f"  SHA256    {module_zip.name}: {checksum}")
    print(f"  created   {created}")
    sbom_json, sbom_spdx = _update_sbom(package, module.name, module.version, checksum, created)

    image_dir = ctx.config.output_dir / SBOM_IMAGE_DIR
    print(f"  validating SBOM online (screenshots: {image_dir})")
    validate_sbom_files(sbom_json, sbom_spdx, image_dir, ctx.options.sbom_show_browser)

    count = zip_package_folder(package, zip_path)
    shutil.rmtree(out / "build")
    print(f"  zipped    {zip_path.name} ({count} entries)")

    ctx.report.add("zip_package", "demo_zip", zip_path.name)
    ctx.report.add("zip_package", "module_zip_sha256", checksum)
    ctx.report.add("zip_package", "sbom_created", created)
    ctx.report.add("zip_package", "sbom_screenshots", str(image_dir))
