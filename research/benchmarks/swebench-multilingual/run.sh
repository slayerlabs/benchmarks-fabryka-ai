#!/usr/bin/env bash
# SWE-bench Multilingual (300 tasks) via Harbor + OpenCode on Fabryka AI.
#
# Usage:
#   bash run.sh <model-id> [--limit N] [--recompute] [--concurrency N] [--run-id NAME] [--dry-run]
#
# Modes:
#   (default)      full run: all 300 tasks, one attempt each, into out/.
#   --limit N      smoke run: the first N tasks in the dataset order, one attempt
#                  each, into out/limit/ (never into results/).
#   --recompute    do not run the model: recompute % resolved and the standard
#                  error from the committed results/bielik-11b-v3.1.jsonl.gz.
#
# Supported model-id values:
#   bielik-11b-v3.1  Fabryka AI API, model bielik-11b-v3.1
#   slayer-1b        null per METHODOLOGY section 8 (4096-token context)
#
# Requirements:
#   - Docker (x86_64 Linux host; SWE-bench task images are x86_64), >=120 GB free
#     disk, >=16 GB RAM, >=8 cores.
#   - Harbor 0.27.0 (uv tool install "harbor==0.27.0"); a pinned checkout at
#     /opt/harbor provides registry.json for swebench_multilingual@1.0. See vm_setup.sh.
#   - FABRYKA_API_KEY in the environment for bielik-11b-v3.1. The key is passed to
#     Harbor only by name (--api-key-name FABRYKA_API_KEY); it is never written to
#     disk or into the job config.
#   - Network access to pull the SWE-bench task images on the first run.
#
# Settings reproduced from the actual full run (Harbor job config, job log and
# vm_setup.sh):
#   Harbor 0.27.0 @ 96c86af3bc6d7e92f21fc771d21273be4714c8e9
#   dataset swebench_multilingual@1.0 (harbor-datasets @ 61366953049fd63a7dff54f67193bf39f5d1cde6)
#   OpenCode 1.19.6, temperature 0.6, top_p 0.95, 250 steps, context 32768,
#   output cap 8192 tokens per turn, 1 attempt, 6 concurrent trials,
#   timeout_multiplier 1.0, max_retries 2. The Fabryka account advertised an
#   x-fabryka-account-concurrency-limit of 4 while the run used 6; excess
#   requests were rejected and retried by OpenCode (PROTOCOL.md). Settings the
#   provider/agent did not record (dtype, quantization, serving stack, hardware,
#   chat template, reasoning mode, seed) are listed as unknown in PROTOCOL.md and
#   results/bielik-11b-v3.1.json.

set -euo pipefail
export PYTHONUTF8=1

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

MODEL=""
LIMIT=""
RECOMPUTE=0
CONCURRENCY="${CONCURRENCY:-6}"
MAX_RETRIES="${MAX_RETRIES:-2}"
TIMEOUT_MULTIPLIER="${TIMEOUT_MULTIPLIER:-1.0}"
RUN_ID=""
JOBS_ROOT="${JOBS_ROOT:-$HERE/out}"
DRY_RUN=0

DATASET="${DATASET:-swebench_multilingual@1.0}"
OPENCODE_VERSION="${OPENCODE_VERSION:-1.19.6}"
FABRYKA_BASE_URL="${FABRYKA_BASE_URL:-https://fabryka.ai/v1}"
HARBOR_REPO="${HARBOR_REPO:-/opt/harbor}"
HARBOR_EXPECTED_VERSION="${HARBOR_EXPECTED_VERSION:-0.27.0}"
RESULTS_JSONL="$HERE/results/bielik-11b-v3.1.jsonl.gz"

