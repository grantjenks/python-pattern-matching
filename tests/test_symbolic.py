"""Check the downloadable program against the examples in the guide."""

import pytest

from examples.symbolic import derivative, explain, parse, show, simplify


@pytest.mark.parametrize(
    ("text", "variable", "expected"),
    [
        ("x*x + 3*x + 7", "x", "2 · x + 3"),
        ("(2*x+1)**4", "x", "8 · (2 · x + 1)³"),
        ("3*x**2 + 5*x + 1", "x", "6 · x + 5"),
        ("(x+1)**3", "x", "3 · (x + 1)²"),
        ("(x+1)**3", "y", "0"),
        ("x*y + y**2", "x", "y"),
        ("x*y + y**2", "y", "x + 2 · y"),
        ("(x*x + 1)**2", "x", "2 · (x² + 1) · (2 · x)"),
        ("5*x - 2*x", "x", "3"),
        ("theta**2", "theta", "2 · theta"),
        ("x**0", "x", "0"),
        ("x**1", "x", "1"),
        ("x", "x", "1"),
        ("42", "x", "0"),
    ],
)
def test_derivatives(text, variable, expected):
    assert explain(text, variable)["result"] == expected


def test_equal_subtrees_and_the_order_of_rewrites():
    assert simplify(parse("(x+y)+(x+y)")) == ("*", 2, ("+", "x", "y"))
    assert simplify(parse("(x+y)+(y+x)")) == parse("(x+y)+(y+x)")
    steps = []
    assert simplify(derivative(parse("x*x")), steps) == ("*", 2, "x")
    assert steps == [
        ("1 · u", "1 · x", "x"),
        ("u · 1", "x · 1", "x"),
        ("u + u", "x + x", "2 · x"),
    ]


def test_nested_powers_and_subtraction():
    assert show(parse("(x**2)**3")) == "(x²)³"
    assert show(parse("x-(y+1)")) == "x - (y + 1)"
    assert show(simplify(parse("x*0 + 2**3"))) == "8"


@pytest.mark.parametrize(
    "text",
    [
        "f(x)",
        "x.attr",
        "x/2",
        "True",
        "x^2",
        "x**-1",
        "x**y",
        "x**13",
        "x**(1+1)",
        "1.5",
        "2x",
        "x+",
        "2**12**12",
        "((2**12)**12)**12",
        "1+" * 50 + "1",
        "x" * 121,
    ],
)
def test_reject_unsupported_or_oversize_expressions(text):
    with pytest.raises(ValueError):
        explain(text)


def test_reject_invalid_variable():
    with pytest.raises(ValueError):
        explain("x", "x+y")


def test_simplification_without_differentiation():
    assert explain("(x + 1) + (x + 1)", None)["result"] == "2 · (x + 1)"
    assert explain("x * 2 * 3", None)["result"] == "6 · x"
    assert explain("x * 0", None)["result"] == "0"
    assert explain("(x + 1) - (x + 1)", None)["result"] == "0"
    assert explain("-x + x", None)["result"] == "0"
    for expr in ["x + y", "x*2", "3*(2*x)", "(x*x)*(x*x)", "0**0", "-3*x"]:
        once = simplify(parse(expr))
        assert simplify(once) == once
