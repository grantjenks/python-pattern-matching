Python Pattern Matching
=======================

.. meta::
   :description: Match Python objects, capture parts of a data structure, and write regular expressions over sequences. Includes a working symbolic differentiator.

Build patterns from ordinary Python objects. Pull a field from a nested
record, find a sequence of events, or write a rule that recognizes the
same expression in two places.

Suppose you're simplifying algebra. How do you tell whether two terms
in a sum are equal? Give them the same name in a pattern.

.. doctest::

   >>> from patternmatching import bind, match
   >>> double = ("+", bind.term, bind.term)
   >>> match(("+", "x", "x"), double)
   Match({'term': 'x'})
   >>> match(("+", "x", "y"), double) is None
   True

The first ``bind.term`` captures a value. The second asks whether the next
value equals it. The same rule works when each term is itself a product.

.. doctest::

   >>> product = ("*", 3, "x")
   >>> result = match(("+", product, product), double)
   >>> result.term
   ('*', 3, 'x')
   >>> ("*", 2, result.term)
   ('*', 2, ('*', 3, 'x'))

That's the algebraic rule *u + u = 2u*. The pattern describes when the
rule applies. Ordinary Python decides what to do with the captured term.

.. container:: feature

   **Try the symbolic differentiator**

   Start with *x · x + 3 · x + 7*. Watch the product rule create *x + x*,
   then see the pattern above turn it into *2 · x*. Change the expression
   and follow each rewrite.

   :doc:`Run the case study → <symbolic>`

Quickstart
----------

Install the package on Python 3.11 through 3.15. It's pure Python, includes
type information, and has no runtime dependencies.

.. code-block:: console

   $ python -m pip install --upgrade patternmatching

Try the examples in a Python shell. A successful call returns a
:class:`~patternmatching.Match` with the captured values. It counts as
true even when the pattern captures nothing. A mismatch returns ``None``.

.. doctest::

   >>> from patternmatching import bind, match
   >>> event = {"kind": "login", "user": {"id": 42, "name": "Ada"}}
   >>> login = {"kind": "login", "user": {"id": bind.user_id}}
   >>> match(event, login).user_id
   42
   >>> bool(match(event, {"kind": "login"}))
   True

.. _features:

What can a pattern describe?
----------------------------

**A shape inside a larger object.** Pick a few keys from a nested mapping,
select attributes of a dataclass, or combine both. Put a type in any slot to
check it, or use a callable to express a condition such as a positive price.
See :doc:`recipes`.

**A run of events.** The operators you know from regular expressions work
on sequences of Python objects. Capture all the line items between an order
and its payment, and require both events to carry the same order ID.
Follow the :doc:`tutorial`.

**A rule built at run time.** A pattern is a Python value. You can return one
from a function, put several in a table, and choose the first rule that
applies. The :doc:`symbolic` uses one table for all its algebraic identities.

.. _project-links:

Where to go next
----------------

- :doc:`reference` gives the call signatures, matching order, and edge cases.
- :doc:`migration` covers the changes from 3.x and what's new in 4.1.
- Browse the `source code <https://github.com/grantjenks/python-pattern-matching>`_,
  `report an issue <https://github.com/grantjenks/python-pattern-matching/issues>`_,
  or get a release from `PyPI <https://pypi.org/project/patternmatching/>`_.

.. _python-pattern-matching-license:

Python Pattern Matching is written by Grant Jenks and distributed under the
`Apache License 2.0 <https://github.com/grantjenks/python-pattern-matching/blob/master/LICENSE>`_.

.. toctree::
   :hidden:

   tutorial
   symbolic
   recipes
   reference
   migration
