# Protocol — Claw-Eval General (R2, EN)

This protocol pins the evaluation of Claw-Eval General for Bielik 11B v3.1 on the
Fabryka AI API. It follows `research/METHODOLOGY.md` and the harness at
`claw-eval/claw-eval` @ `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0).

## Subset
- Split: `general` = 161 tasks (task directories prefixed `T` in the harness).
- R2 runs on **136 tasks**: the 25 tasks using `web_real` / `web_real_injection`
  (SERP) are skipped (no `SERP_DEV_KEY`, cost unknown). See `tasks_serp_25.txt`.
- Of the 136: 61 mock-service-only tasks and 75 tasks requiring a sandbox
  (Docker). Overlap note: 5 of the 25 SERP tasks also require a sandbox, so the
  harness totals are 80 sandbox / 61 mock-only / 25 SERP out of 161.
- Task id lists: `tasks_136.txt`, `tasks_mock_61.txt`, `tasks_sandbox_75.txt`,
  `tasks_serp_25.txt`.
- Primary metric: pass^3 (a task counts only if all 3 trials pass).
- Secondary metric: mean task score (0-1).

## Settings (pinned)
- Decoding: greedy (temperature 0.0), 3 trials per task.
- Harness: `claw-eval batch --config <cfg> --trials 3` (mock tasks directly;
  sandbox tasks via `--sandbox` on a VM).
- Max turns / timeout: from each task.yaml (`max_turns`, `timeout_seconds`), unchanged.
- No output limit other than the context window (32768 for Bielik).
- Mock services run locally; no real web search.
- Same settings for every model.

## Models
- Bielik 11B v3.1: `bielik-11b-v3.1` via `https://fabryka.ai/v1` (context 32768).
- Slayer 1B: not served by the Fabryka API and its initial prompt (4498-9720 tokens)
  exceeds its 4096 context in all 161 tasks. Per METHODOLOGY, Slayer gets
  `score: null` with reason; the benchmark is not cut down to fit.

## Judge (deviation)
- Official harness uses gemini-3-flash. R2 uses **Claude Sonnet 5.5
  (`claude-sonnet-5-5`) via the Anthropic Message Batches API** ($1 / $5 per 1M
  tokens). Rationale: owner decision, documented deviation (precedent:
  `research/api-benchmarks/hle/`).
- Trials run with `--no-judge`; judging is performed offline from saved traces
  by `grade_batches.py`, which rebuilds each judge request with the same system
  prompt, user content and parameters as `graders/llm_judge.py` and submits them
  through Anthropic Message Batches. Results are applied back per `custom_id`.
- Returned model id is verified to start with the configured model id; a mismatch
  aborts the run.

## Standard errors
- pass^3 is 0/1 per task -> SE = sqrt(p*(1-p)/n) with n = 136 (percent scale).
- Mean task score: tasks are clusters (3 trials per task) -> cluster-robust SE
  over the 136 task clusters.
- Every comparison reports SE and a verdict (tools/liczby.py thresholds).

## Infrastructure errors
- An API/network failure is retried (up to 3 times in the harness); a task that
  cannot complete after retries is marked errored and re-run, never scored as zero.
- Context overflow is not truncated; with >50% overflow the model score is `null`.

## Cost
- Cap 3 USD total (VM + judge). Judge estimate gate: if the estimated batch cost
  exceeds 2.5 USD, `grade_batches.py` stops before sending.
- VM: vast.ai, `vms_enabled=true`, ~0.10 USD/h, 8+ cores; no API keys on the VM.

## Architecture (keys)
- Agent loop, mock services and judging all run on the laptop. Only Docker sandbox
  containers run on the VM, reached through `DOCKER_HOST=ssh://root@<vm>`.
- The sandbox container runs only the sandbox HTTP server; it does not call the
  mock services or any model API, so no Fabryka/Anthropic keys need to be on the
  VM. See `POSTEP.md` (R2, step 1) and `RAPORT_CLAW_EVAL_R2.md`.

## Reference results
- LFM3-1.7B (model card): average 68.64, pass^3 51.40 (greedy, 3 trials).
- Bielik and Slayer: to be filled after the full run.

## Deviations
- SERP: 25 tasks use `web_real` / `web_real_injection` and are skipped.
- Judge: Claude Sonnet 5.5 via Batches instead of gemini-3-flash.
- Docker: required for 75 sandbox tasks; run on a VM, not the laptop.
- No judge during trials (`--no-judge`); grading offline.
- Results are not directly comparable to the LFM3 card (68.64 / 51.40) because
  of the judge change and the 136-task subset.