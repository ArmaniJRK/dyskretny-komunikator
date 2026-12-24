"""JavaScript ES-module backend for portable translation IR v1."""
from __future__ import annotations

import json
from typing import Any


_BINARY = {"add": "+", "sub": "-", "mul": "*", "div": "/", "mod": "%", "pow": "**"}
_COMPARE = {"eq": "===", "ne": "!==", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}


class JavaScriptBackend:
    def __init__(self) -> None:
        self.helpers: set[str] = set()
        self._temporary = 0

    def expression(self, node: dict[str, Any]) -> str:
        kind = node["kind"]
        if kind == "literal":
            return json.dumps(node["value"], ensure_ascii=False, allow_nan=False)
        if kind == "name":
            return node["name"]
        if kind == "array":
            return "[" + ", ".join(self.expression(x) for x in node["items"]) + "]"
        if kind == "object":
            pairs = (f"{json.dumps(x['key'], ensure_ascii=False)}: {self.expression(x['value'])}"
                     for x in node["entries"])
            return "{" + ", ".join(pairs) + "}"
        if kind == "binary":
            left, right = self.expression(node["left"]), self.expression(node["right"])
            if node["operator"] == "floor_div":
                return f"Math.floor(({left}) / ({right}))"
            return f"({left} {_BINARY[node['operator']]} {right})"
        if kind == "unary":
            value = self.expression(node["operand"])
            if node["operator"] == "not":
                self.helpers.add("truthy")
                return f"(!__py_truthy({value}))"
            return f"({('+' if node['operator'] == 'positive' else '-')}{value})"
        if kind == "boolean":
            self.helpers.add("truthy")
            values = [self.expression(x) for x in node["values"]]
            result = values[-1]
            for value in reversed(values[:-1]):
                temp = f"__py_tmp_{self._temporary}"
                self._temporary += 1
                condition = f"__py_truthy({temp})"
                chosen = result if node["operator"] == "and" else temp
                fallback = temp if node["operator"] == "and" else result
                result = f"(({temp}) => {condition} ? {chosen} : {fallback})({value})"
            return result
        if kind == "compare":
            return f"({self.expression(node['left'])} {_COMPARE[node['operator']]} {self.expression(node['right'])})"
        if kind == "call":
            name, args = node["name"], [self.expression(x) for x in node["args"]]
            if name == "print":
                return "console.log(" + ", ".join(args) + ")"
            if name == "len":
                self.helpers.add("len")
                return f"__py_len({args[0]})"
            if name == "bool":
                self.helpers.add("truthy")
                return f"__py_truthy({args[0]})"
            if name == "str":
                self.helpers.add("str")
                return f"__py_str({args[0]})"
            if name == "int":
                self.helpers.add("int")
                return f"__py_int({args[0]})"
            if name == "float":
                self.helpers.add("float")
                return f"__py_float({args[0]})"
        raise ValueError(f"unsupported IR expression node: {kind}")

    def statement(self, node: dict[str, Any], indent: int = 0, *, top_level: bool = False) -> list[str]:
        pad, kind = "    " * indent, node["kind"]
        if kind == "function":
            prefix = "export " if top_level else ""
            lines = [f"{pad}{prefix}function {node['name']}({', '.join(node['params'])}) {{"]
            for child in node["body"]:
                lines.extend(self.statement(child, indent + 1))
            lines.append(f"{pad}}}")
            return lines
        if kind == "assign":
            # var is intentionally used: Python permits repeated assignment to a local name.
            return [f"{pad}var {node['name']} = {self.expression(node['value'])};"]
        if kind == "return":
            value = "" if node["value"] is None else " " + self.expression(node["value"])
            return [f"{pad}return{value};"]
        if kind == "expression":
            return [f"{pad}{self.expression(node['value'])};"]
        if kind == "pass":
            return [f"{pad};"]
        if kind == "if":
            self.helpers.add("truthy")
            lines = [f"{pad}if (__py_truthy({self.expression(node['test'])})) {{"]
            for child in node["body"]:
                lines.extend(self.statement(child, indent + 1))
            if node["else"]:
                lines.append(f"{pad}}} else {{")
                for child in node["else"]:
                    lines.extend(self.statement(child, indent + 1))
            lines.append(f"{pad}}}")
            return lines
        raise ValueError(f"unsupported IR statement node: {kind}")

    def emit(self, program: dict[str, Any]) -> str:
        if program.get("ir_version") != 1 or program.get("source_language") != "python":
            raise ValueError("unsupported IR version or source language")
        body: list[str] = []
        for node in program["body"]:
            body.extend(self.statement(node, top_level=True))
        helpers: list[str] = []
        if "truthy" in self.helpers:
            helpers.append("""function __py_truthy(value) {
    if (value === null || value === false) return false;
    if (typeof value === "number") return value !== 0 && !Number.isNaN(value);
    if (typeof value === "string") return value.length !== 0;
    if (Array.isArray(value)) return value.length !== 0;
    if (value !== null && typeof value === "object") return Object.keys(value).length !== 0;
    return true;
}""")
        if "len" in self.helpers:
            helpers.append("""function __py_len(value) {
    if (typeof value === "string") return Array.from(value).length;
    if (Array.isArray(value)) return value.length;
    if (value !== null && typeof value === "object") return Object.keys(value).length;
    throw new TypeError("object has no Python length");
}""")
        if "str" in self.helpers:
            helpers.append("""function __py_str(value) {
    if (value === null) return "None";
    if (value === true) return "True";
    if (value === false) return "False";
    return String(value);
}""")
        if "int" in self.helpers:
            helpers.append("""function __py_int(value) {
    if (value === null || (typeof value === "string" && value.trim() === "")) {
        throw new TypeError("int() argument is invalid");
    }
    const number = Number(value);
    if (!Number.isFinite(number)) throw new TypeError("invalid literal for int()");
    return Math.trunc(number);
}""")
        if "float" in self.helpers:
            helpers.append("""function __py_float(value) {
    if (value === null || (typeof value === "string" && value.trim() === "")) {
        throw new TypeError("float() argument is invalid");
    }
    const number = Number(value);
    if (Number.isNaN(number)) throw new TypeError("could not convert value to float");
    return number;
}""")
        sections = helpers + (["\n".join(body)] if body else [])
        return "\n\n".join(sections) + ("\n" if sections else "")


def emit_javascript(program: dict[str, Any]) -> str:
    return JavaScriptBackend().emit(program)
