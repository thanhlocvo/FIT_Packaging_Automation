"""
Every name that contains the module name, serial or version.

Examples (DTC, serial 1819, version 4.70, release date 20270129):
    version_code("4.70")      -> "0470"
    APN English PDF           -> r01an1819ej0470-rx-dtc-dmac2.pdf
    APN Japanese PDF          -> r01an1819jj0470-rx-dtc-dmac2.pdf
    demo zip                  -> r01an1819xx0470-rx-dtc-dmac2.zip
    demo zip top folder       -> r01an1819xx0470-rx-dtc-dmac2
    module base               -> r_dtc_rx_v4.70   (folder, .zip, .xml, _extend.mdf)
    SBOM files                -> r_dtc_rx_v4.70_sbom.json / r_dtc_rx_v4.70_sbom.spdx
    MP package folder         -> 20270129_1819_DTC_v4_70
"""

import re
from datetime import datetime
from pathlib import Path

# "4.70": major 0-99 without a leading zero, minor exactly 2 digits
_VERSION_RE = re.compile(r"^(0|[1-9]\d?)\.(\d{2})$")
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


def check_serial(serial: str) -> str:
    """Return the serial if it is 4 digits ('1819')."""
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
    serial = check_serial(serial)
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


# --------------------------------------------------------------------------- #
# Module name, demo zip, module files, SBOM, MP folder (refactor step 6)
# --------------------------------------------------------------------------- #
# Module name as used in r_<name>_rx: lowercase letters, digits, underscores
_MODULE_NAME_RE = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")

# <YYYYMMDD>_<serial>_<NAME>_v<major>_<minor>, e.g. 20270129_1819_DTC_v4_70
MP_FOLDER_RE = re.compile(
    r"^(?P<release_date>\d{8})_(?P<serial>\d{4})_(?P<name>[A-Za-z0-9_]+?)"
    r"_v(?P<major>\d{1,2})_(?P<minor>\d{2})$"
)


def check_module_name(name: str) -> str:
    """Return the module name in lowercase ('DTC' -> 'dtc'); reject anything else."""
    normalized = str(name).strip().lower()
    if not _MODULE_NAME_RE.match(normalized):
        raise ValueError(
            f"module name must be letters/digits, optionally joined by '_' "
            f"(e.g. \"dtc\", \"sci_iic\"), got {name!r}"
        )
    if normalized.startswith("r_") or normalized.endswith("_rx"):
        raise ValueError(
            f"module name {name!r} looks like the full module ID; give only the "
            f"name part (\"dtc\" for r_dtc_rx)"
        )
    return normalized


def check_version(version: str) -> str:
    """Return the version stripped ('4.70'); reject anything version_code rejects."""
    version_code(version)
    return str(version).strip()


def check_release_date(release_date: str) -> str:
    """Return the date if it is a real date in YYYYMMDD format."""
    value = str(release_date).strip()
    try:
        if len(value) != 8:
            raise ValueError
        datetime.strptime(value, "%Y%m%d")
    except ValueError:
        raise ValueError(
            f"release date must be a real date in YYYYMMDD format (e.g. \"20270129\"), "
            f"got {release_date!r}"
        ) from None
    return value


def demo_zip_name(source_zip_name: str, serial: str, new_version: str) -> str:
    """
    New demo zip name: replace only the version code, keep the suffix.
    ('r01an1819xx0470-rx-dtc-dmac2.zip', '1819', '4.80')
        -> 'r01an1819xx0480-rx-dtc-dmac2.zip'
    The serial must match the source zip name.
    """
    serial = check_serial(serial)
    match = DEMO_ZIP_RE.match(Path(source_zip_name).name)
    if not match:
        raise ValueError(
            f"demo zip name {source_zip_name!r} does not look like "
            f"r01an<serial>xx<vvvv>-<name>.zip"
        )
    if match["serial"] != serial:
        raise ValueError(
            f"demo zip {source_zip_name!r} has serial {match['serial']}, expected {serial}"
        )
    return f"r01an{serial}xx{version_code(new_version)}-{match['suffix']}.zip"


