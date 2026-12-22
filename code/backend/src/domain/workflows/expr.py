"""A small, safe expression language for workflow conditions and values.

Allowed: literals, names resolved from the run context (dotted paths such as
``payment.amount`` or ``input.limit``), comparisons, ``and``/``or``/``not``,
arithmetic (+ - * / %), ``in``, and a few functions (``len``, ``lower``,
``upper``, ``abs``, ``min``, ``max``, ``decimal``). No attribute access on
Python objects, no imports, no indexing into arbitrary objects, no lambdas.
Money values in the context are decimal strings; use ``decimal(x)`` to
compare them numerically without floats.
"""

import ast
import operator
from decimal import Decimal, InvalidOperation

from ..errors import ValidationFailed

MAX_LENGTH = 500

_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_CMP = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


def _decimal(v):
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        raise ValidationFailed(f"decimal(): '{v}' is not a number")


_FUNCS = {
    "len": len,
    "lower": lambda s: str(s).lower(),
    "upper": lambda s: str(s).upper(),
    "abs": abs,
    "min": min,
    "max": max,
    "decimal": _decimal,
}


class ExpressionError(ValidationFailed):
    pass


def parse(source: str) -> ast.Expression:
    if not isinstance(source, str) or not source.strip():
        raise ExpressionError("Expression is empty")
    if len(source) > MAX_LENGTH:
        raise ExpressionError(f"Expression is longer than {MAX_LENGTH} characters")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ExpressionError(f"Invalid expression: {exc.msg}")
    for node in ast.walk(tree):
        if (
            isinstance(
                node,
                (
                    ast.Expression,
                    ast.BoolOp,
                    ast.And,
                    ast.Or,
                    ast.UnaryOp,
                    ast.Not,
                    ast.USub,
                    ast.BinOp,
                    ast.Compare,
                    ast.Constant,
                    ast.Name,
                    ast.Load,
                    ast.List,
                    ast.Tuple,
                ),
            )
            or type(node) in _BIN
            or type(node) in _CMP
        ):
            continue
        if isinstance(node, ast.Attribute):
            if not _is_dotted(node):
                raise ExpressionError(
                    "Only dotted context paths like payment.amount are allowed"
                )
            continue
        if isinstance(node, ast.Call):
            if (
                not isinstance(node.func, ast.Name)
                or node.func.id not in _FUNCS
                or node.keywords
            ):
                raise ExpressionError(f"Allowed functions: {', '.join(sorted(_FUNCS))}")
            continue
        raise ExpressionError(f"'{type(node).__name__}' is not allowed in expressions")
    return tree


def _is_dotted(node) -> bool:
    while isinstance(node, ast.Attribute):
        if node.attr.startswith("_"):
            return False
        node = node.value
    return isinstance(node, ast.Name) and not node.id.startswith("_")


def _path(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    parts.append(node.id)
    return list(reversed(parts))


def _lookup(ctx: dict, parts):
    cur = ctx
    for p in parts:
        if isinstance(cur, dict) and p in cur:
            cur = cur[p]
        else:
            return None
    return cur


def _eval(node, ctx):
    if isinstance(node, ast.Expression):
        return _eval(node.body, ctx)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in ("true", "True"):
            return True
        if node.id in ("false", "False"):
            return False
        if node.id in ("null", "None"):
            return None
        return _lookup(ctx, [node.id])
    if isinstance(node, ast.Attribute):
        return _lookup(ctx, _path(node))
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval(e, ctx) for e in node.elts]
    if isinstance(node, ast.BoolOp):
        vals = (_eval(v, ctx) for v in node.values)
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, ctx)
        return (not v) if isinstance(node.op, ast.Not) else -v
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, ctx), _eval(node.right, ctx)
        if isinstance(node.op, ast.Mult) and (
            isinstance(left, (str, list)) or isinstance(right, (str, list))
        ):
            raise ExpressionError("Repeating text or lists is not allowed")
        if (
            isinstance(node.op, ast.Add)
            and isinstance(left, (str, list))
            and len(left) + len(right if isinstance(right, (str, list)) else "")
            > 10_000
        ):
            raise ExpressionError("Result is too long")
        return _BIN[type(node.op)](left, right)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, ctx)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval(comp, ctx)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        return _FUNCS[node.func.id](*[_eval(a, ctx) for a in node.args])
    raise ExpressionError(f"Unsupported expression: {type(node).__name__}")


def evaluate(source: str, ctx: dict):
    tree = parse(source)
    try:
        return _eval(tree, ctx)
    except ExpressionError:
        raise
    except Exception as exc:  # TypeError comparing None to int, division by zero, ...
        raise ExpressionError(f"Expression failed: {type(exc).__name__}: {exc}")
