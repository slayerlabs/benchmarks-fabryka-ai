"""LiveClawBench: recomputation and artifact checks without network or model weights.

Verifies the committed per-task artifact recomputes to the published Avg@3/stderr,
the jsonl artifact matches recomputation, result JSON has required fields, and the
known judge-trial mapping caveat is explicit (15/21 judge tasks have 4 judge entries
for 3 stored trials; recompute preserves published numbers by design until owner
decision).
Run: python -m pytest research/tests/test_liveclaw.py
"""
import gzip
import json
import math
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "benchmarks" / "liveclaw"
RESULTS = BENCH / "results"


def load_json(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def recompute_from_artifacts():
    nag = load_json("nagrody_po_podmianie.json")
    judge_raw = load_json("judge_rewards.json")
    by = {}
    for item in judge_raw:
        reward = item.get("reward")
        if reward is None:
            continue
        by.setdefault(item["task"], []).append((item.get("trial_dir", ""), float(reward)))
    judge = {task: [reward for _, reward in sorted(items)] for task, items in by.items()}
    per = {}
    for task in sorted(nag):
        rewards = list(nag[task])
        if task in judge and len(judge[task]) == len(rewards):
            rewards = list(judge[task])
        per[task] = rewards
    vals = [sum(v) / len(v) * 100 for v in per.values()]
    n = len(vals)
    mean = sum(vals) / n
    se = math.sqrt(sum((x - mean) ** 2 for x in vals) / (n * (n - 1)))
    return n, mean, se, per, judge


def test_recompute_matches_published_result():
    n, mean, se, _, _ = recompute_from_artifacts()
    result = load_json("bielik-11b-v3.1.json")
    assert n == 134
    assert result["n"] == 134
    assert abs(mean - 4.0247) < 0.001
    assert abs(se - 1.039) < 0.001
    assert abs(result["score"] - 4.0247) < 0.001
    assert abs(result["stderr"] - 1.039) < 0.001
    assert result["status"] == "final"


def test_jsonl_matches_recompute_and_shape():
    n, mean, se, per, _ = recompute_from_artifacts()
    rows = []
    with gzip.open(RESULTS / "bielik-11b-v3.1.jsonl.gz", "rt", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    assert len(rows) == 402
    by_task = {}
    for row in rows:
        assert set(row.keys()) == {"task_id", "trial", "score"}
        assert row["trial"] in (1, 2, 3)
        assert 0.0 <= float(row["score"]) <= 1.0
        by_task.setdefault(row["task_id"], []).append(float(row["score"]))
    assert len(by_task) == n
    for task, rewards in per.items():
        assert len(by_task[task]) == 3
        for a, b in zip(sorted(by_task[task]), sorted(rewards)):
            assert abs(a - b) < 1e-9
    vals = [sum(v) / len(v) * 100 for v in by_task.values()]
    n2 = len(vals)
    mean2 = sum(vals) / n2
    se2 = math.sqrt(sum((x - mean2) ** 2 for x in vals) / (n2 * (n2 - 1)))
    assert abs(mean2 - mean) < 1e-9
    assert abs(se2 - se) < 1e-9


def test_judge_mapping_caveat_is_explicit():
    nag = load_json("nagrody_po_podmianie.json")
    judge_raw = load_json("judge_rewards.json")
    counts = {}
    for item in judge_raw:
        if item.get("reward") is None:
            continue
        counts[item["task"]] = counts.get(item["task"], 0) + 1
    assert len(counts) == 21
    four = [task for task, count in counts.items() if count == 4]
    three = [task for task, count in counts.items() if count == 3]
    assert len(four) == 15
    assert len(three) == 6
    for task in four:
        assert len(nag[task]) == 3
    result = load_json("bielik-11b-v3.1.json")
    assert result["score"] == 4.0247
    assert result["other_metrics"]["score_before_judge"] == 3.51
    assert any("21 LLM-judge tasks" in d for d in result["deviations"]) or "judge" in result["judge"].lower()


def test_result_schema_and_null_slayer():
    result = load_json("bielik-11b-v3.1.json")
    for key in ["benchmark", "model", "metric", "score", "stderr", "n", "date", "harness", "data", "settings", "deviations"]:
        assert key in result
    settings = result["settings"]
    for key in ["dtype", "temperature", "top_p", "serving_stack", "hardware", "concurrency", "chat_template", "system_prompt", "reasoning_mode"]:
        assert key in settings
    assert "unknown" in json.dumps(settings[key]).lower() or settings[key] is not None

    slayer = load_json("slayer-1b.json")
    assert slayer["score"] is None
    assert slayer["status"] == "null"
    assert "4096" in slayer["reason"]
    assert "not cut down" in slayer["reason"].lower()
