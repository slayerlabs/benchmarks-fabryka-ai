#!/usr/bin/env bash
# Claw-Eval General, Bielik 11B v3.1: English sandbox tasks (53), requires Docker.
# Attach VM first: export DOCKER_HOST=ssh://root@<vm>; ensure image present.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CLAW_SRC="${CLAW_SRC:-D:/VPS/fabryka/bench/_claw_src}"
TASKS_SRC="${CLAW_TASKS_DIR:-$CLAW_SRC/tasks}"
CONFIG="${CONFIG:-$HERE/config_bielik.yaml}"
TRIALS="${TRIALS:-3}"
CONCURRENCY="${CONCURRENCY:-4}"
TRACE_ROOT="${TRACE_ROOT:-D:/VPS/fabryka/bench/_claw_runs/traces}"

if [[ -f "${FABRYKA_ENV_FILE:-D:/VPS/fabryka/bench/claw-eval/research/.env}" ]]; then
  set -a; source "${FABRYKA_ENV_FILE:-D:/VPS/fabryka/bench/claw-eval/research/.env}"; set +a
fi

RUN_TASKS="$CLAW_SRC/.run_tasks_en_sandbox"
rm -rf "$RUN_TASKS"; mkdir -p "$RUN_TASKS"
python - "$TASKS_SRC" "$HERE/tasks_en_sandbox_53.txt" "$RUN_TASKS" <<'PY'
import os, pathlib, sys
src, listfile, dst = sys.argv[1], sys.argv[2], sys.argv[3]
names = [x.strip() for x in open(listfile) if x.strip()]
for n in names:
    import shutil; shutil.copytree(pathlib.Path(src)/n, pathlib.Path(dst)/n)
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

echo "STATUS=DONE" > "$HERE/STATUS"