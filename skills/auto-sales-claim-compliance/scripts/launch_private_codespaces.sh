#!/usr/bin/env bash
# Safe launch of the CURRENT AutoClaim React workbench on a NEW Codespaces port.
# Does not terminate old services, change branches, or expose a public port.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "$SKILL_DIR/../.." && pwd)"
TARGET_BRANCH="feature/auto-sales-claim-compliance-skill-v01"
PORT="${1:-8511}"

if [[ ! "$PORT" =~ ^[0-9]+$ ]] || (( PORT < 1024 || PORT > 65535 )); then
  echo "Invalid port: $PORT" >&2
  exit 1
fi

CURRENT_BRANCH="$(git -C "$REPO_DIR" branch --show-current)"
if [[ "$CURRENT_BRANCH" != "$TARGET_BRANCH" ]]; then
  echo "Wrong branch: '$CURRENT_BRANCH'. Expected '$TARGET_BRANCH'. Do not switch branches over local changes." >&2
  exit 1
fi

cd "$SKILL_DIR"
if [[ ! -f frontend/src/design-glass.css ]] || ! grep -q "design-glass.css" frontend/src/main.tsx; then
  echo "This checkout does not contain the restored AutoClaim glass design. Run 'git pull --ff-only' from the repo root." >&2
  exit 1
fi
if ! grep -q "V0.6 RC · UI 2 · 恢复版" frontend/src/main.tsx; then
  echo "This checkout lacks the AutoClaim editor frontend. Stop to investigate." >&2
  exit 1
fi

# Codespaces may start a fresh non-login shell without Node.js on PATH.
# Try system/preinstalled nvm locations, then bootstrap a local pinned nvm.
# This is idempotent and does not modify system packages or the repo branch.
have_node22() {
  command -v node >/dev/null 2>&1 &&
  command -v npm >/dev/null 2>&1 &&
  [[ "$(node -p 'Number(process.versions.node.split(".")[0])' 2>/dev/null)" -ge 22 ]]
}
if ! have_node22; then
  for location in "${NVM_DIR:-}" "$HOME/.nvm" /usr/local/share/nvm /opt/nvm; do
    if [[ -n "$location" && -s "$location/nvm.sh" ]]; then
      export NVM_DIR="$location"
      # nvm's own shell initialization is not guaranteed to be nounset-safe.
      set +u
      # shellcheck disable=SC1090
      source "$NVM_DIR/nvm.sh"
      set -u
      break
    fi
  done
fi
if ! have_node22; then
  export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
  if ! command -v nvm >/dev/null 2>&1; then
    if [[ -e "$NVM_DIR" && ! -f "$NVM_DIR/nvm.sh" ]]; then
      echo "Node.js is missing, and $NVM_DIR exists without a working nvm.sh. Please check the directory." >&2
      exit 1
    fi
    if [[ ! -d "$NVM_DIR" ]]; then
      echo "Node.js 22 not found; installing nvm v0.40.3 under $NVM_DIR..."
      git clone --quiet --depth 1 --branch v0.40.3 https://github.com/nvm-sh/nvm.git "$NVM_DIR"
    fi
    set +u
    # shellcheck disable=SC1090
    source "$NVM_DIR/nvm.sh"
    set -u
  fi
  echo "Installing / activating Node.js 22 for this Codespace..."
  set +u
  nvm install 22
  nvm use 22
  nvm alias default 22 >/dev/null
  set -u
fi
if ! have_node22; then
  echo "Node.js 22 and npm are unavailable. Verify network access to nodejs.org and github.com." >&2
  exit 1
fi

echo "Git: $(git -C "$REPO_DIR" rev-parse --short HEAD)"
echo "Node: $(node --version)"
echo "Building frontend (will STOP if build fails)..."
npm --prefix frontend ci
npm --prefix frontend run build
if ! grep -R -q "V0.6 RC · UI 2 · 恢复版" frontend/dist/assets/; then
  echo "Build completed but restored UI version marker was NOT found in dist/assets. Refusing to serve stale frontend." >&2
  exit 1
fi

python - <<PY
import socket
port = int("$PORT")
with socket.socket() as sock:
    if sock.connect_ex(("127.0.0.1", port)) == 0:
        raise SystemExit(f"Port {port} is occupied. Run this script again with a different port (e.g. 8512).")
PY

echo "Frontend: V0.6 RC · UI 2 · 恢复版 (restored glass layout)"
echo "Server endpoint: http://127.0.0.1:$PORT/api/settings"
echo "Open NEW port $PORT via Codespaces Ports; keep visibility PRIVATE."
python -m waitress --listen="0.0.0.0:$PORT" service:app
