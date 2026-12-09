# Refactor Proposal: FIT Release Packaging Scripts

Status: proposal v5. All review questions are resolved. Nothing has been implemented yet.

## 1. Current state

### 1.1 Pipeline

| # | Script | Reads | Produces |
|---|---|---|---|
| 0 | `APN_Comparison.py` | APN PDFs from **SVN** (base + modified) | Draftable comparison links |
| 1 | `FITModules_APN_Update.py` | `FITModules` folder (**local**), APN PDFs (**local**) | `FITModules` with new PDFs inside and `r_<name>_rx_v<ver>.zip` rebuilt |
| 2 | `Zip_Package_Update.py` | Demo zip (**local**), output of step 1, APN PDFs (**local**) | Rebuilt demo zip with updated FITModules, APN, SBOM |
| 3 | `FITModules_MP_Update.py` | MP package folder (**local**), output of steps 1 and 2, Readme SVN info | Updated, renamed MP package folder |

### 1.2 Duplicated and hand-wired inputs

- **Module name and version** are in all 3 build configs.
- **APN PDFs** are in config 1 and config 2, and the APN SVN folder appears again in config 3 and in the comparison config.
- **One MP package location, three keys:** `source_module_path`, `path_zip_package` and `dir_FITModules_MP`.
- **Hand-wired step outputs:** step outputs are passed on by hand, with `dir_FITModules` pointing at step 1's output and `path_zip_package` at step 2's output.
- **Inconsistent key names:** `output_dir` / `dir_output`, and `source_module_path` / `dir_FITModules`.

### 1.3 Issues found, with your decisions

| # | Issue | Decision |
|---|---|---|
| 1 | `Zip_Package_Update.py` never deletes its temp folder. `FITModules_APN_Update.py` leaves its temp folder behind when a run fails. | **Fix.** One shared temp workspace per run, always cleaned up. |
| 2 | `Zip_Package_Update.py` hardcodes `debug=True` for SBOM validation (a browser window always opens). | **Make it a CLI option:** `--sbom-show-browser` (default: no browser). The APN comparison browser has its own flag (§2). |
| 3 | The APN PDF clean-up patterns `*es*.pdf` / `*js*.pdf` match any PDF name containing "es" / "js". | **Fix.** Match the APN naming exactly: `r01an<serial>(ej\|es)<vvvv>-*.pdf` (English) and `r01an<serial>(jj\|js)<vvvv>-*.pdf` (Japanese). |
| 4 | `SBOM_Validate.py` calls `sys.exit(1)` inside library functions. | **Fix.** Raise an exception, and let the caller report it and clean up. |
| 5 | File and folder names that contain the version keep the old version when the version changes. | **Update dynamically.** Design in §4, for your review. |
| 6 | Each script re-implements config loading, temp folder handling and copying. | **Fix.** Shared code in one package (§2). |

## 2. Recommendation (approved)

**One command and one JSON per module release.** The steps stay as separate modules inside a small package.

```
Package/
  fit_release.py              # the only CLI
  fit_release/
    config.py                 # load + validate the single JSON
    naming.py                 # every name that contains name/serial/version (§4)
    svn.py                    # export, info, resolve "latest", copy, checkout, add/rm sync, commit
    workspace.py              # one temp workspace per run, cleanup, --debug explorer pause
    report.py                 # run_report.json (resolved revisions, checksums, links, commit rev)
    steps/
      fetch.py                # export all SVN inputs at pinned revisions
      apn_compare.py          # was APN_Comparison.py
      fitmodules_apn.py       # was FITModules_APN_Update.py
      zip_package.py          # was Zip_Package_Update.py
      mp_update.py            # was FITModules_MP_Update.py
      svn_commit.py           # new
    sbom_validate.py          # was SBOM_Validate.py (raises instead of sys.exit)
  DTC_Config/DTC_v4_70.json   # one file per module release
```

CLI:

