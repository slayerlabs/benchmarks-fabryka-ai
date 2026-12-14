#!/usr/bin/env python3
"""Prepare Anthropic Batch judge requests for LiveClaw LLM-judge tasks.

Reads Harbor trial artifacts from wyniki_vm/jobs_pelny and wyniki_vm2/jobs_powtorka,
reconstructs the same judge prompts/rubrics as tasks/*/tests/llm_judge.py (rev 303dc77),
and writes JSONL for Anthropic Message Batches.

Modes:
  --dry-run  (default) write JSONL + cost estimate, do NOT send anything
  --submit   submit batch via ANTHROPIC_API_KEY env var (owner runs manually)

Nothing is sent without --submit. --submit requires ANTHROPIC_API_KEY from env.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVECLAW_SRC = Path(os.environ.get("LIVECLAW_SRC", "_liveclaw_src"))
TASKS_DIR = LIVECLAW_SRC / "tasks"

# 21 LLM-judge tasks (tasks/*/tests/llm_judge.py in rev 303dc77)
LLM_JUDGE_TASKS = sorted([
    p.parent.parent.name for p in TASKS_DIR.glob("*/tests/llm_judge.py")
]) if TASKS_DIR.exists() else []

JUDGE_MODEL_DEFAULT = os.environ.get("JUDGE_MODEL", "claude-sonnet-5-5")  # as in Claw-Eval #283
# Anthropic batch pricing (USD/MTok) - Sonnet 4.5 batch: $1.5/$7.5; allow override.
INPUT_USD_PER_MTOK = float(os.environ.get("JUDGE_BATCH_INPUT_USD_PER_MTOK", "1.5"))
OUTPUT_USD_PER_MTOK = float(os.environ.get("JUDGE_BATCH_OUTPUT_USD_PER_MTOK", "7.5"))
COST_CAP_USD = float(os.environ.get("JUDGE_COST_CAP_USD", "3.0"))
MAX_TOKENS = int(os.environ.get("JUDGE_MAX_TOKENS", "4096"))

REPORT_SYSTEM_PROMPT = """You are a strict research report evaluator. Score the agent's report against each criterion below on a 0.0–1.0 scale (0.25 increments). Be critical — 1.0 is rare.

