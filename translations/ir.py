"""Versioned language-neutral IR for a deliberately restricted Python subset."""
from __future__ import annotations

import ast
from typing import Any


class TranslationError(ValueError):
    """Source cannot be represented by the selected translator subset."""


_BINOPS = {
    ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "div",
    ast.FloorDiv: "floor_div", ast.Mod: "mod", ast.Pow: "pow",
}
_CMPOPS = {
    ast.Eq: "eq", ast.NotEq: "ne", ast.Lt: "lt", ast.LtE: "le",
    ast.Gt: "gt", ast.GtE: "ge",
}
_UNARY = {ast.UAdd: "positive", ast.USub: "negative", ast.Not: "not"}
_BUILTINS = {"print", "len", "str", "int", "float", "bool"}
_JS_RESERVED = set("""await break case catch class const continue debugger default delete
do else enum export extends false finally for function if import in instanceof
let new null return static super switch this throw true try typeof var void
while with yield""".split())


def _fail(node: ast.AST, message: str) -> TranslationError:
    return TranslationError(f"line {getattr(node, 'lineno', 1)}: {message}")


def _identifier(name: str, node: ast.AST) -> str:
    if not name.isidentifier() or name in _JS_RESERVED:
        raise _fail(node, f"identifier {name!r} cannot be represented safely in JavaScript")
    return name


def _expr(node: ast.AST) -> dict[str, Any]:
    line = getattr(node, "lineno", 1)
    if isinstance(node, ast.Constant):
        value = node.value
        if value is None or isinstance(value, (str, int, float, bool)):
            if isinstance(value, float) and not (float("-inf") < value < float("inf")):
                raise _fail(node, "non-finite floating point literals are unsupported")
            return {"kind": "literal", "value": value, "line": line}
        raise _fail(node, "unsupported constant")
    if isinstance(node, ast.Name):
        return {"kind": "name", "name": _identifier(node.id, node), "line": line}
    if isinstance(node, (ast.List, ast.Tuple)):
        return {"kind": "array", "items": [_expr(x) for x in node.elts], "line": line}
    if isinstance(node, ast.Dict):
        entries = []
        for key, value in zip(node.keys, node.values):
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                raise _fail(node, "dictionary keys must be string literals")
            entries.append({"key": key.value, "value": _expr(value)})
        return {"kind": "object", "entries": entries, "line": line}
    if isinstance(node, ast.BinOp):
        operator = _BINOPS.get(type(node.op))
        if operator is None:
            raise _fail(node, f"unsupported binary operator: {type(node.op).__name__}")
        return {"kind": "binary", "operator": operator, "left": _expr(node.left),
                "right": _expr(node.right), "line": line}
    if isinstance(node, ast.UnaryOp):
        operator = _UNARY.get(type(node.op))
        if operator is None:
            raise _fail(node, f"unsupported unary operator: {type(node.op).__name__}")
        return {"kind": "unary", "operator": operator, "operand": _expr(node.operand), "line": line}
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        return {"kind": "boolean", "operator": "and" if isinstance(node.op, ast.And) else "or",
                "values": [_expr(x) for x in node.values], "line": line}
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        operator = _CMPOPS.get(type(node.ops[0]))
        if operator is None:
            raise _fail(node, f"unsupported comparison operator: {type(node.ops[0]).__name__}")
        return {"kind": "compare", "operator": operator, "left": _expr(node.left),
                "right": _expr(node.comparators[0]), "line": line}
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            raise _fail(node, "attribute calls are not supported (for example: object.method())")
        if not isinstance(node.func, ast.Name) or node.func.id not in _BUILTINS:
            raise _fail(node, "only calls to print, len, str, int, float and bool are supported")
        if node.keywords:
            raise _fail(node, "keyword arguments are not supported")
        name = node.func.id
        if name in {"len", "str", "int", "float", "bool"} and len(node.args) != 1:
            raise _fail(node, f"{name}() expects exactly one argument")
        return {"kind": "call", "name": name, "args": [_expr(x) for x in node.args], "line": line}
    if isinstance(node, ast.Attribute):
        raise _fail(node, "attribute access is not supported")
    raise _fail(node, f"unsupported expression: {type(node).__name__}")


def _statements(nodes: list[ast.stmt], *, in_function: bool) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for node in nodes:
        line = getattr(node, "lineno", 1)
        if isinstance(node, ast.FunctionDef):
            if in_function:
                raise _fail(node, "nested function definitions are unsupported")
            if node.decorator_list or node.returns or node.type_comment:
                raise _fail(node, "decorators, annotations and type comments are unsupported")
            if (node.args.posonlyargs or node.args.vararg or node.args.kwarg
                    or node.args.kwonlyargs or node.args.defaults or node.args.kw_defaults):
                raise _fail(node, "only required positional parameters are supported")
            name = _identifier(node.name, node)
            params = [_identifier(arg.arg, arg) for arg in node.args.args]
            if any(arg.annotation or arg.type_comment for arg in node.args.args):
                raise _fail(node, "annotated parameters are unsupported")
            body = list(node.body)
            if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                body = body[1:]  # Python docstring
            result.append({"kind": "function", "name": name, "params": params,
                           "body": _statements(body, in_function=True), "line": line})
        elif isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                raise _fail(node, "only simple name assignments are supported")
            result.append({"kind": "assign", "name": _identifier(node.targets[0].id, node),
                           "value": _expr(node.value), "line": line})
        elif isinstance(node, ast.AnnAssign):
            raise _fail(node, "annotated assignments are unsupported")
        elif isinstance(node, ast.Return):
            if not in_function:
                raise _fail(node, "return is only supported inside a function")
            result.append({"kind": "return",
                           "value": None if node.value is None else _expr(node.value), "line": line})
        elif isinstance(node, ast.Expr):
            result.append({"kind": "expression", "value": _expr(node.value), "line": line})
        elif isinstance(node, ast.If):
            result.append({"kind": "if", "test": _expr(node.test),
                           "body": _statements(node.body, in_function=in_function),
                           "else": _statements(node.orelse, in_function=in_function), "line": line})
        elif isinstance(node, ast.Pass):
            result.append({"kind": "pass", "line": line})
        else:
            raise _fail(node, f"unsupported statement: {type(node).__name__}")
    return result


def lower_python(source: str) -> dict[str, Any]:
    """Parse Python and lower the documented subset to versioned IR."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise TranslationError(f"line {exc.lineno}: {exc.msg}") from exc
    return {"ir_version": 1, "source_language": "python",
            "body": _statements(tree.body, in_function=False)}
