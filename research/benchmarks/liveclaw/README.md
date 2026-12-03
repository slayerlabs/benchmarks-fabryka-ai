# LiveClawBench

Agent evaluation on complex real-world assistant tasks (134 tasks, LiveClawBench).

- Harness: [Mosi-AI/LiveClawBench](https://github.com/Mosi-AI/LiveClawBench) @
  `303dc77ea8d8b6c5b6fc561348b24d13f0c4e448` (dataset `liveclawbench@0.2.0`).
- Paper: [LiveClawBench: Benchmarking LLM Agents on Complex, Real-World Assistant Tasks](https://arxiv.org/abs/2604.13072) (arXiv:2604.13072).
- Data: 134 tasks (53 easy / 58 medium / 23 hard), 10 domains, 22 mock services.
- Agent: OpenClaw via Harbor/`claw-harbor`.
- Metric: Avg@3, mean per-task score over 3 independent trials, scaled to [0, 100].
- Model: Bielik 11B v3.1 (`bielik-11b-v3.1`) through [fabryka.ai](https://fabryka.ai/platform).
- Settings: 134 tasks x 3 trials, max 8192 tokens/turn, context window 32768, VM with Docker.
  See `PROTOCOL.md` and `results/bielik-11b-v3.1.json` for recorded/unknown settings.

## Results

| model | how it runs | Avg@3 | stderr | n | date | status |
|---|---|---:|---:|---:|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | Fabryka AI API via OpenClaw/Harbor on VM | 4.85 | 1.06 | 134 | 2026-11-30 | final |
| Slayer 1B (`slayer-1b`) | not run (context window too small) | null | null | null | 2026-11-30 | null |

> Final: 21 LLM-judge tasks graded by Claude Sonnet 5.5 (Batches) instead of DeepSeek-V3.2 (deviation). Before judge override the score was 3.51.
> Corrected 2026-12-02 from 4.02: judge rewards for 15 rerun tasks are now mapped to the stored trials via `results/substitutions.json` (see `PROTOCOL.md`, "Judge rewards and rerun trials").

## Artifacts

- `results/bielik-11b-v3.1.json` - METHODOLOGY-format result.
- `results/bielik-11b-v3.1.jsonl.gz` - one row per task trial: `task_id`, `trial`, `score`. Trajectories/model outputs are intentionally not included; this file is the per-task/per-trial score artifact used for recomputation.
- `results/nagrody_po_podmianie.json` - post-substitution base rewards (all 134 tasks x 3 trials).
- `results/judge_rewards.json` - judge reward overrides for 21 LLM-judge tasks.
- `results/substitutions.json` - for each of the 81 rerun tasks, the full-run trial the rerun replaced, with the API 503 evidence; the 9 outage trials outside that list were rerun on 2026-12-03 (`zadania_powtorka2.txt`, `rerun_job: jobs_powtorka2`).
- `grade_liveclaw.py`, `podsumuj_liveclaw.py` - judge preparation/summary scripts (`podsumuj_liveclaw.py` produced the earlier 4.02 and does not apply the rerun mapping; `recompute_liveclaw.py` is the reference).
- `recompute_liveclaw.py` - recomputes Avg@3 and stderr from committed artifacts.
- `run.sh` - interface check/recompute helper; `--limit N` writes smoke output outside `results/`.

## Recompute

```bash
python research/benchmarks/liveclaw/recompute_liveclaw.py research/benchmarks/liveclaw
```

Expected output: `n=134 avg3=4.8502 stderr=1.0648` (and the same from `results/bielik-11b-v3.1.jsonl.gz`).

## Reproduction

Full generation requires the LiveClawBench/Harbor/OpenClaw VM setup, Fabryka API credentials,
and owner-submitted Anthropic judge batches for 21 tasks. See `PROTOCOL.md` and `vm_setup.sh`.
The committed artifacts support offline recomputation and smoke checks:

```bash
bash research/benchmarks/liveclaw/run.sh bielik-11b-v3.1 --limit 5
```

The smoke check reads committed per-task scores, recomputes the selected subset, and writes
to `out/limit/` (never `results/`).

## Slayer 1B

Slayer 1B receives `score: null` per `benchmarks/docs/methodology.md`, section 8: its
4096-token context window is below LiveClaw task requirements. The benchmark is not cut
down to fit. `SlayerLab/Slayer1B-1.09-Instruct-26.11` has ChatML tool-calling support,
so the earlier "no tool-calling/chat-template support" reason is no longer current.

## Deviations

See `PROTOCOL.md`. Main deviations: Claude Sonnet 5.5 judge via Anthropic Batches instead
of official DeepSeek-V3.2; model context 32768 vs 256k reference; 81 tasks had outage-window
trials rerun/substituted (substitution list in `zadania_powtorka.txt`); some runtime
settings were not recorded in committed artifacts and are marked unknown in result JSON.
