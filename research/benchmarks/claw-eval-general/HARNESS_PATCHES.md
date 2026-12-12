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

The exact harness diff is vendored in `claw_eval_harness.patch` (this
directory). Apply it to a clean checkout of the pinned harness commit before
running `run.sh` or `run_vm.sh`:

```bash
git -C "$CLAW_SRC" checkout 5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7
git -C "$CLAW_SRC" apply research/benchmarks/claw-eval-general/claw_eval_harness.patch
git -C "$CLAW_SRC" diff --stat   # cli.py, graders/base.py, graders/llm_judge.py, runner/sandbox_runner.py
```

## Problem 3 - sandbox tasks on a remote Docker host

For the sandbox subset the Docker daemon ran on a VM (`DOCKER_HOST` over SSH)
and the mapped container port was not reachable directly. The second part of
`claw_eval_harness.patch` (`src/claw_eval/runner/sandbox_runner.py`) opens a
per-container SSH tunnel (`CLAW_SSH_TUNNEL`, e.g. `-p <port> root@<vm>`) and
closes it when the container stops. It is a no-op when `CLAW_SSH_TUNNEL` is
unset, so a local Docker host does not need it.

## Files changed

Harness (outside this repo), all in `claw_eval_harness.patch`:
- `src/claw_eval/cli.py`
- `src/claw_eval/graders/base.py`
- `src/claw_eval/graders/llm_judge.py`
- `src/claw_eval/runner/sandbox_runner.py` (SSH tunnel, only with `CLAW_SSH_TUNNEL`)
