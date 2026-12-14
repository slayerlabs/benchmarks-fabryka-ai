"""Recompute the LiveClawBench Avg@3 for bielik-11b-v3.1 from the committed artifacts.

Inputs (results/):
  rewards_after_substitution.json  verifier rewards per task (3 stored trials, re-runs already substituted)
  judge_rewards.json               LLM-judge rewards for the 21 judge-scored tasks; for re-run tasks it holds
                                   the 3 full-run trials and the re-run trial (4 entries)
  substitutions.json               which full-run trial each re-run trial replaced (evidence: API 503 in the log)

Usage: python recompute_liveclaw.py <liveclaw dir> [--write]
  --write regenerates results/bielik-11b-v3.1.jsonl.gz from the recomputed per-trial scores.
"""

import gzip
import json
import math
import sys
from pathlib import Path


def _is_number(value):
    if isinstance(value, bool) or value is None or value == "":
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True


def validate_judge_entry(item):
    """Abort on a missing or empty judge result; it must never be counted as 0.

    A legitimate judge score of 0.0 (numeric, with its raw scores present) passes.
    An empty/missing raw dimension, a missing dimension score, a non-empty
    ``missing`` list, or a missing/non-numeric reward raises ValueError naming
    the task, trial and dimension, so the run can be resent instead of scored.
    """
    task = item.get("task", "?")
    trial = str(item.get("trial_dir", "?")).rstrip("/").split("/")[-1]
    where = f"{task} / {trial}"
    if not _is_number(item.get("reward")):
        raise ValueError(
            f"missing or non-numeric judge reward for {where}; "
            "resubmit the judge request instead of counting it as 0"
        )
    detail = item.get("detail")
    if not isinstance(detail, dict) or not detail:
        raise ValueError(f"missing judge detail for {where}")
    if detail.get("missing"):
        raise ValueError(
            f"missing judge result(s) {detail['missing']} for {where}; "
            "resubmit them instead of counting them as 0"
        )
    kind = detail.get("kind")
    if kind == "report_no_report":
        return  # deterministic 0: the trial produced no report, so no judge call was made
    if kind == "report":
        dims = detail.get("dimension_scores")
        raw = detail.get("raw")
        if not isinstance(dims, dict) or not dims or not isinstance(raw, dict) or not raw:
            raise ValueError(f"empty judge dimension scores for {where}")
        if set(raw) != set(dims):
            raise ValueError(
                f"judge dimensions mismatch for {where}: raw={sorted(raw)} scores={sorted(dims)}"
            )
        for dim, value in dims.items():
            if not _is_number(value):
                raise ValueError(f"empty judge score for dimension {dim!r} ({where})")
            payload = raw.get(dim)
            scores = payload.get("scores") if isinstance(payload, dict) else None
            if not isinstance(scores, list) or not scores:
                raise ValueError(
                    f"empty judge result for dimension {dim!r} ({where}); "
                    "resubmit that judge request instead of counting it as 0"
                )
            for entry in scores:
                if not isinstance(entry, dict) or not _is_number(entry.get("score")):
                    raise ValueError(f"empty judge criterion score in dimension {dim!r} ({where})")
        return
    if kind == "email_judge":
        payload = detail.get("judge_payload")
        if not isinstance(payload, dict) or not _is_number(payload.get("score")):
            raise ValueError(f"empty judge result for {where}; resubmit it instead of counting it as 0")
        return
    if kind == "pkb_judge":
        payload = detail.get("judge_payload")
        if not isinstance(payload, dict) or not payload:
            raise ValueError(f"empty judge result for {where}; resubmit it instead of counting it as 0")
        return
    raise ValueError(f"unknown judge detail kind {kind!r} for {where}")


def stored_trials(base):
    """Per-task list of the 3 stored trial scores, with judge rewards applied per substitutions.json."""
    res = Path(base) / "results"
    nag = json.loads((res / "rewards_after_substitution.json").read_text(encoding="utf-8"))
    judge_raw = json.loads((res / "judge_rewards.json").read_text(encoding="utf-8"))
    subs = json.loads((res / "substitutions.json").read_text(encoding="utf-8"))["substitutions"]
    subs = {s["task"]: s for s in subs}

    judge = {}
    for item in judge_raw:
        validate_judge_entry(item)
        name = item["trial_dir"].rstrip("/").split("/")[-1]
        judge.setdefault(item["task"], {})[name] = float(item["reward"])

    per = {}
    for task in sorted(nag):
        rewards = [float(r) for r in nag[task]]
        if task not in judge:
            per[task] = rewards
            continue
        by_trial = judge[task]
        if task not in subs:
            assert len(by_trial) == len(rewards) == 3, task
            per[task] = [by_trial[k] for k in sorted(by_trial)]
            continue
        s = subs[task]
        assert len(by_trial) == 4 and s["rerun_trial"] in by_trial, task
        if s["replaced_trial"] is None:
            # replaced trial not identifiable: only allowed when the choice cannot change the score
            assert len(set(by_trial.values())) == 1, task
            per[task] = [next(iter(by_trial.values()))] * 3
            continue
        kept = [s["rerun_trial"] if t == s["replaced_trial"] else t for t in s["full_run_trials"]]
        per[task] = [by_trial[k] for k in kept]
    return per


def score(per):
    vals = [sum(v) / len(v) * 100 for v in per.values()]
    n = len(vals)
    mean = sum(vals) / n
    se = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n * (n - 1)))
    return n, mean, se


def main():
    base = Path(sys.argv[1])
    try:
        per = stored_trials(base)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    n, mean, se = score(per)
    print(f"n={n} avg3={mean:.4f} stderr={se:.4f}")
    path = base / "results" / "bielik-11b-v3.1.jsonl.gz"
    if "--write" in sys.argv:
        with gzip.GzipFile(path, "wb", mtime=0) as raw:
            for task, rewards in per.items():
                for i, r in enumerate(rewards, 1):
                    raw.write((json.dumps({"task_id": task, "trial": i, "score": r}) + "\n").encode("utf-8"))
    rows = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    by = {}
    for r in rows:
        by.setdefault(r["task_id"], []).append(float(r["score"]))
    n2, mean2, se2 = score(by)
    print(f"jsonl rows={len(rows)} n={n2} avg3={mean2:.4f} stderr={se2:.4f}")


if __name__ == "__main__":
    main()
