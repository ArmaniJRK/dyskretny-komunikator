"""Restricted Python AST → portable IR → JavaScript ES-module translator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from translations.ir import TranslationError, lower_python
from translations.backends.javascript import emit_javascript


def translate(source: str) -> str:
    return emit_javascript(lower_python(source))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--emit-ir", action="store_true", help="print portable IR as JSON")
    args = parser.parse_args(argv)
    try:
        source = args.input.read_text(encoding="utf-8")
        result = (json.dumps(lower_python(source), ensure_ascii=False, indent=2) + "\n"
                  if args.emit_ir else translate(source))
    except (OSError, TranslationError, ValueError) as exc:
        parser.exit(2, f"translation error: {exc}\n")
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
