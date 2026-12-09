"""
Load and check the single release JSON (Refactor_Proposal.md §3.2).

    config = load_config("DTC_Config/DTC_v4_70.json")

Every problem in the file is collected and reported together in one
ConfigError, before any step runs. Keys that start with "_" are ignored, so
they can be used as comments.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from fit_release import naming

NO_UPDATE = "no_update"
LATEST = "latest"
SVN_SCHEMES = ("https", "http", "svn", "svn+ssh", "file")

_SOURCE_KEYS = ("svn_link", "svn_revision")
_MODULE_KEYS = ("name", "serial", "version", "release_date")
_TOP_KEYS = (
    "module", "source_mp", "apn", "apn_compare_base",
    "fitmodules", "demos", "doxygen",
    "peer_review_link", "target_mp_parent", "output_dir",
)


class ConfigError(ValueError):
    """The release JSON is missing, unreadable, or has invalid values."""

    def __init__(self, path, problems: list[str]):
        self.path = Path(path)
        self.problems = list(problems)
        lines = "\n".join(f"  - {p}" for p in self.problems)
        super().__init__(f"Invalid config {self.path}:\n{lines}")


@dataclass(frozen=True)
class SvnSource:
    svn_link: str
    svn_revision: int | str  # a revision number, or LATEST until it is resolved


@dataclass(frozen=True)
class Module:
    name: str           # "dtc"
    serial: str         # "1819"
    version: str        # "4.70"
    release_date: str   # "20270129"


@dataclass(frozen=True)
class ReleaseConfig:
    path: Path                      # the JSON file this was loaded from
    module: Module
    source_mp: SvnSource
    apn: SvnSource
    apn_compare_base: SvnSource
    fitmodules: SvnSource | None    # None = "no_update"
    demos: SvnSource | None
    doxygen: SvnSource | None
    peer_review_link: str
    target_mp_parent: str
    output_dir: Path                # relative paths are relative to the current folder
    source_mp_info: dict            # parsed source folder name (release_date, serial, name, version)


# --------------------------------------------------------------------------- #
# Value checks: each returns the cleaned value, or adds a problem and returns None
# --------------------------------------------------------------------------- #
def _svn_link(value, where: str, problems: list[str]) -> str | None:
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{where}: must be a non-empty SVN URL")
        return None
    link = value.strip().rstrip("/")
    parsed = urlparse(link)
    if parsed.scheme not in SVN_SCHEMES or not (parsed.netloc or parsed.scheme == "file"):
        problems.append(f"{where}: {value!r} is not an SVN URL ({'/'.join(SVN_SCHEMES)}://...)")
        return None
    return link


def _svn_revision(value, where: str, problems: list[str]) -> int | str | None:
    if isinstance(value, bool):
        pass  # true/false are not revisions
    elif isinstance(value, int) and value > 0:
        return value
    elif isinstance(value, str):
        text = value.strip()
        if text.lower() == LATEST:
            return LATEST
        if text.isdigit() and int(text) > 0:
            return int(text)
    problems.append(f"{where}: must be a revision number or \"{LATEST}\", got {value!r}")
    return None


def _svn_source(value, where: str, problems: list[str]) -> SvnSource | None:
    if not isinstance(value, dict):
        problems.append(f"{where}: must be an object with {' and '.join(_SOURCE_KEYS)}")
        return None
    before = len(problems)
    for key in _SOURCE_KEYS:
        if key not in value:
            problems.append(f"{where}.{key}: missing")
    _unknown_keys(value, _SOURCE_KEYS, where, problems)
    link = _svn_link(value["svn_link"], f"{where}.svn_link", problems) if "svn_link" in value else None
    rev = (_svn_revision(value["svn_revision"], f"{where}.svn_revision", problems)
           if "svn_revision" in value else None)
    if len(problems) > before:
        return None
    return SvnSource(link, rev)


def _optional_source(value, where: str, problems: list[str]) -> tuple[bool, SvnSource | None]:
    """(ok, source): "no_update" -> (True, None); an object -> (ok, SvnSource)."""
    if value == NO_UPDATE:
        return True, None
    if isinstance(value, str):
        problems.append(f"{where}: must be \"{NO_UPDATE}\" or an object with svn_link and "
                        f"svn_revision, got {value!r}")
        return False, None
    source = _svn_source(value, where, problems)
    return source is not None, source


def _unknown_keys(obj: dict, allowed, where: str, problems: list[str]) -> None:
    for key in obj:
        if key not in allowed and not key.startswith("_"):
            prefix = f"{where}." if where else ""
            problems.append(f"{prefix}{key}: unknown key (allowed: {', '.join(allowed)})")


def _check(func, value, where: str, problems: list[str]):
    """Run a naming.check_* function, turning its ValueError into a problem."""
    try:
        return func(value)
    except ValueError as exc:
        problems.append(f"{where}: {exc}")
        return None


def _module(value, problems: list[str]) -> Module | None:
    if not isinstance(value, dict):
        problems.append("module: must be an object with " + ", ".join(_MODULE_KEYS))
        return None
    before = len(problems)
    for key in _MODULE_KEYS:
        if key not in value:
            problems.append(f"module.{key}: missing")
    _unknown_keys(value, _MODULE_KEYS, "module", problems)
    checks = {
        "name": naming.check_module_name,
        "serial": naming.check_serial,
        "version": naming.check_version,
        "release_date": naming.check_release_date,
    }
    cleaned = {key: _check(func, value[key], f"module.{key}", problems)
               for key, func in checks.items() if key in value}
    if len(problems) > before:
        return None
    return Module(**cleaned)


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def _read_json(path: Path) -> dict:
    if path.suffix.lower() != ".json":
        raise ConfigError(path, [f"config file must be a .json file, got '{path.suffix}'"])
    if not path.is_file():
        raise ConfigError(path, ["config file not found"])
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise ConfigError(path, [f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"])
    if not isinstance(data, dict):
        raise ConfigError(path, ["the top level must be a JSON object { ... }"])
    return data


def load_config(path) -> ReleaseConfig:
    """Read and check a release JSON. Raises ConfigError listing every problem."""
    path = Path(path)
    data = _read_json(path)
    problems: list[str] = []

    for key in _TOP_KEYS:
        if key not in data:
            problems.append(f"{key}: missing")
    _unknown_keys(data, _TOP_KEYS, "", problems)

    module = _module(data["module"], problems) if "module" in data else None
    sources = {
        key: _svn_source(data[key], key, problems)
        for key in ("source_mp", "apn", "apn_compare_base") if key in data
    }
    optional = {}
    for key in ("fitmodules", "demos", "doxygen"):
        if key in data:
            ok, source = _optional_source(data[key], key, problems)
            if ok:
                optional[key] = source

    peer_review = data.get("peer_review_link")
    if "peer_review_link" in data:
        if not isinstance(peer_review, str) or urlparse(peer_review.strip()).scheme not in ("http", "https"):
            problems.append(f"peer_review_link: must be an http(s) link, got {peer_review!r}")
        else:
            peer_review = peer_review.strip()

    target_parent = (_svn_link(data["target_mp_parent"], "target_mp_parent", problems)
                     if "target_mp_parent" in data else None)

    output_dir = data.get("output_dir")
    if "output_dir" in data and (not isinstance(output_dir, str) or not output_dir.strip()):
        problems.append("output_dir: must be a non-empty folder path")

    # The source package folder name must match the module (old Step 1 check).
    source_info = None
    source_mp = sources.get("source_mp")
    if source_mp is not None:
        folder = unquote(urlparse(source_mp.svn_link).path.rstrip("/").rsplit("/", 1)[-1])
        try:
            source_info = naming.parse_mp_folder_name(folder)
        except ValueError as exc:
            problems.append(f"source_mp.svn_link: {exc}")

    if module is not None and source_info is not None:
        if source_info["name"] != module.name:
            problems.append(f"source_mp.svn_link: folder is for module '{source_info['name']}', "
                            f"but module.name is '{module.name}'")
        if source_info["serial"] != module.serial:
            problems.append(f"source_mp.svn_link: folder has serial {source_info['serial']}, "
                            f"but module.serial is {module.serial}")
        # Early form of the version check (§4.4); fetch checks the real files again.
        if "fitmodules" in optional and optional["fitmodules"] is None \
                and source_info["version"] != module.version:
            problems.append(
                f"fitmodules is \"{NO_UPDATE}\", so FITModules come unchanged from "
                f"{folder} (version {source_info['version']}), but module.version is "
                f"{module.version}. Give a \"fitmodules\" link to the {module.version} module, "
                f"or set module.version back to {source_info['version']}."
            )

    if problems:
        raise ConfigError(path, problems)

    return ReleaseConfig(
        path=path,
        module=module,
        source_mp=sources["source_mp"],
        apn=sources["apn"],
        apn_compare_base=sources["apn_compare_base"],
        fitmodules=optional["fitmodules"],
        demos=optional["demos"],
        doxygen=optional["doxygen"],
        peer_review_link=peer_review,
        target_mp_parent=target_parent,
        output_dir=Path(output_dir.strip()),
        source_mp_info=source_info,
    )
