# Protocol - SWE-bench Multilingual (Bielik 11B v3.1)

This protocol documents the SWE-bench Multilingual run for Bielik 11B v3.1
(`bielik-11b-v3.1`) on the Fabryka AI API, prepared for comparison with the
LFM3-1.7B model card row (23.00, OpenCode agent). It follows
[`benchmarks/docs/methodology.md`](../../../../benchmarks/docs/methodology.md).
No model API calls or Docker image pulls were made while preparing this file.

## Sources

- Benchmark site: <https://www.swebench.com/multilingual> (300 instances,
  42 repositories, 9 languages).
- Official harness: [`SWE-bench/SWE-bench`](https://github.com/SWE-bench/SWE-bench)
  @ `v5.0.1`, commit `87ab1f6ced28f75ba73ca899dc759b019310944a`.
  License: MIT.
- Dataset: [`SWE-bench/SWE-bench_Multilingual`](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual),
  split `test`, 300 rows.
- Execution harness: [`harbor-framework/harbor`](https://github.com/harbor-framework/harbor)
  @ `v0.27.0`, commit `96c86af3bc6d7e92f21fc771d21273be4714c8e9`.
  License: Apache-2.0.
- SWEBench adapter: built into Harbor at `adapters/swebench`, with a registry
  dataset `swebench_multilingual@1.0` (300 tasks) pinned to `harbor-datasets`
  @ `61366953049fd63a7dff54f67193bf39f5d1cde6`.
- Agent: OpenCode 1.19.6 (`npm opencode-ai`), a Harbor pre-integrated agent.
- Reference model card: [`LiquidAI/LFM3-1.7B`](https://huggingface.co/LiquidAI/LFM3-1.7B),
  table "SWE-bench Multilingual = 23.00", evaluation details
  "SWE-bench: OpenCode agent, up to 250 turns".
- Model endpoint: `https://fabryka.ai/v1`, model id `bielik-11b-v3.1`.

## Scope

- Full set: 300 tasks, split `test`, no subset and no task removed.
- Languages: C, C++, Go, Java, JavaScript, TypeScript, PHP, Ruby, Rust.
- The benchmark is not cut down for a model that cannot run it.

## Execution stack

The official harness is SWE-bench v5.0.1. The run uses Harbor v0.27.0 with
Harbor's SWEBench Multilingual adapter/dataset instead of invoking the official
harness directly, because Harbor provides the OpenCode agent that the LFM3 card
names and because the adapter is the supported integration for agents. This is
a harness deviation even though the adapter is parity-validated.

Each Harbor task is a prebuilt SWE-bench Multilingual Docker image, with the
issue text as `instruction.md`. The agent edits the repository; the verifier
applies the test patch, runs the repository's test command, and writes reward
1 or 0 to `/logs/verifier/reward.txt`.

## Task and metric

- Task: given the issue text and the repository at `base_commit`, produce a
  working-tree change. Tests are hidden from the agent.
- Resolved: all `FAIL_TO_PASS` tests pass and all `PASS_TO_PASS` tests pass.
- Metric: **% resolved (pass@1)**, `100 * resolved / n`, `n = 300` in the full
  run and `n = 299` scored after the one unscored API rejection. These counts
  describe the raw committed per-task file; the published Bielik row is
  `not run` with `score: null` (see "Grading and summary" below).
- Standard error: per-task rewards `x_i` in {0, 1}:

  ```
  p      = sum(x_i) / n
  stderr = 100 * sqrt(p * (1 - p) / n)
  ```

  With zero resolved tasks `p = 0`, so the binomial stderr is exactly zero by
  construction. The report therefore also states the 95% Wilson score interval
  upper bound, `z = 1.959964`, `n = 299`:

  ```
  upper = z^2 / (n + z^2) = 1.27%
  ```

  The general per-task form for non-0/1 rewards is `100 * sd / sqrt(n)`.
  With one attempt per task there is no within-task clustering; a
  multi-attempt variant would cluster by task.

## Settings

| setting | value | source / note |
|---|---|---|
| Model | `bielik-11b-v3.1` | Fabryka AI API |
| Endpoint | `https://fabryka.ai/v1` | OpenAI-compatible chat completions |
| Agent | OpenCode 1.19.6 | pinned by `run.sh`; LFM3 card does not name a version |
| Model steps | 250 per task | [LFM3 card](https://huggingface.co/LiquidAI/LFM3-1.7B) "up to 250 turns"; enforced with OpenCode v1 `agent.build.steps` |
| Temperature | 0.6 | LFM3 card default for evaluations not listed separately |
| top_p | 0.95 | same |
| Bielik `generation_config.json` (pinned revision) | temperature 0.3 only; top_p not set (neutral 1.0) | `speakleash/Bielik-11B-v3.1-Instruct` at the pinned revision, as recorded in `research/benchmarks/ifbench/README.md`; the Bielik card lists no evaluation settings. Methodology section 3 requires the model's own recommendation first, so 0.6/0.95 above is a deviation from the Bielik setting, taken from the LFM3 card instead (see run.sh) |
| Context window | 32768 tokens | Fabryka/Bielik limit |
| Output cap per turn | 8192 tokens | **our choice** to leave prompt room; LFM3 card uses no separate cap |
| Attempts | 1 | pass@1, official SWE-bench protocol |
| Parallel trials | 6 | configured; the Fabryka account advertised concurrency 4 (see below) |
| Timeout multiplier | 1.0 | `TIMEOUT_MULTIPLIER`; scales both task timeouts |
| Agent timeout | 3000 s per task | Harbor dataset `task.toml` |
| Verifier timeout | 3000 s per task | same `task.toml` |
| Task container | 1 CPU, 4 GB RAM, 10 GB storage, no GPU | Harbor dataset `task.toml` |
| Host | x86_64 Linux, Docker, >=120 GB free disk, >=16 GB RAM, >=8 cores | official SWE-bench minimum |
| Retries | 2 for infrastructure errors | Harbor `--max-retries`; failed tests are not retried |
| Judge | none | unit tests only; no external LLM judge API |

## Fabryka account concurrency limit

The Fabryka API response header `x-fabryka-account-concurrency-limit: 4` was
observed for this account. The run was configured with concurrency 6, so the
excess in-flight requests were rejected by the API and retried by OpenCode.
This is an operational deviation, not a change to the task definition or the
metric. It may affect wall-clock time and transient error counts but not the
pass/fail grading of a completed trial.

## Grading and summary

Harbor's SWE-bench verifier runs the official test parser and writes a per-task
reward. `recompute_swebench.py` reads per-task rewards from
`results/bielik-11b-v3.1.jsonl.gz`, skips rows with `unscored: true`, computes
`% resolved`, the binomial standard error, and the 95% Wilson upper bound, and
writes a JSON summary. It can also read a Harbor job `result.json` as a
fallback source.

The full 300-task run produced 0 resolved tasks. One trial,
`fastlane__fastlane-19207`, raised `NonZeroAgentExitCodeError` in the full run
and again in `out_ml_retry1`: the Fabryka API returned HTTP 400
`{"error":{"message":"The model rejected this request",
"type":"invalid_request_error"}}` for that request. This is an API-side
rejection, not a model answer, so the task is stored with `unscored: true`,
`reward: null`, `retried: true`, `attempts: 2` and an `exception` description.
Raw recompute of the committed file gives `0.0000%` pass@1, binomial stderr
`0.0000%`, 95% Wilson upper bound `1.2685%`, `n = 299`. The published status is
nevertheless **`not run`** (`score: null`, `stderr: null`, `n: null` in
`results/bielik-11b-v3.1.json`, reason "agent-setup failure: 92% of trials
made no tool call; see `DIAGNOZA_377.md`"): the diagnosis attributes the
near-absent tool use to our agent-integration setup, so this raw 0/299 must
not enter a results table as a model score. A corrected rerun is gated on a
limit-5 smoke run showing recognised tool calls (see `DIAGNOZA_377.md`).

## Deviations from the LFM3-1.7B card

1. **Context window**: 32768 (Bielik/Fabryka) vs full context in the LFM3 card.
   This is the largest deviation and can change both task success and prompt
   truncation/compaction behaviour.
2. **Output cap**: 8192 tokens per turn; the LFM3 card says "no output limit
   other than the context length". A hard cap is needed because the Bielik
   context is only 32768; long patches may be truncated.
3. **Serving stack and precision**: Fabryka AI API (precision, batching,
   backend unknown), whereas the LFM3 card used a local vLLM BF16 stack.
4. **OpenCode version**: 1.19.6 here; the LFM3 card does not record a version.
5. **Harness wrapper**: Harbor v0.27.0 + SWEBench adapter instead of the exact
   harness used for the LFM3 card (not stated). Harbor's adapter is
   parity-validated but not identical to a direct official-harness run.
6. **Dataset provenance**: the Harbor registry snapshot is pinned to
   `harbor-datasets` @ `61366953049fd63a7dff54f67193bf39f5d1cde6`; the
   Hugging Face dataset revision is not recorded.
7. **Turn semantics**: OpenCode `steps=250` counts model steps; the LFM3 card's
   "turns" may count a different unit. Subagent steps may or may not count.
8. **Concurrency**: configured 6, account header advertised 4; excess requests
   were rejected and retried by OpenCode.
9. **Retries**: infrastructure errors can be retried up to 2 times. The single
   `fastlane__fastlane-19207` API rejection persisted and is unscored, not a
   wrong answer.
10. **Tool use**: only 23/300 trials contain recognised tool calls (75 calls);
    80 of the 277 trials without recognised calls contain shell commands
    written as a code block in the answer text, and 4 trials contain tool-call
    markup as plain text. The same stack shows the same pattern on
    SWE-bench Verified, while the same model under the Claw-Eval harness
    emits structured tool calls in most traces. `DIAGNOZA_377.md` gives the
    counts and the verdict: an agent-integration configuration error on our
    side, so this 0/299 must not enter a results table until a corrected
    run (limit-5 smoke first) reproduces tool use. The published Bielik row
    is therefore marked `not run` with `score: null` (methodology section 8),
    with the reason recorded in `results/bielik-11b-v3.1.json`.

These deviations mean the Bielik score is **not directly comparable** to the
LFM3-1.7B 23.00 without qualification.

## Unknown / not recorded

- Exact OpenCode version and harness wrapper used for the LFM3 card.
- Exact LFM3 per-turn output limit for SWE-bench Multilingual (card says
  context-only).
- Bielik precision, quantization, serving backend, batching and hardware on
  Fabryka.
- The Hugging Face dataset revision behind the Harbor registry snapshot.
- Whether Fabryka's OpenAI-compatible endpoint accepts `temperature`/`top_p`
  and OpenAI-style tool calls for `bielik-11b-v3.1`; the full run exercised
  this endpoint.

## Security

- `FABRYKA_API_KEY` is read only from the environment; `run.sh` passes
  `--api-key-name FABRYKA_API_KEY` (name only, never the secret value).
- `opencode_config` uses `{env:FABRYKA_API_KEY}`; no key is written to disk.
- Do not commit logs or trajectories without a secrets review.
