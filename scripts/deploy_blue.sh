#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
python3 "$ROOT/scripts/verify_env_isolation.py" --env blue
BRANCH="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)"
if [ "$BRANCH" != "blue" ]; then
  echo "ABORT: Must be on branch 'blue', got '$BRANCH'." >&2
  exit 1
fi
if [ -f "$ROOT/.vercel/project.json" ] && grep -Eq "archipelago-sigir|prj_BjRCpNfUItbG8BO26CIQbPhP1oi9" "$ROOT/.vercel/project.json"; then
  echo "ABORT: .vercel/project.json points to archipelago-sigir!" >&2
  exit 1
fi
if [ "${EXECUTE_DEPLOY:-0}" = "1" ]; then
  echo "ABORT: Do NOT run 'vercel --prod' from this machine (local Vercel CLI is scoped to team 'sigir1' / archipelago-sigir)." >&2
  echo "Deploy archipelago-blue via: git push origin blue" >&2
  exit 1
fi
echo "DRY-RUN OK: Verified blue isolation. Deploy archipelago-blue via: git push origin blue"