```
python fit_release.py DTC_Config/DTC_v4_70.json                       # fetch -> build -> output folder
python fit_release.py DTC_Config/DTC_v4_70.json --workspace ws/dtc   # keep the work files in ws/dtc
python fit_release.py DTC_Config/DTC_v4_70.json --workspace ws/dtc --only zip_package   # run one step again
python fit_release.py DTC_Config/DTC_v4_70.json --workspace ws/dtc --from mp_update     # resume from a step
python fit_release.py DTC_Config/DTC_v4_70.json --only fetch          # fetch needs no earlier step
python fit_release.py DTC_Config/DTC_v4_70.json --compare             # also run APN comparison (browser visible)
python fit_release.py DTC_Config/DTC_v4_70.json --compare --compare-headless   # APN comparison, no browser window
python fit_release.py DTC_Config/DTC_v4_70.json --sbom-show-browser   # visible browser for SBOM validation
python fit_release.py DTC_Config/DTC_v4_70.json --debug               # pause with explorer before cleanup
python fit_release.py DTC_Config/DTC_v4_70.json --commit              # build, show svn status, confirm, commit
```

Workspace (added in step 9): without `--workspace`, each run uses a temp folder that is removed at the end, so `--only` / `--from` can only start at a step whose earlier steps run in the same command (`--only fetch`). With `--workspace DIR` the folder is kept, and a state file records which steps finished, so later runs can continue with `--from` / `--only`. A changed config file is detected and refused.

Browser flags:

| Flag | Applies to | Default |
|---|---|---|
| `--compare` | Runs the APN comparison. It doesn't run without this flag. | off |
| `--compare-headless` | APN comparison browser | browser **visible** (the flag hides it) |
| `--sbom-show-browser` | SBOM validation browser | browser **hidden** (the flag shows it) |

## 3. Single JSON

### 3.1 Principles (from your review)

- **APN is always required** (`svn_link` + `svn_revision`). It changes in almost every release.
- **The APN comparison base has its own `svn_link`.** It is often in a different folder of the SVN tree (e.g. `RVC_PDF/[2026.03.30]` vs `RVC_PDF/[2027.01.29]`), not just a different revision.
- **FITModules, Demos and Doxygen** each take either `{ "svn_link", "svn_revision" }` or the string `"no_update"`.
  - **A link:** the new package takes that content from the link, and Readme.txt records that link.
    - `fitmodules`: an SVN **folder** that replaces `FITModules`.
    - `demos`: an SVN **FITDemos folder** that replaces `FITDemos/` inside the demo zip.
    - `doxygen`: an SVN **folder** that replaces `Doxygen`.
  - **`"no_update"`:** the new package keeps that content from the source FITModules_MP. Readme.txt records a link **derived from the source FITModules_MP link**, not copied from the old Readme.txt (§3.3).
- **`svn_revision`** is a number or `"latest"`. Every `"latest"` is resolved to a number once at the start of the run. All steps then use those numbers, and they are written to `run_report.json`.

### 3.2 Schema and examples

**Example A: DTC v4.70, only the APN changed.**

```json
{
  "module": {
    "name": "dtc",
    "serial": "1819",
    "version": "4.70",
    "release_date": "20270129"
  },
  "source_mp": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/trunk/FITModules_MP/20270129_1819_DTC_v4_70",
    "svn_revision": "latest"
  },
  "apn": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/branches/FIT_Development/02_Development/01_FIT_Module/ApplicationNote/10_DTC_Module/RVC_PDF/%5B2027.01.29%5D",
    "svn_revision": "latest"
  },
  "apn_compare_base": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/branches/FIT_Development/02_Development/01_FIT_Module/ApplicationNote/10_DTC_Module/RVC_PDF/%5B2027.01.29%5D",
    "svn_revision": 35287
  },
  "fitmodules": "no_update",
  "demos": "no_update",
  "doxygen": "no_update",
  "peer_review_link": "https://jira.renesas.eu/confluence/spaces/ISDRXFITRDVRC/pages/363920045/Release+Review+Minutes_FIT_DTC_v4.70_2027-01-29",
  "target_mp_parent": "https://172.29.68.10:8001/svn/usbdev/trunk/FITModules_MP",
  "output_dir": "tmp_output/DTC"
}
```

**Example B: RIIC v3.12, module code and APN changed.** Only the keys that differ from Example A are shown:

```json
{
  "module": { "name": "riic", "serial": "1692", "version": "3.12", "release_date": "20270129" },
  "source_mp": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/trunk/FITModules_MP/20260330_1692_RIIC_v3_11",
    "svn_revision": "latest"
  },
  "apn": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/branches/FIT_Development/02_Development/01_FIT_Module/ApplicationNote/27_RIIC_Module/RVC_PDF/%5B2027.01.29%5D",
    "svn_revision": "latest"
  },
  "apn_compare_base": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/branches/FIT_Development/02_Development/01_FIT_Module/ApplicationNote/27_RIIC_Module/RVC_PDF/%5B2026.03.30%5D",
    "svn_revision": "latest"
  },
  "fitmodules": {
    "svn_link": "https://172.29.68.10:8001/svn/usbdev/<path to the new RIIC FITModules>",
    "svn_revision": "latest"
  },
  "demos": "no_update",
  "doxygen": "no_update"
}
```

