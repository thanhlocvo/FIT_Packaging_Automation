"""
run_report.json: what one run did.

Written to <output_dir>/run_report.json at the end of every run, also when a
step fails, so the result of the last run can always be checked. Steps add
their own sections, e.g. report.add("revisions", "apn", 36000).
"""

import json
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

REPORT_NAME = "run_report.json"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RunReport:
    def __init__(self, config, options: dict, selected_steps: list[str]):
        self.data = {
            "tool": "fit_release",
            "status": "running",
            "started": _now(),
            "finished": None,
            "config": str(Path(config.path).resolve()),
            "module": asdict(config.module),
            "options": options,
            "selected_steps": list(selected_steps),
            "workspace": None,
            "steps": [],
            "warnings": [],
            "error": None,
        }
        self._step_start: dict[str, float] = {}

    # ---- steps --------------------------------------------------------- #
    def step_started(self, name: str) -> None:
        self._step_start[name] = time.monotonic()
        self.data["steps"].append({"name": name, "status": "running", "seconds": None})

    def _close_step(self, name: str, status: str) -> None:
        entry = next(s for s in reversed(self.data["steps"]) if s["name"] == name)
        entry["status"] = status
        entry["seconds"] = round(time.monotonic() - self._step_start.pop(name), 1)

    def step_done(self, name: str) -> None:
        self._close_step(name, "ok")

    def step_failed(self, name: str) -> None:
        self._close_step(name, "failed")

    # ---- content -------------------------------------------------------- #
    def add(self, section: str, key: str, value) -> None:
        """Add one value to a section, e.g. add("revisions", "apn", 36000)."""
        self.data.setdefault(section, {})[key] = value

    def warn(self, message: str) -> None:
        print(f"[WARNING] {message}", file=sys.stderr)
        self.data["warnings"].append(message)

    def set_workspace(self, path: Path, kept: bool) -> None:
        self.data["workspace"] = {"path": str(path), "kept": kept}

    # ---- end ------------------------------------------------------------ #
    def finish(self, error: BaseException | None = None) -> None:
        if error is None:
            self.data["status"] = "ok"
        elif isinstance(error, KeyboardInterrupt):
            self.data["status"] = "interrupted"
            self.data["error"] = "interrupted by the user (Ctrl+C)"
        else:
            self.data["status"] = "failed"
            self.data["error"] = f"{type(error).__name__}: {error}"
        for step in self.data["steps"]:
            if step["status"] == "running":  # interrupted inside a step
                self._close_step(step["name"], "failed")
        self.data["finished"] = _now()

    def write(self, output_dir: Path) -> Path:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / REPORT_NAME
        with path.open("w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        return path
