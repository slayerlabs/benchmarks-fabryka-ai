# Claw-Eval General (EN)

Agent evaluation on real-world personal-assistant tasks from the `general` split.

- Harness: [claw-eval/claw-eval](https://github.com/claw-eval/claw-eval) @ `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0)
- Data: [claw-eval/Claw-Eval](https://huggingface.co/datasets/claw-eval/Claw-Eval), split `general` = 161 tasks
- Metric: pass^3 (primary, percent), mean task score (secondary, percent). 3 trials per task.
- Subset: 83 EN tasks (30 mock-service + 53 sandbox); 60 ZH and 25 SERP tasks skipped. See `PROTOCOL.md`.
- Settings: greedy decoding (temperature 0.0), 3 trials, no output limit other than context window. See `PROTOCOL.md`.

## Results

| model | pass^3 (%) | stderr | n | date |
|---|---:|---:|---:|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | 2.41 | 1.68 | 83 | 2026-11-29 |
| Slayer 1B | null | | 0 | |
| LFM3-1.7B (model card) | 51.40 | | 161 | |

Slayer 1B is `null` because Claw-Eval General prompts exceed its 4096-token context window (methodology section 8: model cannot run the benchmark).

Secondary (Bielik 11B v3.1): mean task score 32.1 ± 1.9 (cluster-robust SE over 83 tasks); 2/83 tasks passed in all 3 trials.

## Deviations

- Judge: Claude Sonnet 5.5 via Anthropic Message Batches (offline) instead of the official judge, so judge-based numbers are not directly comparable with the paper/model card.
- Scope: 60 ZH and 25 SERP tasks are outside the evaluated EN subset.
- Temperature: the Bielik run used temperature 0.0; `generation_config.json` for Bielik 11B v3.1 recommends 0.3. Per methodology section 3, the model recommendation should be used first; this is recorded as a deviation. Fabryka API may not respect the temperature parameter (#372). No rerun was performed.
- Results are not directly comparable to the LFM3 card (pass^3 51.40, average 68.64) because of the judge change and 83-task EN subset.