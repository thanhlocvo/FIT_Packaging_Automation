"""
Names that contain the module serial or version.

First part (refactor step 5): version code, APN PDF names, serial from the
demo zip name. The rest of the naming rules is added in step 6.

Examples (DTC, serial 1819, version 4.70):
    version_code("4.70")                      -> "0470"
    APN English PDF                           -> r01an1819ej0470-rx-dtc-dmac2.pdf
    APN Japanese PDF                          -> r01an1819jj0470-rx-dtc-dmac2.pdf
    demo zip                                  -> r01an1819xx0470-rx-dtc-dmac2.zip
"""

import re
from pathlib import Path

# "4.70": major 1-2 digits, minor exactly 2 digits
_VERSION_RE = re.compile(r"^(\d{1,2})\.(\d{2})$")
_SERIAL_RE = re.compile(r"^\d{4}$")

# Document codes in APN file names: ej/es = English, jj/js = Japanese
APN_LANG_CODES = {
    "english": ("ej", "es"),
    "japan": ("jj", "js"),
}

# r01an<serial>xx<vvvv>-<suffix>.zip
DEMO_ZIP_RE = re.compile(
    r"^r01an(?P<serial>\d{4})xx(?P<vvvv>\d{4})-(?P<suffix>.+)\.zip$", re.IGNORECASE
)


def version_code(version: str) -> str:
    """'4.70' -> '0470', '3.12' -> '0312', '10.05' -> '1005'."""
    match = _VERSION_RE.match(str(version).strip())
    if not match:
        raise ValueError(
            f"version must look like <major>.<minor> with a 2-digit minor "
            f"(e.g. \"4.70\"), got {version!r}"
        )
    major, minor = match.groups()
    return f"{int(major):02d}{minor}"


def _check_serial(serial: str) -> str:
    serial = str(serial).strip()
    if not _SERIAL_RE.match(serial):
        raise ValueError(f"serial must be 4 digits (e.g. \"1819\"), got {serial!r}")
    return serial


def _check_lang(lang: str) -> tuple[str, ...]:
    if lang not in APN_LANG_CODES:
        raise ValueError(f"lang must be one of {sorted(APN_LANG_CODES)}, got {lang!r}")
    return APN_LANG_CODES[lang]


def apn_pdf_regex(serial: str, lang: str, version: str | None = None) -> re.Pattern:
    """
    Regex for an APN PDF name: r01an<serial><code><vvvv>-<anything>.pdf

    lang    : "english" (ej/es) or "japan" (jj/js)
    version : "4.70" to require that version; None to accept any 4-digit
              version code (used to find the old PDFs to remove)
    """
    serial = _check_serial(serial)
    codes = "|".join(_check_lang(lang))
    vvvv = version_code(version) if version is not None else r"\d{4}"
    return re.compile(rf"^r01an{serial}(?:{codes}){vvvv}-.+\.pdf$", re.IGNORECASE)


def find_apn_pdfs(folder: Path, serial: str, lang: str, version: str | None = None) -> list[Path]:
    """APN PDFs directly inside folder (not in subfolders), sorted by name."""
    pattern = apn_pdf_regex(serial, lang, version)
    return sorted(p for p in Path(folder).iterdir() if p.is_file() and pattern.match(p.name))


def serial_from_demo_zip(zip_name: str) -> str:
    """'r01an1819xx0470-rx-dtc-dmac2.zip' -> '1819'."""
    match = DEMO_ZIP_RE.match(Path(zip_name).name)
    if not match:
        raise ValueError(
            f"demo zip name {zip_name!r} does not look like "
            f"r01an<serial>xx<vvvv>-<name>.zip"
        )
    return match["serial"]
