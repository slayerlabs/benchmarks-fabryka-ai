#!/usr/bin/env bash
# Claw-Eval General (EN), sandbox subset (53 tasks), requires Docker.
# Usage: bash run_vm.sh <model-id> [--limit N]
# Apply the harness patch first (HARNESS_PATCHES.md):
#   git -C "$CLAW_SRC" apply research/benchmarks/claw-eval-general/claw_eval_harness.patch
# Attach VM first: export DOCKER_HOST=ssh://root@<vm>; ensure image present.
# If the mapped container port is not reachable from here, also export CLAW_SSH_TUNNEL="-p <port> root@<vm>".
# --limit N writes traces under out/, not results/.
set -euo pipefail

MODEL="${1:?usage: bash run_vm.sh <model-id> [--limit N]}"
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
CONCURRENCY="${CONCURRENCY:-4}"

if [[ -n "${FABRYKA_ENV_FILE:-}" && -f "$FABRYKA_ENV_FILE" ]]; then
  set -a; source "$FABRYKA_ENV_FILE"; set +a
fi

TASK_LIST="$HERE/tasks_en_sandbox_53.txt"
TRACE_ROOT="$HERE/traces"
if [[ -n "$LIMIT" ]]; then
  TRACE_ROOT="$HERE/out/limit-$LIMIT/traces-sandbox"
  mkdir -p "$HERE/out/limit-$LIMIT"
  TASK_LIST="$HERE/out/limit-$LIMIT/tasks-sandbox.txt"
  head -n "$LIMIT" "$HERE/tasks_en_sandbox_53.txt" > "$TASK_LIST"
  DEFAULT_TRIALS=1
fi
TRIALS="${TRIALS:-$DEFAULT_TRIALS}"

RUN_TASKS="$CLAW_SRC/.run_tasks_en_sandbox${LIMIT:+_limit$LIMIT}"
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
  --sandbox \
  --trace-dir "$TRACE_ROOT"

echo "Traces: $TRACE_ROOT"
if [[ -n "$LIMIT" ]]; then
  echo "Smoke test only; outputs are under out/, not results/."
else
  echo "Run grade_batches.py and summarize.py to produce scored results."
fi