# Harness patches (claw-eval, outside this repo)

The claw-eval harness was checked out at commit
`5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7` (v1.1.0, detached HEAD). Local
changes were needed for the offline-judge run; they are recorded here because
the harness checkout is outside this repository.

## Problem 1 - judge loop with `--no-judge`

Root cause: task graders (for example email triage graders) call
`judge.client.chat.completions.create(...)` directly inside their own
30-iteration retry loop. With `--no-judge`, `judge` was `None`, so the first
attribute access raised `AttributeError` and the grader retried it 30 times.

Fix:
- `graders/base.py`: `AbstractGrader.__init_subclass__` wraps `grade` so a
  `None` judge is replaced by a no-op `NullJudge`.
- `graders/llm_judge.py`: added `NullJudge` (no-op `evaluate*` and a fake
  `client` returning `"{}"`).
- `cli.py`: `_grade_with_optional_params` also swaps `None` for `NullJudge`.
- Retry messages now include `type(exc).__module__` and `repr(exc)`.

## Problem 2 - env snapshot for offline grading

`cli.py::_save_env_snapshot` already writes `env_snapshot_full.json`;
`grade_batches.py::_load_snapshot` reads it and re-adds `local_grader_files`
from the task directory, matching what `cli.py` passes to
`_grade_with_optional_params` in the sandbox path. `RecordingJudge` gained a
fake `client` so graders that call `judge.client` directly still produce a
batch request instead of crashing.

## Files changed

Harness (outside this repo):
- `src/claw_eval/cli.py`
- `src/claw_eval/graders/base.py`
- `src/claw_eval/graders/llm_judge.py`

In this repo:
- `research/benchmarks/claw-eval-general/grade_batches.py`

The exact harness diff was applied in the local claw-eval checkout used for the
run and is not vendored here; this file records the patch intent and touched
files.
