"""Summarise Claw-Eval General (EN) results from saved traces.

Combines mock-service (30) and sandbox (53) English tasks into a single
METHODOLOGY-format result, using judge_results.jsonl when available.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import subprocess
import sys
from collections import OrderedDict, defaultdict
from datetime import date
from pathlib import Path

# The harness opens task.yaml without an explicit encoding. On Windows the
# default code page (cp1250/cp1252) cannot decode some task files (e.g. T140),
# so re-run the script in Python UTF-8 mode.
if __name__ == "__main__" and not sys.flags.utf8_mode:
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", *sys.argv]))

HERE = Path(__file__).resolve().parent
CLAW_SRC = Path(os.environ.get("CLAW_SRC", ""))
if not CLAW_SRC or not (CLAW_SRC / "src").is_dir():
    sys.exit(
        "Set CLAW_SRC to a local checkout of claw-eval/claw-eval (must contain src/)."
    )
sys.path.insert(0, str(CLAW_SRC / "src"))

from claw_eval.cli import _grade_with_optional_params
from claw_eval.graders.registry import get_grader
from claw_eval.models.scoring import compute_task_score, is_pass
from claw_eval.models.task import TaskDefinition
from claw_eval.trace.reader import load_trace

sys.path.insert(0, str(HERE))
import grade_batches

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5")


def parse_judge_content(entry):
    content = entry.get("content", [])
    text = ""
    for block in content:
        if isinstance(block, dict) and block.get("type") == "text":
            text += block.get("text", "")
    return text


def norm_path(p):
    return os.path.normcase(os.path.abspath(str(p)))


def build_queues(trace_dir, judge_results_path, mapping_paths=()):
    """Judge answers per trace file, in the order the grader asks for them.

    The mapping written by ``grade_batches.extract`` lives next to the request
    file (``<out>.mapping.json``), usually outside the trace directory, so it
    can be passed explicitly; mappings inside the trace directory are found too.
    Keys are normalised trace paths; values keep the mapping's insertion order,
    which is the order of the judge calls during extraction.
    """
    queues = defaultdict(list)
    if not judge_results_path or not Path(judge_results_path).exists():
        return queues, 0
    entries = {}
    with open(judge_results_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            e = json.loads(line)
            entries[e["custom_id"]] = e
    paths = [Path(p) for p in mapping_paths if p]
    paths += [p for p in Path(trace_dir).rglob("*.mapping.json") if p not in paths]
    trace_dir_n = norm_path(trace_dir)
    matched = 0
    for mapping_path in paths:
        mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
        for cid, info in mapping.items():
            tp = norm_path(info.get("trace_path", ""))
            if not tp.startswith(trace_dir_n + os.sep):
                continue
            entry = entries.get(cid)
            if entry is None:
                raise SystemExit(f"judge result missing for {cid} ({mapping_path})")
            queues[tp].append(parse_judge_content(entry))
            matched += 1
    return queues, matched


class BatchJudge:
    def __init__(self, queue):
        self.queue = list(queue)
        self.pos = 0
        self.model_id = JUDGE_MODEL
        self._call_log = []

    def _next(self):
        if self.pos < len(self.queue):
            t = self.queue[self.pos]
            self.pos += 1
            return t
        raise RuntimeError(
            f"judge result queue exhausted after {self.pos} call(s); "
            "a missing judge result is an error, not a zero score"
        )

    @staticmethod
    def _parse(text):
        import re

        raw = text.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            raw = m.group(0)
        try:
            obj = json.loads(raw)
        except Exception:
            obj = None
        if isinstance(obj, dict) and "score" in obj:
            try:
                score = float(obj["score"])
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"judge result has non-numeric score: {obj['score']!r}"
                ) from e
            reasoning = str(obj.get("reasoning", ""))
            return max(0.0, min(1.0, score)), reasoning
        sm = re.search(r'"score"\s*:\s*([0-9.]+)', raw)
        if sm:
            return max(0.0, min(1.0, float(sm.group(1)))), raw[:200]
        raise ValueError(f"judge result has no numeric score: {raw[:120]!r}")

    def reset_call_log(self):
        self._call_log.clear()

    def get_call_log(self):
        return list(self._call_log)

    def evaluate(self, *args, **kwargs):
        from claw_eval.graders.llm_judge import JudgeResult

        score, reasoning = self._parse(self._next())
        r = JudgeResult(score=score, reasoning=reasoning)
        self._call_log.append(
            {"method": "evaluate", "score": score, "reasoning": reasoning}
        )
        return r

    def evaluate_actions(self, *args, **kwargs):
        from claw_eval.graders.llm_judge import JudgeResult

        score, reasoning = self._parse(self._next())
        r = JudgeResult(score=score, reasoning=reasoning)
        self._call_log.append(
            {"method": "evaluate_actions", "score": score, "reasoning": reasoning}
        )
        return r

    def evaluate_visual(self, *args, **kwargs):
        text = self._next()
        score, reasoning = self._parse(text)
        from claw_eval.graders.llm_judge import JudgeResult

        return JudgeResult(score=score, reasoning=reasoning)

    class _Resp:
        def __init__(self, text):
            self.choices = [
                type("C", (), {"message": type("M", (), {"content": text})()})()
            ]

    class _Completions:
        def __init__(self, judge):
            self.judge = judge

        def create(self, *a, **k):
            return BatchJudge._Resp(self.judge._next())

    class _Chat:
        def __init__(self, judge):
            self.completions = BatchJudge._Completions(judge)

    @property
    def client(self):
        c = type("Client", (), {})()
        c.chat = BatchJudge._Chat(self)
        return c


def collect_trace_files(trace_dir):
    trace_dir = Path(trace_dir)
    files = sorted(trace_dir.rglob("*.jsonl"))
    return [f for f in files if not f.name.startswith("judge_")]


def group_by_task(trace_files):
    groups = defaultdict(list)
    for f in trace_files:
        # task id = prefix before first underscore? Use trace start instead.
        try:
            start, *_ = load_trace(f)
            task_id = start.task_id
        except Exception:
            # fallback: filename prefix
            task_id = f.stem.split("_")[0]
        groups[task_id].append(f)
    for tid in groups:
        groups[tid].sort()
    return groups


def find_task_dir(tasks_dir, task_id):
    tasks_dir = Path(tasks_dir)
    direct = tasks_dir / task_id
    if direct.exists():
        return direct
    for d in tasks_dir.iterdir():
        if d.is_dir() and d.name.startswith(task_id):
            return d
    return direct


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock-dir", default=None)
    ap.add_argument("--sandbox-dir", default=None)
    ap.add_argument(
        "--mock-mapping",
        default=None,
        help="<requests>.mapping.json from grade_batches extract for the mock run",
    )
    ap.add_argument(
        "--sandbox-mapping",
        default=None,
        help="<requests>.mapping.json from grade_batches extract for the sandbox run",
    )
    ap.add_argument(
        "--allow-skips",
        action="store_true",
        help="write results even if some tasks/trials could not be graded",
    )
    ap.add_argument("--tasks-dir", default=str(CLAW_SRC / "tasks"))
    ap.add_argument("--out", default=str(HERE / "results" / "bielik-11b-v3.1.json"))
    ap.add_argument(
        "--out-jsonl", default=str(HERE / "results" / "bielik-11b-v3.1.jsonl.gz")
    )
    args = ap.parse_args()

    tasks_dir = Path(args.tasks_dir)
    all_trial_rows = []
    task_scores = OrderedDict()

    problems = []  # (task_id, trace or None, reason) for anything not graded as expected
    judge_stats = {}

    runs = [
        (args.mock_dir, args.mock_mapping),
        (args.sandbox_dir, args.sandbox_mapping),
    ]
    for trace_dir, mapping_path in runs:
        if not trace_dir:
            continue
        trace_dir = Path(trace_dir)
        if not trace_dir.exists():
            raise SystemExit(f"trace dir not found: {trace_dir}")
        judge_results_path = trace_dir / "judge_results.jsonl"
        has_judge = judge_results_path.exists()
        queues, matched = build_queues(
            trace_dir, judge_results_path, [mapping_path] if mapping_path else []
        )
        if has_judge and matched == 0:
            raise SystemExit(
                f"{judge_results_path} exists but no judge result maps to traces in {trace_dir}; "
                "pass the extract mapping with --mock-mapping/--sandbox-mapping"
            )
        consumed = 0
        files = collect_trace_files(trace_dir)
        groups = group_by_task(files)
        for task_id, traces in groups.items():
            task_dir = find_task_dir(tasks_dir, task_id)
            try:
                task = TaskDefinition.from_yaml(task_dir / "task.yaml")
                grader = get_grader(task_id, tasks_dir=tasks_dir, task_dir=task_dir)
            except Exception as e:
                problems.append((task_id, None, f"task load: {type(e).__name__}: {e}"))
                continue
            trial_scores = []
            for idx, trace_path in enumerate(traces):
                try:
                    _start, messages, dispatches, media_events, _end, audit_data = (
                        load_trace(trace_path)
                    )
                    env_snapshot = grade_batches._load_snapshot(
                        trace_path, task, task_dir
                    )
                except Exception as e:
                    problems.append(
                        (
                            task_id,
                            trace_path.name,
                            f"trace load: {type(e).__name__}: {e}",
                        )
                    )
                    continue
                queue = queues.get(norm_path(trace_path), [])
                if has_judge:
                    judge = BatchJudge(queue)
                else:
                    from claw_eval.graders.llm_judge import NullJudge

                    judge = NullJudge()
                try:
                    scores, _ = _grade_with_optional_params(
                        grader,
                        messages,
                        dispatches,
                        task,
                        audit_data=audit_data,
                        judge=judge,
                        media_events=media_events,
                        env_snapshot=env_snapshot,
                    )
                except Exception as e:
                    problems.append(
                        (task_id, trace_path.name, f"grading: {type(e).__name__}: {e}")
                    )
                    continue
                if has_judge:
                    consumed += judge.pos
                    if judge.pos != len(queue):
                        problems.append(
                            (
                                task_id,
                                trace_path.name,
                                f"judge calls {judge.pos} != judge results {len(queue)}",
                            )
                        )
                ts = compute_task_score(scores)
                trial_scores.append(ts)
                all_trial_rows.append({"task_id": task_id, "trial": idx, "score": ts})
            if len(trial_scores) != 3:
                problems.append(
                    (task_id, None, f"{len(trial_scores)} graded trials (expected 3)")
                )
            if trial_scores:
                task_scores[task_id] = trial_scores
        judge_stats[str(trace_dir)] = {
            "judge_results_matched": matched,
            "judge_results_used": consumed,
        }

    for tid, tr, reason in problems:
        print(f"[problem] {tid} {tr or ''}: {reason}", file=sys.stderr)
    print(f"[judge] {json.dumps(judge_stats)}", file=sys.stderr)
    if problems and not args.allow_skips:
        raise SystemExit(
            f"{len(problems)} problem(s); fix them or rerun with --allow-skips"
        )

    # Aggregate
    n_tasks = len(task_scores)
    pass3_count = 0
    task_means = []
    for tid, trials in task_scores.items():
        all_pass = all(is_pass(s) for s in trials) if trials else False
        if all_pass:
            pass3_count += 1
        task_means.append(sum(trials) / len(trials) if trials else 0.0)

    if n_tasks > 0:
        p = pass3_count / n_tasks
        score = p * 100.0
        se_pass3 = math.sqrt(p * (1 - p) / n_tasks) * 100.0
        mean_task_score = sum(task_means) / len(task_means) * 100.0
        if len(task_means) > 1:
            var = sum((x * 100 - mean_task_score) ** 2 for x in task_means) / (
                len(task_means) - 1
            )
            se_mean = math.sqrt(var / len(task_means))
        else:
            se_mean = 0.0
    else:
        score = None
        se_pass3 = None
        mean_task_score = None
        se_mean = None

    result = {
        "benchmark": "Claw-Eval General (EN)",
        "model": "bielik-11b-v3.1",
        "metric": "pass^3 (percent)",
        "score": score,
        "stderr": se_pass3,
        "n": n_tasks,
        "date": str(date.today()),
        "harness": "claw-eval @ 5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7 (v1.1.0)",
        "data": "claw-eval/Claw-Eval, split general (EN subset)",
        "settings": {
            "trials": 3,
            "temperature": 0.0,
            "judge": "Claude Sonnet 5.5 via Anthropic Message Batches (offline)",
        },
        "other_metrics": {
            "mean_task_score": mean_task_score,
            "mean_task_score_stderr": se_mean,
            "pass3_count": pass3_count,
        },
        "deviations": (
            f"{n_tasks} of 83 planned EN tasks graded (30 mock + 53 sandbox); "
            "60 ZH and 18 EN SERP tasks skipped."
            + (f" {len(problems)} grading problem(s), see stderr." if problems else "")
        ),
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))

    # jsonl.gz
    jsonl_path = Path(args.out_jsonl)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(jsonl_path, "wt", encoding="utf-8") as f:
        for row in all_trial_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {jsonl_path} ({len(all_trial_rows)} rows)")


if __name__ == "__main__":
    main()
