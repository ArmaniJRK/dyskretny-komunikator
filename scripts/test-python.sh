#!/bin/sh
# Wspólny test runner Python dla GitLab CI, GitHub Actions i Termuxa.
set -eu
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT_DIR"
python -m unittest discover -s tests -v
(
  cd "$ROOT_DIR/przypal"
  python -m unittest discover -s tests -v
)
