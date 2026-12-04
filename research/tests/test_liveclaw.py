"""LiveClawBench: recomputation and artifact checks without network or model weights.

Verifies the committed per-task artifact recomputes to the published Avg@3/stderr,
the jsonl artifact matches recomputation, result JSON has required fields, and the
judge rewards of the 15 rerun tasks are mapped to stored trials via substitutions.json.
Run: python research/tests/test_liveclaw.py (or python -m pytest research/tests/test_liveclaw.py)
"""
import argparse
import gzip
import importlib.util
import json
import math
from pathlib import Path

import pytest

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
    assert abs(mean - 4.8502) < 0.0001
    assert abs(se - 1.0648) < 0.0001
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
    nag = load_json("rewards_after_substitution.json")
    judge_raw = load_json("judge_rewards.json")
    subs = load_json("substitutions.json")
    def task_list(name):
        return [line.strip() for line in (BENCH / name).read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith("#")]

    rerun, rerun2 = task_list("rerun_tasks.txt"), task_list("rerun_tasks_2.txt")
    assert len(rerun2) == 9 and not set(rerun) & set(rerun2)
    by_task = {s["task"]: s for s in subs["substitutions"]}
    assert sorted(by_task) == sorted(rerun + rerun2)
    assert sorted(s["task"] for s in subs["substitutions"] if s.get("rerun_job") == "jobs_powtorka2") == sorted(rerun2)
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
    assert len(four) == 16  # 15 from jobs_powtorka + cross-border-data-privacy-comparison from jobs_powtorka2
    assert all(task in by_task and len(nag[task]) == 3 for task in four)
    assert all(task not in by_task for task, count in counts.items() if count == 3)
    _, _, _, per = recompute_from_artifacts()
    # judge rewards are now applied to the 15 rerun tasks (the old count rule dropped them)
    assert per["ai-copyright-international-jurisprudence"] != nag["ai-copyright-international-jurisprudence"]
    assert "unrepeated_503_trials" not in subs
    assert per["cross-border-data-privacy-comparison"] == [0.2644, 0.1484, 0.1747]
    result = load_json("bielik-11b-v3.1.json")
    assert result["other_metrics"]["score_before_judge"] == 3.51
    assert result["other_metrics"]["score_before_rerun_judge_mapping"] == 4.0247
    assert result["other_metrics"]["score_before_second_rerun"] == 4.7845
    assert any("substitutions.json" in d for d in result["deviations"])


def test_result_schema_and_null_slayer():
    result = load_json("bielik-11b-v3.1.json")
    for key in ["benchmark", "model", "metric", "score", "stderr", "n", "date", "harness", "data", "settings", "deviations"]:
        assert key in result
    settings = result["settings"]
    for key in ["dtype", "temperature", "top_p", "serving_stack", "hardware", "concurrency", "chat_template", "system_prompt", "reasoning_mode"]:
        value = settings[key]
        assert value is not None, key
        if isinstance(value, dict):
            assert value.get("unknown"), key  # an unknown setting must name its reason

    slayer = load_json("slayer-1b.json")
    assert slayer["score"] is None
    assert slayer["status"] == "null"
    assert "4096" in slayer["reason"]
    assert "not cut down" in slayer["reason"].lower()


def test_grader_apply_rejects_unparsable_judge_result(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("grade_liveclaw", BENCH / "grade_liveclaw.py")
    grade = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(grade)
    task_dir = tmp_path / "tasks" / "report-task" / "tests"
    task_dir.mkdir(parents=True)
    rubric = {"dimension_weights": {"insight": 0.5, "readability": 0.5},
              "criteria": {"insight": [{"criterion": "depth", "weight": 1.0}],
                           "readability": [{"criterion": "clarity", "weight": 1.0}]}}
    (task_dir / "rubric.json").write_text(json.dumps(rubric), encoding="utf-8")
    monkeypatch.setattr(grade, "TASKS_DIR", tmp_path / "tasks")
    mapping = {f"c-{dim}": {"task": "report-task", "kind": "report", "dimension": dim, "trial_dir": "jobs/t1"}
               for dim in ("insight", "readability")}
    (tmp_path / "mapping.json").write_text(json.dumps(mapping), encoding="utf-8")

    def apply(readability_text):
        texts = {"c-insight": '{"scores": [{"criterion": "depth", "score": 0.4}]}', "c-readability": readability_text}
        lines = [json.dumps({"custom_id": cid, "content": [{"type": "text", "text": text}]}) for cid, text in texts.items()]
        (tmp_path / "results.jsonl").write_text("\n".join(lines), encoding="utf-8")
        args = argparse.Namespace(mapping=str(tmp_path / "mapping.json"), results=str(tmp_path / "results.jsonl"),
                                  out=str(tmp_path / "judge_rewards.json"))
        return grade.cmd_apply(args)

    assert apply('{"scores": [{"criterion": "clarity", "score": 0.6}]}') == 0
    assert json.loads((tmp_path / "judge_rewards.json").read_text(encoding="utf-8"))[0]["reward"] == 0.5
    for broken in ("{}", "not json", '{"scores": [{"criterion": "other", "score": 1}]}'):
        with pytest.raises(SystemExit, match="c-readability"):
            apply(broken)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
