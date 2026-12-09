#!/usr/bin/env python3
"""
fit_release.py: build a FITModules_MP release package from SVN with one command.

Steps (in order):
  fetch          export all inputs from SVN at fixed revisions, check the module version
  apn_compare    compare base and new APN PDFs on Draftable   (only with --compare)
  fitmodules_apn put the new APN PDFs into the FIT module, rebuild its zip
  zip_package    rebuild the demo zip (FITModules, FITDemos, APN, SBOM + validation)
  mp_update      build the new FITModules_MP folder and Readme.txt
  svn_commit     commit to SVN                                 (only with --commit)
"""

import argparse
import sys
from pathlib import Path

from fit_release.config import ConfigError, load_config
from fit_release.runner import STEP_ORDER, Options, RunError, run

EXAMPLES = """\
Examples:
  python fit_release.py Config/DTC_v4_70.json
      full build into output_dir, ends after mp_update, no SVN checkout or commit
      (temp workspace, removed at the end)

  python fit_release.py Config/DTC_v4_70.json --only fetch --debug
      only export from SVN, then open the workspace in Explorer before it is removed

  python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc
  python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc --from zip_package
      keep the workspace, then re-run from zip_package using the earlier results

  python fit_release.py Config/DTC_v4_70.json --compare --compare-headless
      also compare the APN PDFs on Draftable, without a browser window

  python fit_release.py Config/DTC_v4_70.json --commit
      build, show what changes in SVN, ask for "yes", then commit

  python fit_release.py Config/DTC_v4_70.json --workspace ws/dtc --only svn_commit
      after a build in ws/dtc: only show what would change in SVN (dry run)

The config format is described in Refactor_Proposal.md section 3.2.
"""


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a FITModules_MP release package from SVN, driven by one release "
                    ".json file per module release.\n\nSteps: " + ", ".join(STEP_ORDER),
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("config", type=Path,
                        help="release .json file, e.g. Config/DTC_v4_70.json")

    steps = parser.add_argument_group("choosing steps")
    steps.add_argument("--only", metavar="STEP", choices=STEP_ORDER,
                       help="run only this step. Its earlier steps must have finished in "
                            "the same --workspace (except for fetch).")
    steps.add_argument("--from", dest="from_step", metavar="STEP", choices=STEP_ORDER,
                       help="run this step and all later ones. Earlier steps must have "
                            "finished in the same --workspace.")
    steps.add_argument("--workspace", type=Path, metavar="DIR",
                       help="keep the work files in DIR (created if missing) so a later run "
                            "can continue with --from/--only. Default: a temp folder that is "
                            "removed at the end.")
    steps.add_argument("--debug", action="store_true",
                       help="with the default temp workspace: open it in Explorer and wait "
                            "for Enter before it is removed (also after an error)")

    browser = parser.add_argument_group("browser checks")
    browser.add_argument("--sbom-show-browser", action="store_true",
                         help="show the browser window during SBOM validation (default: hidden)")
    browser.add_argument("--compare", action="store_true",
                         help="also run apn_compare (APN PDF comparison on Draftable)")
    browser.add_argument("--compare-headless", action="store_true",
                         help="run apn_compare without a browser window (default: shown)")

    commit = parser.add_argument_group("SVN commit")
    commit.add_argument("--commit", action="store_true",
                        help="also run svn_commit: show the SVN changes, ask for 'yes', commit "
                             "(default: the run ends after mp_update). With --only svn_commit "
                             "and no --commit: show the changes only (dry run).")
    commit.add_argument("--yes", action="store_true",
                        help="with --commit: do not ask for confirmation")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    # Keep log lines in order when output goes to a file or pipe
    sys.stdout.reconfigure(line_buffering=True)
    args = parse_args(argv)
    options = Options(
        debug=args.debug,
        sbom_show_browser=args.sbom_show_browser,
        compare=args.compare,
        compare_headless=args.compare_headless,
        commit=args.commit,
        yes=args.yes,
        only=args.only,
        from_step=args.from_step,
        workspace=args.workspace,
    )
    try:
        config = load_config(args.config)
        print(f"[CONFIG] {args.config}: {config.module.name} v{config.module.version} "
              f"({config.module.release_date}), output: {config.output_dir}")
        run(config, options)
    except ConfigError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n[ERROR] interrupted (Ctrl+C)", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - report any step failure cleanly
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        return 1
    print("\n[SUCCESS] all selected steps finished")
    return 0


if __name__ == "__main__":
    sys.exit(main())
