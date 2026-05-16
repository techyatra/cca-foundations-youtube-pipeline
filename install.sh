#!/usr/bin/env bash
# Install prerequisites for the CCA-F automated tutorial pipeline (Windows-oriented via winget).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "== Python venv + pip packages =="
if [[ ! -d ".venv" ]]; then
  python -m venv .venv 2>/dev/null || py -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/Scripts/activate 2>/dev/null || source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo "== npm (Reveal.js / highlight.js) =="
if command -v npm >/dev/null 2>&1; then
  npm install
  npm run copy-vendor || true
else
  echo "npm not found — install Node.js LTS if you want local vendor bundles."
fi

echo "== AutoHotkey v2 (winget) =="
if command -v winget >/dev/null 2>&1; then
  winget install --accept-package-agreements --accept-source-agreements AutoHotkey.AutoHotkey || true
else
  echo "winget not found — install AutoHotkey v2 manually."
fi

echo "== FFmpeg (winget) =="
if command -v winget >/dev/null 2>&1; then
  winget install --accept-package-agreements --accept-source-agreements Gyan.FFmpeg || true
else
  echo "winget not found — install FFmpeg and ensure it is on PATH."
fi

echo "== Sanity checks =="
python - <<'PY'
import shutil
if not shutil.which("ffmpeg"):
    print("WARNING: ffmpeg not found on PATH")
else:
    print("ffmpeg is on PATH")
PY

echo "== OBS Studio WebSocket =="
echo "Ensure OBS Studio 28+ is installed and obs-websocket (built-in WebSocket server) is enabled."
echo "Default port is 4455 — set obs_websocket_password in config/settings.json if your OBS requires authentication."

echo "Done."
