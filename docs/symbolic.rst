Build a symbolic differentiator
===============================

.. meta::
   :description: Differentiate a polynomial in your browser. Follow the product rule, chain rule and simplifications, then download the Python program that performed each step.

The derivative of *x · x* is *2 · x*. Apply the product rule literally
and you get *1 · x + x · 1*. Turning one answer into the other is a
pattern matching problem.

.. raw:: html
   :file: _templates/calculator.html

:download:`Download symbolic.py <../examples/symbolic.py>` or
`read the complete source <https://github.com/grantjenks/python-pattern-matching/blob/master/examples/symbolic.py>`_.
The browser and the command line run the same program. To try it locally,
save the file and run these commands in its directory.

.. code-block:: console

   $ python -m pip install "patternmatching>=4.1,<5"
   $ python symbolic.py 'x*x' x
   d/dx (x · x)
     = 1 · x + x · 1
       1 · x → x   [1 · u]
       x · 1 → x   [u · 1]
       x + x → 2 · x   [u + u]
     = 2 · x

Represent the expression as data
--------------------------------

A number stands for itself, a string names a variable, and a three-element
tuple holds an operator and its two operands. For example, *x · x + 7*
has an addition at the root and a multiplication on the left.

.. doctest::

   >>> from examples.symbolic import parse, derivative, simplify, show
   >>> tree = parse("x*x + 7")
   >>> tree
   ('+', ('*', 'x', 'x'), 7)

The parser reads Python's expression syntax with ``ast.parse``. It uses
:func:`~patternmatching.record` to pick fields out of syntax nodes and
converts the supported ones to tuples. It never evaluates the input as
Python code. You can skip parsing altogether and pass tuples to the two
functions we'll write.

One rule, any subtree
----------------------

Start with the last step of the example. What does it mean to add an
expression to itself?

.. doctest::

   >>> from patternmatching import bind, peek
   >>> twice = ("+", bind.u, bind.u)
   >>> hit = peek(("+", "x", "x"), twice)
   >>> ("*", 2, hit.bindings.u)
   ('*', 2, 'x')

The repeated name does two jobs. It checks that the terms are equal and
saves one copy for the replacement. Change the input from *x* to *x + 1*
and the rule still works, unchanged.

.. doctest::

   >>> hit = peek(parse("(x + 1) + (x + 1)"), twice)
   >>> hit.bindings.u
   ('+', 'x', 1)
   >>> show(("*", 2, hit.bindings.u))
   '2 · (x + 1)'
   >>> peek(parse("(x + 1) + (1 + x)"), twice) is None
   True

That last line matters. Equality here is Python equality of the trees.
The two sums have different operand order. Recognizing that they have the
same mathematical value would require an additional algebraic rule.

Differentiate by shape
-----------------------

There are five cases. A variable has derivative one with respect to itself.
Numbers and other variables have derivative zero. For everything else,
the operator at the root tells us which rule to apply.

.. literalinclude:: ../examples/symbolic.py
   :pyobject: derivative

The product rule uses each captured operand twice. In one term we
differentiate the left operand and keep the right. In the other we keep
the left and differentiate the right. ``peek()`` keeps these recursive
calls out of the caller's binding history.

.. doctest::

   >>> raw = derivative(parse("x*x"))
   >>> raw
   ('+', ('*', 1, 'x'), ('*', 'x', 1))
   >>> show(raw)
   '1 · x + x · 1'

In the power rule, the final ``d(m.u)`` is the chain rule. Try a base
whose derivative is not one, so you can see why the factor matters.

.. doctest::

   >>> raw = derivative(parse("(3*x)**2"))
   >>> show(raw)
   '2 · (3 · x)¹ · (0 · x + 3 · 1)'
   >>> show(simplify(raw))
   '18 · x'

One factor of three comes from the base and the other from its derivative.
Together with the two from the power rule, that gives *2 · 3 · 3 = 18*.
A base raised to the power zero is constant. Handling that case first
avoids introducing a negative power.

Put the identities in a table
------------------------------

