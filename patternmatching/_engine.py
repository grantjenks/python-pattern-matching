"""Ordered, depth-first search over sequence patterns."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from . import (
    Anyone,
    Either,
    Exclude,
    Group,
    Mismatch,
    Pattern,
    Repeat,
    _slice,
    _uses_builtin_cases,
    infinity,
    literal_types,
    name_store,
)


@dataclass(slots=True, eq=False)
class _Items:
    pattern: Sequence
    index: int
    tail: _Step


@dataclass(slots=True, eq=False)
class _Again:
    repeat: Repeat
    count: int
    previous: int | None
    tail: _Step


@dataclass(slots=True, eq=False)
class _Capture:
    name: object
    start: int
    tail: _Step


@dataclass(slots=True, eq=False)
class _Reject:
    # A forbidden option matched. Discard the remaining probes and the
    # consuming fallback together, but leave enclosing alternatives intact.
    boundary: int


_Step = _Items | _Again | _Capture | _Reject | None


def _can_cache(matcher, value, pattern):
    """Only merge paths when position and continuation determine the result."""
    if not _uses_builtin_cases(matcher):
        return False
    if type(value) not in (str, bytes, range, list, tuple):
        return False

    # Cache only ambiguous searches. Flat runs already have a single path
    # to each position and need no table proportional to the input length.
    pending = [pattern]
    checked = set()
    branches = 0
    while pending:
        parts = pending.pop()
        if type(parts) in (str, bytes) or id(parts) in checked:
            continue
        checked.add(id(parts))
        if type(parts) not in (
            list,
            tuple,
            Pattern,
            Repeat,
            Either,
            Exclude,
            Group,
            Anyone,
        ):
            return False
        for item in parts:
            if type(item) is Repeat:
                branches += 1
                pending.append(item.pattern)
            elif type(item) is Group and item.name is None:
                pending.append(item.pattern)
            elif type(item) in (Either, Exclude):
                branches += 1
                pending.extend(item.options)
            elif type(item) is not Anyone and type(item) not in literal_types:
                return False
    if branches < 2:
        return False
    if type(value) in (list, tuple):
        # Avoid invoking user-defined equality while deciding eligibility.
        return all(
            any(type(item) is literal for literal in literal_types) for item in value
        )
    return True


def search(matcher, value, pattern, *, full=False):
    """Return the first acceptable end offset and commit its bindings."""
    state = matcher._state
    names = state.names
    size = len(value)
    base = names.checkpoint()
    # A choice holds the remaining work, the input offset, and the common
    # binding prefix. The last choice pushed is the first one tried.
    choices = [(_Items(pattern, 0, None), 0, base)]
    seen = set()
    cacheable = None
    try:
        while choices:
            step, offset, mark = choices.pop()
            names.rollback(mark)
            names.push()
            try:
                while step is not None:
                    state.tick()
                    if isinstance(step, _Reject):
                        del choices[step.boundary :]
                        break

                    tail = step.tail
                    if isinstance(step, _Capture):
                        name_store(names, step.name, _slice(value, step.start, offset))
                        step = tail
                        continue

                    if isinstance(step, _Again):
                        repeat = step.repeat
                        count = step.count
                        # A zero-width body may satisfy a minimum, but must
                        # eventually try the suffix or a consuming alternative.
                        if step.previous == offset and count >= repeat.min:
                            step = tail
                            continue
                        if repeat.max == infinity and count >= repeat.min:
                            if cacheable is None:
                                cacheable = _can_cache(matcher, value, pattern)
                            if cacheable:
                                key = (id(repeat), tail, offset)
                                if key in seen:
                                    break
                                seen.add(key)
                        if count == repeat.max:
                            step = tail
                            continue

                        again = _Again(repeat, count + 1, offset, tail)
                        body = _Items(repeat.pattern, 0, again)
                        if count < repeat.min:
                            step = body
                            continue
                        first, second = (body, tail) if repeat.greedy else (tail, body)
                        mark = names.checkpoint()
                        choices.append((second, offset, mark))
                        choices.append((first, offset, mark))
                        break

                    parts, index = step.pattern, step.index
                    if index == len(parts):
                        step = tail
                        continue
                    item = parts[index]
                    if index + 1 < len(parts):
                        tail = _Items(parts, index + 1, tail)

                    if isinstance(item, Repeat):
                        step = _Again(item, 0, None, tail)
                    elif isinstance(item, Group):
                        if item.name is not None:
                            tail = _Capture(item.name, offset, tail)
                        step = _Items(item.pattern, 0, tail)
                    elif isinstance(item, (Either, Exclude)):
                        mark = names.checkpoint()
                        if isinstance(item, Exclude):
                            if offset == size:
                                break
                            # Try the consuming path only if all probes fail.
                            reject = _Reject(len(choices))
                            choices.append((tail, offset + 1, mark))
                            tail = reject
                        for option in reversed(item.options):
                            choices.append((_Items(option, 0, tail), offset, mark))
                        break
                    elif offset >= size:
                        break
                    else:
                        matcher.visit(value[offset], item)
                        offset += 1
                        step = tail
                else:
                    if not full or offset == size:
                        names.commit(base)
                        return offset
            except Mismatch:
                continue
        return None
    finally:
        names.rollback(base)