usage() {
  cat <<'MSG'
Usage: bash run.sh <model-id> [--limit N] [--recompute] [--concurrency N] [--run-id NAME] [--dry-run]

  model-id            bielik-11b-v3.1 | slayer-1b
  --limit N           run the first N tasks (dataset order) once, into out/limit/
  --recompute         recompute % resolved/stderr from the committed results, no model run
  --concurrency N     concurrent trials (default: 6, env CONCURRENCY)
  --run-id NAME       Harbor job name (default: <model>-<utc timestamp>)
  --dry-run           let Harbor validate the config without executing trials
  -h, --help          show this help

Environment:
  FABRYKA_API_KEY     required for bielik-11b-v3.1; never written to disk
  JOBS_ROOT           output root (default: ./out)
  MAX_RETRIES         retries for infrastructure errors (default: 2)
  TIMEOUT_MULTIPLIER  Harbor task timeout multiplier (default: 1.0)
  OPENCODE_VERSION    pinned OpenCode CLI version (default: 1.19.6)
  FABRYKA_BASE_URL    OpenAI-compatible endpoint (default: https://fabryka.ai/v1)
  HARBOR_REPO         pinned Harbor checkout with registry.json (default: /opt/harbor)
MSG
}

if [[ $# -lt 1 ]]; then
  usage >&2
  exit 2
fi
if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

MODEL="$1"
shift

while [[ $# -gt 0 ]]; do
  case "$1" in
    --limit)
      LIMIT="${2:?--limit needs a number}"
      shift 2
      ;;
    --limit=*)
      LIMIT="${1#*=}"
      shift
      ;;
    --recompute)
      RECOMPUTE=1
      shift
      ;;
    --concurrency)
      CONCURRENCY="${2:?--concurrency needs a number}"
      shift 2
      ;;
    --concurrency=*)
      CONCURRENCY="${1#*=}"
      shift
      ;;
    --run-id)
      RUN_ID="${2:?--run-id needs a name}"
      shift 2
      ;;
    --run-id=*)
      RUN_ID="${1#*=}"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -n "$LIMIT" && ! "$LIMIT" =~ ^[1-9][0-9]*$ ]]; then
  echo "--limit must be a positive integer" >&2
  exit 2
fi
if [[ "$RECOMPUTE" == "1" && -n "$LIMIT" ]]; then
  echo "--recompute and --limit cannot be combined" >&2
  exit 2
fi
if [[ ! "$CONCURRENCY" =~ ^[1-9][0-9]*$ ]]; then
  echo "--concurrency must be a positive integer" >&2
  exit 2
fi
if [[ ! "$MAX_RETRIES" =~ ^[0-9]+$ ]]; then
  echo "MAX_RETRIES must be a non-negative integer" >&2
  exit 2
fi
if [[ ! "$TIMEOUT_MULTIPLIER" =~ ^[0-9]+([.][0-9]+)?$ ]]; then
  echo "TIMEOUT_MULTIPLIER must be a positive number" >&2
  exit 2
fi

case "$MODEL" in
  slayer-1b)
    if [[ -f "$HERE/results/slayer-1b.json" ]]; then
      cat "$HERE/results/slayer-1b.json"
    else
      echo "missing committed result: $HERE/results/slayer-1b.json" >&2
      exit 2
    fi
    exit 0
    ;;
  bielik-11b-v3.1)
    ;;
  *)
    echo "unknown model-id: $MODEL (expected bielik-11b-v3.1 or slayer-1b)" >&2
    exit 2
    ;;
esac

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! "$PYTHON_BIN" -c "import sys" >/dev/null 2>&1; then
  if command -v python >/dev/null 2>&1 && python -c "import sys" >/dev/null 2>&1; then
    PYTHON_BIN="python"
  else
    echo "python3/python not found or not executable" >&2
    exit 2
  fi
fi

if [[ "$RECOMPUTE" == "1" ]]; then
  if [[ ! -f "$RESULTS_JSONL" ]]; then
    echo "no committed artifact at $RESULTS_JSONL" >&2
    exit 2
  fi
  "$PYTHON_BIN" "$HERE/recompute_swebench.py" "$RESULTS_JSONL"
  exit 0
fi

if [[ -z "${FABRYKA_API_KEY:-}" ]]; then
  echo "FABRYKA_API_KEY is not set; export it before running bielik-11b-v3.1" >&2
  exit 2
fi
export FABRYKA_API_KEY

for tool in harbor docker; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "required tool not found: $tool (run vm_setup.sh first, or use prepared VM)" >&2
    exit 2
  fi
