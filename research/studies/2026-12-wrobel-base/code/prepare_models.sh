#!/usr/bin/env bash
# Pinned weights. LFM3-1.7B-Base at the revision of Bench Team's full run (2026-11); Bielik-1.5B-v3 for the MMLU-PL
# calibration against the Slayer panel.
# Wrobel-1.7B-Preview: its config.json has an auto_map to configuration_lfm3.py / modeling_lfm3.py / lfm3_conv.py,
# but the repo does not ship them. models/wrobel-1.7b-preview links the Preview snapshot files and adds those three
# files from LFM3-1.7B-Base @ 545fc8f (byte-identical to the copies in SlayerLab/Wrobel-1.7B-SFT).
# Weights stay in the standard HF cache (snapshot_download); models/ holds only symlinks to the pinned snapshots,
# plus those three copied files, since transformers 5.22.1 has no native LFM3 and loads it via trust_remote_code.
set -euo pipefail
cd "$(dirname "$0")"
LFM_REV=545fc8f4c7b5fa9f405105274cd29c4f8f44b526
WROBEL_REV=4177e4621878eb893ff796aa1ed006c2aa1455e4
BIELIK_REV=4b25049621bf3952a1fc9314c89773102eda0333
dl() { .venv/bin/python -c 'import sys; from huggingface_hub import snapshot_download as s; print(s(sys.argv[1], revision=sys.argv[2], ignore_patterns=["assets/*", "checkpoints/*", "scripts/*"]))' "$@"; }
LFM=$(dl LiquidAI/LFM3-1.7B-Base $LFM_REV)
WRB=$(dl SlayerLab/Wrobel-1.7B-Preview $WROBEL_REV)
BLK=$(dl speakleash/Bielik-1.5B-v3 $BIELIK_REV)  # MMLU-PL calibration only
mkdir -p models
ln -sfn "$LFM" models/lfm3-1.7b-base
ln -sfn "$BLK" models/bielik-1.5b-v3
rm -rf models/wrobel-1.7b-preview; mkdir -p models/wrobel-1.7b-preview
for f in "$WRB"/*; do ln -sfn "$f" "models/wrobel-1.7b-preview/$(basename "$f")"; done
for f in configuration_lfm3.py modeling_lfm3.py lfm3_conv.py; do cp -f "$LFM/$f" models/wrobel-1.7b-preview/; done
sha256sum "$LFM/model.safetensors" "$WRB/model.safetensors"
ls -l models/ models/wrobel-1.7b-preview/
echo "MODELS OK"
