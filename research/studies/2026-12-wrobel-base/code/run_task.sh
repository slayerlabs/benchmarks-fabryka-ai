#!/usr/bin/env bash
# run_task.sh LABEL TASK: one test of Bench Team's central run, with the same command as the full run of 2026-11
# (research/studies/2026-10-lm-eval-benchmarks/results/full-run-2026-11/manifest.jsonl): float32, batch 1, full set.
set -euo pipefail
cd "$(dirname "$0")"
L=$1 T=$2
R=$(git rev-parse --show-toplevel)/research
case $L in
  lfm3-1.7b-base)     REPO=LiquidAI/LFM3-1.7B-Base;      REV=545fc8f4c7b5fa9f405105274cd29c4f8f44b526 ;;
  wrobel-1.7b-preview) REPO=SlayerLab/Wrobel-1.7B-Preview; REV=4177e4621878eb893ff796aa1ed006c2aa1455e4 ;;
  bielik-1.5b-v3)     REPO=speakleash/Bielik-1.5B-v3;      REV=4b25049621bf3952a1fc9314c89773102eda0333 ;;
  *) echo "unknown label $L" >&2; exit 2 ;;
esac
OUT=runs/$T/$L
mkdir -p "$OUT"
export HIP_VISIBLE_DEVICES=0 AMDGPU_ASIC_ID_TABLE_PATHS=/usr/share/libdrm
COMMON=(--repo $REPO --revision $REV --model_path "$PWD/models/$L" --zadania $T --probka pelna --device cuda --batch 1
        --eval_gpu AMD_Radeon_RX_7900_XTX --etykieta $L --wyjscie "$PWD/$OUT")
start=$(date +%s)
if [[ $T == MMLUPL ]]; then
  .venv/bin/python mmlu_pl.py "$L" "$PWD/models/$L" "$PWD/$OUT"
elif [[ $T == T53 ]]; then
  ( cd $R && "$OLDPWD/.venv/bin/python" studies/2026-10-lm-eval-benchmarks/benchmarks/ewok/ewok.py przebieg "${COMMON[@]}" )
else
  ( cd $R && "$OLDPWD/.venv/bin/python" common/ewaluuj.py --model hf "${COMMON[@]}" --trust_remote_code )
fi 2>&1 | tee "$OUT/log.txt"
echo "DONE $L $T in $(( $(date +%s) - start )) s"
