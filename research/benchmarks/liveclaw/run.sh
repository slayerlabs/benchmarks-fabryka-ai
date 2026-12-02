#!/usr/bin/env bash
# LiveClawBench reproduction/recompute interface.
# Full generation requires LiveClawBench/Harbor/OpenClaw VM setup, Fabryka API
# credentials, and owner-submitted Anthropic judge batches for 21 tasks.
# This script provides the required interface and offline smoke checks.
#
# Usage:
#   bash run.sh <model-id> [--limit N]
#
# --limit N recomputes Avg@3/stderr from committed per-task artifacts for the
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
REPO_ROOT="$(cd "$HERE/../../.." && pwd)"

case "$MODEL" in
  bielik-11b-v3.1) ;;
  slayer-1b)
    python3 - "$HERE/results/slayer-1b.json" <<'PY'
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

if [[ -z "$LIMIT" ]]; then
  cat <<'MSG'
Full LiveClawBench generation is not reproducible from a clean checkout alone.
Required: LiveClawBench harness (Mosi-AI/LiveClawBench @ 303dc77ea8d8b6c5b6fc561348b24d13f0c4e448),
Harbor/OpenClaw agent runtime, Docker VM, Fabryka AI API credentials for bielik-11b-v3.1,
and owner-submitted Anthropic Message Batches for 21 LLM-judge tasks.
See PROTOCOL.md and vm_setup.sh.

Offline recompute from committed artifacts:
  python research/benchmarks/liveclaw/recompute_liveclaw.py research/benchmarks/liveclaw
MSG
  python3 "$HERE/recompute_liveclaw.py" "$HERE"
  exit 0
fi

OUT_DIR="$HERE/out/limit"
mkdir -p "$OUT_DIR"
python3 - "$HERE" "$LIMIT" "$OUT_DIR/$MODEL.limit.json" <<'PY'
import gzip,json,math,sys
from pathlib import Path
base=Path(sys.argv[1]); limit=int(sys.argv[2]); out=Path(sys.argv[3])
rows=[]
with gzip.open(base/'results'/'bielik-11b-v3.1.jsonl.gz','rt',encoding='utf-8') as f:
    for line in f:
        if line.strip(): rows.append(json.loads(line))
by={}
for r in rows:
    by.setdefault(r['task_id'],[]).append(float(r['score']))
tasks=sorted(by)[:limit]
vals=[sum(by[t])/len(by[t])*100 for t in tasks]
n=len(vals); mean=sum(vals)/n; se=math.sqrt(sum((x-mean)**2 for x in vals)/(n*(n-1))) if n>1 else 0.0
obj={"benchmark":"LiveClawBench","model":"bielik-11b-v3.1","metric":"Avg@3","score":round(mean,4),"stderr":round(se,4),"n":n,"limit":limit,"tasks":tasks,"source":"results/bielik-11b-v3.1.jsonl.gz"}
out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f"n={n} avg3={mean:.4f} stderr={se:.4f} out={out}")
PY
