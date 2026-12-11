#!/usr/bin/env python3
"""Pick the next topic from a file, rotating once per call."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "config" / "topics.txt"
    topics = [
        line.strip()
        for line in source.read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ] if source.exists() else []
    if not topics:
        print("no topics in " + str(source), file=sys.stderr)
        return 1
    state = ROOT / "memory" / ".topic_cursor"
    state.parent.mkdir(parents=True, exist_ok=True)
    cursor = int(state.read_text().strip() or 0) if state.exists() else 0
    print(topics[cursor % len(topics)])
    state.write_text(str((cursor + 1) % len(topics)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