Validation rules, all checked before anything runs:
- Every top-level key above is required.
- `fitmodules`, `demos` and `doxygen` must be exactly `"no_update"` or an object with both `svn_link` and `svn_revision`.
- `apn` and `apn_compare_base` links point to **folders**. The English and Japanese PDFs are found inside them by name (§4), so the config doesn't repeat file names.

### 3.3 What Readme.txt records

| Readme section | Config value | Link written | Revision written |
|---|---|---|---|
| `FITModules:` (older packages: `SVN:`, rewritten to `FITModules:`) | link | `fitmodules.svn_link` | resolved `fitmodules.svn_revision` |
| | `"no_update"` | `<source_mp.svn_link>/FITModules` | last-changed revision of that path (see note) |
| `APN:` | always a link | `apn.svn_link` | resolved `apn.svn_revision` |
| `Demos:` | link | `demos.svn_link` | resolved `demos.svn_revision` |
| | `"no_update"` | `<source_mp.svn_link>/<source demo zip name>` | last-changed revision of that path |
| `Doxygen:` | link | `doxygen.svn_link` | resolved `doxygen.svn_revision` |
| | `"no_update"` | `<source_mp.svn_link>/Doxygen` | last-changed revision of that path |
| Peer Review | — | `peer_review_link` | — |

**`"no_update"` revision (confirmed).** The revision is taken per sub-path:
`svn info --show-item last-changed-revision <source_mp.svn_link>/<sub path>@<pinned source_mp revision>`.
That gives the revision at which that sub-path last changed. It matches the current Readme, where the three revisions differ (FITModules 35331, Demos 35333, Doxygen 34325).

**Consequence:** every Readme link now points at something that exists **before** the commit (a source location, not the new folder). So the Readme can be written during the build, and the commit in §5 needs **one** commit, not two.

## 4. Version-dependent names: dynamic update (to-do item, for your check)

### 4.1 Where the version appears

This is from the real DTC v4.70 package. "Old" values come from the **source** MP folder name (`20270129_1819_DTC_v4_70` gives old version `4.70`); "new" values come from `module`.

| Item | Location | Example old (4.70) | Example new (4.80) | How it is updated |
|---|---|---|---|---|
| MP folder | SVN `FITModules_MP/` | `20270129_1819_DTC_v4_70` | `20270315_1819_DTC_v4_80` | Built from module info. Already done in `FITModules_MP_Update.py` Step 6. |
| Demo zip file | MP root | `r01an1819xx0470-rx-dtc-dmac2.zip` | `r01an1819xx0480-rx-dtc-dmac2.zip` | Rebuilt name: replace the `<vvvv>` part only, keep the suffix `rx-dtc-dmac2` |
| Demo zip top folder | inside demo zip | `r01an1819xx0470-rx-dtc-dmac2/` | `r01an1819xx0480-rx-dtc-dmac2/` | Rename the extracted folder before re-zipping |
| APN PDFs | demo zip root | `r01an1819ej0470-…pdf`, `jj0470` | `r01an1819ej0480-…pdf`, `jj0480` | **Not renamed.** The new PDFs come from SVN with the new name already. Old PDFs are removed using the exact pattern from §1.3 #3. The script checks the new PDFs have `<vvvv>` = new version, and stops if not. |
| SBOM files | demo zip root | `r_dtc_rx_v4.70_sbom.json` / `.spdx` | `r_dtc_rx_v4.80_sbom.json` / `.spdx` | Content is updated (as today), then the **file is renamed**. Today the content is updated but the file name stays old. |
| Module files | `FITModules/` in MP and in demo zip | `r_dtc_rx_v4.70` (folder), `.zip`, `.xml`, `_extend.mdf` | `r_dtc_rx_v4.80…` | **Not renamed.** They come from the `fitmodules` source with the right version. **Old-version files are removed first.** Today, copying new files into the demo zip's `FITModules/` leaves the old `r_dtc_rx_v4.70.*` files next to the new ones. |
| Readme | MP root | — | — | Links and revisions per §3.3. Not version-renamed. |

### 4.2 How the names are built (`naming.py`)

