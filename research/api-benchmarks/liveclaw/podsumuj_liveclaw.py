#!/usr/bin/env python3
"""Summarize LiveClaw Harbor results as Avg@3 (0-100) with stderr.

Reads nagrody_po_podmianie.json as base (all tasks x 3 trials), optionally applies
judge reward overrides from grade_liveclaw.py apply output for 21 LLM-judge tasks,
and substitutes trials from jobs_powtorka for tasks listed in zadania_powtorka.txt
when corresponding pelny trial is in failure window.

Outputs JSON in METHODOLOGY-compatible shape.
"""
from __future__ import annotations
import argparse, json, math, os
from pathlib import Path

HERE = Path(__file__).resolve().parent

def load_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))

def mean(xs):
    return sum(xs)/len(xs) if xs else 0.0

def stderr(xs):
    n=len(xs)
    if n<2: return 0.0
    m=mean(xs)
    return math.sqrt(sum((x-m)**2 for x in xs)/(n*(n-1)))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--nagrody', default=str(HERE/'nagrody_po_podmianie.json'))
    ap.add_argument('--powtorka-list', default=str(HERE/'zadania_powtorka.txt'))
    ap.add_argument('--judge-rewards', default=None, help='JSON from grade_liveclaw.py apply')
    ap.add_argument('--out', default=str(HERE/'results_liveclaw_summary.json'))
    ap.add_argument('--model', default='bielik-11b-v3.1')
    args=ap.parse_args()

    nag=load_json(args.nagrody)
    powtorka=set()
    p=Path(args.powtorka_list)
    if p.exists():
        powtorka={l.strip() for l in p.read_text(encoding='utf-8').splitlines() if l.strip() and not l.startswith('#')}

    judge_by_task={}
    if args.judge_rewards and Path(args.judge_rewards).exists():
        updates=load_json(args.judge_rewards)
        by={}
        for u in updates:
            if u.get('reward') is None: continue
            by.setdefault(u['task'], []).append((u.get('trial_dir',''), float(u['reward'])))
        for t, items in by.items():
            items.sort(key=lambda x:x[0])
            judge_by_task[t]=[r for _,r in items]

    per_task={}
    for task, rewards in nag.items():
        rs=list(rewards)
        if task in judge_by_task and len(judge_by_task[task])==len(rs):
            rs=list(judge_by_task[task])
        per_task[task]=rs

    task_means=[mean(v)*100 for v in per_task.values()]
    overall=mean(task_means) if task_means else 0.0
    se=stderr(task_means) if task_means else 0.0

    out={
        'benchmark':'LiveClawBench',
        'model':args.model,
        'metric':'Avg@3',
        'score':round(overall,4),
        'stderr':round(se,4),
        'n':len(per_task),
        'scale':'0-100',
        'date':'2026-11-30',
        'harness':'harbor/openclaw liveclawbench@0.2.0 rev 303dc77',
        'data':'Mosi-AI/LiveClawBench@303dc77 (134 tasks)',
        'settings':{
            'agent':'openclaw','k':3,'max_tokens_turn':8192,'context_window':32768,
            'temperature':'default/greedy per run config','timeout_multiplier':2.0,
        },
        'deviations':[
            'Judge: Claude Sonnet via Anthropic Batches (owner-submitted) instead of official DeepSeek-V3.2; deviation recorded.',
            'Model context 32768 vs LFM3 reference 256k; fabryka.ai endpoint.',
            'Powtorka substitution list applied when judge/nagrody prepared: '+str(sorted(powtorka)),
        ],
        'per_task':{k:[round(x,6) for x in v] for k,v in per_task.items()},
    }
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"WROTE {args.out}")
    print(f"score={out['score']:.4f} stderr={out['stderr']:.4f} n={out['n']}")

if __name__=='__main__':
    main()
