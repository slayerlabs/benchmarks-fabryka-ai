# Claw-Eval General (EN)

Agent evaluation on real-world personal-assistant tasks (161 tasks, `general` split).

- Harness: [claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) @
  `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0)
- Data: [claw-eval/Claw-Eval](https://huggingface.co/datasets/claw-eval/Claw-Eval), split `general` = 161 tasks.
- Metric: pass^3 (primary), mean task score (secondary). 3 trials per task, greedy decoding.
- R3 subset: 83 EN tasks (30 mock + 53 sandbox; 60 ZH and 25 SERP skipped). See `PROTOCOL.md`.
- Settings: see `PROTOCOL.md`. vLLM/OpenAI-compatible endpoint, no output limit other than context.

## Results

| model | score | stderr | n | date |
|---|---|---|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) |  |  | 83 |  |
| Slayer 1B | null |  | 0 |  |
| LFM3-1.7B (model card) | 68.64 |  | 161 |  |

## Deviations
See `PROTOCOL.md`: judge is Claude Sonnet 5.5 via Batches (not gemini-3-flash);
136 of 161 tasks (25 SERP skipped); results not directly comparable to the
LFM3 card (68.64 / 51.40).