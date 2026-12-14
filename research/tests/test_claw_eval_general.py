"""Claw-Eval General (EN): committed results checked without network or harness.

Recomputes pass^3 and cluster-robust mean task SE from the committed per-trial
jsonl.gz, checks result schemas, and verifies benchmark packaging requirements.
Run: python -m pytest research/tests/test_claw_eval_general.py
"""

from __future__ import annotations

import ast
import gzip
import json
import math
import re
import types
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "benchmarks" / "claw-eval-general"
RESULTS = BENCH / "results"


def load_json(name: str) -> dict:
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def rows() -> list[dict]:
    with gzip.open(RESULTS / "bielik-11b-v3.1.jsonl.gz", "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def test_numbers_recompute_from_jsonl():
    data = rows()
    assert len(data) == 249
    by_task: dict[str, list[float]] = {}
    for row in data:
        assert set(row.keys()) == {"task_id", "trial", "score"}
        assert row["trial"] in {0, 1, 2}
        assert 0.0 <= float(row["score"]) <= 1.0
        by_task.setdefault(row["task_id"], []).append(float(row["score"]))
    assert len(by_task) == 83
    assert all(len(v) == 3 for v in by_task.values())

    n = len(by_task)
    pass3 = sum(1 for v in by_task.values() if all(s >= 0.75 for s in v))
    p = pass3 / n
    score = p * 100
    stderr = math.sqrt(p * (1 - p) / n) * 100
    means = [sum(v) / len(v) for v in by_task.values()]
    mean_task = sum(means) / n * 100
    mean_var = sum((m * 100 - mean_task) ** 2 for m in means) / (n - 1)
    mean_se = math.sqrt(mean_var / n)

    result = load_json("bielik-11b-v3.1.json")
    assert result["n"] == 83
    assert result["score"] == score
    assert result["stderr"] == stderr
    assert result["other_metrics"]["pass3_count"] == pass3
    assert result["other_metrics"]["mean_task_score"] == mean_task
    assert result["other_metrics"]["mean_task_score_stderr"] == mean_se
    assert math.isclose(result["score"], 2.4096385542168677, rel_tol=0, abs_tol=1e-12)
    assert math.isclose(result["stderr"], 1.6832180075559027, rel_tol=0, abs_tol=1e-12)


def test_result_schema_and_settings():
    result = load_json("bielik-11b-v3.1.json")
    for key in [
        "benchmark",
        "model",
        "metric",
        "score",
        "stderr",
        "n",
        "date",
        "harness",
        "data",
        "settings",
        "deviations",
    ]:
        assert key in result
    settings = result["settings"]
    for key in [
        "temperature",
        "trials",
        "dtype",
        "serving_stack",
        "hardware",
        "concurrency",
        "chat_template",
        "system_prompt",
        "output_limit",
        "truncated_answers",
        "stderr_method",
    ]:
        assert key in settings
    assert settings["temperature"] == 0.0
    assert settings["trials"] == 3


def test_slayer_is_null_not_not_run():
    result = load_json("slayer-1b.json")
    assert result["score"] is None
    assert result["stderr"] is None
    assert result["n"] == 0
    assert "score_null_reason" in result
    assert "4096" in result["score_null_reason"]
    deviations = result.get("deviations", "").lower()
    assert "null" in deviations
    assert not deviations.lstrip().startswith("not run")


def test_packaging_requirements():
    readme = (BENCH / "README.md").read_text(encoding="utf-8")
    assert "| model | how it runs |" in readme
    assert "bash run.sh bielik-11b-v3.1 --limit 5" in readme
    assert "HARNESS_PATCHES.md" in readme

    run_sh = (BENCH / "run.sh").read_text(encoding="utf-8")
    run_vm = (BENCH / "run_vm.sh").read_text(encoding="utf-8")
    assert "--limit" in run_sh
    assert "<model-id>" in run_sh
    assert "STATUS=DONE" not in run_sh
    assert "STATUS=DONE" not in run_vm

    gitignore = (BENCH / ".gitignore").read_text(encoding="utf-8")
    for entry in ["STATUS", "traces/", "__pycache__/"]:
        assert entry in gitignore

    for old in ["tasks_136.txt", "tasks_mock_61.txt", "tasks_sandbox_75.txt"]:
        assert not (BENCH / old).exists()

    harness = (BENCH / "HARNESS_PATCHES.md").read_text(encoding="utf-8")
    assert "open('/dev/null')" not in harness


def _batchjudge_methods():
    """Extract BatchJudge._next/_parse without importing summarize.py.

    summarize.py exits at import time unless CLAW_SRC points at a claw-eval
    checkout, which CI does not have; the two methods are pure enough to
    exec from the AST.
    """
    src = (BENCH / "summarize.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    cls = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.ClassDef) and n.name == "BatchJudge"
    )
    wanted = {}
    for node in cls.body:
        if isinstance(node, ast.FunctionDef) and node.name in {"_next", "_parse"}:
            seg = ast.get_source_segment(src, node)
            assert seg is not None
            lines = seg.splitlines()
            indent = len(lines[0]) - len(lines[0].lstrip())
            wanted[node.name] = "\n".join(
                line[indent:] if len(line) >= indent else line for line in lines
            )
    ns: dict = {"re": re, "json": json}
    exec(wanted["_next"], ns)
    exec(wanted["_parse"], ns)
    return ns["_next"], ns["_parse"]


def test_batchjudge_missing_result_is_error_not_zero():
    import pytest

    _, parse = _batchjudge_methods()
    # A present, numeric score still parses - including a legitimate 0.0.
    assert parse('{"score": 0.0, "reasoning": "bad"}') == (0.0, "bad")
    assert parse('{"score": 0.75, "reasoning": "ok"}') == (0.75, "ok")
    # Missing / empty / non-numeric score is an error, never a silent 0.
    for bad in ("{}", '{"reasoning": "no score here"}', "not json at all",
                '{"score": null}', '{"score": "high"}'):
        with pytest.raises(ValueError):
            parse(bad)


def test_batchjudge_exhausted_queue_is_error_not_zero():
    import pytest

    nxt, _ = _batchjudge_methods()
    fake = types.SimpleNamespace(queue=['{"score": 0.5}'], pos=0)
    assert nxt(fake) == '{"score": 0.5}'
    with pytest.raises(RuntimeError):
        nxt(fake)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
