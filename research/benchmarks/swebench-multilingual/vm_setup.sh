#!/usr/bin/env bash
# Ubuntu 22.04 bootstrap for SWE-bench Multilingual on Harbor + OpenCode.
# Designed to run on the same VM after swebench-verified setup. Idempotent where practical.
#
# Installs/verifies Docker, uv, Python 3.12, Harbor 0.27.0, and a pinned Harbor checkout
# that provides registry.json. Does NOT read/write API keys and does NOT pre-pull task images.
#
# Pinned versions:
#   Harbor   0.27.0 @ 96c86af3bc6d7e92f21fc771d21273be4714c8e9
#   Dataset  swebench_multilingual@1.0 (harbor-datasets @ 61366953049fd63a7dff54f67193bf39f5d1cde6)
#   OpenCode 1.19.6 (installed in task sandbox by Harbor agent)
#
# Log: /root/setup-swebench-multilingual.log
# Status: /root/SETUP_SWEBENCH_MULTILINGUAL_STATUS

set -euo pipefail
exec > >(tee -a /root/setup-swebench-multilingual.log) 2>&1

HARBOR_VERSION="0.27.0"
HARBOR_COMMIT="96c86af3bc6d7e92f21fc771d21273be4714c8e9"
HARBOR_REPO="/opt/harbor"
OPENCODE_VERSION="1.19.6"

echo START > /root/SETUP_SWEBENCH_MULTILINGUAL_STATUS
trap 'echo "ERROR at line $LINENO" > /root/SETUP_SWEBENCH_MULTILINGUAL_STATUS' ERR

export DEBIAN_FRONTEND=noninteractive

apt-get update -q
apt-get install -yq ca-certificates curl git unzip jq python3 python3-venv build-essential >/dev/null

if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker >/dev/null 2>&1 || true

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12 >/dev/null
uv tool install --python 3.12 "harbor==${HARBOR_VERSION}"
export PATH="$HOME/.local/bin:$PATH"

if [[ -x "$HOME/.local/bin/harbor" ]]; then
  ln -sf "$HOME/.local/bin/harbor" /usr/local/bin/harbor
fi
cat >/etc/profile.d/harbor-path.sh <<'EOF'
export PATH="$HOME/.local/bin:$PATH"
EOF
chmod 0644 /etc/profile.d/harbor-path.sh

# Pinned Harbor checkout: run.sh uses its registry.json so dataset resolves to recorded commit.
if [[ ! -d "$HARBOR_REPO/.git" ]]; then
  mkdir -p "$HARBOR_REPO"
  git init -q "$HARBOR_REPO"
fi
if ! git -C "$HARBOR_REPO" remote get-url origin >/dev/null 2>&1; then
  git -C "$HARBOR_REPO" remote add origin https://github.com/harbor-framework/harbor.git
fi
if ! git -C "$HARBOR_REPO" cat-file -e "${HARBOR_COMMIT}^{commit}" 2>/dev/null; then
  if ! git -C "$HARBOR_REPO" fetch -q --depth 1 origin "$HARBOR_COMMIT"; then
    git -C "$HARBOR_REPO" fetch -q --depth 1 origin "refs/tags/v${HARBOR_VERSION}:refs/tags/v${HARBOR_VERSION}"
    HARBOR_COMMIT="$(git -C "$HARBOR_REPO" rev-parse "refs/tags/v${HARBOR_VERSION}^{commit}")"
  fi
fi
git -C "$HARBOR_REPO" checkout -q --detach "$HARBOR_COMMIT"

echo BUILD > /root/SETUP_SWEBENCH_MULTILINGUAL_STATUS

echo "=== versions ==="
docker --version
docker compose version 2>/dev/null || true
uv --version
python3 --version
harbor --version
git -C "$HARBOR_REPO" log --oneline -1

echo "=== registry / dataset ==="
if [[ -f "$HARBOR_REPO/registry.json" ]]; then
  python3 - "$HARBOR_REPO/registry.json" <<'PY'
import json, sys
registry = json.load(open(sys.argv[1], encoding='utf-8'))
entry = next((item for item in registry if item.get('name') == 'swebench_multilingual'), None)
if entry is None:
    raise SystemExit('swebench_multilingual not found in registry.json')
tasks = entry.get('tasks') or []
commit = tasks[0].get('git_commit_id') if tasks else None
print(f"dataset=swebench_multilingual version={entry.get('version')} tasks={len(tasks)} git_commit={commit}")
PY
else
  echo "WARN: $HARBOR_REPO/registry.json missing"
fi
harbor datasets list 2>/dev/null | grep -i "swebench" || echo "WARN: swebench not listed by harbor datasets list"

echo "=== host resources (official SWE-bench minimum: 120 GB disk, 16 GB RAM, 8 cores) ==="
df -h /
free -g
nproc

DISK_KB="$(df -Pk / | awk 'NR==2 {print $4}')"
RAM_MB="$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
CORES="$(nproc)"
if [[ "${DISK_KB:-0}" -lt 125829120 ]]; then
  echo "WARN: less than 120 GB free on / (have $((DISK_KB/1024/1024)) GB)"
fi
if [[ "${RAM_MB:-0}" -lt 16000 ]]; then
  echo "WARN: less than 16 GB RAM (have $((RAM_MB/1024)) GB)"
fi
if [[ "${CORES:-0}" -lt 8 ]]; then
  echo "WARN: fewer than 8 CPU cores (have $CORES)"
fi

echo "=== connectivity (no model API calls) ==="
for url in https://github.com https://huggingface.co https://fabryka.ai https://registry-1.docker.io/v2/; do
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 15 "$url" || echo ERR)"
  echo "$url -> $code"
done

echo "READY harbor=${HARBOR_VERSION} commit=${HARBOR_COMMIT} opencode=${OPENCODE_VERSION} registry=${HARBOR_REPO}/registry.json" > /root/SETUP_SWEBENCH_MULTILINGUAL_STATUS
echo "done; no Docker task images were pulled and no API key was stored"
