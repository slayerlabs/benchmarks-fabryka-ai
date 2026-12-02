"""Offline grading of saved Claw-Eval traces via Anthropic Message Batches.

Extracts the judge calls that the harness graders would make (same prompts and
fields as ``graders/llm_judge.py``), writes them as an Anthropic Message
Batches JSONL request file, estimates the cost, and (optionally) submits it.

Usage:
    python grade_batches.py --trace-dir <dir> [--tasks-dir <dir>] [--out <jsonl>]
    python grade_batches.py --trace-dir <dir> --submit
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Make the claw-eval harness importable.
CLAW_SRC = Path(os.environ.get("CLAW_SRC", ""))
if not CLAW_SRC or not (CLAW_SRC / "src").is_dir():
    sys.exit(
        "Set CLAW_SRC to a local checkout of claw-eval/claw-eval (must contain src/)."
    )
sys.path.insert(0, str(CLAW_SRC / "src"))

import anthropic
from claw_eval.cli import _grade_with_optional_params
from claw_eval.graders.llm_judge import (
    _ACTIONS_SYSTEM_PROMPT,
    _SYSTEM_PROMPT,
    _VISUAL_SYSTEM_PROMPT,
    JudgeResult,
)
from claw_eval.graders.registry import get_grader
from claw_eval.models.task import TaskDefinition
from claw_eval.trace.reader import load_trace

JUDGE_MODEL_DEFAULT = os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5")
INPUT_USD_PER_MTOK = float(os.environ.get("JUDGE_BATCH_INPUT_USD_PER_MTOK", "1"))
OUTPUT_USD_PER_MTOK = float(os.environ.get("JUDGE_BATCH_OUTPUT_USD_PER_MTOK", "5"))
COST_CAP_USD = 2.5


def _env(name):
    v = os.environ.get(name)
    if not v:
        raise SystemExit(f"missing required env: {name}")
    return v


def _load_dotenv():
    # Best-effort load from FABRYKA_ENV_FILE or a local .env next to this script.
    env_file = os.environ.get("FABRYKA_ENV_FILE", "")
    candidates = [Path(env_file)] if env_file else [HERE / ".env"]
    for p in candidates:
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return


class _RecordingResponse:
    def __init__(self):
        self.choices = [
            type("C", (), {"message": type("M", (), {"content": "{}"})()})()
        ]


class _RecordingCompletions:
    def __init__(self, judge):
        self.judge = judge

    def create(self, *args, **kwargs):
        messages = kwargs.get("messages", []) or []
        content = ""
        for m in messages:
            if isinstance(m, dict):
                c = m.get("content", "")
                if isinstance(c, str):
                    content += c + "\n"
        cid = self.judge._custom_id("complete")
        req = {
            "custom_id": cid,
            "params": {
                "model": kwargs.get("model", self.judge.model_id),
                "max_tokens": kwargs.get("max_tokens", 8192),
                "system": "",
                "messages": [{"role": "user", "content": content}],
            },
        }
        self.judge.requests.append(
            {"custom_id": cid, "request": req, "method": "complete"}
        )
        self.judge._call_log.append(
            {
                "method": "complete",
                "rubric_preview": content[:300],
                "score": 0.5,
                "reasoning": "recorded",
            }
        )
        return _RecordingResponse()


class _RecordingChat:
    def __init__(self, judge):
        self.completions = _RecordingCompletions(judge)


class _RecordingClient:
    def __init__(self, judge):
        self.chat = _RecordingChat(judge)


class RecordingJudge:
    def __init__(self, model_id, task_id, trace_stem, trial_index):
        self.model_id = model_id
        self.task_id = task_id
        self.trace_stem = trace_stem
        self.trial_index = trial_index
        self.requests = []
        self._call_log = []
        self._counter = 0
        self.client = _RecordingClient(self)

    def reset_call_log(self):
        self._call_log.clear()

    def get_call_log(self):
        return list(self._call_log)

    def _custom_id(self, method):
        h = hashlib.md5(self.trace_stem.encode("utf-8")).hexdigest()[:8]
        cid = f"{self.task_id}__{h}__{method[:8]}__{self._counter}"
        self._counter += 1
        return cid

    def _record(self, method, system_prompt, user_content):
        cid = self._custom_id(method)
        # convert user content to Anthropic content blocks
        if isinstance(user_content, str):
            content = user_content
        else:
            content = []
            for part in user_content:
                if part.get("type") == "text":
                    content.append({"type": "text", "text": part["text"]})
                elif part.get("type") == "image_url":
                    url = part["image_url"]["url"]
                    if url.startswith("data:"):
                        meta, b64 = url.split(",", 1)
                        mime = meta.split(":")[1].split(";")[0]
                        content.append(
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": mime,
                                    "data": b64,
                                },
                            }
                        )
                    else:
                        content.append({"type": "text", "text": url})
                else:
                    content.append(part)
        req = {
            "custom_id": cid,
            "params": {
                "model": self.model_id,
                "max_tokens": 8192,
                "system": system_prompt,
                "messages": [{"role": "user", "content": content}],
            },
        }
        self.requests.append({"custom_id": cid, "request": req, "method": method})
        self._call_log.append(
            {
                "method": method,
                "rubric_preview": (
                    user_content[:300] if isinstance(user_content, str) else ""
                ),
                "score": 0.5,
                "reasoning": "recorded",
            }
        )
        return JudgeResult(score=0.5, reasoning="recorded")

    def evaluate(self, task_prompt, conversation, actions_summary, rubric):
        user_msg = (
            f"## Task Prompt\n{task_prompt}\n\n"
            f"## Conversation\n{conversation}\n\n"
            f"## Actions Taken\n{actions_summary}\n\n"
            f"## Rubric\n{rubric}"
        )
        return self._record("evaluate", _SYSTEM_PROMPT, user_msg)

    def evaluate_actions(self, task_prompt, artifacts, rubric):
        user_msg = (
            f"## Task Prompt\n{task_prompt}\n\n"
            f"## Agent Actions (from server audit log)\n{artifacts}\n\n"
            f"## Rubric\n{rubric}"
        )
        return self._record("evaluate_actions", _ACTIONS_SYSTEM_PROMPT, user_msg)

    def evaluate_visual(
        self, rubric, reference_images_b64, candidate_images_b64, context=""
    ):
        # Replicate LLMJudge.evaluate_visual content construction
        content_parts = []
        header = "## Visual Evaluation\n"
        if context:
            header += f"{context}\n\n"
        header += f"## Rubric\n{rubric}\n\n"
        header += (
            "## Scoring Calibration\n"
            "- 0.0-0.2: Output is mostly wrong, unrecognizable, or missing most required content\n"
            "- 0.2-0.4: Some elements present but major content errors (wrong notes, wrong colors, wrong layout)\n"
            "- 0.4-0.6: General structure is right but significant content inaccuracies remain\n"
            "- 0.6-0.8: Most content is correct with some minor issues\n"
            "- 0.8-1.0: Content is substantially correct, matching reference closely\n\n"
            "IMPORTANT: Looking nice is NOT enough. The CONTENT must be accurate. "
            "Check each rubric criterion individually and sum up the weighted scores.\n\n"
        )
        header += "Below are reference images followed by candidate images.\n"
        header += 'Respond with JSON only: {"score": <float>, "reasoning": "<brief explanation>"}'
        content_parts.append({"type": "text", "text": header})
        if reference_images_b64:
            content_parts.append(
                {
                    "type": "text",
                    "text": f"\n### Reference ({len(reference_images_b64)} images)",
                }
            )
            for img in reference_images_b64:
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{img}"},
                    }
                )
        if candidate_images_b64:
            content_parts.append(
                {
                    "type": "text",
                    "text": f"\n### Candidate ({len(candidate_images_b64)} images)",
                }
            )
            for img in candidate_images_b64:
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{img}"},
                    }
                )
        return self._record("evaluate_visual", _VISUAL_SYSTEM_PROMPT, content_parts)


def _load_snapshot(trace_path, task, task_dir):
    """Full env snapshot saved by the patched harness + local grader files (as cli.py does)."""
    import base64 as _b64

    snap = None
    f = (
        Path(trace_path).parent
        / f"{Path(trace_path).stem}_snapshot"
        / "env_snapshot_full.json"
    )
    if f.exists():
        snap = json.loads(f.read_text(encoding="utf-8"))
    local = getattr(task, "local_grader_files", None) or []
    if local:
        snap = snap or {}
        for rel in local:
            lp = Path(task_dir) / rel
            snap[f"local_file:{rel}"] = (
                {
                    "encoding": "base64",
                    "content": _b64.b64encode(lp.read_bytes()).decode(),
                }
                if lp.exists()
                else {"error": f"not found: {lp}"}
            )
    return snap


def extract(trace_dir, tasks_dir, model_id, out_path):
    trace_dir = Path(trace_dir)
    tasks_dir = Path(tasks_dir)
    all_requests = []
    mapping = {}
    trial_counters = {}
    for trace_path in sorted(trace_dir.rglob("*.jsonl")):
        if trace_path.name.startswith("judge_"):
            continue
        try:
            start, messages, dispatches, media_events, _end, audit_data = load_trace(
                trace_path
            )
        except Exception:
            continue
        task_id = start.task_id
        task_dir = tasks_dir / task_id
        task = TaskDefinition.from_yaml(task_dir / "task.yaml")
        # trial index per task
        trial_counters.setdefault(task_id, 0)
        trial_index = trial_counters[task_id]
        trial_counters[task_id] += 1
        judge = RecordingJudge(model_id, task_id, trace_path.stem, trial_index)
        grader = get_grader(task_id, tasks_dir=tasks_dir, task_dir=task_dir)
        try:
            _scores, _judge_calls = _grade_with_optional_params(
                grader,
                messages,
                dispatches,
                task,
                audit_data=audit_data,
                judge=judge,
                media_events=media_events,
                env_snapshot=_load_snapshot(trace_path, task, task_dir),
            )
        except Exception as e:
            print(f"[extract] {trace_path.name}: grader error: {e}")
            continue
        for r in judge.requests:
            cid = r["custom_id"]
            mapping[cid] = {
                "trace_path": str(trace_path),
                "task_id": task_id,
                "trial_index": trial_index,
                "method": r["method"],
            }
            all_requests.append(r["request"])
        print(f"[extract] {trace_path.name}: {len(judge.requests)} judge calls")

    # write JSONL
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(req, ensure_ascii=False) + "\n" for req in all_requests)
    # mapping
    mapping_path = out_path.with_suffix(".mapping.json")
    with open(mapping_path, "w", encoding="utf-8") as f:
        json.dump(mapping, f, indent=2, ensure_ascii=False)

    # cost estimate
    inp = 0
    for req in all_requests:
        params = req["params"]
        sysp = params.get("system", "")
        msgs = params.get("messages", [])
        chars = len(sysp)
        for m in msgs:
            c = m.get("content", "")
            if isinstance(c, str):
                chars += len(c)
            elif isinstance(c, list):
                for part in c:
                    if isinstance(part, dict):
                        if part.get("type") == "text":
                            chars += len(part.get("text", ""))
                        elif part.get("type") == "image":
                            chars += 1000 * 4  # rough
        inp += chars / 3.5
    out = len(all_requests) * 150
    price_in = INPUT_USD_PER_MTOK / 1e6
    price_out = OUTPUT_USD_PER_MTOK / 1e6
    est = inp * price_in + out * price_out
    print(f"[extract] total requests: {len(all_requests)}")
    print(f"[extract] est input tokens: {int(inp)} output tokens: {int(out)}")
    print(f"[extract] est cost: ${est:.4f} (cap ${COST_CAP_USD})")
    print(f"[extract] wrote {out_path}")
    print(f"[extract] mapping {mapping_path}")
    if est > COST_CAP_USD:
        print("[extract] STOP: estimated cost exceeds cap")
        raise SystemExit(2)
    return all_requests, mapping


def submit(trace_dir, out_path):
    _load_dotenv()
    client = anthropic.Anthropic(
        api_key=_env("ANTHROPIC_API_KEY"), timeout=300.0, max_retries=0
    )
    reqs = [
        json.loads(l)
        for l in Path(out_path).read_text(encoding="utf-8").splitlines()
        if l.strip()
    ]
    print(f"[submit] submitting {len(reqs)} requests")
    batch = client.messages.batches.create(requests=reqs)
    print(f"[submit] batch id {batch.id}")
    # save batch id
    (Path(trace_dir) / "batch_id.txt").write_text(batch.id, encoding="utf-8")
    # poll
    while True:
        b = client.messages.batches.retrieve(batch.id)
        counts = getattr(b, "request_counts", None)
        print(f"[submit] {b.processing_status} {counts}", flush=True)
        if b.processing_status == "ended":
            break
        time.sleep(30)
    # collect
    results_path = Path(trace_dir) / "judge_results.jsonl"
    total_in = total_out = 0
    failed = []
    model = os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5")
    with open(results_path, "w", encoding="utf-8") as f:
        for entry in client.messages.batches.results(batch.id):
            cid = entry.custom_id
            result = entry.result
            if result.type != "succeeded":
                err = getattr(result, "error", None)
                inner = getattr(err, "error", err)
                failed.append(
                    (
                        cid,
                        result.type,
                        getattr(inner, "type", None),
                        str(getattr(inner, "message", ""))[:300],
                    )
                )
                continue
            msg = result.message
            returned_model = getattr(msg, "model", None)
            if not returned_model or not str(returned_model).startswith(
                model.split("-")[0]
            ):
                # loose check; refine below
                pass
            if not returned_model or not str(returned_model).startswith(model):
                raise SystemExit(
                    f"model mismatch for {cid}: got {returned_model!r}, expected prefix {model!r}"
                )
            usage = msg.usage
            total_in += getattr(usage, "input_tokens", 0)
            total_out += getattr(usage, "output_tokens", 0)
            # content to text
            content_blocks = []
            for block in msg.content:
                if getattr(block, "type", None) == "text":
                    content_blocks.append({"type": "text", "text": block.text})
            out_obj = {
                "custom_id": cid,
                "model": returned_model,
                "input_tokens": getattr(usage, "input_tokens", 0),
                "output_tokens": getattr(usage, "output_tokens", 0),
                "content": content_blocks,
            }
            f.write(json.dumps(out_obj, ensure_ascii=False) + "\n")
    print(
        f"[submit] collected; failed={len(failed)} tokens_in={total_in} tokens_out={total_out}"
    )
    usd = total_in * (INPUT_USD_PER_MTOK / 1e6) + total_out * (
        OUTPUT_USD_PER_MTOK / 1e6
    )
    print(f"[submit] actual cost ${usd:.4f}")
    if failed:
        errors_path = Path(trace_dir) / "judge_errors.jsonl"
        with open(errors_path, "w", encoding="utf-8") as ef:
            for cid, rtype, etype, emsg in failed:
                ef.write(
                    json.dumps(
                        {
                            "custom_id": cid,
                            "result": rtype,
                            "error_type": etype,
                            "message": emsg,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
        reasons = {}
        for _, rtype, etype, emsg in failed:
            reasons[(rtype, etype, emsg)] = reasons.get((rtype, etype, emsg), 0) + 1
        for (rtype, etype, emsg), n in sorted(reasons.items(), key=lambda kv: -kv[1])[
            :5
        ]:
            print(f"[submit] {n} x {rtype} {etype}: {emsg}")
        print(f"[submit] errors written to {errors_path}")


def main():
    _load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace-dir", required=True)
    ap.add_argument("--tasks-dir", default=str(CLAW_SRC / "tasks"))
    ap.add_argument("--model", default=JUDGE_MODEL_DEFAULT)
    ap.add_argument("--out", default=None)
    ap.add_argument("--submit", action="store_true")
    args = ap.parse_args()

    trace_dir = Path(args.trace_dir)
    out_path = Path(args.out) if args.out else (trace_dir / "judge_requests.jsonl")

    if args.submit:
        submit(trace_dir, out_path)
    else:
        extract(trace_dir, args.tasks_dir, args.model, out_path)


if __name__ == "__main__":
    main()
