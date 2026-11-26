# Protocol — Claw-Eval General (EN)

This protocol pins the evaluation of Claw-Eval General for Bielik 11B v3.1 and Slayer 1B on the Fabryka AI API.
It follows `research/METHODOLOGY.md` and the harness at
`claw-eval/claw-eval` @ `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0).

## Subset
- Split: `general` = 161 tasks (task directories prefixed `T` in the harness).
- Primary metric: pass^3 (a task counts only if all 3 trials pass).
- Secondary metric: mean task score (0-1).

## Settings (pinned)
- Decoding: greedy (temperature 0.0), 3 trials per task.
- Harness: `claw-eval batch --config <cfg> --sandbox --trials 3`.
- Max turns / timeout: from each task.yaml (`max_turns`, `timeout_seconds`), unchanged.
- No output limit other than the context window (32768 for Bielik).
- Mock services run locally; real web tasks use `web_real` (SERP_DEV_KEY) — see Deviations.
- Same settings for every model.

## Models
- Bielik 11B v3.1: `bielik-11b-v3.1` via `https://fabryka.ai/v1` (context 32768).
- Slayer 1B: not served by the Fabryka API and its initial prompt (4498-9720 tokens) exceeds its 4096 context in all 161 tasks.
  Per METHODOLOGY, Slayer gets `score: null` with reason; the benchmark is not cut down to fit.

## Judge (two variants, owner decision)
- Variant A (official): Gemini 3 Flash (README: "we use gemini-3-flash in general ... tasks") via Google API — paid.
- Variant B (alternative): Claude Sonnet 5.5 via Message Batches ($1/$5 per 1M tokens) — paid, as in HLE.
- Both are documented deviations until the owner decides. No paid calls are made in preparation.

## Standard errors
- pass^3 is 0/1 per task -> SE = sqrt(p*(1-p)/n) with n = 161 (on the percent scale).
- Mean task score: tasks are clusters (3 trials per task) -> cluster-robust SE over the 161 task clusters.
- Every comparison reports SE and a verdict (tools/liczby.py thresholds).

## Infrastructure errors
- An API/network failure is retried (up to 3 times in the harness); a task that cannot complete after retries is marked
  errored and re-run, never scored as zero.
- Context overflow is not truncated; with >50% overflow the model score is `null`.

## Reference results
- LFM3-1.7B (model card): average 68.64, pass^3 51.40 (greedy, 3 trials).
- Bielik and Slayer: to be filled after the full run.

## Deviations
- SERP: 25 tasks use `web_real`/`web_real_injection`. Proposed to skip them (no SERP_DEV_KEY, cost unknown) and run on 136 tasks;
  owner decision. If run, each task uses up to 20 searches (MAX_SEARCHES).
- Docker: required for 80 tasks with sandbox files; without Docker only 61 mock-service tasks run. Owner must enable Docker on D:
  or rent a CPU machine (harness README offers one).
- No judge during preparation (dry run used `--no-judge`).
"