```python
def version_code(version: str) -> str:
    """'4.70' -> '0470', '3.12' -> '0312', '10.05' -> '1005'."""
    major, minor = version.split(".")
    if len(minor) != 2:
        raise ValueError(f"version minor must be 2 digits: {version!r}")
    return f"{int(major):02d}{minor}"

# r01an<serial>xx<vvvv>-<suffix>.zip ; suffix taken from the source zip name
DEMO_ZIP_RE = re.compile(r"^r01an(?P<serial>\d{4})xx(?P<vvvv>\d{4})-(?P<suffix>.+)\.zip$", re.I)

def demo_zip_name(source_zip_name: str, serial: str, new_version: str) -> str:
    m = DEMO_ZIP_RE.match(source_zip_name)
    if not m or m["serial"] != serial:
        raise ValueError(f"unexpected demo zip name: {source_zip_name}")
    return f"r01an{serial}xx{version_code(new_version)}-{m['suffix']}.zip"

def apn_pdf_glob(serial: str, version: str, lang: str) -> list[str]:
    codes = {"english": ("ej", "es"), "japan": ("jj", "js")}[lang]
    return [f"r01an{serial}{c}{version_code(version)}-*.pdf" for c in codes]

def module_base(name: str, version: str) -> str:      # r_dtc_rx_v4.80
    return f"r_{name}_rx_v{version}"

def sbom_names(name: str, version: str) -> tuple[str, str]:
    base = module_base(name, version)
    return f"{base}_sbom.json", f"{base}_sbom.spdx"

# r_<name>_rx_v<X.YY>.zip inside FITModules -> X.YY (exactly one expected)
def detect_module_version(fitmodules_dir: Path, name: str) -> str:
    pat = re.compile(rf"^r_{re.escape(name)}_rx_v(\d+\.\d{{2}})\.zip$")
    found = [m[1] for p in fitmodules_dir.iterdir() if (m := pat.match(p.name))]
    if len(found) != 1:
        raise ValueError(f"expected one r_{name}_rx_v*.zip in {fitmodules_dir}, found {found}")
    return found[0]
```

### 4.3 Where each step uses it

- **fetch:**
  - Find the APN PDFs: in `apn`, glob with the **new** version and require exactly one match per language. In `apn_compare_base`, glob with any version code (`r01an<serial>ej????-*.pdf`) and require exactly one match.
  - Detect the module version from the FITModules that will be used (`detect_module_version`). If it differs from `module.version`, **stop** (§4.4).
- **fitmodules_apn:** unchanged logic. It uses `module_base(name, new_version)`.
- **zip_package:**
  1. Extract.
  2. Rename the top folder to the new demo zip stem.
  3. If `demos` has a link: replace `FITDemos/` with the exported FITDemos folder.
  4. Remove `FITModules/r_<name>_rx_v*` (all versions).
  5. Copy the new module files in.
  6. Replace the APN PDFs.
  7. Update the SBOM content, then rename the SBOM files to `sbom_names(name, new_version)`.
  8. Validate.
  9. Zip as `demo_zip_name(...)`.
- **mp_update:**
  1. Replace `FITModules` and Doxygen (if a link is given).
  2. Remove the old demo zip and add the new one.
  3. Write the Readme.
  4. Rename the folder.

When old and new versions are equal (as in Example A), every rename above is a no-op, so the same code path covers both cases.

### 4.4 Version consistency check (stop on mismatch)

Decided in review: the same FITModules can't be released under a new package version. The module version must therefore equal `module.version`.

- **The check:** in the `fetch` step, before any build work, the script reads the module version from the FITModules that will be used, whether from a `fitmodules` link or from the source package (`"no_update"`). It uses `detect_module_version` (§4.2).
- **On a mismatch** the run stops with exit code 1, before anything is built or committed. For example:
  `ERROR: module.version is 4.80 but FITModules (no_update, from 20270129_1819_DTC_v4_70) contain r_dtc_rx_v4.70. Give a "fitmodules" link to the 4.80 module, or set module.version back to 4.70.`
- **The same check applies with a `fitmodules` link,** so a link to the wrong module build is caught too.
- **After the check, there is only one version** in the whole run, used for every name in §4.1, including the SBOM files and content.
- **Module files are never renamed.** The version is also written inside `.xml`, `.mdf` and the source code.

**Out of scope (agreed):** module versions inside the FITDemos project zips (`dtc_demo_rskrx130.zip`, …) are not checked or changed.

