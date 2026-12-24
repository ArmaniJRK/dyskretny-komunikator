#!/bin/sh
# Kotlin/JVM core: ten sam runner używany lokalnie i w CI.
set -eu
ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
command -v java >/dev/null 2>&1 || { echo "Brak Java w PATH" >&2; exit 127; }
command -v kotlinc >/dev/null 2>&1 || { echo "Brak kotlinc w PATH" >&2; exit 127; }
java -version
kotlinc -version
bash "$ROOT_DIR/kotlin/run-tests.sh"
