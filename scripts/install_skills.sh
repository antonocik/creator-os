#!/usr/bin/env bash
# Installs the five upstream projects this agent composes.
# Skills are cloned, not copied: `git pull` updates them in place.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/.agents/skills"
WITH_POSTIZ=0

for arg in "$@"; do
  case "$arg" in
    --with-postiz) WITH_POSTIZ=1 ;;
    *) echo "unknown flag: $arg" >&2; exit 2 ;;
  esac
done

mkdir -p "$DEST"

clone() {
  local url="$1" name="$2"
  if [ -d "$DEST/$name/.git" ]; then
    echo "updating $name"
    git -C "$DEST/$name" pull --ff-only --quiet
  else
    echo "cloning $name"
    git clone --depth 1 --quiet "$url" "$DEST/$name"
  fi
}

clone https://github.com/mvanhorn/last30days-skill.git last30days-skill
clone https://github.com/coreyhaines31/marketingskills.git marketingskills
clone https://github.com/blader/humanizer.git humanizer
clone https://github.com/heygen-com/hyperframes.git hyperframes

if [ "$WITH_POSTIZ" = "1" ]; then
  clone https://github.com/gitroomhq/postiz-app.git postiz-app
fi

echo
echo "skills installed under $DEST"
echo "last30days engine: $DEST/last30days-skill/skills/last30days/scripts/last30days.py"
echo "hyperframes CLI:   npx hyperframes --help   (Node 22.19+, FFmpeg)"
if [ "$WITH_POSTIZ" = "0" ]; then
  echo "postiz app not cloned; use Postiz Cloud or rerun with --with-postiz to self-host."
fi
echo
echo "Verify with: creator-os doctor --probe"
