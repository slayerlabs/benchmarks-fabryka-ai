# LiveClawBench

Agent evaluation on complex real-world assistant tasks (134 tasks, LiveClawBench).

- Harness: [Mosi-AI/LiveClawBench](https://github.com/Mosi-AI/LiveClawBench) @
  `303dc77ea8d8b6c5b6fc561348b24d13f0c4e448` (dataset `liveclawbench@0.2.0`).
- Paper: [LiveClawBench: Benchmarking LLM Agents on Complex, Real-World Assistant Tasks](https://arxiv.org/abs/2604.13072) (arXiv:2604.13072).
- Data: 134 tasks (53 easy / 58 medium / 23 hard), 10 domains, 22 mock services.
- Agent: OpenClaw via Harbor/`claw-harbor`.
- Metric: Avg@3, mean per-task score over 3 independent trials, scaled to [0, 100].
- Model: Bielik 11B v3.1 (`bielik-11b-v3.1`) through [fabryka.ai](https://fabryka.ai/platform).
- Settings: 134 tasks × 3 trials, max 8192 tokens/turn, context window 32768, VM with Docker.
  See `PROTOCOL.md`.

## Results

| model | Avg@3 | stderr | n | date | status |
|---|---:|---:|---:|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | 3.51 | 1.02 | 134 | 2026-11-30 | pending_judge |
| Slayer 1B | null |  | 0 | 2026-11-30 | not run |

> `pending_judge`: scores are computed from Harbor/verifier rewards before applying
> the LLM-judge pass for the 21 LLM-judge tasks. After judge results are applied,
> numbers will be replaced by `podsumuj_liveclaw.py`.

## Slayer 1B

Slayer 1B is not served by the Fabryka API, has no tool-calling/chat-template support
required by the OpenClaw agent harness, and its 4096-token context is below LiveClaw
task requirements. Per `research/METHODOLOGY.md`, it receives `score: null` with reason;
the benchmark is not cut down to fit.

## Deviations

See `PROTOCOL.md`. Main deviations: Claude Sonnet judge via Anthropic Batches instead
of official DeepSeek-V3.2; model context 32768 vs 256k reference; 81 trials rerun after
fabryka.ai API outage windows (substitution list in `zadania_powtorka.txt`).
