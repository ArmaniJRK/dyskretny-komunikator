#!/bin/sh
# Rust core: lockfile przypięty, build offline i bez sieci.
set -eu
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v cargo >/dev/null 2>&1 || { echo "Brak cargo w PATH" >&2; exit 127; }
rustc --version
cd "$ROOT_DIR/rust"
cargo test --locked --offline