def demo_zip_folder(zip_name: str) -> str:
    """Top folder inside the demo zip = zip name without '.zip'."""
    name = Path(zip_name).name
    if not name.lower().endswith(".zip"):
        raise ValueError(f"not a .zip name: {zip_name!r}")
    return name[: -len(".zip")]


def module_base(name: str, version: str) -> str:
    """('dtc', '4.70') -> 'r_dtc_rx_v4.70' (module folder name)."""
    return f"r_{check_module_name(name)}_rx_v{check_version(version)}"


def module_zip_name(name: str, version: str) -> str:
    """('dtc', '4.70') -> 'r_dtc_rx_v4.70.zip' (also the SBOM packageFileName)."""
    return f"{module_base(name, version)}.zip"


def module_file_regex(name: str) -> re.Pattern:
    """
    Any version of the module's files and folder in FITModules:
    r_<name>_rx_v<X.YY> followed by nothing, '.zip', '.xml', '.mdf' or '_extend.mdf'.
    Used to remove old-version module files before new ones are copied in.
    """
    name = re.escape(check_module_name(name))
    return re.compile(
        rf"^r_{name}_rx_v\d{{1,2}}\.\d{{2}}(?:\.zip|\.xml|\.mdf|_extend\.mdf)?$"
    )


def sbom_names(name: str, version: str) -> tuple[str, str]:
    """('dtc', '4.70') -> ('r_dtc_rx_v4.70_sbom.json', 'r_dtc_rx_v4.70_sbom.spdx')."""
    base = module_base(name, version)
    return f"{base}_sbom.json", f"{base}_sbom.spdx"


def mp_folder_name(release_date: str, serial: str, name: str, version: str) -> str:
    """('20270129', '1819', 'dtc', '4.70') -> '20270129_1819_DTC_v4_70'."""
    release_date = check_release_date(release_date)
    serial = check_serial(serial)
    name = check_module_name(name).upper()
    version = check_version(version)
    return f"{release_date}_{serial}_{name}_v{version.replace('.', '_')}"


def parse_mp_folder_name(folder_name: str) -> dict:
    """
    '20270129_1819_DTC_v4_70'
        -> {'release_date': '20270129', 'serial': '1819', 'name': 'dtc', 'version': '4.70'}
    Used to read the old values from the source FITModules_MP folder.
    """
    match = MP_FOLDER_RE.match(Path(folder_name).name)
    if not match:
        raise ValueError(
            f"FITModules_MP folder name {folder_name!r} does not look like "
            f"<YYYYMMDD>_<serial>_<NAME>_v<major>_<minor> (e.g. 20270129_1819_DTC_v4_70)"
        )
    return {
        "release_date": check_release_date(match["release_date"]),
        "serial": match["serial"],
        "name": check_module_name(match["name"]),
        "version": f"{int(match['major'])}.{match['minor']}",
    }


def detect_module_version(fitmodules_dir: Path, name: str) -> str:
    """
    Version of the module in a FITModules folder, read from r_<name>_rx_v<X.YY>.zip.
    Exactly one such zip must exist.
    """
    folder = Path(fitmodules_dir)
    if not folder.is_dir():
        raise FileNotFoundError(f"FITModules folder not found: {folder}")
    name = check_module_name(name)
    pattern = re.compile(rf"^r_{re.escape(name)}_rx_v(\d{{1,2}}\.\d{{2}})\.zip$")
    found = sorted(m[1] for p in folder.iterdir() if p.is_file() and (m := pattern.match(p.name)))
    if len(found) != 1:
        raise ValueError(
            f"expected exactly one r_{name}_rx_v<X.YY>.zip in {folder}, "
            f"found {len(found)}: {found}"
        )
    return found[0]
