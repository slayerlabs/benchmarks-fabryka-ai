# Protocol - Claw-Eval General (EN)

This protocol pins the evaluation of Claw-Eval General for Bielik 11B v3.1 on the
Fabryka AI API. It follows `benchmarks/docs/methodology.md` and the harness at
`claw-eval/claw-eval` @ `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0).

## Subset
- Split: `general` = 161 tasks = 101 EN + 60 ZH (task directories prefixed `T`).
- This run covers **83 EN tasks**: the 60 ZH tasks are out of scope for the EN card
  and the 18 EN SERP tasks (`web_real` / `web_real_injection`) are skipped
  (no `SERP_DEV_KEY`, cost unknown). See `tasks_serp_25.txt` (25 SERP tasks, 7 of them ZH).
- Of the 83: 30 mock-service-only tasks and 53 tasks requiring a sandbox
  (Docker).
- Task id lists: `tasks_en_83.txt`, `tasks_en_mock_30.txt`,
  `tasks_en_sandbox_53.txt`, `tasks_serp_25.txt`.
- Primary metric: pass^3 (a task counts only if all 3 trials pass).
- Secondary metric: mean task score (0-1).

## Settings (pinned)
- Decoding: greedy (temperature 0.0), 3 trials per task. Deviation: Bielik `generation_config.json` recommends temperature 0.3 (methodology section 3); 0.0 was used in the completed run and is recorded here. Fabryka API may not respect the temperature parameter (#372).
- Harness: `claw-eval batch --config <cfg> --trials 3` (mock tasks directly;
  sandbox tasks via `--sandbox` on a VM).
- Max turns / timeout: from each task.yaml (`max_turns`, `timeout_seconds`), unchanged.
- No output limit other than the context window (32768 for Bielik).
- Mock services run locally; no real web search.
- Same settings for every model.

## Models
- Bielik 11B v3.1: `bielik-11b-v3.1` via `https://fabryka.ai/v1` (context 32768).
- Slayer 1B: `score: null`, `n: 0`. Claw-Eval General prompts exceed Slayer's 4096-token context window, so the model cannot run the benchmark (methodology section 8). The benchmark is not cut down to fit the model.

## Judge (deviation)
- Official harness uses gemini-3-flash. This run uses **Claude Sonnet 5.5
  (`claude-sonnet-5-5`) via the Anthropic Message Batches API** ($1 / $5 per 1M
  tokens). Rationale: owner decision, documented deviation (precedent:
  `research/benchmarks/hle/`).
- Trials run with `--no-judge`; judging is performed offline from saved traces
  by `grade_batches.py`, which rebuilds each judge request with the same system
  prompt, user content and parameters as `graders/llm_judge.py` and submits them
  through Anthropic Message Batches. Results are applied back per `custom_id`.
- Returned model id is verified to start with the configured model id; a mismatch
  aborts the run.

## Standard errors
- pass^3 is 0/1 per task -> SE = sqrt(p*(1-p)/n) with n = 83 (percent scale).
- Mean task score: tasks are clusters (3 trials per task) -> cluster-robust SE
  over the 83 task clusters.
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
  VM. See `HARNESS_PATCHES.md` for the local harness patches used in this run.

## Reference results
- LFM3-1.7B (model card): average 68.64, pass^3 51.40 (greedy, 3 trials).
- Bielik 11B v3.1: results in `results/bielik-11b-v3.1.json` and `README.md`.
- Slayer 1B: `score: null`, `n: 0` because of the 4096-token context window.

## Deviations
- SERP: 25 tasks (18 EN, 7 ZH) use `web_real` / `web_real_injection` and are skipped.
- Judge: Claude Sonnet 5.5 via Batches instead of gemini-3-flash; judge-based numbers are not directly comparable with the paper.
- Temperature: Bielik `generation_config.json` recommends 0.3 (methodology section 3), but the completed run used temperature 0.0. Fabryka API may not respect the temperature parameter (#372). No rerun was performed.
- Docker: required for 53 sandbox tasks; run on a VM, not the laptop.
- No judge during trials (`--no-judge`); grading offline.
- Harness: local claw-eval patches described in `HARNESS_PATCHES.md`.
- Results are not directly comparable to the LFM3 card (pass^3 51.40, average 68.64) because of the judge change and 83-task EN subset.