## 5. SVN in and out

### 5.1 Fetch

- **What is exported:** `svn export -r <pinned rev> <link>@<pinned rev>` for `source_mp`, `apn`, `apn_compare_base`, and each of `fitmodules` / `demos` / `doxygen` that has a link. The export has no `.svn` folders or stray local files.
- **How SVN is called:** through `svn.py`, with `--non-interactive`, a timeout, and clear error text.

### 5.2 Commit (off by default, `--commit` to enable)

1. **Create the target folder.** If the new MP folder name differs from the source, run
   `svn copy <source_mp>@<rev> <target_mp_parent>/<new_name> -m "<module> v<ver>: create from <source name>"`.
   This is a server-side copy, so the history is kept. Skip it if the name is unchanged.
2. **Check out** the target folder into the workspace.
3. **Copy in the build.** Copy the build output over the checkout, then sync it: run `svn add` for `?` files and `svn rm` for `!` files.
4. **Review.** Print `svn status`, then confirm by typing `yes`. `--yes` skips the prompt.
5. **Commit once.** The Readme already holds only pre-existing links (§3.3). Record the commit revision in `run_report.json`.

The commit is never attempted if any step or check failed. Without `--commit`, the run still prints what *would* change.

## 6. Implementation steps

The work is split into 18 small steps. For each step:
- I write only that step.
- I run its check and report the result.
- I stop for your review.
- I commit only after you approve.

The old scripts keep working until step 18. Steps 1–5 only fix bugs in the existing scripts.

Tests use Python's built-in `unittest` (no new dependency). They live in `tests/`, and you run them with `python -m unittest`.

### Phase 1: fix the existing scripts

Why the old scripts are edited even though they are replaced later (decided in review): real releases keep using `FITModules_APN_Update.py`, `Zip_Package_Update.py` and `SBOM_Validate.py` until step 18. So the bug fixes go into them now, and the new package reuses the same code (`workspace.py`, `naming.py`) when the steps are ported in Phase 3. These edits are kept small. They are deleted together with the old scripts in step 18.

| Step | Work | Files | Check |
|---|---|---|---|
| 1 | Package skeleton and `workspace.py`. The temp folder is always removed. `--debug` opens it in Explorer and waits for Enter first. | `fit_release/__init__.py`, `fit_release/workspace.py`, `tests/test_workspace.py` | Unit tests: folder removed on success **and** on error, nothing left in `%TEMP%` |
| 2 | Use `workspace.py` in `FITModules_APN_Update.py` and `Zip_Package_Update.py`. Fixes §1.3 #1. | the 2 scripts | Run both with the DTC config. Run again with a wrong path to force an error. No `fitmodules_*` / `apn_update_*` folders are left behind. |
| 3 | `SBOM_Validate.py` raises `SbomValidationError` instead of calling `sys.exit`. Fixes §1.3 #4. | `SBOM_Validate.py`, `Zip_Package_Update.py` | Validate a deliberately broken SBOM: a clear error, exit code 1, temp folder removed |
| 4 | `--sbom-show-browser` flag. Default is no browser. Fixes §1.3 #2. | `Zip_Package_Update.py` | Run without the flag (no window), then with it (window) |
| 5 | `naming.py`, first part: `version_code` and `apn_pdf_glob`. Use them for the exact APN clean-up pattern. Fixes §1.3 #3. | `fit_release/naming.py`, `Zip_Package_Update.py`, `tests/test_naming.py` | Unit tests with real and look-alike file names (e.g. `...-res.pdf` is **not** matched) |

### Phase 2: new core (config, SVN, CLI)

| Step | Work | Files | Check |
|---|---|---|---|
| 6 | `naming.py`, rest of §4.2: demo zip name, module base, SBOM names, MP folder name, `detect_module_version`. | `fit_release/naming.py`, `tests/test_naming.py` | Unit tests incl. `4.70`→`0470`, `3.12`→`0312`, bad versions rejected |
| 7 | `config.py`: the single JSON (§3.2), checked before anything runs, including `"no_update"`. Add the first new config. | `fit_release/config.py`, `DTC_Config/DTC_v4_70.json`, `tests/test_config.py` | Unit tests: valid config passes. Each missing or wrong key gives its own clear error. |
| 8 | `svn.py`, read-only part: `info` (last-changed revision), `resolve "latest"`, `export` (`--non-interactive`, timeout). | `fit_release/svn.py`, `tests/test_svn.py` | Unit tests with a fake `svn` command. One real read-only `svn info` against the APN folder. |
| 9 | `fit_release.py` CLI and step runner: `--only`, `--from`, `--debug`, `--sbom-show-browser`, `--compare`, `--compare-headless`, `--commit`, `--yes`. Steps are still stubs that just print. Also `run_report.json`. | `fit_release.py`, `fit_release/runner.py`, `fit_release/report.py` | `-h` output. Step order shown for `--only` / `--from`. Report file written. |

