#!/usr/bin/env bash
# LiveClaw on the VM (run of 2026-11-29): Docker, node, bun, uv, harness at the pinned revision, image build.
# No keys on the VM disk. Log: /root/setup.log, status: /root/SETUP_STATUS
set -uo pipefail
exec > >(tee -a /root/setup.log) 2>&1
echo START > /root/SETUP_STATUS
export DEBIAN_FRONTEND=noninteractive
apt-get update -q && apt-get install -yq ca-certificates curl git unzip python3-pip >/dev/null
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null && apt-get install -yq nodejs >/dev/null
command -v bun >/dev/null || { curl -fsSL https://bun.sh/install | bash; }
export PATH=$HOME/.bun/bin:$HOME/.local/bin:$PATH
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.12 --default --preview
docker --version; node --version; bun --version; uv --version; python3 --version
cd /root && [ -d LiveClawBench ] || git clone https://github.com/Mosi-AI/LiveClawBench.git
cd LiveClawBench && git checkout -q 303dc77ea8d8b6c5b6fc561348b24d13f0c4e448 && git log --oneline -1
echo BUILD > /root/SETUP_STATUS
t0=$(date +%s)
bash setup.sh && uv pip install -q --python .venv/bin/python "daytona<2" && echo "READY $(( ($(date +%s)-t0)/60 )) min" > /root/SETUP_STATUS || echo "ERROR setup.sh" > /root/SETUP_STATUS
docker images | wc -l; df -h / | tail -1
