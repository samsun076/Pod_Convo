#!/bin/sh
# Runs every test: Python (pytest) then the web app (vitest).
set -e
cd "$(dirname "$0")/.."
uv run pytest -q
cd web && npm test
