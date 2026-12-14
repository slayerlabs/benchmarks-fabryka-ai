# SWE-bench Verified

SWE-bench Verified evaluation for Bielik 11B v3.1, prepared for the
CodeSOTA/claw-eval `research/benchmarks/` layout. It contains the protocol,
interfaces, recomputation tooling, and the committed per-task results.

- Benchmark: [SWE-bench Verified](https://www.swebench.com/verified), 500
  human-validated tasks.
- Official harness: [SWE-bench/SWE-bench](https://github.com/SWE-bench/SWE-bench)
  @ `v5.0.1` (`87ab1f6ced28f75ba73ca899dc759b019310944a`).
- Dataset: [SWE-bench/SWE-bench_Verified](https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified),
  split `test`, 500 rows, revision `78f471bf655a3137b2e8a75af1501690ec009ec3`.
- Execution harness: [harbor-framework/harbor](https://github.com/harbor-framework/harbor)
  @ `v0.27.0`, SWEBench adapter, dataset `swebench-verified@1.0`.
- Agent: OpenCode 1.19.6 via Harbor.
- Metric: **% resolved (pass@1)**, with binomial/per-task standard error.

## Results

| model | how it runs | % resolved | stderr | n | date | status |
|---|---|---:|---:|---:|---|---|
| Bielik 11B v3.1 (`bielik-11b-v3.1`) | Fabryka AI API via Harbor/OpenCode on Docker VM | not run | null | null | 2026-12-03 | not run |
| LiquidAI LFM3-1.7B (model card) | OpenCode, up to 250 turns, 262144 context | 43.40 | - | 500 | - | reference |
| Slayer 1B (`slayer-1b`) | not run: 4096-token context | null | null | null | - | null |

The raw per-task file recomputes to 1 resolved of 499 scored (`100 * resolved / n`,
binomial standard error from `recompute_swebench.py`), but the published row above
is **`not run`** with `score: null`: per the diagnosis in PR #377
(`DIAGNOZA_377.md` there), this near-absent tool use is attributed to our
agent-integration setup (the Harbor/OpenCode/Fabryka request path), not
established as model behaviour, so the raw score must not enter a results table
as a model score (see `Behaviour` below). Infrastructure failures are retried and
never scored as wrong answers (methodology section 8): one task was re-run and scored,
and `scikit-learn__scikit-learn-14710` timed out in the verifier three times (up to
6000 s) and is unscored, so the raw recompute has n = 499. The run uses a
32768-token context and a pinned OpenCode/Harbor stack, so it is **not directly
comparable** to the LFM3-1.7B model-card 43.40 (OpenCode, up to 250 turns, 256K
context); see `PROTOCOL.md` for deviations.

## Behaviour

The 500-task full run shows the model rarely acted on the repository. Numbers
come from the full-run trajectories, which are not committed; the tool-call
counts can be checked against `tool_calls` in `results/bielik-11b-v3.1.jsonl.gz`:

| metric | value |
|---|---:|
| tasks without tool use (%) | 97.8 |
| tasks without file edit (%) | 99.2 |
| mean steps | 1.048 |
| mean tool calls | 0.07 |
| total tool calls | 35 |

Tool calls that did occur: `bash` 11, `read` 12, `edit` 4, `glob` 3, `grep` 3,
`task` 2. The single resolved task is `django__django-7530`.

A separate direct API test (`tool_choice` set to `auto` and `required`) returned
correct `tool_calls`, and the same model emits structured tool calls in most
Claw-Eval traces (PR #373). Per the diagnosis of the same stack on
SWE-bench Multilingual (PR #377, `DIAGNOZA_377.md`), this near-absent tool use is
attributed to our agent-integration setup (the Harbor/OpenCode/Fabryka request
path), not established as model behaviour, which is why the row above is
`not run` rather than a published score. The single resolved task is one of the
11 trials with recognised tool calls.

## Artifacts

- `PROTOCOL.md` - full protocol, settings, deviations, unknowns.
- `run.sh` - runs the model: full 500-task run by default, `--limit N` smoke run
  into `out/limit/`, `--recompute` for the offline path.
- `recompute_swebench.py` - recompute % resolved and stderr from
  `results/bielik-11b-v3.1.jsonl.gz` or a Harbor job `result.json`.
- `count_truncated.py` - count `finish_reason=length` steps in saved Harbor/OpenCode
  trajectories (`agent/opencode.txt`).
- `results/bielik-11b-v3.1.jsonl.gz` - one row per task: `task_id`, trial,
  reward, final model output (up to 4000 characters) and tool calls; the two
  infrastructure failures carry `retried` or `exception` with `unscored`; no
  trajectories.
- `results/bielik-11b-v3.1.json` - result in the benchmark methodology format.
- `results/slayer-1b.json` - null result per methodology section 8.
- `research/tests/test_swebench_verified.py` - offline tests: the raw recompute
  of `results/bielik-11b-v3.1.jsonl.gz`, the published `not run` status in
  `results/bielik-11b-v3.1.json` and its agreement with this README and
  `PROTOCOL.md`, a missing reward is an error rather than a zero, and
  `count_truncated.py` counts `length` steps on a synthetic job directory.

## Truncated responses

`count_truncated.py` reads the saved full-run trajectories and counts model steps
whose finish reason is `length` (output cut by the 8192-token per-turn cap). The
500-task run plus the two retries scanned 501 trials with recorded agent events
(526 steps) and found **0** truncated responses; one full-run trial
(`sphinx-doc__sphinx-7454`) had no agent events and its retry finished with `stop`.
The count is also stored as `truncated_answers` in `results/bielik-11b-v3.1.json`.
Trajectories are not committed; run the script on the VM or an archived job
directory:

```bash
python research/benchmarks/swebench-verified/count_truncated.py <harbor-job-dir>
```

## Recompute

```bash
bash research/benchmarks/swebench-verified/run.sh bielik-11b-v3.1 --recompute
```

`--recompute` reads the committed per-task file and prints the raw score/stderr/n
without running the model (the same as calling `recompute_swebench.py` directly);
it does not overwrite the published `not run` status in
`results/bielik-11b-v3.1.json`.

## Run and smoke check

```bash
bash research/benchmarks/swebench-verified/run.sh bielik-11b-v3.1            # full 500 tasks
bash research/benchmarks/swebench-verified/run.sh bielik-11b-v3.1 --limit 5  # first 5 tasks, once
```

`--limit N` runs the first N tasks through Harbor/OpenCode (one attempt each) and
writes to `out/limit/`, never to `results/`. Full generation requires Docker
(x86_64), Harbor 0.27.0, OpenCode 1.19.6, `FABRYKA_API_KEY`, and the SWE-bench task
images; see `PROTOCOL.md` and `vm_setup.sh`.

## Smoke run (10 tasks)

A 10-task smoke run (0 resolved) checked the execution stack before the full
run. The numbers below come only from a trajectory analysis script that is not
committed (the run output and the script are not part of the repo) and are not
an estimate for the 500-task benchmark; see `Behaviour` above for the full-run
numbers.

| metric | value |
|---|---:|
| trials | 10 |
| resolved | 0 |
| pass@1 (%) | 0.0 |
| pass@1 stderr (%) | 0.0 |
| tasks without tool use (%) | 90.0 |
| tasks without file edit (%) | 100.0 |
| tasks with API error (%) | 10.0 |
| tasks with concurrency-limit error (%) | 10.0 |
| total tool calls | 2 |
| tool calls by type | `read` x 2 |

| task | steps | tool calls | tools | edited | finish reason | API error | concurrency-limit errors |
|---|---:|---:|---|---|---|---:|---:|
| django__django-13297 | 1 | 0 | - | no | stop | no | 0 |
| django__django-15098 | 1 | 0 | - | no | stop | no | 0 |
| django__django-15695 | 4 | 2 | `read` | no | stop | no | 0 |
| pydata__xarray-3095 | 1 | 0 | - | no | stop | no | 0 |
| pytest-dev__pytest-5809 | 1 | 0 | - | no | stop | no | 0 |
| sphinx-doc__sphinx-8593 | 1 | 0 | - | no | stop | no | 0 |
| sympy__sympy-13798 | 1 | 0 | - | no | stop | no | 0 |
| sympy__sympy-13852 | 1 | 0 | - | no | stop | no | 0 |
| sympy__sympy-18211 | 1 | 0 | - | no | stop | no | 0 |
| sympy__sympy-23824 | 1 | 0 | - | no | stop | yes | 2 |

Only `django__django-15695` called a tool (two `read` calls) and no task made a
file edit. `sympy__sympy-23824` logged two `Account concurrency limit reached`
errors and is the single task counted with an API error and a concurrency-limit
error.

## Slayer 1B

Slayer 1B receives `score: null` per `benchmarks/docs/methodology.md`, section
8: its 4096-token context window is below SWE-bench Verified task requirements.
The benchmark is not cut down to fit.
