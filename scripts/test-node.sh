#!/bin/sh
# Node.js core: wbudowany runner, bez instalowania zależności.
set -eu
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v node >/dev/null 2>&1 || { echo "Brak node w PATH" >&2; exit 127; }
node --version
cd "$ROOT_DIR/node"
npm test
