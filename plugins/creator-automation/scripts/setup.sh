#!/bin/sh
# Runs before scripts/main.py. The plugin lives inside the creator-os repo, so the
# repo root is two levels up and needs no extra clone.
set -eu
python3 -m pip install --quiet --disable-pip-version-check "PyYAML>=6.0" 2>/dev/null \
  || pip3 install --quiet --disable-pip-version-check "PyYAML>=6.0"
