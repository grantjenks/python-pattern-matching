.. _python-pattern-matching-reference:

API reference
=============

.. py:module:: patternmatching

The input comes first and the pattern second. Module-level calls share a
default :class:`Matcher`. Use your own matcher to keep a separate history
or choose a search limit.

Matching and results
--------------------

.. function:: match(value, pattern)

   Return a :class:`Match` on success and ``None`` on failure. A sequence
   expression starts at offset zero and may end before the input does.
   Literal strings and structural lists and tuples require the entire
   value. A successful call pushes the returned object onto :data:`bound`.

.. function:: fullmatch(value, pattern)

   Require a sequence expression or top-level regular expression to consume
   all input. The matcher can backtrack to find a longer alternative.
   Return a :class:`Match` or ``None`` and update history on success.

.. function:: peek(value, pattern, *, full=False)

   Return a :class:`MatchResult` or ``None`` without changing history.
   Set ``full=True`` to use the same matching rules as :func:`fullmatch`.
   User callbacks still run and may have side effects.

.. doctest::

   >>> import patternmatching as pm
   >>> choice = pm.either("a", "abc")
   >>> pm.peek("abc", choice).end
   1
   >>> pm.peek("abc", choice, full=True).end
   3
   >>> pm.match("abc", "a") is None
   True
   >>> pm.match("abc", pm.Pattern("a"))
   Match({})

.. class:: Match(bindings=())

   An immutable mapping. Even an empty match is truthy. Access captures by
   key or attribute. Use keys for names such as ``items`` and ``values``
   that collide with mapping methods. The mapping holds references to
   captured objects, so mutations to those objects remain visible.

.. class:: MatchResult(bindings, end)

   An immutable pair of attributes returned by :func:`peek`.

   .. attribute:: bindings

      The :class:`Match` containing captures from the winning path.

   .. attribute:: end

      The first unconsumed index. Zero means an empty prefix matched.
      Exact sequence matches report the length. Scalars have no offset
      and report ``None``.

.. doctest::

   >>> pm.peek("abc", pm.padding).end
   0
   >>> pm.peek(42, int).end is None
   True
   >>> pm.match([1, 2], [pm.bind.items, int])["items"]
   1

Structural patterns
-------------------

The first applicable case decides the match. For the built-in cases, the
order is an instance's ``__match__`` hook, a class, literal values,
mappings, sequences, and finally ordinary equality.

- **Classes** check ``isinstance``. A class used as input can also match
  through ``issubclass``. For example, ``True`` and ``bool`` both match
  ``int``.
- **Literals** compare with Python equality. In particular ``1``, ``1.0``,
  and ``True`` compare equal.
- **Mappings** look up each pattern key and recursively match its value.
  Additional input keys are allowed.
- **Sequences** such as lists and tuples compare corresponding elements
  recursively. The input must be an instance of the pattern's type and have
  the same length. A list pattern does not match a tuple.

.. function:: equal(value)

   Force a single Python equality comparison. This is useful when a
   mapping must contain exactly the given data. The pattern type is
   :class:`Equal`.

.. class:: Equal(value)

   The explicit equality pattern returned by :func:`equal`.

.. function:: record(cls, *patterns, **attributes)

   Match an instance of ``cls``. Positional patterns use names from
   ``cls.__match_args__``. Keyword patterns use attributes directly.
   A missing attribute fails the match. Too many positional patterns
   or selecting the same attribute both ways raises ``TypeError``.
   See :doc:`recipes` for dataclass and syntax tree examples.

.. class:: RecordPattern(cls, patterns, attributes)

   The pattern returned by :func:`record`. Its ``attributes`` are ordered
   pairs of field names and patterns.

Names and predicates
--------------------

.. data:: bind

   The default :class:`Binder`. A first occurrence of ``bind.x`` captures a
   value. Later occurrences in the same match require equal values.
   ``bind.any`` is an alias for :data:`anyone`.

.. class:: Binder()

   Creates :class:`Name` instances on attribute access. Use ``Name(key)``
   directly for non-string keys or reserved names such as ``push``,
   ``pop``, and ``reset``.

.. class:: Name(value)

   Bind under a hashable key. For example, ``pm.match(42, pm.Name(0))[0]``
   gives ``42``.

.. function:: like(pattern, name='match', *, strict=False)

   Apply a callable or a regular expression. A truthy return value is the
   capture. A falsy result rejects the input. For a string, bytes, or a
   compiled regular expression the capture is an ``re.Match`` object.

   Omit ``name`` to keep the last unnamed result under ``"match"``.
   An explicit binding with that key takes precedence. A repeated explicit
   name requires equal results. Use ``name=None`` to skip binding.

   By default, exceptions in :data:`like_errors` from a callable count as
   mismatches. Set ``strict=True`` to let them propagate.

.. data:: like_errors

   ``AttributeError``, ``LookupError``, ``NotImplementedError``, ``TypeError``,
   and ``ValueError``.

.. class:: Like(pattern, name='match', strict=False)

   The callable or regular expression pattern returned by :func:`like`.

.. doctest::

   >>> pm.match("42", pm.like(int, name="number")).number
   42
   >>> pm.match("0", pm.like(int)) is None
   True
   >>> pm.match(["a", "b"], [pm.like("a"), pm.like("b")]).match.group()
   'b'

Sequence expressions
--------------------

.. class:: Pattern(*parts)

   Match consecutive elements of a sequence starting at the current
   position. A single sequence argument supplies its elements.
   ``Pattern("ab")`` matches two characters. ``Pattern(["ab"])`` matches
   one element equal to ``"ab"``. Use ``+`` to concatenate expressions.

   These expressions work on strings, bytes, lists, tuples, ranges, and
   other sequences. A group captures a slice of the input. Deques are
   converted to tuples. If a sequence supports only integer indexing,
   captures use tuples.

