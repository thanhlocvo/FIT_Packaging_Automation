"""
Runs the release steps in order, in one workspace.

Workspace:
  - default: a temp folder, always removed at the end (--debug pauses first)
  - --workspace DIR: a folder that is kept. A state file records which steps
    finished, so a later run can continue with --from / --only.

Each step works in its own sub folder <workspace>/<step name>/. When a step
runs again, that folder is cleared first and every later step is marked as
not done.
"""

import hashlib
import json
import sys
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from fit_release.config import ReleaseConfig
from fit_release.report import RunReport
from fit_release.svn import SvnClient
from fit_release.workspace import remove_dir, temp_workspace

STEP_ORDER = ("fetch", "apn_compare", "fitmodules_apn", "zip_package", "mp_update", "svn_commit")

# Steps whose results a step reads
PREREQUISITES = {
    "fetch": (),
    "apn_compare": ("fetch",),
    "fitmodules_apn": ("fetch",),
    "zip_package": ("fetch", "fitmodules_apn"),
    "mp_update": ("fetch", "fitmodules_apn", "zip_package"),
    "svn_commit": ("fetch", "fitmodules_apn", "zip_package", "mp_update"),
}

# Steps that only run when asked for: step -> (command line flag, Options attribute).
# --only <step> runs one anyway (svn_commit without --commit: dry run, the plan only).
OPTIONAL_STEPS = {
    "apn_compare": ("--compare", "compare"),
    "svn_commit": ("--commit", "commit"),
}

STATE_FILE = ".fit_release_state.json"


class RunError(RuntimeError):
    """The requested run is not possible (wrong options or missing earlier steps)."""


@dataclass
class Options:
    debug: bool = False
    sbom_show_browser: bool = False
    compare: bool = False
    compare_headless: bool = False
    commit: bool = False
    yes: bool = False
    only: str | None = None
    from_step: str | None = None
    workspace: Path | None = None


@dataclass
class Context:
    """Everything a step needs. Steps exchange files through step_dir()."""
    config: ReleaseConfig
    options: Options
    work_dir: Path
    report: RunReport
    svn: SvnClient

    def step_dir(self, name: str) -> Path:
        path = self.work_dir / name
        path.mkdir(parents=True, exist_ok=True)
        return path


# --------------------------------------------------------------------------- #
# Step selection
# --------------------------------------------------------------------------- #
def check_options(options: Options) -> None:
    for value, flag in ((options.only, "--only"), (options.from_step, "--from")):
        if value is not None and value not in STEP_ORDER:
            raise RunError(f"{flag}: unknown step '{value}' (steps: {', '.join(STEP_ORDER)})")
    if options.only and options.from_step:
        raise RunError("use either --only or --from, not both")
    if options.yes and not options.commit:
        raise RunError("--yes only makes sense together with --commit")
    compare_requested = options.compare or options.only == "apn_compare"
    if options.compare_headless and not compare_requested:
        raise RunError("--compare-headless only makes sense together with --compare")


def select_steps(options: Options) -> list[str]:
    """The steps this run executes, in order."""
    check_options(options)
    if options.only:
        return [options.only]
    steps = [s for s in STEP_ORDER
             if s not in OPTIONAL_STEPS or getattr(options, OPTIONAL_STEPS[s][1])]
    if options.from_step:
        if options.from_step not in steps:
            raise RunError(f"--from {options.from_step}: this step only runs with "
                           f"{OPTIONAL_STEPS[options.from_step][0]}")
        steps = steps[steps.index(options.from_step):]
    return steps


# --------------------------------------------------------------------------- #
# Workspace state (only for --workspace)
# --------------------------------------------------------------------------- #
def _config_sha256(config: ReleaseConfig) -> str:
    return hashlib.sha256(Path(config.path).read_bytes()).hexdigest()


