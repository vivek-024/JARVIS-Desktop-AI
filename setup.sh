#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  for py in python3.11 python3.12 python3; do
    if command -v "$py" >/dev/null && "$py" -c 'import sys;assert sys.version_info[:2] in ((3,11),(3,12))'; then
      "$py" -m venv .venv
      break
    fi
  done
fi
[[ -x .venv/bin/python ]] || { echo "Install Python 3.11 or 3.12 with venv support."; exit 1; }
node -e "const [a,b]=process.versions.node.split('.').map(Number); process.exit(a>22 || (a===22 && b>=12) ? 0 : 1)" || { echo "Install Node.js 24 LTS with npm."; exit 1; }
[[ -f .env ]] || cp .env.example .env
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-desktop.txt
.venv/bin/python -m pip check
npm ci --include=dev --ignore-scripts --no-audit --no-fund
npm run runtime
[[ -f dist/index.html ]] || npm run build
echo 'Ready. Run npm start inside this folder.'
