"""
Step "fetch": export every SVN input at a fixed revision and check it.

All SVN reads for the build happen here, so every later step sees the same
moment in SVN:
  1. resolve every "latest" to a revision number (once)
  2. export source_mp, apn, and fitmodules / demos / doxygen if they have a link
  3. check what later steps rely on:
       - source_mp has Readme.txt, FITModules, Doxygen (if not linked) and
         exactly one demo zip r01an<serial>xx<vvvv>-*.zip
       - the FITModules used contain module version == module.version (§4.4)
         and the module folder r_<name>_rx_v<ver>
       - apn has exactly one English and one Japanese PDF of module.version
  4. look up what Readme.txt records for each source (§3.3)

Result: <workspace>/fetch/fetch_result.json, read by later steps with
load_result(ctx). Paths in it are relative to the workspace.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from fit_release import naming
from fit_release.config import NO_UPDATE

RESULT_FILE = "fetch_result.json"
STEP = "fetch"

# readme section key -> (config attribute, sub path in source_mp for "no_update")
_OPTIONAL_SOURCES = {
    "FITModule": ("fitmodules", "FITModules"),
    "Demos": ("demos", None),        # sub path = source demo zip name
    "Doxygen": ("doxygen", "Doxygen"),
}


class FetchError(RuntimeError):
    """An SVN input is missing something later steps need."""


@dataclass(frozen=True)
class FetchResult:
    """What fetch produced. All paths are absolute."""
    revisions: dict              # config key -> resolved revision number
    source_mp_dir: Path          # exported source FITModules_MP folder
    source_mp_name: str          # its folder name in SVN, e.g. 20270129_1819_DTC_v4_70
    source_demo_zip: Path        # demo zip inside source_mp_dir
    fitmodules_dir: Path         # FITModules to use (link export or source_mp/FITModules)
    demos_dir: Path | None       # FITDemos replacement, None = keep the one in the demo zip
    doxygen_dir: Path            # Doxygen to use (link export or source_mp/Doxygen)
    apn_pdfs: dict               # "english"/"japan" -> new APN PDF
    module_version: str          # detected from fitmodules_dir (== config module.version)
    readme_sources: dict         # Readme section -> {"svn_link", "revision"}


# --------------------------------------------------------------------------- #
def _resolve_revisions(ctx) -> dict:
    cfg = ctx.config
    revisions = {}
    for key in ("source_mp", "apn", "fitmodules", "demos", "doxygen"):
        source = getattr(cfg, key)
        if source is None:  # no_update
            continue
        revisions[key] = ctx.svn.resolve_revision(source)
        shown = source.svn_revision if source.svn_revision != revisions[key] else "fixed"
        print(f"  {key:11} r{revisions[key]}  ({shown})")
        ctx.report.add("revisions", key, {
            "svn_link": source.svn_link,
            "configured": source.svn_revision,
            "revision": revisions[key],
        })
    return revisions


def _export_all(ctx, revisions: dict, out: Path) -> dict:
    exported = {}
    for key, revision in revisions.items():
        source = getattr(ctx.config, key)
        print(f"  export {key} @r{revision}")
        exported[key] = ctx.svn.export(source.svn_link, revision, out / key)
    return exported


def _single(items: list[Path], what: str, where: Path) -> Path:
    if len(items) != 1:
        names = [p.name for p in items] or "none"
        raise FetchError(f"expected exactly one {what} in {where}, found: {names}")
    return items[0]


def _check_source_mp(ctx, source_dir: Path) -> Path:
    """Check the exported source FITModules_MP; return its demo zip."""
    cfg = ctx.config
    if not (source_dir / "Readme.txt").is_file():
        raise FetchError(f"source_mp has no Readme.txt: {cfg.source_mp.svn_link}")
    if cfg.fitmodules is None and not (source_dir / "FITModules").is_dir():
        raise FetchError(f"source_mp has no FITModules folder (fitmodules is \"{NO_UPDATE}\")")
    if cfg.doxygen is None and not (source_dir / "Doxygen").is_dir():
        raise FetchError(f"source_mp has no Doxygen folder (doxygen is \"{NO_UPDATE}\")")
    zips = sorted(p for p in source_dir.glob("*.zip")
                  if naming.DEMO_ZIP_RE.match(p.name)
                  and naming.serial_from_demo_zip(p.name) == cfg.module.serial)
    return _single(zips, f"demo zip r01an{cfg.module.serial}xx<vvvv>-*.zip", source_dir)


def _check_fitmodules(ctx, fitmodules_dir: Path, origin: str) -> str:
    """Version check (§4.4) on the real files; return the module version."""
    module = ctx.config.module
    found = naming.detect_module_version(fitmodules_dir, module.name)
    if found != module.version:
        hint = (f"Give a \"fitmodules\" link to the {module.version} module, or set "
                f"module.version back to {found}." if ctx.config.fitmodules is None
                else f"The \"fitmodules\" link points to the {found} module; point it to "
                     f"the {module.version} module.")
        raise FetchError(f"module.version is {module.version} but FITModules ({origin}) "
                         f"contain {naming.module_zip_name(module.name, found)}. {hint}")
    base = naming.module_base(module.name, module.version)
    if not (fitmodules_dir / base).is_dir():
        raise FetchError(f"FITModules ({origin}) have {base}.zip but no {base} folder")
    return found


def _find_apn_pdfs(ctx, apn_dir: Path) -> dict:
    module = ctx.config.module
    pdfs = {}
    for lang in ("english", "japan"):
        matches = naming.find_apn_pdfs(apn_dir, module.serial, lang, module.version)
        if len(matches) != 1:
            any_version = [p.name for p in naming.find_apn_pdfs(apn_dir, module.serial, lang)]
            codes = "/".join(naming.APN_LANG_CODES[lang])
            raise FetchError(
                f"expected exactly one {lang} APN PDF "
                f"r01an{module.serial}<{codes}>{naming.version_code(module.version)}-*.pdf "
                f"in {ctx.config.apn.svn_link}, found: {[p.name for p in matches] or 'none'}"
                f" (all {lang} APN PDFs there: {any_version or 'none'})"
            )
        pdfs[lang] = matches[0]
        print(f"  APN {lang:8} {matches[0].name}")
    return pdfs


def _readme_sources(ctx, revisions: dict, demo_zip_name: str) -> dict:
    """What Readme.txt records for each source (§3.3)."""
    cfg = ctx.config
    sources = {"APN": {"svn_link": cfg.apn.svn_link, "revision": revisions["apn"]}}
    for section, (key, sub_path) in _OPTIONAL_SOURCES.items():
        source = getattr(cfg, key)
        if source is not None:
            sources[section] = {"svn_link": source.svn_link, "revision": revisions[key]}
            continue
        link = f"{cfg.source_mp.svn_link}/{sub_path or demo_zip_name}"
        rev = ctx.svn.last_changed_revision(link, at_revision=revisions["source_mp"])
        sources[section] = {"svn_link": link, "revision": rev}
    for section in ("FITModule", "APN", "Demos", "Doxygen"):
        print(f"  Readme {section:9} r{sources[section]['revision']}  {sources[section]['svn_link']}")
    return sources


# --------------------------------------------------------------------------- #
def run(ctx) -> None:
    out = ctx.step_dir(STEP)
    cfg = ctx.config

    print("  Resolving revisions...")
    revisions = _resolve_revisions(ctx)

    print("  Exporting from SVN...")
    exported = _export_all(ctx, revisions, out)

    print("  Checking inputs...")
    source_dir = exported["source_mp"]
    demo_zip = _check_source_mp(ctx, source_dir)
    print(f"  source demo zip {demo_zip.name}")

    fitmodules_dir = exported.get("fitmodules", source_dir / "FITModules")
    origin = "fitmodules link" if cfg.fitmodules else f"no_update, from {cfg.source_mp.svn_link.rsplit('/', 1)[-1]}"
    module_version = _check_fitmodules(ctx, fitmodules_dir, origin)
    print(f"  module version  {module_version} (matches module.version)")

    demos_dir = exported.get("demos")
    if demos_dir is not None and not any(demos_dir.iterdir()):
        raise FetchError(f"demos link is an empty folder: {cfg.demos.svn_link}")
    doxygen_dir = exported.get("doxygen", source_dir / "Doxygen")

    apn_pdfs = _find_apn_pdfs(ctx, exported["apn"])

    print("  Readme sources (proposal 3.3)...")
    readme = _readme_sources(ctx, revisions, demo_zip.name)
    ctx.report.add("readme_sources", "sections", readme)

    rel = lambda p: None if p is None else p.relative_to(ctx.work_dir).as_posix()
    result = {
        "revisions": revisions,
        "source_mp_dir": rel(source_dir),
        "source_mp_name": cfg.source_mp.svn_link.rstrip("/").rsplit("/", 1)[-1],
        "source_demo_zip": rel(demo_zip),
        "fitmodules_dir": rel(fitmodules_dir),
        "demos_dir": rel(demos_dir),
        "doxygen_dir": rel(doxygen_dir),
        "apn_pdfs": {lang: rel(p) for lang, p in apn_pdfs.items()},
        "module_version": module_version,
        "readme_sources": readme,
    }
    (out / RESULT_FILE).write_text(json.dumps(result, indent=2), encoding="utf-8")


def load_result(ctx) -> FetchResult:
    """Read fetch_result.json of this workspace (for the later steps)."""
    path = ctx.work_dir / STEP / RESULT_FILE
    if not path.is_file():
        raise FetchError(f"no fetch result in {ctx.work_dir}; run the fetch step first")
    data = json.loads(path.read_text(encoding="utf-8"))
    absolute = lambda p: None if p is None else ctx.work_dir / p
    return FetchResult(
        revisions=data["revisions"],
        source_mp_dir=absolute(data["source_mp_dir"]),
        source_mp_name=data["source_mp_name"],
        source_demo_zip=absolute(data["source_demo_zip"]),
        fitmodules_dir=absolute(data["fitmodules_dir"]),
        demos_dir=absolute(data["demos_dir"]),
        doxygen_dir=absolute(data["doxygen_dir"]),
        apn_pdfs={lang: absolute(p) for lang, p in data["apn_pdfs"].items()},
        module_version=data["module_version"],
        readme_sources=data["readme_sources"],
    )
