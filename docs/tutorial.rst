.. _python-pattern-matching-tutorial:

Match a stream of orders
========================

A cash register sends one event for each item it scans. A customer can buy
any number of items. Your job is to find the first complete sale, add the
prices, and leave the next sale for later.

.. doctest::

   >>> events = [
   ...     {"event": "open", "id": 17, "clerk": "Ada"},
   ...     {"event": "item", "sku": "tea", "cents": 450},
   ...     {"event": "item", "sku": "cake", "cents": 325},
   ...     {"event": "paid", "id": 17},
   ...     {"event": "open", "id": 18},
   ... ]

Start with one event
--------------------

A dictionary pattern names the keys that matter. Extra keys in the input
are fine, so the register can start reporting a clerk's name without
breaking the reader.

.. doctest::

   >>> from patternmatching import bind, match
   >>> opened = {"event": "open", "id": bind.order}
   >>> sale = match(events[0], opened)
   >>> sale.order
   17
   >>> sale["order"]
   17
   >>> match(events[1], opened) is None
   True

``bind.order`` is a placeholder. The value lives in ``sale``. You can keep
that result, pass it to a function, and reuse the same pattern for another
order.

.. doctest::

   >>> next_sale = match(events[4], opened)
   >>> sale.order, next_sale.order
   (17, 18)

Require the same ID at both ends
--------------------------------

First consider a sale with exactly one item. Use a list for the fixed
three-event shape. Each entry in the list is itself a pattern.

.. doctest::

   >>> item = {"event": "item", "cents": int}
   >>> paid = {"event": "paid", "id": bind.order}
   >>> one_item = [opened, item, paid]
   >>> match([events[0], events[1], events[3]], one_item)
   Match({'order': 17})
   >>> wrong_payment = {"event": "paid", "id": 99}
   >>> match([events[0], events[1], wrong_payment], one_item) is None
   True

Reusing ``bind.order`` within one match enforces equality. You never have
to look up and compare the two IDs yourself. Using ``int`` for the price
checks its type without asking two different products to cost the same.

Capture a variable number of items
-----------------------------------

A plain list requires a fixed length. Turn its middle entry into a
sequence expression with ``repeat``. Then apply ``group`` to the whole run
to save the matching slice.

.. doctest::

   >>> from patternmatching import group, repeat
   >>> items = ([item] * repeat(min=1)) * group("lines")
   >>> receipt = [opened] + items + [paid]
   >>> result = match(events, receipt)
   >>> result.order
   17
   >>> [line["sku"] for line in result.lines]
   ['tea', 'cake']
   >>> sum(line["cents"] for line in result.lines)
   775

Read the expression from left to right. Match one opening event, at least
one item, and one payment. The brackets around ``opened`` and ``paid`` each
contribute a single event. The ``+`` operator joins consecutive patterns.

**Why a group?** If you put ``bind.price`` inside the repeated item, the
second price would have to equal the first. A group outside the repeat
captures all the original records, including keys the pattern never names.

Choose how much input to consume
--------------------------------

The last opening event belongs to the next customer. For sequence
expressions, ``match()`` can accept a prefix. Use ``fullmatch()`` when
there must be nothing left.

.. doctest::

   >>> from patternmatching import fullmatch, peek
   >>> fullmatch(events, receipt) is None
   True
   >>> fullmatch(events[:4], receipt).order
   17
   >>> preview = peek(events, receipt)
   >>> preview.bindings.order, preview.end
   (17, 4)
   >>> events[preview.end:]
   [{'event': 'open', 'id': 18}]

``peek()`` gives you the index of the first unconsumed element and leaves
the match history alone. That makes it a natural fit for a loop over a
buffer. The loop stops at the first incomplete or invalid sale.

.. doctest::

   >>> def read_receipts(buffer):
   ...     while preview := peek(buffer, receipt):
   ...         data = preview.bindings
   ...         total = sum(line["cents"] for line in data.lines)
   ...         yield data.order, total
   ...         buffer = buffer[preview.end:]
   >>> list(read_receipts(events))
   [(17, 775)]
   >>> more = [events[1], {"event": "paid", "id": 18}]
   >>> list(read_receipts(events + more))
   [(17, 775), (18, 450)]

This particular pattern always advances. If you adapt the loop to a
pattern that can match zero elements, check for ``preview.end == 0``
before slicing. Otherwise the loop can keep reading the same input.

Build a family of patterns
--------------------------

Suppose a second register uses ``settled`` for card payments. All the
rules about items and IDs still apply. Make just the last event a choice,
and let each register supply its vocabulary.

.. doctest::

   >>> from patternmatching import either
   >>> def receipt_for(*endings):
   ...     finish = either(*(
   ...         {"event": name, "id": bind.order} for name in endings
   ...     ))
   ...     return [opened] + items + finish
   >>> card_sale = events[:3] + [{"event": "settled", "id": 17}]
   >>> match(card_sale, receipt) is None
   True
   >>> flexible = receipt_for("paid", "settled")
   >>> fullmatch(card_sale, flexible).order
   17

Here a function builds a pattern once and returns it for repeated use.
The same technique works for token grammars, device messages, or a
collection of rewrite rules. Next, :doc:`build a symbolic differentiator
<symbolic>` or :doc:`explore shorter examples <recipes>`.
