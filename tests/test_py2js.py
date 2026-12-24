import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from translations.ir import TranslationError, lower_python
from translations.py2js import translate


class PythonToJavaScriptTests(unittest.TestCase):
    def test_function_and_arithmetic(self):
        self.assertIn("export function add(a, b)", translate(
            "def add(a, b):\n    return a + b\n"))

    def test_conditionals_and_boolean_operators_use_python_truthiness(self):
        result = translate(
            "def allowed(friend, enabled):\n"
            "    if friend and enabled:\n"
            "        return True\n"
            "    else:\n"
            "        return False\n"
        )
        self.assertIn("__py_truthy", result)
        self.assertIn("return true;", result)
        self.assertIn("return false;", result)

    def test_literals_lists_dicts_and_builtins(self):
        result = translate(
            'def describe(name):\n'
            '    values = [name, None, 3]\n'
            '    record = {"name": name, "count": len(values)}\n'
            '    print(str(record))\n'
        )
        self.assertIn('[name, null, 3]', result)
        self.assertIn('"name": name', result)
        self.assertIn("__py_len(values)", result)
        self.assertIn("console.log(__py_str(record));", result)

    def test_floor_division_is_explicit(self):
        self.assertIn("Math.floor((a) / (b))", translate("def f(a, b):\n    return a // b\n"))

    def test_rejects_unsupported_syntax_with_line_number(self):
        with self.assertRaisesRegex(TranslationError, r"line 2: unsupported statement: For"):
            translate("def f():\n    for x in range(3):\n        pass\n")

    def test_rejects_attribute_calls_with_specific_diagnostic(self):
        with self.assertRaisesRegex(TranslationError, r"line 2: attribute calls are not supported"):
            translate("def f(x):\n    return x.strip()\n")

    def test_ir_is_language_neutral_and_versioned(self):
        program = lower_python("def add(a, b):\n    return a + b\n")
        self.assertEqual(program["ir_version"], 1)
        self.assertEqual(program["source_language"], "python")
        self.assertEqual(program["body"][0]["kind"], "function")
        self.assertEqual(program["body"][0]["body"][0]["kind"], "return")

    def test_rejects_javascript_reserved_identifiers(self):
        with self.assertRaisesRegex(TranslationError, "cannot be represented safely"):
            translate("def let(x):\n    return x\n")

    def test_rejects_nonfinite_literals(self):
        with self.assertRaisesRegex(TranslationError, "non-finite"):
            translate("def f():\n    return 1e999\n")


if __name__ == "__main__":
    unittest.main()