### Phase 3: build steps from SVN

| Step | Work | Files | Check |
|---|---|---|---|
| 10 | `fetch` step: resolve every `"latest"` once, export `source_mp`, `apn` and any linked `fitmodules` / `demos` / `doxygen`, find the APN PDFs, run the version check (§4.4). | `fit_release/steps/fetch.py` | `--only fetch --debug` with the DTC config shows the workspace. A config with `version: "4.80"` + `"no_update"` stops with the §4.4 error. |
| 11 | `fitmodules_apn` step, ported from `FITModules_APN_Update.py`. | `fit_release/steps/fitmodules_apn.py` | Compare with the old script's output: same files, same zip **contents** (zip timestamps differ) |
| 12 | `zip_package` step, ported from `Zip_Package_Update.py`, plus §4.3: rename the top folder, replace FITDemos when linked, remove old `r_<name>_rx_v*`, rename the SBOM files. | `fit_release/steps/zip_package.py` | Compare with the old script's output: same entries in the zip. The SBOM differs only in timestamp and checksum. SBOM validation passes. |
| 13 | `mp_update` step, ported from `FITModules_MP_Update.py`, plus Readme rules §3.3 (derived `"no_update"` links) and replacing Doxygen when linked. | `fit_release/steps/mp_update.py` | Compare with `FITModules_MP_Update.py` output. Check each Readme line against §3.3. |
| 14 | Full run end to end: `python fit_release.py DTC_Config/DTC_v4_70.json`. | — (fixes only, if needed) | Whole output folder compared with the old 3-script pipeline. Read through `run_report.json`. |

### Phase 4: commit to SVN

| Step | Work | Files | Check |
|---|---|---|---|
| 15 | `svn.py`, write part: `copy`, `checkout`, add/rm sync, `status`, `commit`. | `fit_release/svn.py`, `tests/test_svn.py` | Unit tests with a fake `svn` command. **No real commit yet.** |
| 16 | `svn_commit` step (§5.2): dry run by default, then `--commit` with a `yes` prompt. | `fit_release/steps/svn_commit.py` | Dry run on DTC shows the planned `svn copy` and the status. A real `--commit` only against a **sandbox SVN path you provide**. |

### Phase 5: comparison, other modules, cleanup

| Step | Work | Files | Check |
|---|---|---|---|
| 17 | `apn_compare` step, ported from `APN_Comparison.py`. Runs only with `--compare`. Browser visible by default, hidden with `--compare-headless`. | `fit_release/steps/apn_compare.py` | `--compare` on DTC gives 2 Draftable links in `run_report.json`. Repeat with `--compare-headless`. |
| 18 | Convert the RIIC and SCI configs, run each, then remove the old scripts and per-step configs. Update `AGENT.md` / usage notes. | `RIIC_Config/`, `SCI_Config/`, old scripts | Full run per module. The old files are deleted **only after you approve the runs.** |

**Step 18 as done:** the RIIC and SCI conversion was skipped (your decision), so their old configs in `RIIC_Config/` and `SCI_Config/` are kept as the source for a later conversion. The old scripts, `APN_Draftable.py` and the old DTC per-step configs were removed. `SBOM_Validate.py` moved to `fit_release/sbom_validate.py`. Usage notes are in `README.md`.

**What I need from you before certain steps:**
- **Step 10:** confirm the DTC `source_mp` link I should use, since the reference folder is a local copy.
- **Step 16:** an SVN sandbox path where test commits are allowed.

## 7. Decisions

All review questions are resolved:
- **Demos link:** points to a FITDemos folder, which replaces `FITDemos/` inside the demo zip.
- **`"no_update"` revision:** last-changed revision per sub-path.
- **APN comparison:** runs only with `--compare`. The browser is visible by default, and `--compare-headless` turns it off.
- **FITDemos project contents:** out of scope.
- **New package version with unchanged FITModules:** not allowed. The run stops before any build work (§4.4).
