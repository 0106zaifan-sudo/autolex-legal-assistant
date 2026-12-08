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
  echo "This checkout does not contain the latest AutoClaim visual layer. Run 'git pull --ff-only' from the repo root." >&2
  exit 1
fi
if ! grep -q "V0.6 RC · UI 2" frontend/src/main.tsx; then
  echo "This checkout lacks the AutoClaim V0.6 frontend. Stop to investigate." >&2
  exit 1
fi

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
if [[ -s "$NVM_DIR/nvm.sh" ]]; then
  # shellcheck disable=SC1091
  source "$NVM_DIR/nvm.sh"
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "npm not found. Load Node.js 22 in this Codespace before building." >&2
  exit 1
fi

echo "Git: $(git -C "$REPO_DIR" rev-parse --short HEAD)"
echo "Node: $(node --version)"
echo "Building frontend (will STOP if build fails)..."
npm --prefix frontend ci
npm --prefix frontend run build
if ! grep -R -q "V0.6 RC · UI 2" frontend/dist/assets/; then
  echo "Build completed but V0.6 version marker was NOT found in dist/assets. Refusing to serve stale frontend." >&2
  exit 1
fi

python - <<PY
import socket
port = int("$PORT")
with socket.socket() as sock:
    if sock.connect_ex(("127.0.0.1", port)) == 0:
        raise SystemExit(f"Port {port} is occupied. Run this script again with a different port (e.g. 8512).")
PY

echo "Frontend: V0.6 RC · UI 2 (review-first theme)"
echo "Server endpoint: http://127.0.0.1:$PORT/api/settings"
echo "Open NEW port $PORT via Codespaces Ports; keep visibility PRIVATE."
python -m waitress --listen="0.0.0.0:$PORT" service:app
