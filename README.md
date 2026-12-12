# Python Pattern Matching

Write a pattern once and reuse it on Python objects. A pattern can pick a
field out of a nested record, capture a run of events, or recognize the
same subtree on both sides of an equation.

[Read the guide](https://grantjenks.com/docs/patternmatching/) ·
[Try the symbolic differentiator](https://grantjenks.com/docs/patternmatching/symbolic.html) ·
[API reference](https://grantjenks.com/docs/patternmatching/reference.html)

```console
pip install patternmatching
```

The library is pure Python, has no runtime dependencies, and includes type
information. Python 3.11 through 3.15 are supported.

## Sixty-second tour

`match()` returns an immutable `Match` containing bindings, or `None` when the
pattern does not match:

```python
from patternmatching import bind, match

result = match(
    {"event": "created", "user": {"name": "Ada", "id": 42}},
    {"event": "created", "user": {"name": bind.name}},
)

assert result is not None
assert result.name == "Ada"
assert result["name"] == "Ada"
```

A `Match` is always truthy, even when it has no bindings, so existing
`if match(value, pattern):` code remains natural. Failed matches return `None`.

The latest successful results are also retained in `bound` for the original
ambient-binding style:

```python
from patternmatching import bound

assert bound.name == "Ada"
```

## One rule for many expressions

Reusing a binding requires equal values. Here a single pattern recognizes
`u + u` even when each term is a whole expression tree.

```python
double = ("+", bind.term, bind.term)
product = ("*", 3, "x")
hit = match(("+", product, product), double)
assert hit is not None
assert ("*", 2, hit.term) == ("*", 2, ("*", 3, "x"))
```

The [worked example](https://grantjenks.com/docs/patternmatching/symbolic.html)
turns that idea into a table of rewrite rules. Differentiate `x*x + 3*x + 7`
in your browser, inspect how it simplifies to `2*x + 3`, or download
[the Python program](https://github.com/grantjenks/python-pattern-matching/blob/master/examples/symbolic.py).

## Core patterns

### Literals, types, and sequences

Literal patterns compare equal to values. A class pattern uses `isinstance`;
when the value is itself a class, `issubclass` is used. Lists and tuples match
recursively and require the same concrete sequence type and length.

```python
assert match(42, int)
assert match(bool, int)
assert match([1, "two", [3.0]], [int, str, [float]])
```

### Bindings

Any attribute of `bind` creates a named binding. Reusing a name turns it into
an equality constraint. `bind.any` matches one value without storing it.

```python
assert match(("left", "left"), (bind.side, bind.side))
assert bound.side == "left"

assert match([1, 2, 3], [bind.any, bind.middle, bind.any])
assert bound.middle == 2

assert match(("left", "right"), (bind.side, bind.side)) is None
```

Bindings with names that collide with mapping methods, such as `items`, remain
available through `result["items"]`.

### Mapping patterns

A bare mapping is a recursive subset pattern. Every pattern key must exist and
its value must match; extra keys in the input are allowed.

```python
payload = {
    "user": {"name": "Ada", "roles": ["admin", "author"]},
    "request_id": 42,
}

result = match(
    payload,
    {"user": {"name": bind.name, "roles": [str, bind.role]}},
)

assert result == {"name": "Ada", "role": "author"}
```

Use `equal(value)` when ordinary equality is intended instead of structural
matching:

```python
from patternmatching import equal

assert match(payload, equal(payload))
assert match(payload, equal({"request_id": 42})) is None
```

### Record patterns

`record()` matches an instance and selected attributes. Positional patterns use
the class's `__match_args__`; keyword patterns use `getattr`. Dataclasses define
`__match_args__` automatically, and regular classes can define it themselves.

```python
from dataclasses import dataclass
from patternmatching import record


@dataclass
class Point:
    x: int
    y: int


result = match(Point(2, 3), record(Point, bind.x, y=int))
assert result == {"x": 2}
```

Keyword-only matching works for arbitrary attribute objects, including classes
without `__match_args__`:

```python
class User:
    def __init__(self, name, active):
        self.name = name
        self.active = active


some_user = User("Ada", True)
assert match(some_user, record(User, name=bind.name, active=True))
```

Record and mapping bindings are transactional: a failed nested pattern does not
leak partial bindings into another alternative or result.

### Predicates and regular expressions

`like(predicate)` applies a callable to the value. A falsy result or an
exception listed in `like_errors` counts as a mismatch. Use `strict=True`
to let exceptions from the callable propagate.

The last successful unnamed predicate on the winning path supplies
`result.match`. An explicit binding named `"match"` takes precedence.
Use `like(predicate, name="score")` to require equal results each time you
reuse that name, or `name=None` to skip the capture.

Strings, bytes, and compiled regular expressions use `re.match` semantics.
At the top level, `fullmatch(value, like(regex))` requires the entire input
to match the regex.

```python
from patternmatching import like

result = match("item-42", like(r"item-(\d+)"))
assert result.match.group(1) == "42"

assert match(b"item-42", like(rb"item-(\d+)"))
```

## Regular expressions for object sequences

The sequence helpers compose regex-like patterns with repetition, alternatives,
exclusion, capturing groups, greediness, and backtracking. They work on strings,
bytes, lists, tuples, and other indexable sequences.

```python
from patternmatching import group, padding, repeat

events = ["noise", "BEGIN", 1, 2, 3, "END", "tail"]
pattern = (
    padding
    + ["BEGIN"]
    + (int * repeat(min=1)) * group("values")
    + ["END"]
)

result = match(events, pattern)
assert result["values"] == [1, 2, 3]
```

`match()` starts at offset zero and may consume only a prefix, like `re.match`.
`fullmatch()` requires the entire generic sequence to be consumed:

```python
from patternmatching import fullmatch

pattern = "ab" * group("prefix")
assert match("abc", pattern) == {"prefix": "ab"}
assert fullmatch("abc", pattern) is None
assert fullmatch("ab", pattern) == {"prefix": "ab"}
```

### Previewing a match

Use `peek()` to try a pattern without changing `bound`. A successful preview
returns a `MatchResult` with the same immutable `bindings` as `match()` and
the exclusive `end` offset. A mismatch returns `None`. Set `full=True` to
require the entire input.

```python
from patternmatching import peek

assert match("saved", bind.label)
preview = peek("abc", "ab" * group("prefix"))
assert preview is not None
assert preview.bindings == {"prefix": "ab"}
assert preview.end == 2
assert peek("abc", "ab" * group("prefix"), full=True) is None
assert bound.label == "saved"
```

A zero-length match has `end == 0`. A successful match on a scalar has
`end is None`. For an exact sequence match, `end` is the sequence length.

### Sequence helper vocabulary

- `anyone` matches one object.
- `anything` matches zero or more objects greedily.
- `something` matches one or more objects greedily.
- `padding` matches zero or more objects non-greedily.
- `pattern * repeat(min=0, max=inf, greedy=True)` repeats a pattern.
- `pattern * maybe` matches zero or one occurrence.
- `either(a, b, ...)` matches the first successful alternative.
- `exclude(a, b, ...)` consumes one object if none of its alternatives match.
- `pattern * group(name)` captures the matching slice.
- `left + right` concatenates sequence patterns.

Repeat bounds must be nonnegative integers with `min <= max`. The maximum
can also be infinite. A repeated pattern that consumes no input can satisfy its
minimum without looping forever. Parentheses make the order of repetition,
capture, and concatenation clear.

```python
pattern = ["("] + (int * repeat(min=1)) * group("items") + [")"]
```

### Native text and bytes acceleration

When a regex-like helper pattern is applied to `str` or `bytes`, the matcher
conservatively translates the complete supported pattern to Python's `re`
engine. Hashable patterns can reuse cached translations. The supported subset
includes literals, `anyone`, repetition, non-binding alternatives and
exclusions, captures, and simple bindings and backreferences.

The optimization is all-or-nothing. If any part cannot be represented with the
same semantics—for example an arbitrary predicate—the library runs the generic
engine for the whole pattern. There is no mixed execution and no semantic
approximation. Custom matchers may disable translation with
`Matcher(native=False)`.

### Limiting search work

`Matcher(max_steps=10_000)` uses the generic engine and limits each call to
10,000 dispatch and search steps. Exhausting the budget raises
`MatchLimitError` and leaves the previous bindings intact. The default
`max_steps=None` allows unlimited steps. A step budget does not limit elapsed
time or work inside user callbacks or regular expressions passed to `like()`.

## Match results and ambient bindings

Successful `match()` and `fullmatch()` calls return a `Match` and push that
same object onto the matcher's `bound` history. The default history keeps the
ten latest successes. Failed matches and `peek()` leave history unchanged.

```python
from patternmatching import Matcher

matcher = Matcher(bound_limit=3)
result = matcher.match([1, 2], [bind.left, bind.right])

assert result == {"left": 1, "right": 2}
assert matcher.bound.right == 2
assert len(matcher.bound) == 1
```

`bound.pop()` removes the latest result and `bound.reset()` clears the current
context. `bound.scope()` restores the prior history on exit and works as both a
context manager and a sync or async function decorator:

```python
with bound.scope():
    assert match(42, bind.answer)
    assert bound.answer == 42


@bound.scope()
def parse(value):
    return match(value, bind.value)
```

Binding state is isolated with `contextvars`, so threads and asynchronous tasks
do not overwrite one another. Set `bound_limit=None` for unbounded history.

In v4, `bound.reset()` is deliberately only a clearing operation. Replace the
old `@bound.reset` decorator spelling with `@bound.scope()`.

## Custom patterns and matchers

Pattern objects can implement `__match__(matcher, value)`. Raise
`patternmatching.Mismatch` to reject the value or return normally to accept it:

```python
import patternmatching


class Between:
    def __init__(self, low, high):
        self.low = low
        self.high = high

    def __match__(self, matcher, value):
        if not self.low <= value <= self.high:
            raise patternmatching.Mismatch


assert match(7, Between(1, 10))
```

`Matcher` also accepts an ordered collection of matching cases for applications
that define an entire matching vocabulary. Native text acceleration is enabled
only for the default case set.

## Migrating from v3

- Successful `match()` calls now return `Match` instead of the matched value or
  internal action result. Failed calls still produce a falsy result (`None`).
- Use `fullmatch()` when a sequence helper must consume the entire input.
- `bound` keeps ten results by default and is context-local.
- Replace `@bound.reset` with `@bound.scope()`; `bound.reset()` now only clears.
- Bare mappings are recursive subset patterns. Wrap a mapping in `equal()` to
  request ordinary equality.
- Use `record()` for dataclasses, named tuples, and attribute-based objects.

## Development

Run the test suite locally with uv. GitHub Actions runs it on Python 3.11
through 3.15.

```console
uv run --frozen --extra dev pytest
```

The tests include doctests, v4 behavior and concurrency coverage, native/generic
differential tests, and object-pattern tests adapted from CPython's regular
expression tests.

### Documentation

Build the site and execute its Python examples from the repository root.

```console
uv run --no-project --python 3.13 --with sphinx==8.2.3 --with gjtheme==1.1.0 --exclude-newer-package gjtheme=2026-12-12T21:24:40Z python docs/build.py
python -m http.server --bind 127.0.0.1 --directory docs/_build/html
```

Open [the local guide](http://127.0.0.1:8000/). The build runs Sphinx with
warnings treated as errors and bundles the current library and
`examples/symbolic.py` for the interactive case study. It downloads a
checksum-verified copy of Pyodide on the first build. The browser loads
Python only when a reader submits a custom expression.

The website serves `docs/_build/html/` separately from PyPI. After a release,
build from the release tag and sync that directory to the site's
`docs/patternmatching/` directory. Verify the version in the header and
run a custom expression to check the browser runtime.

## License

Python Pattern Matching is copyright 2015–2026 Grant Jenks and licensed under
the Apache License, Version 2.0.
