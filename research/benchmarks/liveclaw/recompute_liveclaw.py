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


def stored_trials(base):
    """Per-task list of the 3 stored trial scores, with judge rewards applied per substitutions.json."""
    res = Path(base) / "results"
    nag = json.loads((res / "rewards_after_substitution.json").read_text(encoding="utf-8"))
    judge_raw = json.loads((res / "judge_rewards.json").read_text(encoding="utf-8"))
    subs = json.loads((res / "substitutions.json").read_text(encoding="utf-8"))["substitutions"]
    subs = {s["task"]: s for s in subs}

    judge = {}
    for item in judge_raw:
        if item.get("reward") is None:
            continue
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
    per = stored_trials(base)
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
