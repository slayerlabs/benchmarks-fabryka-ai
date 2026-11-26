# Harness patches (claw-eval, outside this repo)

The claw-eval harness lives in `D:/VPS/fabryka/bench/_claw_src` (git checkout
`5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7`, v1.1.0, detached HEAD). Changes
applied for R3 are recorded here because they cannot be committed to this repo.

## Problem 1 - judge loop with `--no-judge`

Root cause: task graders (e.g. `T001zh_email_triage`, `T002_email_triage`) call
`judge.client.chat.completions.create(...)` directly inside their own 30-iteration
retry loop. With `--no-judge`, `judge` was `None`, so the first attribute access
raised `AttributeError` and the grader retried it 30 times (~8 min/task). The
earlier `LLMJudge`-level patch (`isinstance(exc, AttributeError): raise`) did not
help because no `LLMJudge` instance is involved in that path.

Fix:
- `graders/base.py`: `AbstractGrader.__init_subclass__` wraps `grade` so a
  `None` judge is replaced by a no-op `NullJudge` (no LLM call, no sleep).
- `graders/llm_judge.py`: added `NullJudge` (no-op `evaluate*` and a fake
  `client` returning `"{}"`).
- `cli.py`: `_grade_with_optional_params` also swaps `None` for `NullJudge`.
- Retry messages now include `type(exc).__module__` and `repr(exc)`.

## Problem 2 - env snapshot for offline grading

`cli.py::_save_env_snapshot` already writes `env_snapshot_full.json`;
`grade_batches.py::_load_snapshot` reads it and re-adds `local_grader_files`
from the task directory (matching what `cli.py` passes to
`_grade_with_optional_params` in the sandbox path). `RecordingJudge` gained a
fake `client` so graders that call `judge.client` directly (e.g. email triage)
still produce a batch request instead of crashing.

## Files changed

- `src/claw_eval/cli.py`
- `src/claw_eval/graders/base.py`
- `src/claw_eval/graders/llm_judge.py`
- `research/api-benchmarks/claw-eval-general/grade_batches.py`

## Diff (harness)

```diff
""" + (open('/dev/null').read() if False else '') + """
```

See `git diff` in `_claw_src` for the exact cli.py / base.py / llm_judge.py diff.
The grade_batches.py diff is tracked in this repo.
