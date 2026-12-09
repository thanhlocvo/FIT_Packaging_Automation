# fit_release: code structure

This page describes how the code of `fit_release.py` is organized, for anyone who maintains or extends it. For how to run the tool, see [README.md](README.md). For the design decisions, see [Refactor_Proposal.md](Refactor_Proposal.md).

## Layout

```
fit_release.py              command line entry point: parses options, calls runner.run()
fit_release/
├── __init__.py
├── runner.py               runs the steps in order, manages the workspace and the report
├── config.py               loads and checks the release JSON
├── naming.py               every file and folder name built from name, serial, version
├── svn.py                  wrapper around the svn command line client
├── workspace.py            temp work folder: create, remove, open in Explorer
├── report.py               run_report.json
├── sbom_validate.py        SBOM validation on the SPDX online tools (Playwright)
└── steps/                  one module per pipeline step, each with run(ctx)
    ├── __init__.py         STEPS: step name -> run function
    ├── fetch.py
    ├── apn_compare.py
    ├── fitmodules_apn.py
    ├── zip_package.py
    ├── mp_update.py
    └── svn_commit.py
tests/                      one test_<module>.py per module (unittest)
```

The package has two layers:

- **`steps/`** holds the pipeline. Each file is one stage of the release and has one public entry point, `run(ctx)`.
- **`fit_release/*.py`** holds shared helpers. They don't perform a stage themselves; the steps and the runner call them.

## How a run flows

```
fit_release.py
  └─ config.load_config(json)           ReleaseConfig, or ConfigError listing every problem
  └─ runner.run(config, options)
       ├─ select_steps(options)         --only / --from / --compare
       ├─ open workspace                temp folder, or --workspace DIR with a state file
       ├─ for each selected step:
       │     clear <workspace>/<step>/
       │     steps.STEPS[step](ctx)
       │     mark step done in the state file
       └─ report.write(output_dir)       run_report.json, written also when a step fails
```

### Step order and dependencies

The order is set by `STEP_ORDER` in [runner.py](fit_release/runner.py):

| Step | Reads results of | Produces (in `<workspace>/<step>/`) |
|---|---|---|
| `fetch` | (none) | SVN exports and `fetch_result.json`: resolved revisions, the paths found, the Readme sources |
| `apn_compare` (only with `--compare`) | `fetch` | Draftable links, written to `<output_dir>/apn_comparison_results.json` |
| `fitmodules_apn` | `fetch` | `FITModules/` with the new APN PDFs and the rebuilt `r_<name>_rx_v<ver>.zip` |
| `zip_package` | `fetch`, `fitmodules_apn` | The new demo zip, with the SBOM updated and validated |
| `mp_update` | `fetch`, `fitmodules_apn`, `zip_package` | The new FITModules_MP folder, also copied to `output_dir` |
| `svn_commit` (only with `--commit`) | all above except `apn_compare` | An SVN working copy, the commit plan and the commit. `--only svn_commit` without `--commit` stops after the plan (dry run). |

The dependencies are listed in `PREREQUISITES` in [runner.py](fit_release/runner.py). With `--from` or `--only`, the runner checks the state file in `--workspace` and refuses to start if an earlier step has not finished there. When a step runs again, its folder is cleared and every later step is marked as not done.

### The context object

Every step receives one `Context` (defined in [runner.py](fit_release/runner.py)):

| Field | Content |
|---|---|
| `ctx.config` | The `ReleaseConfig` from `config.py`: module, SVN sources, output_dir and the other release settings |
| `ctx.options` | The command line options (`commit`, `yes`, `compare`, `sbom_show_browser`, …) |
| `ctx.work_dir` | The workspace root |
| `ctx.step_dir(name)` | `<workspace>/<name>/`, created on demand |
| `ctx.svn` | The `SvnClient` (tests pass a fake one) |
| `ctx.report` | The `RunReport`: `add(section, key, value)` records a result, `warn(msg)` records a warning |

Steps pass work to each other only through files in the workspace, never through variables in memory. That is why a later run can continue from any step. Each step exposes a small helper so the next step can find its output:

- `fetch.load_result(ctx)` returns a `FetchResult` with paths, revisions and the Readme sources.
- `fitmodules_apn.output_dir(ctx)` returns the folder with the new FITModules.
- `zip_package.demo_zip_path(ctx)` returns the new demo zip.
- `mp_update.mp_dir(ctx)` returns the new FITModules_MP folder.

## Shared modules

### config.py

`load_config(path)` reads the release JSON and returns a `ReleaseConfig`, built from the dataclasses `Module`, `SvnSource` and `ReleaseConfig`.

- It collects every problem first and then raises one `ConfigError` that lists them all, so you fix the file in one pass.
- `"no_update"` (the `NO_UPDATE` constant) marks an optional source that keeps what `source_mp` already has.
- Keys starting with `_` are ignored; any other unknown key is an error.

### naming.py

Every name that contains the module name, serial or version is built here and nowhere else. A naming rule changes in this one file.

| Function | Returns, for DTC 4.70 |
|---|---|
| `version_code("4.70")` | `0470` |
| `module_base(name, ver)` | `r_dtc_rx_v4.70` |
| `module_zip_name(name, ver)` | `r_dtc_rx_v4.70.zip` |
| `demo_zip_name(old_zip, serial, ver)` | `r01an1819xx0470-rx-dtc-dmac2.zip` |
| `sbom_names(name, ver)` | `r_dtc_rx_v4.70_sbom.json`, `r_dtc_rx_v4.70_sbom.spdx` |
| `mp_folder_name(date, serial, name, ver)` | `20270129_1819_DTC_v4_70` |
| `find_apn_pdfs(folder, serial, lang, ver=None)` | The matching `r01an1819ej0470-*.pdf` or `r01an1819jj0470-*.pdf` files |
| `detect_module_version(fitmodules_dir, name)` | The module version found in a FITModules folder |

