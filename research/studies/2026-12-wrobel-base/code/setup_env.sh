#!/usr/bin/env bash
# Builds the "new" environment of Bench Team's central run (research/tools/przebieg_centralny.sh, NEW_ENV_PINS)
# on ROCm: research/common/requirements.lock.txt + transformers 5.22.1, lm_eval 0.4.13, peft 0.21.2.
# Deviation: torch is the machine standard 2.14.1+rocm7.2 instead of the lock's torch 2.8.0 (CUDA in the full run).
set -euo pipefail
cd "$(dirname "$0")"
REPO=$(git rev-parse --show-toplevel)
VENV=${VENV:-$PWD/.venv}  # set VENV to keep it elsewhere; .venv then links to it
[[ -d $VENV ]] || uv venv "$VENV" --python 3.12
[[ -e .venv ]] || ln -s "$VENV" .venv
uv pip install --python .venv --link-mode hardlink --index-url https://download.pytorch.org/whl/rocm7.2 torch==2.14.1 triton-rocm==3.8.0
grep -vE '^(torch==|--only-binary)' "$REPO/research/common/requirements.lock.txt" > .lock-no-torch.txt  # uv rejects pip's comma list; same rule via --only-binary below
printf 'torch==2.14.1\ntriton ; sys_platform == "never"\ntorchaudio ; sys_platform == "never"\n' > .overrides.txt
uv pip install --python .venv --link-mode hardlink --overrides .overrides.txt --only-binary numpy --only-binary scipy -r .lock-no-torch.txt pytest
uv pip install --python .venv --link-mode hardlink --overrides .overrides.txt transformers==5.22.1 lm_eval==0.4.13 peft==0.21.2
.venv/bin/python -c "import torch,transformers,lm_eval;print('torch',torch.__version__,'gpu',torch.cuda.get_device_name(0));print('transformers',transformers.__version__,'lm_eval',lm_eval.__version__)"
stat -c 'libtorch_hip links: %h' .venv/lib/python3.12/site-packages/torch/lib/libtorch_hip.so
.venv/bin/pip freeze 2>/dev/null > freeze.txt || uv pip freeze --python .venv > freeze.txt
echo "SETUP OK"
