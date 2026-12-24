# Source translators and portable IR

## First implemented path: Python → JavaScript ES modules

```sh
python -m translations.py2js input.py -o output.mjs
python -m translations.py2js input.py --emit-ir
python -m unittest tests.test_py2js tests.test_translation_ir -v
```

The Python front end lowers the supported AST subset to **portable IR v1**
(`translations/ir.py`, schema: `translations/ir-v1.schema.json`). The
JavaScript backend (`translations/backends/javascript.py`) consumes that IR.
This separation is the intended foundation for the other target backends;
it is not yet a multi-language compiler.

### Supported Python subset

- top-level function definitions, required positional parameters, and returns;
- simple name assignments, expression statements, `if/else`, and `pass`;
- strings, finite numbers, booleans, `None`, lists/tuples and string-key dictionaries;
- arithmetic, single comparisons, `and/or/not`;
- calls to `print`, `len`, `str`, `int`, `float`, and `bool`.

### Explicit limitations

Loops, classes, imports, exceptions, comprehensions, async syntax, nested functions,
annotations, decorators, default/keyword arguments, attribute access/calls, chained
comparisons and arbitrary function calls are rejected with line-numbered diagnostics.
The backend models common Python truthiness, but this subset is not a full Python
runtime: numeric precision, object equality, all conversion edge cases, and Python
container formatting are not guaranteed to match exactly. Do not use it to translate
security-sensitive or production application logic without adding conformance tests.

Each additional direction needs its own parser/front end or source-specific IR
lowering and a target backend. A direction is complete only after generated code
parses/runs and semantic conformance tests pass. No other direction is currently
claimed as implemented.
