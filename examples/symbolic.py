"""Differentiate and simplify polynomials using patternmatching 4.1.

Run with: python symbolic.py 'x*x + 3*x + 7' x
Expressions are integers, variable names, or (operator, left, right) tuples.
"""

import argparse
import ast
import operator

from patternmatching import Like, Name, bind, like, peek, record


def derivative(expr, variable="x"):
    """Build the derivative tree, keeping every term for the next pass."""
    if isinstance(expr, (int, str)):
        return 1 if expr == variable else 0

    def d(part):
        return derivative(part, variable)

    if hit := peek(expr, ("+", bind.u, bind.v)):
        m = hit.bindings
        return ("+", d(m.u), d(m.v))

    if hit := peek(expr, ("*", bind.u, bind.v)):
        m = hit.bindings
        return ("+", ("*", d(m.u), m.v), ("*", m.u, d(m.v)))

    if hit := peek(expr, ("**", bind.u, bind.n)):
        m = hit.bindings
        if m.n == 0:
            return 0
        power = ("**", m.u, m.n - 1)
        return ("*", ("*", m.n, power), d(m.u))

    raise ValueError(f"Unknown expression: {expr!r}")


def coefficient(value):
    """Capture a nonzero integer. Separate rules handle zero."""
    return value if type(value) is int else None


c = like(coefficient, "c")
d = like(coefficient, "d")

RULES = [
    (("+", bind.u, 0), lambda m: m.u),
    (("+", 0, bind.u), lambda m: m.u),
    (("*", bind.u, 0), lambda m: 0),
    (("*", 0, bind.u), lambda m: 0),
    (("*", bind.u, 1), lambda m: m.u),
    (("*", 1, bind.u), lambda m: m.u),
    (("**", bind.u, 0), lambda m: 1),
    (("**", bind.u, 1), lambda m: m.u),
    (("+", bind.u, ("*", -1, bind.u)), lambda m: 0),
    (("+", ("*", -1, bind.u), bind.u), lambda m: 0),
    (("+", bind.u, bind.u), lambda m: ("*", 2, m.u)),
    (("*", bind.u, bind.u), lambda m: ("**", m.u, 2)),
    (("*", bind.u, c), lambda m: ("*", m.c, m.u)),
    (("*", c, ("*", d, bind.u)), lambda m: ("*", ("*", m.c, m.d), m.u)),
]

OPERATIONS = {"+": operator.add, "*": operator.mul, "**": operator.pow}


def simplify(expr, steps=None):
    """Reduce children first. Optionally save each local rewrite."""
    if not isinstance(expr, tuple):
        return expr

    op, left, right = expr
    a = simplify(left, steps)
    b = simplify(right, steps)
    node = (op, a, b)

    if isinstance(a, int) and isinstance(b, int):
        result = OPERATIONS[op](a, b)
        if result.bit_length() > 256:
            raise ValueError("Use smaller constants or powers.")
        rule = "Fold constants"
    else:
        for pattern, replace in RULES:
            if hit := peek(node, pattern):
                result = replace(hit.bindings)
                rule = show(pattern)
                break
        else:
            return node

    if steps is not None:
        steps.append((rule, show(node), show(result)))
    return simplify(result, steps)


def parse(text):
    """Translate a small subset of Python's expression syntax into tuples."""
    if len(text) > 120:
        raise ValueError("Use at most 120 characters.")
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError:
        raise ValueError(
            "Check parentheses and use * for multiplication."
        ) from None
    if sum(1 for _ in ast.walk(tree)) > 64:
        raise ValueError("Try a shorter expression.")

    def convert(node):
        if hit := peek(node, record(ast.Name, id=bind.name)):
            return hit.bindings.name
        if hit := peek(node, record(ast.Constant, value=bind.number)):
            number = hit.bindings.number
            if type(number) is int and number.bit_length() <= 64:
                return number
            raise ValueError("Use integers of at most 64 bits.")
        if hit := peek(node, record(ast.UnaryOp, op=ast.USub, operand=bind.u)):
            return ("*", -1, convert(hit.bindings.u))

        binary = record(ast.BinOp, left=bind.a, op=bind.op, right=bind.b)
        if hit := peek(node, binary):
            m = hit.bindings
            a, b = convert(m.a), convert(m.b)
            if isinstance(m.op, ast.Add):
                return ("+", a, b)
            if isinstance(m.op, ast.Sub):
                return ("+", a, ("*", -1, b))
            if isinstance(m.op, ast.Mult):
                return ("*", a, b)
            if isinstance(m.op, ast.Pow):
                if type(b) is not int or not 0 <= b <= 12:
                    raise ValueError("Use a literal integer power from 0 to 12.")
                return ("**", a, b)

        raise ValueError("Use names, integers, +, -, *, ** and parentheses only.")

    return convert(tree.body)


SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def show(expr, outer=0):
    """Print a tree or pattern with parentheses where precedence needs them."""
    if isinstance(expr, Name):
        return expr.value
    if isinstance(expr, Like):
        return expr.name
    if not isinstance(expr, tuple):
        text = str(expr)
        return f"({text})" if outer > 2 and text.startswith("-") else text
    op, a, b = expr
    if op == "**":
        level = 3
        text = show(a, 4) + str(b).translate(SUPERSCRIPT)
    elif op == "*":
        level = 2
        text = f"-{show(b, 2)}" if a == -1 else f"{show(a, 2)} · {show(b, 3)}"
    else:
        level = 1
        left, right = show(a, 1), show(b, 1)
        text = (
            f"{left} - {right[1:]}"
            if right.startswith("-")
            else f"{left} + {right}"
        )
    return f"({text})" if level < outer else text


def explain(text, variable="x"):
    """Return the same worked example for the command line and the docs."""
    if variable is not None and (
        not variable.isidentifier() or len(variable) > 32
    ):
        raise ValueError("Choose a variable name such as x or y.")
    expr = parse(text)
    raw = expr if variable is None else derivative(expr, variable)
    steps = []
    result = simplify(raw, steps)
    return {
        "expression": show(expr),
        "variable": variable,
        "raw": show(raw),
        "result": show(result),
        "steps": steps,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expression", nargs="?", default="x*x + 3*x + 7")
    parser.add_argument("variable", nargs="?", default="x")
    parser.add_argument(
        "--simplify", action="store_true", help="skip differentiation"
    )
    args = parser.parse_args()
    variable = None if args.simplify else args.variable
    try:
        example = explain(args.expression, variable)
    except ValueError as error:
        parser.error(str(error))
    if variable is None:
        print(example["expression"])
    else:
        print(f"d/d{variable} ({example['expression']})")
        print(f"  = {example['raw']}")
    for rule, before, after in example["steps"]:
        print(f"    {before} → {after}   [{rule}]")
    print(f"  = {example['result']}")
