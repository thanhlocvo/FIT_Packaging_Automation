# fit_release

`fit_release.py` builds a FITModules_MP release package from SVN and, if you ask it to, commits the result back to SVN. One release JSON file describes one module release.

It replaces the old scripts `FITModules_APN_Update.py`, `Zip_Package_Update.py`, `FITModules_MP_Update.py` and `APN_Comparison.py`, and their per-script config files. The design is in [Refactor_Proposal.md](Refactor_Proposal.md).

## Requirements

- Python 3.12 or newer.
- The svn command line client in `PATH`. With TortoiseSVN, select "command line client tools" during setup. Log in once with TortoiseSVN or `svn info <url>`. The tool never asks for a password: it runs svn with `--non-interactive`.
- Playwright with Chromium, used for the SBOM validation and the APN comparison:
  `pip install playwright` and then `playwright install chromium`.

## Usage

```
python fit_release.py Config/DTC_v4_70.json                      # build into output_dir, no SVN commit
python fit_release.py Config/DTC_v4_70.json --commit             # build, show the SVN changes, type "yes", commit
python fit_release.py Config/DTC_v4_70.json --compare            # also compare the APN PDFs on Draftable
python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc   # keep the work files
python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc --from zip_package   # re-run from a step
python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc --only svn_commit    # only show the SVN changes
```

Without `--commit`, the run ends after `mp_update`. It doesn't check out from SVN at all.

`python fit_release.py -h` lists every option.

## Steps

| Step | What it does |
|---|---|
| `fetch` | Turns every `"latest"` into a revision number, once per run. Exports the SVN inputs at those revisions. Checks them: the module version must equal `module.version`, and there must be exactly one APN PDF per language and exactly one demo zip. |
| `apn_compare` | Only with `--compare`. Compares the `apn_compare_base` PDFs with the new ones on Draftable. Writes the links to `apn_comparison_results.json`. |
| `fitmodules_apn` | Puts the new APN PDFs into the module and rebuilds `r_<name>_rx_v<ver>.zip`. |
| `zip_package` | Rebuilds the demo zip: module files, APN PDFs, FITDemos (when linked), and SBOM checksum and date. Validates the SBOM online. |
| `mp_update` | Builds the FITModules_MP folder: FITModules, Doxygen (when linked), demo zip and `Readme.txt`. Copies it to `output_dir`. |
| `svn_commit` | Only with `--commit`. Checks out `source_mp`, puts the build into that working copy, and shows the `svn copy` and `svn status` of the commit. Writes to SVN after you type `yes`. `--only svn_commit` without `--commit` shows the changes and stops (dry run). |

## Output

All output goes to `output_dir` from the JSON:

- `<YYYYMMDD>_<serial>_<NAME>_v<maj>_<min>/`: the new FITModules_MP folder. An older output with the same name is replaced.
- `run_report.json`: what the run did. It records the resolved revisions, the step results, the checksum, the Readme changes, the Draftable links and the commit revision.
- `SBOM_validate_capture/`: screenshots of the SBOM validation.
- `apn_comparison_results.json`: the Draftable links (only with `--compare`).

## Release JSON

The full format is in Refactor_Proposal.md §3.2, and [Config/DTC_v4_70.json](Config/DTC_v4_70.json) is an example. In short:

| Key | Value |
|---|---|
| `module` | `name`, `serial`, `version`, `release_date` of the **new** release |
| `source_mp` | The FITModules_MP folder in SVN to start from: `svn_link` and `svn_revision` (a number or `"latest"`). |
| `apn` | The SVN folder with the new English and Japanese APN PDFs. |
| `apn_compare_base` | The SVN folder with the APN PDFs to compare against (used only with `--compare`). |
| `fitmodules`, `demos`, `doxygen` | An SVN link, or `"no_update"` to keep what `source_mp` has. |
| `peer_review_link` | Written to `Readme.txt`. |
| `target_mp_parent` | The SVN folder that receives the new FITModules_MP folder. |
| `output_dir` | Local output folder. A relative path is relative to the folder you run the command from. |

Keys starting with `_` (e.g. `_comment`) are ignored.

## Tests

```
python -m unittest discover tests
```

The tests use fake SVN and browser objects, plus a throw-away local SVN repository when `svnadmin` is installed. Nothing is uploaded and no real SVN server is touched.
