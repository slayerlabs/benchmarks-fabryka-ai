#!/usr/bin/env python3
"""Count truncated model responses (finish_reason=length) in Harbor/OpenCode trials.

Harbor's OpenCode agent writes one JSON event per line to
``<trial>/agent/opencode.txt``. Every model step ends with a ``step_finish`` event
whose ``part.reason`` is the finish reason reported by the provider ("stop",
"tool-calls", "length", ...). This script reads a finished Harbor job directory and
counts steps/trials finished with ``length`` (output cut by the per-turn output
limit). It falls back to ``finish_reason`` in ``<trial>/agent/trajectory.json``
only for a trial that has no ``step_finish`` events, so the same step is never
counted twice.

Usage:
    python count_truncated.py <harbor-job-dir> [<harbor-job-dir> ...] [--json OUT]

The job directories are not committed (trajectories are large); run this on the VM
or on an archived job directory. The output is a JSON summary on stdout.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TRUNCATED_REASON = "length"


def scan_trial(trial_dir: Path) -> dict:
    reasons: dict[str, int] = {}
    truncated_steps = 0
    step_finish_events = 0

    opencode = trial_dir / "agent" / "opencode.txt"
    if opencode.exists():
        for line in opencode.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") != "step_finish":
                continue
            reason = (event.get("part") or {}).get("reason") or "unknown"
            reasons[reason] = reasons.get(reason, 0) + 1
            step_finish_events += 1
            if reason == TRUNCATED_REASON:
                truncated_steps += 1

    trajectory_finish_reasons = 0
    if step_finish_events == 0:
        trajectory = trial_dir / "agent" / "trajectory.json"
        if trajectory.exists():
            try:
                data = json.loads(trajectory.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                data = {}
            for step in data.get("steps", []) if isinstance(data, dict) else []:
                if isinstance(step, dict) and step.get("finish_reason") is not None:
                    reason = step["finish_reason"]
                    reasons[reason] = reasons.get(reason, 0) + 1
                    trajectory_finish_reasons += 1
                    if reason == TRUNCATED_REASON:
                        truncated_steps += 1

    return {
        "trial": trial_dir.name,
        "has_events": step_finish_events + trajectory_finish_reasons > 0,
        "reasons": reasons,
        "truncated_steps": truncated_steps,
    }


def scan_job(job_dir: Path) -> list[dict]:
    return [scan_trial(path) for path in sorted(job_dir.iterdir()) if path.is_dir()]


def summarize(job_dirs: list[Path]) -> dict:
    all_reasons: dict[str, int] = {}
    trials = 0
    with_events = 0
    missing = 0
    truncated_steps = 0
    truncated_trials = 0
    per_job = {}
    for job_dir in job_dirs:
        rows = scan_job(job_dir)
        per_job[str(job_dir)] = {
            "trials": len(rows),
            "truncated_trials": sum(1 for row in rows if row["truncated_steps"]),
        }
        for row in rows:
            trials += 1
            if row["has_events"]:
                with_events += 1
            else:
                missing += 1
            for reason, count in row["reasons"].items():
                all_reasons[reason] = all_reasons.get(reason, 0) + count
            truncated_steps += row["truncated_steps"]
            if row["truncated_steps"]:
                truncated_trials += 1
    return {
        "jobs": [str(path) for path in job_dirs],
        "trials": trials,
        "trials_with_events": with_events,
        "trials_missing_events": missing,
        "step_finish_reasons": all_reasons,
        "total_steps": sum(all_reasons.values()),
        "truncated_steps": truncated_steps,
        "truncated_trials": truncated_trials,
        "method": 'step_finish part.reason == "length" in agent/opencode.txt; finish_reason in agent/trajectory.json only when a trial has no step_finish events (no double count)',
        "per_job": per_job,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+", type=Path, help="Harbor job directories")
    parser.add_argument("--json", type=Path, default=None, help="Write the summary to this path")
    args = parser.parse_args()
    missing = [str(path) for path in args.jobs if not path.is_dir()]
    if missing:
        raise SystemExit(f"not a directory: {', '.join(missing)}")
    summary = summarize(args.jobs)
    text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