The `check_*` functions validate the parts of a name (module name, serial, version, release date).

### svn.py

`SvnClient` runs the `svn` command line client.

- Every call uses `--non-interactive`, a timeout, and no stdin, so the tool never hangs at a password prompt.
- A URL with a revision is always pinned as `url@rev` (a peg revision).
- Any svn failure raises `SvnError`, which includes the svn output.

| Group | Methods |
|---|---|
| Read | `resolve_revision`, `last_changed_revision`, `export`, `exists` |
| Write | `copy`, `checkout`, `switch`, `url_of`, `status`, `sync`, `commit` |

The module also has these helper functions:

- `mirror_tree(src, wc)` makes a working copy's files equal to a folder. It never touches the `.svn` folder.
- `committed_revision(output)` reads the new revision number from `svn commit` output.

`sync()` runs `svn add` and `svn delete` for new and removed files. It reads status with `--no-ignore`, so build files that the svn ignore rules would normally skip are still added.

### workspace.py

- `temp_workspace(prefix, debug)` is a context manager for a temp folder that is always removed. With `--debug`, it opens the folder in Explorer first and waits for Enter.
- `remove_dir(path)` also removes read-only files, such as the ones in `.svn` on Windows.

### report.py

`RunReport` collects what the run did:

- the options and the selected steps;
- the start and end time and status of each step;
- the resolved revisions;
- the results of each step and any warnings.

`write()` saves it as `<output_dir>/run_report.json`. The runner writes it even when a step fails.

### sbom_validate.py

`validate_sbom()` checks both SBOM files on the SPDX online validator. `conformance_check_sbom()` runs the NTIA conformance check. Both use Playwright, save screenshots, and raise `SbomValidationError` on failure. `zip_package` imports this module only when it validates, so the other steps and the tests run without Playwright.

## Steps

Each step file starts with a docstring that lists its inputs, outputs and numbered sub-steps. Read that first; it matches the code below it.

| File | Ported from | Main functions |
|---|---|---|
| [fetch.py](fit_release/steps/fetch.py) | new | `_resolve_revisions`, `_export_all`, `_check_source_mp`, `_check_fitmodules`, `_find_apn_pdfs`, `_readme_sources`, `load_result` |
| [apn_compare.py](fit_release/steps/apn_compare.py) | APN_Comparison.py | `_export_base`, `compare_on_draftable` |
| [fitmodules_apn.py](fit_release/steps/fitmodules_apn.py) | FITModules_APN_Update.py | `_copy_fitmodules`, `_replace_pdfs`, `zip_folder_contents` |
| [zip_package.py](fit_release/steps/zip_package.py) | Zip_Package_Update.py | `_extract`, `_replace_demos`, `_replace_module_files`, `_replace_apn_pdfs`, `update_sbom_json`, `update_sbom_spdx`, `validate_sbom_files`, `zip_package_folder` |
| [mp_update.py](fit_release/steps/mp_update.py) | FITModules_MP_Update.py | `_replace_dir`, `_replace_demo_zip`, `update_readme_text`, `_copy_to_output` |
| [svn_commit.py](fit_release/steps/svn_commit.py) | new | `_messages`, `_confirm`, `run` |

Every step has its own error class (`FetchError`, `ZipPackageError`, `SvnCommitError`, …). `fit_release.py` catches any of them, prints `[ERROR] <message>`, and exits with code 1.

### Safety rules in the steps

- **SVN reads happen only in `fetch`.** It does them at fixed revisions, so every later step sees the same moment in SVN.
- **SVN writes happen only in `svn_commit`.** It writes only with `--commit`, and only after you type `yes` (or pass `--yes`).
  - It never overwrites an existing target folder.
  - When committing into the source folder itself, it stops if that folder changed in SVN after `fetch`.
- **Text edits must match exactly once.** Each field edited in the SBOM files and in `Readme.txt` must be found exactly once; otherwise the step stops instead of guessing.

## Tests

Tests live in `tests/`, one `test_<module>.py` per module. Run them with `python -m unittest discover tests`.

- **No network, no real SVN server.** `test_fetch.FakeSvn` replaces SVN with local folders. The browser functions (`compare_on_draftable`, `validate_sbom_files`) are replaced with `mock.patch`.
- **Real svn on a local repository.** `test_svn.py` and `test_svn_commit.py` also run the real svn client against a throw-away `file://` repository created with `svnadmin`. They are skipped when `svnadmin` is not installed.

## Adding a step

1. Create `fit_release/steps/<name>.py` with `run(ctx)`. Write files only under `ctx.step_dir("<name>")` or `ctx.config.output_dir`.
2. Register it in `STEPS` in [steps/__init__.py](fit_release/steps/__init__.py).
3. In [runner.py](fit_release/runner.py), add it to `STEP_ORDER` and `PREREQUISITES`. If it runs only on request, also add it to `OPTIONAL_STEPS` (step → flag and `Options` attribute), add the field to `Options`, and add the flag in [fit_release.py](fit_release.py).
4. If a later step needs its output, add a small helper like `output_dir(ctx)`.
5. Add `tests/test_<name>.py`.