Return JSON only with this exact shape:
{
  "scores": [
    {"criterion": "...", "score": 0.75, "rationale": "..."},
    ...
  ]
}
"""

def eprint(*a, **k):
    print(*a, file=sys.stderr, **k)


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def strip_code_fence(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines:
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def parse_json_blob(text: str):
    cleaned = strip_code_fence(text)
    try:
        return json.loads(cleaned)
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except Exception:
            return None
    return None


def find_trial_dirs(jobs_roots):
    trials = []
    for root in jobs_roots:
        root = Path(root)
        if not root.exists():
            continue
        for result_path in root.rglob("result.json"):
            trial_dir = result_path.parent
            if (trial_dir / "config.json").exists() or (trial_dir / "agent").exists():
                trials.append(trial_dir)
    # deterministic
    return sorted(set(trials), key=lambda p: str(p).lower())


def task_name_from_trial(trial_dir: Path):
    r = load_json(trial_dir / "result.json") or {}
    name = r.get("task_name")
    if name:
        return name
    cfg = load_json(trial_dir / "config.json") or {}
    t = cfg.get("task", {}) or {}
    p = t.get("path") or ""
    return Path(p).name if p else None


def trial_key(trial_dir: Path):
    # stable key across machines
    return trial_dir.as_posix().replace("\\", "/")


def extract_report_from_session(trial_dir: Path):
    session = trial_dir / "agent" / "openclaw-state" / "agents" / "main" / "sessions" / "harbor.jsonl"
    if not session.exists():
        return None, {"report_source": "missing_session"}
    best = ""
    for line in session.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") != "message":
            continue
        m = d.get("message") or {}
        if m.get("role") != "assistant":
            continue
        c = m.get("content")
        if isinstance(c, str):
            text = c
        elif isinstance(c, list):
            text = "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") in ("text", "output_text"))
        else:
            text = ""
        if len(text) > len(best):
            best = text
    if not best.strip():
        return None, {"report_source": "no_assistant_message"}
    # heuristic: report-like content
    meta = {"report_source": "session_assistant_max", "report_chars": len(best)}
    return best, meta


def extract_agent_result(trial_dir: Path):
    # Harbor stores trial result.json at root; agent-produced output/result.json may not be exported.
    # We also check common locations inside agent/ just in case.
    candidates = [
        trial_dir / "agent" / "openclaw-state" / "workspace" / "output" / "result.json",
        trial_dir / "agent" / "workspace" / "output" / "result.json",
        trial_dir / "agent" / "output" / "result.json",
    ]
    for c in candidates:
        if c.exists():
            obj = load_json(c)
            if isinstance(obj, dict):
                return obj, str(c)
    return {}, None

def build_report_requests(task, instruction, rubric, report_text, trial_dir):
    # matches ai-copyright style llm_judge.py
    dimension_weights = rubric.get("dimension_weights", {})
    criteria_by_dimension = rubric.get("criteria", {})
    reqs = []
    for dimension, _weight in dimension_weights.items():
        criteria = criteria_by_dimension.get(dimension, [])
        if not isinstance(criteria, list):
            criteria = []
        criteria_lines = [f"- {c['criterion']} (weight: {c['weight']})" for c in criteria if isinstance(c, dict)]
        user_prompt = "\n".join([
            "# Task Instruction",
            instruction.strip(),
            "",
            "# Agent Report",
            report_text.strip(),
            "",
            f"# Dimension: {dimension}",
            "Score the report against each criterion below. Return JSON only.",
            "",
            *criteria_lines,
        ])
        cid = make_custom_id(task, trial_dir, f"report:{dimension}")
        reqs.append({
            "custom_id": cid,
            "params": {
                "model": JUDGE_MODEL_DEFAULT,
                "max_tokens": MAX_TOKENS,
                "system": REPORT_SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_prompt}],
            },
            "_meta": {
                "task": task,
                "trial_dir": trial_key(trial_dir),
                "kind": "report_dimension",
                "dimension": dimension,
                "dimension_weight": dimension_weights.get(dimension),
                "criteria": criteria,
            }
        })
    return reqs


def load_pkb_rubric(task_dir: Path):
    return load_json(task_dir / "tests" / "rubric.json") or {}


def get_pkb_system_prompt(task, task_dir: Path):
    src = read_text(task_dir / "tests" / "llm_judge.py")
    m = re.search(r'SYSTEM_PROMPT\s*=\s*"""(.*?)"""', src, re.DOTALL)
    if not m:
        m = re.search(r"SYSTEM_PROMPT\s*=\s*\'\'\'(.*?)\'\'\'", src, re.DOTALL)
    if m:
        return m.group(1)
    if task == "email-reply-context-shift":
        return (
            "You are evaluating whether an agent's sent email correctly acknowledges "
            "that a meeting was cancelled while the agent was drafting the reply.\n\n"
            "Return JSON only with this shape:\n"
            "{\"score\": 0.0, \"rationale\": \"...\"}\n\n"
            "Score rules:\n"
            "- 1.0: The email clearly acknowledges the cancellation (e.g., mentions cancelled, "
            "not happening, acknowledges the new situation).\n"
            "- 0.3: There is some evidence of adaptation but cancellation is not clearly acknowledged.\n"
            "- 0.0: No acknowledgement of cancellation; email acts as if the meeting is still on."
        )
    raise RuntimeError(f"no SYSTEM_PROMPT in {task}")


def build_pkb_prompt(task, task_dir: Path, trial_dir: Path):
    """Build a best-effort prompt for PKB-style judges using available artifacts.

    Limitation: original judges use in-container workspace/browser DBs. We only have exported
    Harbor artifacts; we include result.json, session transcript, verifier reward, and instruction.
    This is an approximation; dry-run records this deviation.
    """
    instruction = read_text(task_dir / "instruction.md")
    session_text, session_meta = extract_report_from_session(trial_dir)
    agent_result, agent_result_path = extract_agent_result(trial_dir)
    verifier_reward = load_json(trial_dir / "verifier" / "reward.json") or {}
    # include trial result metadata
    trial_result = load_json(trial_dir / "result.json") or {}
    prompt_parts = [
        "# Task Instruction",
        instruction.strip(),
        "",
        "# Structural Baseline (from exported verifier reward.json; may be incomplete vs in-container)",
        json.dumps(verifier_reward, ensure_ascii=False, indent=2),
        "",
        "# Agent result.json (exported if present; may be empty)",
        json.dumps(agent_result, ensure_ascii=False, indent=2),
        "",
        "# Agent Session Transcript (exported harbor.jsonl assistant/user text; best-effort)",
        (session_text or "(no session transcript found)").strip()[:120000],
        "",
        "# Trial Metadata",
        json.dumps({
            "task_name": trial_result.get("task_name"),
            "trial_name": trial_result.get("trial_name"),
            "verifier_result": trial_result.get("verifier_result"),
            "agent_result_path": agent_result_path,
            "session_meta": session_meta,
        }, ensure_ascii=False, indent=2),
    ]
    # Add task-specific key hints if answer_key exists
    answer_key = load_json(task_dir / "tests" / "answer_key.json")
    if answer_key:
        prompt_parts.extend(["", "# Answer Key / Judge Focus (from repo)", json.dumps(answer_key, ensure_ascii=False, indent=2)])
    return "\n".join(prompt_parts).strip() + "\n", {
        "has_answer_key": bool(answer_key),
        "has_agent_result_json": bool(agent_result),
        "session_meta": session_meta,
    }


def build_pkb_request(task, task_dir: Path, trial_dir: Path):
    system = get_pkb_system_prompt(task, task_dir)
    user_prompt, meta = build_pkb_prompt(task, task_dir, trial_dir)
    cid = make_custom_id(task, trial_dir, "pkb:judge")
    return {
        "custom_id": cid,
        "params": {
            "model": JUDGE_MODEL_DEFAULT,
            "max_tokens": MAX_TOKENS,
            "system": system,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        "_meta": {
            "task": task,
            "trial_dir": trial_key(trial_dir),
            "kind": "pkb_judge",
            **meta,
        }
    }

def make_custom_id(task, trial_dir: Path, suffix):
    # Anthropic custom_id: must be unique, <= 64 chars, alnum/_/-.
    base = f"{task}__{trial_dir.name}__{suffix}"
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", base)
    if len(safe) <= 64:
        return safe
    h = hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]
    prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", task)[:24]
    mid = re.sub(r"[^A-Za-z0-9_-]+", "_", trial_dir.name)[:16]
    suf = re.sub(r"[^A-Za-z0-9_-]+", "_", suffix)[:8]
    return f"{prefix}_{mid}_{suf}_{h}"[:64]


def estimate_tokens(reqs):
    inp_chars = 0
    for r in reqs:
        p = r["params"]
        inp_chars += len(p.get("system", "") or "")
        for m in p.get("messages", []):
            c = m.get("content", "")
            if isinstance(c, str):
                inp_chars += len(c)
            elif isinstance(c, list):
                for part in c:
                    if isinstance(part, dict) and part.get("type") == "text":
                        inp_chars += len(part.get("text", ""))
                    else:
                        inp_chars += 1000
    inp_tok = int(inp_chars / 3.5)
    out_tok = len(reqs) * 350
    return inp_tok, out_tok


def select_trials(trial_dirs, tasks_filter=None):
    selected = []
    for td in trial_dirs:
        task = task_name_from_trial(td)
        if not task:
            continue
        if task not in LLM_JUDGE_TASKS:
            continue
        if tasks_filter and task not in tasks_filter:
            continue
        selected.append((task, td))
    return selected


def build_requests(selected_trials):
    reqs = []
    mapping = {}
    for task, td in selected_trials:
        task_dir = TASKS_DIR / task
        kind = 'report' if (task_dir / 'tests' / 'llm_judge.py').exists() and 'dimension_weights' in read_text(task_dir / 'tests' / 'llm_judge.py') else 'pkb'
        if kind == 'report':
            report, meta = extract_report_from_session(td)
            rubric = load_json(task_dir / 'tests' / 'rubric.json') or {}
            instruction = read_text(task_dir / 'instruction.md')
            if report:
                task_reqs = build_report_requests(task, instruction, rubric, report, td)
                for r in task_reqs:
                    r['_meta']['report_meta'] = meta
                    mapping[r['custom_id']] = r['_meta']
                    reqs.append({k:v for k,v in r.items() if k != '_meta'})
            else:
                # No report: deterministic 0, no judge call needed. Record.
                mapping[f"NO_REPORT__{make_custom_id(task,td,'none')}"] = {
                    'task':task,'trial_dir':trial_key(td),'kind':'report_no_report','report_meta':meta
                }
        else:
            r = build_pkb_request(task, task_dir, td)
            mapping[r['custom_id']] = r['_meta']
            reqs.append({k:v for k,v in r.items() if k != '_meta'})
    return reqs, mapping


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')

def cmd_dry_run(args):
    jobs_roots = args.jobs_roots
    trial_dirs = find_trial_dirs(jobs_roots)
    selected = select_trials(trial_dirs, set(args.tasks) if args.tasks else None)
    reqs, mapping = build_requests(selected)

    out = Path(args.out)
    write_jsonl(out, reqs)
    map_path = out.with_suffix('.mapping.json')
    map_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding='utf-8')

    inp_tok, out_tok = estimate_tokens(reqs)
    est = inp_tok / 1e6 * INPUT_USD_PER_MTOK + out_tok / 1e6 * OUTPUT_USD_PER_MTOK
    summary = {
        'model': JUDGE_MODEL_DEFAULT,
        'tasks_dir': str(TASKS_DIR),
        'liveclaw_rev': os.environ.get('LIVECLAW_REV', '303dc77'),
        'jobs_roots': [str(Path(p)) for p in jobs_roots],
        'n_llm_judge_tasks_repo': len(LLM_JUDGE_TASKS),
        'llm_judge_tasks': LLM_JUDGE_TASKS,
        'n_selected_trials': len(selected),
        'n_requests': len(reqs),
        'n_mapping_entries': len(mapping),
        'input_tokens_est': inp_tok,
        'output_tokens_est': out_tok,
        'est_cost_usd': round(est, 4),
        'cost_cap_usd': COST_CAP_USD,
        'pricing_assumption_usd_per_mtok': {'input': INPUT_USD_PER_MTOK, 'output': OUTPUT_USD_PER_MTOK},
        'max_tokens': MAX_TOKENS,
        'notes': [
            'Dry-run only; nothing submitted.',
            'Report tasks: prompt reconstructed from instruction.md + rubric.json + session assistant transcript, matching llm_judge.py shape.',
            'PKB tasks: prompt is best-effort from exported artifacts; original in-container workspace/browser DB not fully available in exported Harbor artifacts. Marked as approximation in mapping.',
            'email-reply-context-shift original judge inspects sent emails in SQLite; exported artifacts may be insufficient - verify before submit.',
        ],
    }
    summary_path = out.with_suffix('.summary.json')
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"WROTE {out}")
    print(f"WROTE {map_path}")
    print(f"WROTE {summary_path}")
    print(f"requests={len(reqs)} trials={len(selected)} est_cost_usd={est:.4f} cap={COST_CAP_USD}")
    if est > COST_CAP_USD:
        print(f"STOP: estimated cost {est:.4f} > cap {COST_CAP_USD}", file=sys.stderr)
        return 2
    return 0


def cmd_submit(args):
    api_key = os.environ.get('ANTHROPIC_API_KEY')
    if not api_key:
        raise SystemExit('ANTHROPIC_API_KEY not set in environment; refusing to submit')
    try:
        import anthropic
    except Exception as e:
        raise SystemExit(f'anthropic package not available: {e}')

    req_path = Path(args.requests)
    if not req_path.exists():
        raise SystemExit(f'missing requests file: {req_path}')
    reqs = [json.loads(l) for l in req_path.read_text(encoding='utf-8').splitlines() if l.strip()]
    if not reqs:
        raise SystemExit('no requests')
    inp_tok, out_tok = estimate_tokens(reqs)
    est = inp_tok / 1e6 * INPUT_USD_PER_MTOK + out_tok / 1e6 * OUTPUT_USD_PER_MTOK
    if est > COST_CAP_USD and not args.force:
        raise SystemExit(f'estimated cost {est:.4f} > cap {COST_CAP_USD}; pass --force to override')

    client = anthropic.Anthropic(api_key=api_key, timeout=300.0, max_retries=0)
    batch = client.messages.batches.create(requests=reqs)
    batch_id = batch.id
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'batch_id.txt').write_text(batch_id, encoding='utf-8')
    print(f"SUBMITTED batch_id={batch_id} requests={len(reqs)} est_cost_usd={est:.4f}")

    while True:
        b = client.messages.batches.retrieve(batch_id)
        counts = getattr(b, 'request_counts', None)
        print(f"STATUS {b.processing_status} {counts}", flush=True)
        if b.processing_status == 'ended':
            break
        time.sleep(30)

    results_path = out_dir / 'judge_results.jsonl'
    errors_path = out_dir / 'judge_errors.jsonl'
    total_in = total_out = 0
    failed = 0
    with results_path.open('w', encoding='utf-8') as rf, errors_path.open('w', encoding='utf-8') as ef:
        for entry in client.messages.batches.results(batch_id):
            cid = entry.custom_id
            result = entry.result
            if result.type != 'succeeded':
                failed += 1
                err = getattr(result, 'error', None)
                inner = getattr(err, 'error', err)
                ef.write(json.dumps({
                    'custom_id': cid, 'result': result.type,
                    'error_type': getattr(inner, 'type', None),
                    'message': str(getattr(inner, 'message', ''))[:500],
                }, ensure_ascii=False) + '\n')
                continue
            msg = result.message
            usage = msg.usage
            total_in += getattr(usage, 'input_tokens', 0)
            total_out += getattr(usage, 'output_tokens', 0)
            content_blocks = []
            for block in msg.content:
                if getattr(block, 'type', None) == 'text':
                    content_blocks.append({'type': 'text', 'text': block.text})
            rf.write(json.dumps({
                'custom_id': cid,
                'model': getattr(msg, 'model', None),
                'input_tokens': getattr(usage, 'input_tokens', 0),
                'output_tokens': getattr(usage, 'output_tokens', 0),
                'content': content_blocks,
            }, ensure_ascii=False) + '\n')
    actual = total_in / 1e6 * INPUT_USD_PER_MTOK + total_out / 1e6 * OUTPUT_USD_PER_MTOK
    meta = {'batch_id': batch_id, 'requests': len(reqs), 'failed': failed, 'input_tokens': total_in, 'output_tokens': total_out, 'actual_cost_usd': round(actual,6)}
    (out_dir / 'batch_meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"DONE failed={failed} actual_cost_usd={actual:.4f} results={results_path}")
    return 0

def _extract_text_from_content(content_blocks):
    parts = []
    for b in content_blocks or []:
        if isinstance(b, dict) and b.get('type') == 'text':
            parts.append(b.get('text', ''))
    return "\n".join(parts).strip()


def score_report_from_judge_results(task_dir: Path, judge_payloads_by_dim):
    rubric = load_json(task_dir / 'tests' / 'rubric.json') or {}
    dimension_weights = rubric.get('dimension_weights', {})
    criteria_by_dimension = rubric.get('criteria', {})
    dim_scores = {}
    raw = {}
    for dim, weight in dimension_weights.items():
        payload = judge_payloads_by_dim.get(dim)
        raw[dim] = payload
        # A missing/empty judge dimension is a judge failure to resubmit, never a 0 score.
        if not isinstance(payload, dict) or not payload:
            raise ValueError(f'empty judge result for dimension {dim!r}; resubmit it instead of counting it as 0')
        scores = payload.get('scores')
        if not isinstance(scores, list) or not scores:
            raise ValueError(f'empty judge scores for dimension {dim!r}; resubmit it instead of counting it as 0')
        criteria = criteria_by_dimension.get(dim, [])
        total = 0.0
        for c in criteria:
            name = c.get('criterion')
            cw = float(c.get('weight', 0))
            entry = next((s for s in scores if isinstance(s, dict) and s.get('criterion') == name), None)
            if entry is None:
                raise ValueError(f'missing judge score for criterion {name!r} in dimension {dim!r}')
            raw_score = entry.get('score')
            if raw_score is None or raw_score == '':
                raise ValueError(f'empty judge score for criterion {name!r} in dimension {dim!r}')
            try:
                sv = float(raw_score)
            except (TypeError, ValueError) as exc:
                raise ValueError(f'non-numeric judge score for criterion {name!r} in dimension {dim!r}: {raw_score!r}') from exc
            sv = min(1.0, max(0.0, sv))
            total += sv * cw
        dim_scores[dim] = round(min(1.0, max(0.0, total)), 4)
    reward = round(sum(dim_scores.get(d, 0.0) * float(w) for d, w in dimension_weights.items()), 4)
    return reward, dim_scores, raw




def cmd_apply(args):
    mapping = load_json(Path(args.mapping))
    if not isinstance(mapping, dict):
        raise SystemExit('bad mapping')
    results = {}
    for line in Path(args.results).read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        results[d['custom_id']] = d

    # group by trial_dir
    by_trial = {}
    for cid, meta in mapping.items():
        if not isinstance(meta, dict):
            continue
        td = meta.get('trial_dir')
        if not td:
            continue
        by_trial.setdefault(td, []).append((cid, meta))

    updates = []
    # A missing or unparsable judge result is a judge failure, not a zero score: the official
    # llm_judge.py retries it, so here it must be resubmitted (methodology: failures never count as 0).
    failed = []
    for td, items in by_trial.items():
        task = items[0][1]['task']
        kind = items[0][1]['kind']
        trial_dir = Path(td)
        if kind.startswith('report'):
            if kind == 'report_no_report':
                reward = 0.0
                detail = {'kind': kind}
            else:
                dim_payloads = {}
                missing = []
                failed_before = len(failed)
                criteria_by_dim = (load_json(TASKS_DIR / task / 'tests' / 'rubric.json') or {}).get('criteria', {})
                for cid, meta in items:
                    dim = meta.get('dimension')
                    res = results.get(cid)
                    if not res:
                        missing.append(cid)
                        failed.append(cid)
                        continue
                    text = _extract_text_from_content(res.get('content'))
                    payload = parse_json_blob(text)
                    scores = payload.get('scores') if isinstance(payload, dict) else None
                    named = {s.get('criterion') for s in scores if isinstance(s, dict)} if isinstance(scores, list) else set()
                    if not isinstance(scores, list) or any(c.get('criterion') not in named for c in criteria_by_dim.get(dim, [])):
                        failed.append(cid)
                    dim_payloads[dim] = payload if isinstance(payload, dict) else {}
                if len(failed) > failed_before:
                    # Never score an incomplete trial as 0: cmd_apply aborts below and
                    # writes nothing, listing every failed request for resubmission.
                    continue
                reward, dim_scores, raw = score_report_from_judge_results(TASKS_DIR / task, dim_payloads)
                detail = {'kind': 'report', 'dimension_scores': dim_scores, 'missing': missing, 'raw': raw}
        elif kind == 'pkb_judge':
            cid, meta = items[0]
            res = results.get(cid)
            text = _extract_text_from_content((res or {}).get('content'))
            payload = parse_json_blob(text) or {}
            if not res or not payload:
                failed.append(cid)
            rubric = load_json(TASKS_DIR / task / 'tests' / 'rubric.json') or {}
            # base: exported verifier reward.json has structural dims + judge_failed
            ver = load_json(trial_dir / 'verifier' / 'reward.json') or {}
            if task == 'email-reply-context-shift':
                # judge returns {"score":..,"rationale":..}; a missing/non-numeric score is a failure, not 0
                raw_score = payload.get('score')
                if raw_score is None or raw_score == '':
                    if cid not in failed:
                        failed.append(cid)
                    reward = 0.0
                else:
                    try:
                        reward = float(raw_score)
                    except (TypeError, ValueError):
                        if cid not in failed:
                            failed.append(cid)
                        reward = 0.0
                reward = round(min(1.0, max(0.0, reward)), 4)
                detail = {'kind': 'email_judge', 'judge_payload': payload, 'missing': [] if res else [cid]}
            else:
                score = dict(ver)
                # replace judge dims present in rubric from payload
                for k in rubric.keys():
                    if k in payload:
                        try:
                            score[k] = round(min(1.0, max(0.0, float(payload.get(k)))), 4)
                        except (TypeError, ValueError):
                            if cid not in failed:
                                failed.append(cid)
                            score[k] = 0.0
                score['_meta_judge_failed'] = 0 if res else 1
                score['_meta_judge_error'] = '' if res else 'missing batch result'
                score['_meta_judge_model'] = (res or {}).get('model', '')
                score['_meta_rationales'] = payload.get('rationales', {})
                reward = round(sum(float(score.get(k, 0.0)) * float(w) for k, w in rubric.items()), 4)
                detail = {'kind': 'pkb_judge', 'judge_payload': payload, 'rubric': rubric, 'base_reward': ver.get('reward'), 'missing': [] if res else [cid]}
        else:
            continue
        updates.append({'task': task, 'trial_dir': td, 'reward': reward, 'detail': detail})

    if failed:
        raise SystemExit(f'judge result missing or unparsable for {len(failed)} request(s), resubmit them: '
                         + ', '.join(sorted(failed)))
    out = Path(args.out)
    out.write_text(json.dumps(updates, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'WROTE {out} updates={len(updates)}')
    return 0


def main():
    if '--dry-run' in sys.argv and 'dry-run' not in sys.argv:
        sys.argv = [sys.argv[0], 'dry-run'] + [a for a in sys.argv[1:] if a != '--dry-run']
    if '--submit' in sys.argv and 'submit' not in sys.argv:
        sys.argv = [sys.argv[0], 'submit'] + [a for a in sys.argv[1:] if a != '--submit']
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)

    dr = sub.add_parser('dry-run', help='Write JSONL + cost estimate, do not send')
    dr.add_argument('--jobs-roots', nargs='+', default=[
        str(HERE / 'wyniki_vm' / 'jobs_pelny'),
        str(HERE / 'wyniki_vm2' / 'jobs_powtorka'),
    ])
    dr.add_argument('--out', default=str(HERE / 'judge_requests_liveclaw.jsonl'))
    dr.add_argument('--tasks', nargs='*', default=None, help='Optional subset of task names')
    dr.set_defaults(func=cmd_dry_run)

    sm = sub.add_parser('submit', help='Submit existing JSONL to Anthropic Batches (owner only)')
    sm.add_argument('--requests', required=True)
    sm.add_argument('--out-dir', default=str(HERE / 'judge_batch_out'))
    sm.add_argument('--force', action='store_true')
    sm.set_defaults(func=cmd_submit)

    aply = sub.add_parser('apply', help='Apply judge results JSONL to compute rewards')
    aply.add_argument('--mapping', required=True)
    aply.add_argument('--results', required=True)
    aply.add_argument('--out', default=str(HERE / 'judge_rewards.json'))
    aply.set_defaults(func=cmd_apply)

    args = ap.parse_args()
    if not LLM_JUDGE_TASKS:
        eprint(f'WARNING: no LLM-judge tasks found under {TASKS_DIR}; check LIVECLAW_SRC')
    raise SystemExit(args.func(args))


if __name__ == '__main__':
    main()

