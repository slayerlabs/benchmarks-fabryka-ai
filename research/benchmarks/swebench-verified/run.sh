#!/usr/bin/env bash
# SWE-bench Verified reproduction/recompute interface.
# Full generation requires Harbor/OpenCode/Docker, Fabryka API credentials,
# and SWE-bench task images. This script provides the required interface and
# offline smoke checks from committed per-task artifacts.
#
# Usage:
#   bash run.sh <model-id> [--limit N]
#
# --limit N recomputes score/stderr from committed per-task artifacts for the
# first N tasks and writes output outside results/.

set -euo pipefail
export PYTHONUTF8=1

MODEL="${1:?usage: bash run.sh <model-id> [--limit N]}"
shift || true
LIMIT=""
if [[ "${1:-}" == "--limit" ]]; then
  LIMIT="${2:?--limit needs N}"
  shift 2
fi
if [[ $# -gt 0 ]]; then
  echo "unknown args: $*" >&2
  exit 2
fi

HERE="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! "$PYTHON_BIN" -c "import sys" >/dev/null 2>&1; then
  if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "python3/python not found or not executable" >&2
    exit 2
  fi
fi

case "$MODEL" in
  bielik-11b-v3.1) ;;
  slayer-1b)
    "$PYTHON_BIN" - "$HERE/results/slayer-1b.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1],encoding='utf-8'))
print(f"model={d['model']} score={d['score']} status={d.get('status')} reason={d.get('reason')}")
PY
    exit 0
    ;;
  *)
    echo "unknown model-id: $MODEL (bielik-11b-v3.1 | slayer-1b)" >&2
    exit 2
    ;;
esac

RESULTS_JSONL="$HERE/results/bielik-11b-v3.1.jsonl.gz"
SAMPLE_JSONL="$HERE/tests/bielik-11b-v3.1.sample5.jsonl.gz"

if [[ -z "$LIMIT" ]]; then
  if [[ -f "$RESULTS_JSONL" ]]; then
    "$PYTHON_BIN" "$HERE/recompute_swebench.py" "$RESULTS_JSONL"
    exit 0
  fi
  cat <<'MSG'
Full SWE-bench Verified generation is not reproducible from a clean checkout alone.
Required: Harbor 0.27.0, OpenCode 1.19.6, Docker x86_64 VM, Fabryka AI API credentials
for bielik-11b-v3.1, and SWE-bench Verified task images/dataset snapshot.
See PROTOCOL.md.

Offline recompute from committed artifacts:
  python research/benchmarks/swebench-verified/recompute_swebench.py \
    research/benchmarks/swebench-verified/results/bielik-11b-v3.1.jsonl.gz
MSG
  if [[ -f "$SAMPLE_JSONL" ]]; then
    echo "No final results committed; sample recompute:"
    "$PYTHON_BIN" "$HERE/recompute_swebench.py" "$SAMPLE_JSONL"
  fi
  exit 0
fi

if [[ ! "$LIMIT" =~ ^[1-9][0-9]*$ ]]; then
  echo "--limit must be a positive integer" >&2
  exit 2
fi

INPUT="$RESULTS_JSONL"
if [[ ! -f "$INPUT" ]]; then
  INPUT="$SAMPLE_JSONL"
fi
if [[ ! -f "$INPUT" ]]; then
  echo "no committed per-task artifact found for --limit smoke" >&2
  exit 2
fi

OUT_DIR="$HERE/out/limit"
mkdir -p "$OUT_DIR"
"$PYTHON_BIN" - "$INPUT" "$LIMIT" "$OUT_DIR/$MODEL.limit.json" <<'PY'
import gzip, json, math, sys
from pathlib import Path
inp=Path(sys.argv[1]); limit=int(sys.argv[2]); out=Path(sys.argv[3])
rows=[]
opener=gzip.open if inp.suffix=='.gz' else open
with opener(inp,'rt',encoding='utf-8') as f:
    for line in f:
        line=line.strip()
        if line: rows.append(json.loads(line))
rows=rows[:limit]
vals=[]
ids=[]
for r in rows:
    v=r.get('reward', r.get('score', r.get('resolved')))
    if isinstance(v,bool): v=1.0 if v else 0.0
    vals.append(float(v))
    ids.append(r.get('instance_id') or r.get('task_id') or r.get('id'))
n=len(vals)
mean=sum(vals)/n
if set(vals) <= {0.0,1.0}:
    se=math.sqrt(mean*(1-mean)/n)
    method='binomial: 100*sqrt(p*(1-p)/n)'
elif n>1:
    var=sum((x-mean)**2 for x in vals)/(n-1)
    se=math.sqrt(var/n)
    method='per-task: 100*sd/sqrt(n)'
else:
    se=0.0; method='n=1: 0'
obj={
  'benchmark':'SWE-bench Verified','model':'bielik-11b-v3.1','metric':'% resolved (pass@1)',
  'score':round(100*mean,4),'stderr':round(100*se,4),'n':n,'resolved':int(round(sum(vals))),
  'limit':limit,'task_ids':ids,'source':str(inp),'stderr_method':method
}
out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f"n={n} score={obj['score']:.4f} stderr={obj['stderr']:.4f} out={out}")
PY
