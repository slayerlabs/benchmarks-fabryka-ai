#!/usr/bin/env bash
# Claw-Eval General (EN), mock-service subset (30 tasks).
# Usage: bash run.sh <model-id> [--limit N]
#   --limit N  smoke test: first N mock tasks, 1 trial unless TRIALS is set, traces written under out/, not results/.
# Full reproduction needs a local claw-eval checkout at 5680b8b11ff2ee5dd2b07b89086a29a5c5c984d7
# with the vendored harness patch applied first (see HARNESS_PATCHES.md):
#   git -C "$CLAW_SRC" apply research/benchmarks/claw-eval-general/claw_eval_harness.patch
# plus FABRYKA_API_KEY (or FABRYKA_ENV_FILE), and the official judge offline flow (grade_batches.py + summarize.py).
# Sandbox tasks (53) are run via run_vm.sh after a Docker VM is attached.
set -euo pipefail

MODEL="${1:?usage: bash run.sh <model-id> [--limit N]}"
shift || true
LIMIT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --limit) LIMIT="${2:?--limit needs N}"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

case "$MODEL" in
  bielik-11b-v3.1) CONFIG_NAME="config_bielik.yaml" ;;
  *) echo "unknown model-id: $MODEL (supported: bielik-11b-v3.1)" >&2; exit 2 ;;
esac

HERE="$(cd "$(dirname "$0")" && pwd)"
: "${CLAW_SRC:?Set CLAW_SRC to a local checkout of claw-eval/claw-eval}"
TASKS_SRC="${CLAW_TASKS_DIR:-$CLAW_SRC/tasks}"
CONFIG="${CONFIG:-$HERE/$CONFIG_NAME}"
DEFAULT_TRIALS=3
CONCURRENCY="${CONCURRENCY:-8}"

if [[ -n "${FABRYKA_ENV_FILE:-}" && -f "$FABRYKA_ENV_FILE" ]]; then
  set -a; source "$FABRYKA_ENV_FILE"; set +a
fi

TASK_LIST="$HERE/tasks_en_mock_30.txt"
TRACE_ROOT="$HERE/traces"
if [[ -n "$LIMIT" ]]; then
  TRACE_ROOT="$HERE/out/limit-$LIMIT/traces"
  mkdir -p "$HERE/out/limit-$LIMIT"
  TASK_LIST="$HERE/out/limit-$LIMIT/tasks.txt"
  head -n "$LIMIT" "$HERE/tasks_en_mock_30.txt" > "$TASK_LIST"
  DEFAULT_TRIALS=1
fi
TRIALS="${TRIALS:-$DEFAULT_TRIALS}"

RUN_TASKS="$CLAW_SRC/.run_tasks_en_mock${LIMIT:+_limit$LIMIT}"
rm -rf "$RUN_TASKS"; mkdir -p "$RUN_TASKS"
python - "$TASKS_SRC" "$TASK_LIST" "$RUN_TASKS" <<'PY'
import pathlib, shutil, sys
src, listfile, dst = sys.argv[1], sys.argv[2], sys.argv[3]
names = [x.strip() for x in open(listfile, encoding="utf-8") if x.strip()]
for n in names:
    shutil.copytree(pathlib.Path(src) / n, pathlib.Path(dst) / n)
PY

cd "$CLAW_SRC"
export CLAW_TASKS_DIR="$TASKS_SRC"
python -m claw_eval.cli batch \
  --tasks-dir "$RUN_TASKS" \
  --config "$CONFIG" \
  --trials "$TRIALS" \
  --parallel "$CONCURRENCY" \
  --no-judge \
  --trace-dir "$TRACE_ROOT"

echo "Traces: $TRACE_ROOT"
if [[ -n "$LIMIT" ]]; then
  echo "Smoke test only; outputs are under out/, not results/."
else
  echo "Run grade_batches.py and summarize.py to produce scored results."
fi