# Protocol - SWE-bench Verified (Bielik 11B v3.1)

This protocol documents the SWE-bench Verified run for Bielik 11B v3.1
(`bielik-11b-v3.1`) on the Fabryka AI API, prepared for comparison with the
LFM3-1.7B model card row (43.40, OpenCode agent). It follows
[`benchmarks/docs/methodology.md`](../../../../benchmarks/docs/methodology.md).
No model API calls or Docker image pulls were made while preparing this file.

## Sources

- Benchmark site: <https://www.swebench.com/verified> (500 human-validated
  instances).
- Official harness: [`SWE-bench/SWE-bench`](https://github.com/SWE-bench/SWE-bench)
  @ `v5.0.1`, commit `87ab1f6ced28f75ba73ca899dc759b019310944a`
  (2026-08-18). License: MIT.
- Dataset: [`SWE-bench/SWE-bench_Verified`](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified),
  split `test`, 500 rows, revision `78f471bf655a3137b2e8a75af1501690ec009ec3`
  (2026-08-16). The older mirror `princeton-nlp/SWE-bench_Verified` is at
  revision `c104f840cc67f8b6eec6f759ebc8b2693d585d4a` (2025-02-18); the Harbor
  adapter hardcodes that mirror name without a revision.
- Paper: <https://arxiv.org/abs/2310.06770>.
- Human validation and difficulty split (196 easy, 45 hard):
  <https://openai.com/index/introducing-swe-bench-verified/>.
- Execution harness: [`harbor-framework/harbor`](https://github.com/harbor-framework/harbor)
  @ `v0.27.0`, commit `96c86af3bc6d7e92f21fc771d21273be4714c8e9`
  (2026-11-21). License: Apache-2.0. The repository was previously under
  `laude-institute/harbor`.
- SWEBench adapter: built into Harbor at
  `adapters/swebench` (`swebench>=4.1.0`), with a registry dataset
  `swebench-verified@1.0` (500 tasks) pinned to `harbor-datasets` @
  `86723674f04e4209ac479d0fb75d9d9f44b4377e` (2026-03-10). The adapter README
  reports parity against the original benchmark; see its "Comparison with
  Original Benchmark (Parity)" section.
- Agent: OpenCode 1.19.6 (`npm opencode-ai`, released 2026-11-17), a Harbor
  pre-integrated agent.
- Reference model card: [`LiquidAI/LFM3-1.7B`](https://huggingface.co/LiquidAI/LFM3-1.7B),
  table "SWE-bench Verified (OpenCode) = 43.40", evaluation details
  "SWE-bench: OpenCode agent, up to 250 turns".
- Model endpoint: `https://fabryka.ai/v1`, model id `bielik-11b-v3.1`.

## Scope

- Full set: 500 tasks, split `test`, no subset and no task removed.
- Difficulty metadata: 196 easy, 45 hard (the rest medium/unlabelled per the
  OpenAI annotation release); these labels do not change the score.
- The benchmark is not cut down for a model that cannot run it.

## Execution stack

The official harness is SWE-bench v5.0.1. The run uses Harbor v0.27.0 with
Harbor's SWEBench Verified adapter/dataset instead of invoking
`swebench eval verified` directly, because Harbor provides the OpenCode agent
that the LFM3 card names and because the adapter is the supported integration
for agents. This is a harness deviation even though the adapter is
parity-validated.

Each Harbor task is a prebuilt SWE-bench Docker image
(`swebench/sweb.eval.x86_64.<repo>_1776_<repo>-<pr>:latest`), with the issue
text as `instruction.md`. The agent edits `/testbed`; the verifier applies the
test patch, runs the repository's test command, and writes reward 1 or 0 to
`/logs/verifier/reward.txt`. The parser in `tests/test.sh` pins
`swebench==4.0.3`, while the adapter package requires `swebench>=4.1.0` and the
official harness is v5.0.1; this is the snapshot's grading stack and is
recorded as a deviation.

## Task and metric

- Task: given the issue text and the repository at `base_commit`, produce a
  working-tree change. Tests are hidden from the agent.
- Resolved: all `FAIL_TO_PASS` tests pass and all `PASS_TO_PASS` tests pass.
- Metric: **% resolved (pass@1)**, `100 * resolved / n`, `n` = scored tasks
  (499 of 500 here; see "Grading and summary").
- Standard error: per-task rewards `x_i` in {0, 1}:

  ```
  p      = sum(x_i) / n
  stderr = 100 * sqrt(p * (1 - p) / n)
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
| Temperature | 0.6 | LFM3 card setting; deviation: Bielik's own `generation_config.json` sets temperature 0.3 (methodology section 3) |
| top_p | 0.95 | same |
| Bielik `generation_config.json` (pinned revision) | temperature 0.3 only; top_p not set (neutral 1.0) | `speakleash/Bielik-11B-v3.1-Instruct` at the pinned revision, as recorded in `research/benchmarks/ifbench/README.md`; the Bielik card lists no evaluation settings. Methodology section 3 requires the model's own recommendation first, so 0.6/0.95 above is a deviation from the Bielik setting, taken from the LFM3 card instead (see run.sh) |
| Context window | 32768 tokens | Fabryka/Bielik limit |
| Output cap per turn | 8192 tokens | **our choice** to leave prompt room; LFM3 card uses no separate cap |
| Attempts | 1 | pass@1, official SWE-bench protocol |
| Parallel trials | 6 | Fabryka account concurrency limit; configurable with `--concurrency` |
| Timeout multiplier | 1.0 | `TIMEOUT_MULTIPLIER`; scales both task timeouts |
| Agent timeout | 3000 s per task | [Harbor dataset `task.toml`](https://github.com/laude-institute/harbor-datasets/blob/86723674f04e4209ac479d0fb75d9d9f44b4377e/datasets/swebench-verified/django__django-15098/task.toml) |
| Verifier timeout | 3000 s per task | same `task.toml` |
| Task container | 1 CPU, 4 GB RAM, 10 GB storage, no GPU | same `task.toml` |
| Host | x86_64 Linux, Docker, >=120 GB free disk, >=16 GB RAM, >=8 cores | [official SWE-bench minimum](https://github.com/SWE-bench/SWE-bench) |
| Retries | 2 for infrastructure errors | Harbor `--max-retries`; failed tests are not retried |
| Judge | none | unit tests only; no external LLM judge API |

## Grading and summary

Harbor's SWE-bench verifier runs the official test parser and writes a per-task
reward. `recompute_swebench.py` reads per-task rewards from
`results/bielik-11b-v3.1.jsonl.gz`, computes `% resolved` and the binomial
standard error, and writes a JSON summary. It can also read a Harbor job
`result.json` as a fallback source.

The full 500-task run produced 1 resolved task. Two trials raised infrastructure
exceptions and were retried: `sphinx-doc__sphinx-7454` (`NonZeroAgentExitCodeError`)
re-ran cleanly and scored 0; `scikit-learn__scikit-learn-14710` hit
`VerifierTimeoutError` three times (3000 s, 3000 s, then 6000 s with
`--timeout-multiplier 2.0`) and is stored with `unscored: true`. The raw
recompute of the committed per-task file is `0.2004%` pass@1 (1 resolved),
binomial stderr `0.2002%`, `n = 499`. The published status is `not run`
(score: null) per methodology section 8: deviation 10 below attributes the
near-absent tool use to our agent-integration setup, so this raw score must
not enter a results table as a model score, and a `--limit 5` smoke run has
not been run yet. A corrected rerun requires a limit-5 smoke run showing
recognised tool calls first.

## Deviations from the LFM3-1.7B card

1. **Context window**: 32768 (Bielik/Fabryka) vs 262144 in the LFM3 card. This
   is the largest deviation and can change both task success and prompt
   truncation/compaction behaviour.
2. **Output cap**: 8192 tokens per turn; the LFM3 card says "no output limit
   other than the context length". A hard cap is needed because the Bielik
   context is only 32768; long patches may be truncated.
3. **Serving stack and precision**: Fabryka AI API (precision, batching,
   backend unknown), whereas the LFM3 card used vLLM BF16 at full context in the LFM3 card.
4. **OpenCode version**: 1.19.6 here; the LFM3 card does not record a version.
5. **Harness wrapper**: Harbor v0.27.0 + SWEBench adapter instead of the exact harness
   used for the LFM3 card (not stated). Harbor's adapter is parity-validated but
   not identical to a direct official-harness run.
6. **Dataset provenance**: the Harbor registry snapshot was generated
   2026-03-10; the current Hugging Face dataset revision is 2026-08-16. The
   snapshot does not record the dataset revision it was generated from.
7. **Grading library**: the snapshot's parser pins `swebench==4.0.3`, while the
   official harness is v5.0.1 and the adapter dependency is `>=4.1.0`.
8. **Turn semantics**: OpenCode `steps=250` counts model steps; the LFM3 card's
   "turns" may count a different unit. Subagent steps may or may not count.
9. **Retries**: infrastructure errors can be retried up to 2 times. A trial
   that times out may be scored or retried depending on Harbor's error
   classification; this is recorded in the job logs.
10. **Tool use**: in the committed per-task file only 11 of 500 trials contain
    recognised tool calls (35 calls in total); 81 of the remaining trials
    contain shell commands written as a code block in the answer text instead
    of tool calls, and 3 trials contain tool-call markup written as plain
    text. The same model under the Claw-Eval harness (PR #373) emits
    structured tool calls in most traces, and a direct API test with
    `tool_choice` set returned correct `tool_calls`. Per the diagnosis of the
    same stack on SWE-bench Multilingual (PR #377, `DIAGNOZA_377.md`), this
    near-absent tool use is attributed to our agent-integration setup (the
    Harbor/OpenCode/Fabryka request path), not established as model behaviour;
    that is why the published status is `not run` rather than a score (see
    "Grading and summary"). The single resolved trial is one of the 11 trials
    with tool calls.

These deviations mean the Bielik score is **not directly comparable** to the
LFM3-1.7B 43.40 without qualification.

## Unknown / not recorded

- Exact OpenCode version and harness wrapper used for the LFM3 card.
- Exact LFM3 per-turn output limit for SWE-bench (card says context-only).
- Bielik precision, quantization, serving backend, batching and hardware on
  Fabryka.
- Whether Fabryka's OpenAI-compatible endpoint accepts `temperature`/`top_p`
  and OpenAI-style tool calls for `bielik-11b-v3.1`; the 10-task smoke run and
  the full run exercised this endpoint. A separate direct API test
  (`tool_choice` set to `auto` and `required`) returned correct `tool_calls`.

## Smoke run settings (10 tasks)

These are the settings recorded for the 10-task smoke run (output not committed);
full-run numbers are in `README.md` and `results/bielik-11b-v3.1.json`.

| setting | value | note |
|---|---|---|
| Harness | Harbor 0.27.0 | SWEBench `swebench-verified@1.0` adapter |
| Agent | OpenCode 1.19.6 | Harbor pre-integrated agent |
| Provider | `fabryka` | Fabryka AI, `https://fabryka.ai/v1` |
| Concurrency | 6 | Fabryka account concurrency limit |
| Temperature | 0.6 | OpenCode agent/model config |
| top_p | 0.95 | OpenCode agent/model config |
| Context window | 32768 tokens | model `limit.context` |
| Output cap per turn | 8192 tokens | model `limit.output` |
| Model steps | up to 250 | OpenCode `agent.build.steps` |
