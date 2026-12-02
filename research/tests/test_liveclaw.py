"""LiveClawBench: recomputation and artifact checks without network or model weights.

Verifies the committed per-task artifact recomputes to the published Avg@3/stderr,
the jsonl artifact matches recomputation, result JSON has required fields, and the
judge rewards of the 15 rerun tasks are mapped to stored trials via substitutions.json.
Run: python -m pytest research/tests/test_liveclaw.py
"""
import gzip
import importlib.util
import json
import math
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "benchmarks" / "liveclaw"
RESULTS = BENCH / "results"


def load_json(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def recompute_from_artifacts():
    spec = importlib.util.spec_from_file_location("recompute_liveclaw", BENCH / "recompute_liveclaw.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    per = mod.stored_trials(BENCH)
    n, mean, se = mod.score(per)
    return n, mean, se, per


def test_recompute_matches_published_result():
    n, mean, se, _ = recompute_from_artifacts()
    result = load_json("bielik-11b-v3.1.json")
    assert n == 134
    assert result["n"] == 134
    assert abs(mean - 4.7845) < 0.0001
    assert abs(se - 1.06) < 0.0001
    assert abs(result["score"] - mean) < 0.0001
    assert abs(result["stderr"] - se) < 0.0001
    assert result["status"] == "final"


def test_jsonl_matches_recompute_and_shape():
    n, mean, se, per = recompute_from_artifacts()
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


def test_judge_rewards_mapped_through_substitutions():
    nag = load_json("nagrody_po_podmianie.json")
    judge_raw = load_json("judge_rewards.json")
    subs = load_json("substitutions.json")
    rerun = [line.strip() for line in (BENCH / "zadania_powtorka.txt").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    by_task = {s["task"]: s for s in subs["substitutions"]}
    assert sorted(by_task) == sorted(rerun)
    for s in subs["substitutions"]:
        assert len(s["full_run_trials"]) == 3
        if s["replaced_trial"] is not None:
            assert s["full_run_trials_with_503"] == [s["replaced_trial"]]
    counts = {}
    for item in judge_raw:
        if item.get("reward") is not None:
            counts[item["task"]] = counts.get(item["task"], 0) + 1
    assert len(counts) == 21
    four = [task for task, count in counts.items() if count == 4]
    assert len(four) == 15
    assert all(task in by_task and len(nag[task]) == 3 for task in four)
    assert all(task not in by_task for task, count in counts.items() if count == 3)
    _, _, _, per = recompute_from_artifacts()
    # judge rewards are now applied to the 15 rerun tasks (the old count rule dropped them)
    assert per["ai-copyright-international-jurisprudence"] != nag["ai-copyright-international-jurisprudence"]
    assert len(subs["unrepeated_503_trials"]) == 9
    result = load_json("bielik-11b-v3.1.json")
    assert result["other_metrics"]["score_before_judge"] == 3.51
    assert result["other_metrics"]["score_before_rerun_judge_mapping"] == 4.0247
    assert any("substitutions.json" in d for d in result["deviations"])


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
