# Progress log — Claw-Eval General (EN)

Step-by-step record of preparation work for card #283 (research/claw-eval-general).

## Step 1 — Read methodology and conventions
- Read `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `research/README.md`, `research/METHODOLOGY.md`.
- METHODOLOGY (api-benchmarks) requires per benchmark dir: `README.md`, `run.sh`, `results/<model-id>.json`, `results/<model-id>.jsonl.gz`.
- Common core rules applied: same protocol for every model, infrastructure errors != zeros, no context truncation (>50% overflow -> `score: null`), number gate + SE + verdict on every comparison.

## Step 2 — Harness on laptop without Docker
- Cloned `claw-eval/claw-eval` to `D:/VPS/fabryka/bench/_claw_src`, checked out `5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0).
- Installed in venv `D:/VPS/fabryka/bench/_claw_venv` (Python 3.12).
- No-sandbox mode: `claw-eval run` without `--sandbox` uses mock services via `ServiceManager` and grades locally; no Docker needed.
- Split selection: task directories prefixed `T` = general (161 tasks); `M` = multimodal (101); `C` = multi_turn (38).
- Model config: YAML `model:` block (`api_key`, `base_url`, `model_id`, `context_window`, `extra_body`) + `judge:` block; OpenAI-compatible.
- pass^3: `compute_pass_hat_k(trial_scores, k=trials)` over N trials; average = mean trial score. Primary metric pass^3 (all 3 trials pass).
- Judge: `graders/llm_judge.py` LLMJudge (gemini or OpenAI-compat), methods evaluate / evaluate_actions / evaluate_visual; 150 judge calls per full trial set (161 tasks).
- SERP: 25 general tasks use `web_real`/`web_real_injection` service (real search via SERP_DEV_KEY). 80 tasks require sandbox files (Docker). 61 tasks run on mock services only.

## Step 3 — Models via Fabryka API
- `GET https://fabryka.ai/v1/models`: Bielik `bielik-11b-v3.1` (context 32768); `basal-2.0-max` (typed-decision, not an agent model). Slayer 1B is NOT served (no id).
- Tool calling: endpoint returns `tool_calls` for Bielik (tested with forced tool_choice) -> supported.

## Step 4 — Context
- Tokenizers: Bielik `speakleash/Bielik-11B-v3.1-Instruct` @ `d6e755d356ad418d0f0e30b8c428db267415ddb9`; Slayer `SlayerLab/Slayer1B-1.08` @ `5f854a0cc7160594d54d1788d37a44e8ebabe16c` (tokenizer.json).
- Initial prompt = system (with sandbox tools) + tools JSON + user query, templated with Bielik chat template; Slayer counted as raw +1.
- Result: Bielik 5916-10353 tokens, 0/161 over 32768. Slayer 4498-9720 tokens, 161/161 over 4096.
- Per METHODOLOGY rule (>50% overflow -> `score: null`): Slayer 1B gets `score: null` without running.

## Step 5 — Dry run
- Ran 3 mock-service general tasks (T106, T108, T110) with Bielik via Fabryka API, 1 trial, greedy (temp 0), no judge, no sandbox.
- Traces saved under `D:/VPS/fabryka/bench/_claw_runs/traces/`.
- Model calls tools and mock services respond; no format errors. Task scores 0.20 (no judge) as expected for smoke.

## Step 6 — Cost and time (no paid calls made)
- Judge calls: 150 per model per trial set (161 tasks); 450 for Bielik (3 trials). Slayer not run.
- Judge tokens (est.): ~3000 input + ~100 output per call -> 450 calls * 3.1k = ~1.4M input, 45k output for Bielik.
- Gemini 3 Flash pricing (Google, 2026-10-27): $0.50/1M input, $3.00/1M output -> ~$0.70 + $0.14 = ~$0.84 for Bielik; ~$1.68 if both models ran.
- Claude Sonnet 5.5 via Batches ($1/$5 per 1M) alternative: ~$1.40 + $0.23 = ~$1.63 for Bielik.
- SERP: 25 web_real tasks; propose skipping (no SERP_DEV_KEY; cost unknown) -> run on 136 tasks; owner decision.
- Time: ~161 tasks * 3 trials at concurrency 16, ~20-30s/task -> roughly 10-15 minutes for Bielik (API Fabryka).

## Step 7 — Protocol and README skeleton
- Created `PROTOCOL.md` and `README.md` (empty results table).

## Step 8 — Docker preparation for owner
- See RAPORT_CLAW_EVAL_R1.md.

STATUS=GOTOWE
"