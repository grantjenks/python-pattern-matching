Patterns for everyday data
==========================

These examples use the same small vocabulary on data from four different
places. Each section starts with its own imports.

Select fields from a record
---------------------------

A parcel service sends a dictionary whose destination is a dataclass.
Select two fields, check the shipping method, and keep the remaining
fields out of your code.

.. doctest::

   >>> from dataclasses import dataclass
   >>> from patternmatching import bind, match, record
   >>> @dataclass
   ... class Address:
   ...     city: str
   ...     country: str
   ...     postcode: str
   >>> parcel = {
   ...     "method": "express",
   ...     "to": Address("Kyoto", "JP", "600-8216"),
   ...     "weight": 3,
   ... }
   >>> express = {
   ...     "method": "express",
   ...     "to": record(Address, bind.city, country="JP"),
   ... }
   >>> match(parcel, express).city
   'Kyoto'

The positional pattern selects the first field in
``Address.__match_args__``. The keyword selects an attribute by name.
If the class may change field order, write ``city=bind.city`` explicitly.

Use the same idea on Python's own syntax trees. For instance, a checker
can find calls to a particular function and save the argument nodes.

.. doctest::

   >>> import ast
   >>> call = record(ast.Call, func=record(ast.Name, id="round"), args=bind.args)
   >>> tree = ast.parse("round(price, 2)", mode="eval")
   >>> [ast.unparse(arg) for arg in match(tree.body, call).args]
   ['price', '2']

Capture the result of a calculation
-----------------------------------

A predicate can return more than a yes or no. Here the value is a string,
and the capture is a parsed date ready for subtraction or sorting.

.. doctest::

   >>> from datetime import date
   >>> from patternmatching import like, match
   >>> due = {"due": like(date.fromisoformat, name="day")}
   >>> match({"due": "2028-02-29"}, due).day
   datetime.date(2028, 2, 29)
   >>> match({"due": "2027-02-29"}, due) is None
   True

``date.fromisoformat`` raises ``ValueError`` for an impossible date.
By default ``like`` treats that as a mismatch. Use ``strict=True`` to see
the exception during debugging.

A callable that returns zero, an empty string, or any other falsy value
also signals a mismatch. If zero is valid, test a condition and capture
the original field separately, or return a truthy wrapper.

.. doctest::

   >>> amount = like(lambda s: (int(s),), name="parsed")
   >>> match("0", amount).parsed[0]
   0

Read a token without consuming the next one
--------------------------------------------

A compiled regular expression can keep its flags and capture groups.
``peek()`` tells you exactly where the token ended.

.. doctest::

   >>> import re
   >>> from patternmatching import fullmatch, like, peek
   >>> sku = like(re.compile(r"([a-z]+)-(\d+)", re.IGNORECASE))
   >>> text = "Tea-42, Coffee-19"
   >>> token = peek(text, sku)
   >>> token.bindings.match.groups()
   ('Tea', '42')
   >>> token.end, text[token.end:]
   (6, ', Coffee-19')
   >>> fullmatch(text, sku) is None
   True

For a binary protocol, a byte accessed by position is an integer. A
captured slice is still ``bytes``. Here a frame begins with a fixed marker,
has a one-byte type, and ends at the first zero byte.

.. doctest::

   >>> from patternmatching import Pattern, bind, exclude, group, repeat
   >>> body = (exclude(0) * repeat) * group("payload")
   >>> frame = Pattern(0xAA, bind.kind) + body + 0
   >>> hit = peek(b"\xaa\x03tea\x00next", frame)
   >>> hit.bindings.kind, hit.bindings.payload, hit.end
   (3, b'tea', 6)

``exclude(0)`` consumes one byte only if it is nonzero. The last
``+ 0`` consumes the delimiter. A frame without its delimiter fails.

Choose the first or last delimiter
----------------------------------

A log line can contain several separators. The choice of repeat determines
where the first capture ends.

.. doctest::

   >>> from patternmatching import anything, fullmatch, group, padding
   >>> def split_at_colon(left):
   ...     return left * group("key") + ":" + anything * group("value")
   >>> line = "build:linux:passed"
   >>> fullmatch(line, split_at_colon(padding))
   Match({'key': 'build', 'value': 'linux:passed'})
   >>> fullmatch(line, split_at_colon(anything))
   Match({'key': 'build:linux', 'value': 'passed'})

``padding`` tries the shortest prefix first. ``anything`` tries the
longest and backs up until the colon can match. Both leave room for the
suffix, which is why the greedy version stops at the last colon.

Write a pattern with its own rule
----------------------------------

A reusable object can decide whether to accept an input and then delegate
a smaller match to the same matcher. Here's a bounded integer that also
binds its value.

.. doctest::

   >>> from dataclasses import dataclass
   >>> from patternmatching import Mismatch, bind, match
   >>> @dataclass
   ... class Between:
   ...     low: int
   ...     high: int
   ...     capture: object
   ...
   ...     def __match__(self, matcher, value):
   ...         if type(value) is not int or not self.low <= value <= self.high:
   ...             raise Mismatch
   ...         matcher.visit(value, self.capture)
   >>> port = Between(1, 65535, bind.port)
   >>> match({"port": 443}, {"port": port})
   Match({'port': 443})
   >>> match(0, port) is None
   True

``visit()`` shares captures with the surrounding pattern. If that pattern
later fails, the capture disappears along with it. Returning normally from
a hook signals success, even if the return value is ``False``. Raise
:exc:`~patternmatching.Mismatch` to reject a value.
