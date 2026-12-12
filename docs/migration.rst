Moving to version 4
===================

The public package and import name are both ``patternmatching``. Version
4.1 supports Python 3.11 through 3.15.

.. code-block:: console

   $ python -m pip install --upgrade patternmatching
   $ python -c "import patternmatching as pm; print(pm.__version__)"
   4.1.0

From 3.x to 4.0
---------------

**Keep the result of a match.** Existing ``if match(value, pattern):``
checks still work. Successful calls now return a :class:`~patternmatching.Match`
and a mismatch returns ``None``. Replace comparisons with ``True`` or
``False`` with a truth test or an explicit ``is None`` check.

.. doctest::

   >>> from patternmatching import bind, bound, match
   >>> saved = match(["Ada", 42], [bind.name, int])
   >>> if match(["Grace", 37], [bind.name, int]):
   ...     print(saved.name, bound.name)
   Ada Grace

**Decide what counts as a mapping match.** A dictionary pattern checks
only the keys it names, recursively. Wrap the pattern in
:func:`~patternmatching.equal` to require ordinary Python equality.

.. doctest::

   >>> from patternmatching import equal
   >>> data = {"name": "Ada", "id": 42}
   >>> bool(match(data, {"name": "Ada"}))
   True
   >>> match(data, equal({"name": "Ada"})) is None
   True

**Replace the old decorator.** Use ``@bound.scope()`` where you used
``@bound.reset``. The new ``bound.reset()`` just clears the history in the
current execution context. Each matcher keeps its ten most recent successes
by default. Set ``Matcher(bound_limit=None)`` only if you need to keep them all.

.. doctest::

   >>> from patternmatching import bound
   >>> saved = match("Grace", bind.name)
   >>> @bound.scope()
   ... def read_name(value):
   ...     return match(value, bind.name).name
   >>> read_name("Katherine")
   'Katherine'
   >>> bound.name
   'Grace'

**Choose prefix or whole-input matching.** Use
:func:`~patternmatching.fullmatch` for a sequence expression that must
consume every element. Plain lists, tuples, and literal strings already
require an exact length. See :doc:`tutorial` for the difference in practice.

What's new in 4.1
------------------

- :func:`~patternmatching.peek` returns bindings and a stopping offset
  without adding anything to the match history. A successful empty prefix
  has offset zero.
- :class:`~patternmatching.Matcher` accepts ``max_steps``. Exceeding the
  limit raises :exc:`~patternmatching.MatchLimitError`, so you can tell a
  stopped search from a completed mismatch.
- ``like(predicate, strict=True)`` lets exceptions from the callable
  propagate. Unnamed predicates keep the last result on the winning path.
  To require equal results, give the predicates the same explicit name.
- A top-level ``fullmatch(value, like(regex))`` now requires the regex
  to consume the entire input. Use ``match`` to keep prefix behavior.
- Sequence matching uses an iterative search. Repetition bounds are
  checked at construction, empty repeats terminate, and failed alternatives
  leave no partial captures. An exclusion at the end of the input fails
  because it must consume one element.

For the full history, see the
`changelog <https://github.com/grantjenks/python-pattern-matching/blob/master/CHANGELOG.md>`_.
