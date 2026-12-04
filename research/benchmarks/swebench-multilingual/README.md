# SWE-bench Multilingual

SWE-bench Multilingual evaluation for Bielik 11B v3.1, prepared for the
CodeSOTA/claw-eval `research/benchmarks/` layout. It contains the protocol,
interfaces, recomputation tooling, and the committed per-task results.

- Benchmark: [SWE-bench Multilingual](https://www.swebench.com/multilingual),
  300 tasks across 42 repositories and 9 languages (C, C++, Go, Java,
  JavaScript, TypeScript, PHP, Ruby, Rust).
- Official harness: [SWE-bench/SWE-bench](https://github.com/SWE-bench/SWE-bench)
  @ `v5.0.1` (`87ab1f6ced28f75ba73ca899dc759b019310944a`).
- Dataset: [SWE-bench/SWE-bench_Multilingual](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual),
  split `test`, 300 rows.
- Execution harness: [harbor-framework/harbor](https://github.com/harbor-framework/harbor)
  @ `v0.27.0`, SWEBench adapter, dataset `swebench_multilingual@1.0`
  (`harbor-datasets` @ `61366953049fd63a7dff54f67193bf39f5d1cde6`).
- Agent: OpenCode 1.19.6 via Harbor.
- Metric: **% resolved (pass@1)**, with binomial/per-task standard error.

## Results

| model | how it runs | % resolved | stderr | n | date | status |
|---|---|---:|---:|---:|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | Fabryka AI API via Harbor/OpenCode on Docker VM | 0.00 | 0.00 | 299 | 2026-12-03 | final |
| LiquidAI LFM3-1.7B (model card) | OpenCode, up to 250 turns | 23.00 | - | 300 | - | reference |
| Slayer 1B (`slayer-1b`) | not run: 4096-token context | null | null | null | - | null |

The Bielik score is `100 * resolved / n` (0 resolved of 299 scored). With zero
resolved tasks the binomial standard error is exactly zero by construction:
`100 * sqrt(0 * (1 - 0) / 299) = 0`. The 95% Wilson score interval upper bound
is **1.27%** (`z = 1.959964`, `n = 299`), which is the more useful bound for a
zero-success run.

One task, `fastlane__fastlane-19207`, is unscored: both attempts (the full run
and `out_ml_retry1`) ended in `NonZeroAgentExitCodeError` because the Fabryka
API returned HTTP 400 `{"error":{"message":"The model rejected this request",
"type":"invalid_request_error"}}` for that request. This is an API-side
rejection, not a model answer, so it is excluded from `n` per methodology
section 8; `n = 299` of 300.

It uses a 32768-token context and a pinned OpenCode/Harbor stack, so it is
**not directly comparable** to the LFM3-1.7B model-card 23.00 (OpenCode, up to
250 turns); see `PROTOCOL.md` for deviations. Decoding (temperature 0.6,
top_p 0.95) follows the LFM3-1.7B card as issue #293 asks, not a Bielik-specific
configuration (methodology section 1), so this row is a different configuration.

## Behaviour

The 300-task full run shows the model rarely acted on the repository. Numbers
come from the full run's trajectories (`out_ml_full`, 300 trials, 0 resolved;
trajectories and the analysis script are not committed). The tool-use and
file-edit shares and the tool-call counts can be recomputed from `tool_calls`
in `results/bielik-11b-v3.1.jsonl.gz`; steps and token totals cannot:

| metric | value |
|---|---:|
| tasks without tool use (%) | 92.33 |
| tasks without file edit (%) | 98.33 |
| mean steps | 1.153 |
| mean tool calls | 0.25 |
| total tool calls | 75 |
| total input tokens | 3,558,852 |
| total output tokens | 113,624 | <!-- liczba-spoza-wynikow: token count with thousands separator, not a score -->
| total cache tokens | 3,230,384 |

Tool calls that did occur: `bash` 20, `glob` 16, `read` 14, `task` 11, `grep` 9,
`edit` 5. Only a small minority of trials reached a file edit, and none produced
a patch that passed the hidden tests.

The full run also recorded a Fabryka API account concurrency header
`x-fabryka-account-concurrency-limit: 4` while the run used concurrency 6; the
excess requests were rejected and retried by OpenCode. The run's API-error
share is 0.33% (the single `fastlane__fastlane-19207` rejection), and the
concurrency-limit error share is 0% because the header limit did not surface as
an OpenCode concurrency error.

## Artifacts

- `PROTOCOL.md` - full protocol, settings, deviations, unknowns.
- `run.sh` - runs the model: full 300-task run by default, `--limit N` smoke run
  into `out/limit/`, `--recompute` for the offline path.
- `vm_setup.sh` - idempotent Ubuntu 22.04 bootstrap for Harbor 0.27.0.
- `recompute_swebench.py` - recompute % resolved and stderr from
  `results/bielik-11b-v3.1.jsonl.gz` or a Harbor job `result.json`; rows with
  `unscored: true` are skipped.
- `results/bielik-11b-v3.1.jsonl.gz` - per-task `task_id`, trial, reward,
  output (at most 4000 characters) and `tool_calls`; the one infrastructure
  failure carries `unscored`, `retried`, `attempts` and `exception`; no
  trajectories.
- `results/bielik-11b-v3.1.json` - result in the benchmark methodology format.
- `results/slayer-1b.json` - null result per methodology section 8.
- `research/tests/test_swebench_multilingual.py` - checks that recompute
  reproduces the committed score/stderr and handles the unscored row.

## Recompute

```bash
bash research/benchmarks/swebench-multilingual/run.sh bielik-11b-v3.1 --recompute
```

`--recompute` reads the committed per-task file and prints score/stderr/n without
running the model (the same as calling `recompute_swebench.py` directly).

## Run and smoke check

```bash
bash research/benchmarks/swebench-multilingual/run.sh bielik-11b-v3.1            # full 300 tasks
bash research/benchmarks/swebench-multilingual/run.sh bielik-11b-v3.1 --limit 5  # first 5 tasks, once
```

`--limit N` runs the first N tasks through Harbor/OpenCode (one attempt each) and
writes to `out/limit/`, never to `results/`. Full generation requires Docker
(x86_64), Harbor 0.27.0, OpenCode 1.19.6, `FABRYKA_API_KEY`, and the SWE-bench
Multilingual task images; see `PROTOCOL.md` and `vm_setup.sh`.

## Slayer 1B

Slayer 1B receives `score: null` per `benchmarks/docs/methodology.md`, section
8: its 4096-token context window is below SWE-bench Multilingual task
requirements. The benchmark is not cut down to fit.