.. data:: anyone

   Match one object without binding it. As a standalone pattern it
   accepts a value of any type. Inside a sequence expression it consumes
   one element.

.. class:: Anyone()

   The pattern type of :data:`anyone`.

.. function:: repeat(min=0, max=infinity, greedy=True, pattern=())

   Use ``p * repeat(min=1, max=3)`` for one to three copies of ``p``.
   A greedy repeat tries the longest run first. A lazy repeat
   (``greedy=False``) tries the shortest. Either can change its choice to
   let the rest of the expression match.

   The bounds count copies of the whole body. They must be nonnegative
   integers in ascending order, with an infinite maximum allowed. A body
   that consumes nothing can meet its minimum without looping forever.

.. class:: Repeat(pattern=(), min=0, max=infinity, greedy=True)

   The underlying operator. Unlike the ``repeat(...)`` shorthand, the
   constructor takes the pattern first.

.. data:: maybe

   Equivalent to ``repeat(max=1)``. Write ``"s" * pm.maybe`` for an
   optional suffix.

.. data:: anything

   Equivalent to ``anyone * repeat``. Greedily consume zero or more items.

.. data:: something

   Equivalent to ``anyone * repeat(min=1)``. Consume at least one item.

.. data:: padding

   Equivalent to ``anyone * repeat(greedy=False)``. Skip as few items as
   possible. To find the first occurrence of a pattern inside a sequence,
   put ``padding`` before it.

.. function:: group(name=None, pattern=())

   Use ``p * group("key")`` to capture the entire slice matched by ``p``.
   Omit the name to group a subexpression without capturing it.
   A repeated name is an equality constraint. To collect a run of different
   values, wrap the repeat in the group as in the :doc:`tutorial`.

.. class:: Group(pattern=(), name=None)

   The constructor takes the pattern first, then the optional capture name.

.. function:: either(*options)

   Try alternatives in order. If a later part fails, the matcher can return
   to this choice. ``either("ab", "cd")`` tries two strings.
   ``"ab" * either`` tries individual characters.

.. class:: Either(*options)

   The pattern type returned by :func:`either`.

.. function:: exclude(*options)

   Consume exactly one element if no option matches at the current
   position. An option can inspect several elements. Probes never contribute
   bindings. Exclusion fails at the end of input.

.. class:: Exclude(*options)

   The pattern type returned by :func:`exclude`.

.. doctest::

   >>> between = pm.padding + "[" + pm.exclude("]") * pm.repeat * pm.group("text") + "]"
   >>> pm.match("tag [first] [second]", between).text
   'first'
   >>> pm.fullmatch("ab", pm.exclude("ac") + "b")
   Match({})

Binding history
---------------

.. data:: bound

   The default matcher's history. Only successful calls to :func:`match`
   and :func:`fullmatch` push results. A failed match leaves the previous
   success in place. Use the returned result to decide if the current call
   succeeded.

.. class:: Bounder(matches=(), *, limit=10)

   A context-local history of successful matches. Look up the latest
   capture with ``bound.name`` or ``bound["name"]``. ``len(bound)`` counts
   stored matches. ``len(result)`` counts captures in one result.

   .. method:: push(match)

      Add and return a :class:`Match`. Discard the oldest entry if the
      history would exceed its limit.

   .. method:: pop()

      Remove and return the latest match. An empty history raises ``IndexError``.

   .. method:: reset()

      Clear the current execution context's history.

   .. method:: scope()

      Restore the previous history on exit, including exceptional exits.
      Use as a context manager or as a decorator on sync or async functions.

.. doctest::

   >>> saved = pm.match("outer", pm.bind.label)
   >>> with pm.bound.scope():
   ...     inner = pm.match("inner", pm.bind.label)
   ...     print(pm.bound.label)
   inner
   >>> pm.bound.label
   'outer'

Custom matchers and limits
--------------------------

.. class:: Matcher(cases=None, *, bound_limit=10, native=True, max_steps=None)

   Each matcher exposes ``match()``, ``fullmatch()``, ``peek()``, and
   ``bound`` with the same behavior as the module-level API. Bindings
   are isolated across threads and asynchronous tasks. The history limit
   accepts a positive integer or ``None`` for unlimited history.

   With the default cases, compatible patterns over strings and bytes can
   run through Python's ``re`` engine. Unsupported patterns fall back to the
   generic engine as a whole. Use ``native=False`` to force generic matching.

   A positive ``max_steps`` counts dispatch and search steps per call
   and selects the generic engine. The default is unlimited. The budget
   does not bound elapsed time, Python code in callbacks, or work inside
   regular expressions passed to :func:`like`.

   .. method:: visit(value, pattern)

      Dispatch a subpattern within a custom hook. A successful visit
      keeps its bindings in the current operation. Failure raises
      :exc:`Mismatch` and rolls back that visit's bindings. See
      :doc:`recipes` for a complete hook.

.. class:: Case(name, predicate, action)

   A dispatch rule for ``Matcher(cases=...)``. Both functions receive
   ``(matcher, value, pattern)``. The first truthy predicate selects
   its action. Raising :exc:`Mismatch` rejects that path. The matcher
   does not try later cases for the same dispatch.

.. exception:: Mismatch

   Raise this from a pattern's ``__match__(matcher, value)`` method
   or a case action to signal an ordinary mismatch.

.. exception:: MatchLimitError

   The search exhausted its step budget. The exception propagates to the
   caller and the matcher keeps its previous history.

.. doctest::

   >>> limited = pm.Matcher(max_steps=5)
   >>> try:
   ...     limited.fullmatch("abcdefgh", pm.anything)
   ... except pm.MatchLimitError:
   ...     print("Search stopped")
   Search stopped