Each entry has a pattern and a function that builds its replacement.
``m`` is the immutable mapping of captures for the successful pattern.
The simplifier tries the rows in order. For arithmetic on integer constants
it uses the standard library’s ``operator`` module.

.. literalinclude:: ../examples/symbolic.py
   :start-at: def coefficient(
   :end-at: OPERATIONS =

The rules for *u · 1* and *1 · u* are separate because the patterns care
about order. Likewise, *u + u* and *u · u* share the same equality test
but produce different expressions. Look for the two rows that return
zero when one term is the negative of the other. The same name appears
at different depths in the tree.

.. doctest::

   >>> parse("x - x")
   ('+', 'x', ('*', -1, 'x'))
   >>> simplify(parse("(x + 1) - (x + 1)"))
   0

Simplify from the leaves up
----------------------------

At first, the two sides of *1 · x + x · 1* are different trees. Reducing
the children first exposes *x + x* at the parent. This is why the order
of traversal matters as much as the order of the rules.

.. literalinclude:: ../examples/symbolic.py
   :pyobject: simplify

If both children are integers, ordinary arithmetic gives the answer.
Otherwise the first matching rule wins. A replacement can expose another
rule, so the function visits the replacement again. A call with no
matching rule returns the rebuilt node unchanged.

.. doctest::

   >>> simplify(derivative(parse("x*x + 3*x + 7")))
   ('+', ('*', 2, 'x'), 3)
   >>> show(simplify(derivative(parse("(x + 1)**3"))))
   '3 · (x + 1)²'

Change the question
-------------------

Keep the tree and vary the name of the variable. The same code now computes
partial derivatives. With respect to *x*, the term *y²* is constant.
With respect to *y*, it contributes *2 · y*.

.. doctest::

   >>> expr = parse("x*y + y**2")
   >>> show(simplify(derivative(expr, "x")))
   'y'
   >>> show(simplify(derivative(expr, "y")))
   'x + 2 · y'

A derivative is another expression, so you can feed it back to the same
function to take a second derivative.

.. doctest::

   >>> first = simplify(derivative(parse("x**3")))
   >>> show(first), show(simplify(derivative(first)))
   ('3 · x²', '6 · x')

Combine coefficients with a predicate
---------------------------------------

The second derivative offers a subtle example. We start with
*3 · (2 · x)*. The two integers are never siblings, so the constant-folding
branch cannot multiply them yet. Look at the final pattern in the table.

.. doctest::

   >>> from examples.symbolic import c, d
   >>> nested = ("*", c, ("*", d, bind.u))
   >>> hit = peek(parse("3*(2*x)"), nested)
   >>> hit.bindings
   Match({'c': 3, 'd': 2, 'u': 'x'})
   >>> peek(parse("3*(y*x)"), nested) is None
   True

Here ``c`` and ``d`` are :func:`~patternmatching.like` patterns.
Their predicate returns the integer it found, so the rule can use that
number in its replacement. Zero is falsy and is handled earlier by the
multiplication-by-zero rules.

The replacement builds *(3 · 2) · x*. Now the arithmetic branch can
fold *3 · 2* into *6*. Try **Simplify only** with ``3*(2*x)`` to see
both steps without taking a derivative.

If you extend the table, choose one direction for each transformation.
Adding both *u + u → 2 · u* and *2 · u → u + u* would make the simplifier
alternate forever. A useful test for a new rule is that simplifying a
second time leaves the result alone.

Scope of the example
--------------------

To use the simplifier by itself on the command line, run
``python symbolic.py --simplify '3*(2*x)'``.

The parser accepts names, integer literals, parentheses, addition,
subtraction, multiplication, and literal powers from 0 through 12.
It represents subtraction using multiplication by −1 and follows Python's
convention that a zeroth power, including ``0**0``, is one. The example
limits input size and integer growth so a typo stays manageable. It
doesn't expand polynomials, sort terms, or try to find a unique normal
form. Those are separate choices about the algebra.

The presets are calculated when this guide is built. Custom expressions
run locally in a Python worker using
`Pyodide 314.0.8 <https://github.com/pyodide/pyodide/tree/314.0.8>`_
(`license <_static/pyodide/LICENSE.txt>`_). Your expression stays in your
browser.
