# Claw-Eval General (EN)

Agent evaluation on real-world personal-assistant tasks (161 tasks, `general` split).

- Harness: [claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) @
  `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0)
- Data: [claw-eval/Claw-Eval](https://huggingface.co/datasets/claw-eval/Claw-Eval), split `general` = 161 tasks.
- Metric: pass^3 (primary), mean task score (secondary). 3 trials per task, greedy decoding.
- Settings: see `PROTOCOL.md`. vLLM/OpenAI-compatible endpoint, no output limit other than context.

## Results

| model | score | stderr | n | date |
|---|---|---|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) |  |  |  |  |
| Slayer 1B | null |  | 0 |  |
| LFM3-1.7B (model card) | 68.64 |  |  |  |

## Deviations
See `PROTOCOL.md`.
"