class WorkspaceState:
    def __init__(self, work_dir: Path, config: ReleaseConfig, persistent: bool):
        self.path = work_dir / STATE_FILE
        self.persistent = persistent
        self.config_sha256 = _config_sha256(config)
        self.config_path = str(Path(config.path).resolve())
        self.completed: list[str] = []
        if persistent and self.path.is_file():
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            if saved.get("config_sha256") != self.config_sha256:
                raise RunError(
                    f"workspace {work_dir} was made with a different config "
                    f"({saved.get('config_path')}), or the config file changed since. "
                    f"Use a new --workspace folder or run without --from/--only."
                )
            self.completed = [s for s in saved.get("completed", []) if s in STEP_ORDER]

    def save(self) -> None:
        if self.persistent:
            self.path.write_text(json.dumps({
                "config_path": self.config_path,
                "config_sha256": self.config_sha256,
                "completed": self.completed,
            }, indent=2), encoding="utf-8")

    def reset_from(self, name: str) -> None:
        """name runs again: it and every later step are no longer done."""
        later = STEP_ORDER[STEP_ORDER.index(name):]
        self.completed = [s for s in self.completed if s not in later]
        self.save()

    def mark_done(self, name: str) -> None:
        if name not in self.completed:
            self.completed.append(name)
        self.save()


@contextmanager
def _open_workspace(config: ReleaseConfig, options: Options):
    """Yield (work_dir, kept)."""
    if options.workspace is None:
        prefix = f"fit_release_{config.module.name}_v{config.module.version}_"
        with temp_workspace(prefix, debug=options.debug) as work_dir:
            yield work_dir, False
        return
    work_dir = Path(options.workspace).resolve()
    if work_dir.exists() and any(work_dir.iterdir()) and not (work_dir / STATE_FILE).is_file():
        raise RunError(f"--workspace {work_dir} is not empty and is not a fit_release "
                       f"workspace; use an empty or new folder")
    work_dir.mkdir(parents=True, exist_ok=True)
    print(f"[WORKSPACE] Using (kept): {work_dir}")
    yield work_dir, True


# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #
def _check_prerequisites(selected: list[str], completed: list[str], kept: bool) -> None:
    """Every step a selected step reads from must run now or have finished before."""
    missing = sorted(
        {p for s in selected for p in PREREQUISITES[s] if p not in selected and p not in completed},
        key=STEP_ORDER.index,
    )
    if missing:
        hint = ("run them first in this workspace" if kept
                else "add --workspace <folder of an earlier run that finished them>")
        raise RunError(f"{', '.join(selected)} needs the result of {', '.join(missing)}; {hint}")


def _default_steps() -> dict:
    from fit_release.steps import STEPS
    return STEPS


def run(config: ReleaseConfig, options: Options, steps: dict | None = None,
        svn: SvnClient | None = None) -> RunReport:
    """
    Run the selected steps. Always writes <output_dir>/run_report.json.
    Raises the step's error (after writing the report) if a step fails.
    """
    selected = select_steps(options)
    if options.workspace is None:
        # Usage mistake: fail before a workspace or report is created, so the
        # report of the last real run is not overwritten.
        _check_prerequisites(selected, completed=[], kept=False)
    steps = steps if steps is not None else _default_steps()
    options_dict = {k: (str(v) if isinstance(v, Path) else v) for k, v in asdict(options).items()}
    report = RunReport(config, options_dict, selected)
    error = None
    try:
        with _open_workspace(config, options) as (work_dir, kept):
            report.set_workspace(work_dir, kept)
            state = WorkspaceState(work_dir, config, persistent=kept)
            _check_prerequisites(selected, state.completed, kept)

            ctx = Context(config, options, work_dir, report, svn or SvnClient())
            for number, name in enumerate(selected, 1):
                print(f"\n[STEP {number}/{len(selected)}] {name}")
                state.reset_from(name)
                if (work_dir / name).exists():
                    remove_dir(work_dir / name)
                report.step_started(name)
                try:
                    steps[name](ctx)
                except BaseException:
                    report.step_failed(name)
                    raise
                report.step_done(name)
                state.mark_done(name)
    except BaseException as exc:
        error = exc
        raise
    finally:
        report.finish(error)
        path = report.write(config.output_dir)
        print(f"\n[REPORT] {path.resolve()}  (status: {report.data['status']})",
              file=sys.stderr if error else sys.stdout)
    return report