done

HARBOR_VERSION_TEXT="$(harbor --version 2>&1 || true)"
echo "harbor: ${HARBOR_VERSION_TEXT}"
if [[ "$HARBOR_VERSION_TEXT" != *"$HARBOR_EXPECTED_VERSION"* ]]; then
  echo "Harbor ${HARBOR_EXPECTED_VERSION} required (see vm_setup.sh); found: ${HARBOR_VERSION_TEXT}" >&2
  exit 2
fi

if ! docker info >/dev/null 2>&1; then
  echo "Docker is not available to this user (docker info failed)" >&2
  exit 2
fi

if [[ "$(uname -m)" != "x86_64" ]]; then
  echo "warning: SWE-bench task images are x86_64; current architecture is $(uname -m)" >&2
fi

# OpenCode config: Fabryka OpenAI-compatible provider. API key is an env reference only.
OPENCODE_CONFIG="$(cat <<JSON
{
  "\$schema": "https://opencode.ai/config.json",
  "agent": {
    "build": {
      "steps": 250,
      "temperature": 0.6,
      "top_p": 0.95
    }
  },
  "provider": {
    "fabryka": {
      "npm": "@ai-sdk/openai-compatible",
      "name": "Fabryka AI",
      "options": {
        "baseURL": "${FABRYKA_BASE_URL}",
        "apiKey": "{env:FABRYKA_API_KEY}"
      },
      "models": {
        "${MODEL}": {
          "name": "${MODEL}",
          "tool_call": true,
          "temperature": true,
          "limit": {
            "context": 32768,
            "output": 8192
          },
          "options": {
            "temperature": 0.6,
            "top_p": 0.95
          }
        }
      }
    }
  }
}
JSON
)"

"$PYTHON_BIN" -c 'import json, sys; json.loads(sys.argv[1])' "$OPENCODE_CONFIG"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
if [[ -z "$RUN_ID" ]]; then
  RUN_ID="${MODEL//\//_}-${STAMP}"
fi

if [[ -n "$LIMIT" ]]; then
  JOBS_ROOT="$JOBS_ROOT/limit"
  RUN_ID="${RUN_ID}-limit-${LIMIT}"
fi
JOB_DIR="$JOBS_ROOT/$RUN_ID"
mkdir -p "$JOBS_ROOT"

CMD=(
  harbor run
  --dataset "$DATASET"
  --agent opencode
  --model "fabryka/${MODEL}"
  --base-url "$FABRYKA_BASE_URL"
  --api-key-name FABRYKA_API_KEY
  --n-attempts 1
  --n-concurrent "$CONCURRENCY"
  --max-retries "$MAX_RETRIES"
  --timeout-multiplier "$TIMEOUT_MULTIPLIER"
  --jobs-dir "$JOBS_ROOT"
  --job-name "$RUN_ID"
  --ak "version=${OPENCODE_VERSION}"
  --ak "opencode_config=${OPENCODE_CONFIG}"
)

if [[ ! -f "${HARBOR_REPO}/registry.json" ]]; then
  echo "${HARBOR_REPO}/registry.json not found: the dataset must resolve from the pinned Harbor checkout (run vm_setup.sh)" >&2
  exit 2
fi
CMD+=(--registry-path "${HARBOR_REPO}/registry.json")

if [[ -n "$LIMIT" ]]; then
  # Harbor's --n-tasks selects the first N tasks in dataset order.
  CMD+=(--n-tasks "$LIMIT")
fi
if [[ "$DRY_RUN" == "1" ]]; then
  CMD+=(--dry-run)
fi

printf 'running:'
printf ' %q' "${CMD[@]}"
printf '\n'

"${CMD[@]}"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "dry run complete; no trials executed"
  exit 0
fi

if [[ -f "$JOB_DIR/result.json" ]]; then
  "$PYTHON_BIN" "$HERE/recompute_swebench.py" "$JOB_DIR" --out "$JOB_DIR/summary.json"
  echo "summary: $JOB_DIR/summary.json"
else
  echo "warning: $JOB_DIR/result.json not found; inspect $JOBS_ROOT for the job output" >&2
fi
