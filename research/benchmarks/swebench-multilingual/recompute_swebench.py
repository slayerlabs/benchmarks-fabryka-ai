#!/usr/bin/env python3
"""Recompute SWE-bench Multilingual % resolved and standard error.

Primary input: per-task JSONL(.gz) with fields like `instance_id`/`task_id`
and `reward`/`score`/`resolved` (0/1). This matches the committed artifact
shape used by claw-eval benchmark directories. Rows with `unscored: true`
are infrastructure failures after retries and are never counted as wrong
answers (methodology section 8).

Fallback input: Harbor job directory containing `result.json` (and optionally
per-trial `*/result.json` files), reusing the same aggregation logic as the
preparation summarize script.

Metric: % resolved (pass@1), single attempt per task.
  p      = resolved / n
  stderr = 100 * sqrt(p * (1 - p) / n)   for 0/1 rewards
  stderr = 100 * sd / sqrt(n)             for non-0/1 rewards, n > 1
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from pathlib import Path


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _open_text(path: Path):
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def _coerce_reward(value) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"1", "true", "resolved", "pass", "passed"}:
            return 1.0
        if v in {"0", "false", "unresolved", "fail", "failed"}:
            return 0.0
    raise ValueError(f"unsupported reward value: {value!r}")


def _values_from_jsonl(path: Path) -> tuple[list[float], list[str]]:
    values: list[float] = []
    ids: list[str] = []
    with _open_text(path) as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                raise SystemExit(f"invalid JSON at {path}:{line_no}: {e}") from e
            if not isinstance(row, dict):
                raise SystemExit(f"expected object at {path}:{line_no}")
            task_id = row.get("instance_id") or row.get("task_id") or row.get("task") or row.get("id")
            if row.get("unscored"):
                # infrastructure failure after retries: never scored as a wrong answer (methodology section 8)
                continue
            reward = row.get("reward")
            if reward is None:
                reward = row.get("score")
            if reward is None:
                reward = row.get("resolved")
            if reward is None:
                rewards = row.get("rewards")
                if isinstance(rewards, dict):
                    reward = rewards.get("reward", next(iter(rewards.values()), None))
            if reward is None:
                raise SystemExit(f"missing reward/score/resolved at {path}:{line_no}")
            try:
                values.append(_coerce_reward(reward))
            except ValueError as e:
                raise SystemExit(f"{e} at {path}:{line_no}") from e
            ids.append(str(task_id) if task_id is not None else f"row-{line_no}")
    return values, ids


def _values_from_harbor_stats(job: dict):
    stats = job.get("stats") or {}
    evals = stats.get("evals") or {}
    candidates = []
    for eval_key, eval_stats in evals.items():
        reward_stats = (eval_stats or {}).get("reward_stats") or {}
        for reward_name, by_value in reward_stats.items():
            if not isinstance(by_value, dict):
                continue
            values: list[float] = []
            for raw_value, trials in by_value.items():
                try:
                    value = float(raw_value)
                except (TypeError, ValueError):
                    continue
                values.extend([value] * len(trials or []))
            if values:
                candidates.append((eval_key, reward_name, values))
    if not candidates:
        return None
    for candidate in candidates:
        if candidate[1] == "reward":
            return candidate
    return candidates[0]


def _values_from_trial_results(job_dir: Path):
    values: list[float] = []
    for path in sorted(job_dir.glob("*/result.json")):
        try:
            trial = _load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        rewards = (trial.get("verifier_result") or {}).get("rewards") or {}
        if not rewards:
            continue
        value = rewards.get("reward")
        if value is None:
            value = next(iter(rewards.values()))
        if isinstance(value, (int, float)):
            values.append(float(value))
    return values


def _stderr(values: list[float]) -> tuple[float, str]:
    n = len(values)
    if n == 0:
        return 0.0, "n=0"
    mean = sum(values) / n
    if set(values) <= {0.0, 1.0}:
        return math.sqrt(mean * (1.0 - mean) / n), "binomial: 100*sqrt(p*(1-p)/n)"
    if n > 1:
        variance = sum((value - mean) ** 2 for value in values) / (n - 1)
        return math.sqrt(variance / n), "per-task: 100*sd/sqrt(n)"
    return 0.0, "n=1: 0"


def _wilson_upper(values: list[float], z: float = 1.959963984540054) -> float:
    """Upper bound of the 95% Wilson score interval for the resolved rate."""
    n = len(values)
    if n == 0:
        return 0.0
    p = sum(values) / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / denom
    return min(1.0, center + half)


def summarize(input_path: Path) -> dict:
    if input_path.is_dir():
        result_path = input_path / "result.json"
        job = _load_json(result_path)
        found = _values_from_harbor_stats(job)
        stats = job.get("stats") or {}
        usage = {
            key: stats[key]
            for key in ("n_input_tokens", "n_output_tokens", "n_cache_tokens", "cost_usd")
            if stats.get(key) is not None
        }
        if found is None:
            values = _values_from_trial_results(input_path)
            eval_key, reward_name = "trials", "reward"
        else:
            eval_key, reward_name, values = found
        source = "Harbor job result.json"
        task_ids = None
    else:
        values, task_ids = _values_from_jsonl(input_path)
        eval_key, reward_name = "jsonl", "reward"
        usage = {}
        source = str(input_path)

    n = len(values)
    if n == 0:
        raise SystemExit(f"no rewards found in {input_path}")
    mean = sum(values) / n
    stderr, stderr_method = _stderr(values)
    out = {
        "benchmark": "SWE-bench Multilingual",
        "metric": "% resolved (pass@1)",
        "score": round(100.0 * mean, 4),
        "stderr": round(100.0 * stderr, 4),
        "n": n,
        "resolved": int(round(sum(values))),
        "wilson95_upper_pct": round(100.0 * _wilson_upper(values), 4),
        "reward_name": reward_name,
        "eval_key": eval_key,
        "input": str(input_path),
        "source": source,
        "stderr_method": stderr_method,
    }
    if usage:
        out["usage"] = usage
    if task_ids is not None:
        out["task_ids"] = task_ids
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Per-task JSONL(.gz) or Harbor job directory")
    parser.add_argument("--out", type=Path, default=None, help="Write summary JSON to this path")
    args = parser.parse_args()

    summary = summarize(args.input)
    text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
