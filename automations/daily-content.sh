#!/usr/bin/env bash
# Daily content run. Cron-safe: loads .env, rotates the topic, stops on error.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

TOPIC="${1:-$(python3 scripts/pick_topic.py)}"
export PATH="$HOME/.local/bin:$PATH"

echo "[$(date -Iseconds)] topic: $TOPIC"
creator-os run --topic "$TOPIC" --until publish
creator-os status --run "$(ls -1t runs | head -n1)"
