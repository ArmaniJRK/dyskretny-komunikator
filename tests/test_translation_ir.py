import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from translations.ir import lower_python, TranslationError


class PortableIRTests(unittest.TestCase):
    def test_boolean_and_collections_have_structured_nodes(self):
        ir = lower_python('def f(a):\n    x = a and [1, 2]\n    return {"x": x}\n')
        body = ir["body"][0]["body"]
        self.assertEqual(body[0]["value"]["kind"], "boolean")
        self.assertEqual(body[0]["value"]["values"][1]["kind"], "array")
        self.assertEqual(body[1]["value"]["kind"], "object")

    def test_rejects_chained_comparisons_until_semantics_are_implemented(self):
        with self.assertRaisesRegex(TranslationError, "unsupported expression: Compare"):
            lower_python("def f(a, b, c):\n    return a < b < c\n")

    def test_rejects_keyword_calls(self):
        with self.assertRaisesRegex(TranslationError, "keyword arguments"):
            lower_python("def f(x):\n    print(x, sep=' ')\n")


if __name__ == "__main__":
    unittest.main()
