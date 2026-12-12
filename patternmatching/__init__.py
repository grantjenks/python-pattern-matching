"""Python Pattern Matching

Python pattern matching library.

"""

import functools
import inspect
import re
from collections import deque, namedtuple
from collections.abc import Mapping, Sequence
from contextlib import ContextDecorator
from contextvars import ContextVar
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from weakref import WeakKeyDictionary

infinity = float('inf')


class _Record:
    """Mutable "named tuple"-like base class."""

    __slots__ = ()

    def __init__(self, *args):
        if len(self.__slots__) != len(args):
            raise TypeError(
                f'{type(self).__name__} expects {len(self.__slots__)} arguments, '
                f'got {len(args)}'
            )
        for field, value in zip(self.__slots__, args):
            setattr(self, field, value)

    def __getitem__(self, index):
        return getattr(self, self.__slots__[index])

    def __eq__(self, that):
        if not isinstance(that, type(self)):
            return NotImplemented
        if self.__slots__ != that.__slots__:
            return False
        return all(item == iota for item, iota in zip(self, that))

    def __repr__(self):
        args = ', '.join(repr(item) for item in self)
        return '%s(%s)' % (type(self).__name__, args)

    def __getstate__(self):
        return tuple(self)

    def __setstate__(self, state):
        self.__init__(*state)


class Case(_Record):
    """Three-ple of `name`, `predicate`, and `action`.

    `Matcher` objects successively try a sequence of `Case` predicates. When a
    match is found, the `Case` action is applied.

    """

    __slots__ = 'name', 'predicate', 'action'


default_cases = []


class Mismatch(Exception):
    "Raised by `action` functions of `Case` records to abort on mismatch."


###############################################################################
# Match Case: __match__
###############################################################################


def match_predicate(matcher, value, pattern):
    "Use instance hooks. Classes themselves are type patterns."
    return not isinstance(pattern, type) and callable(
        getattr(pattern, '__match__', None)
    )


def match_action(matcher, value, pattern):
    "Match `value` by calling `__match__` attribute of `pattern`."
    return pattern.__match__(matcher, value)


default_cases.append(Case('__match__', match_predicate, match_action))


###############################################################################
# Match Case: patterns
###############################################################################


class APattern(Sequence):
    """Abstract base class extending `Sequence` to define equality and hashing.

    Defines one slot, `_details`, for comparison and hashing.

    Used by `Pattern` and `PatternMixin` types.

    """

    __slots__ = ('_details',)

    def __eq__(self, that):
        if type(self) is not type(that):
            return NotImplemented
        return self._details == that._details

    def __hash__(self):
        return hash(self._details)

    def __match__(self, matcher, value):
        state = matcher._state
        return self._match(matcher, value, full=state.full and state.depth == 1)

    def _match(self, matcher, value, *, full):
        """Match `pattern` to `value` with `Pattern` semantics.

        The `Pattern` type is used to define semantics like regular expressions.

        >>> bool(match([0, 1, 2], [0, 1] + anyone))
        True
        >>> bool(match([0, 0, 0, 0], 0 * repeat))
        True
        >>> bool(match('blue', either('red', 'blue', 'yellow')))
        True
        >>> bool(match([2, 4, 6], exclude(like(lambda num: num % 2)) * repeat(min=3)))
        True

        """
        from ._engine import search

        if not isinstance(value, Sequence):
            raise Mismatch
        if isinstance(value, deque):
            value = tuple(value)
        end = search(matcher, value, self, full=full)
        if end is None:
            raise Mismatch
        state = matcher._state
        if state.depth == 1 and state.full is not None:
            state.end = end
            return
        return _slice(value, 0, end)


def _slice(value, start, end):
    """Support sequences with integer indexing but no slicing."""
    try:
        return value[start:end]
    except TypeError:
        return tuple(value[i] for i in range(start, end))


def make_tuple(value):
    """Return value as tuple.

    >>> make_tuple((1, 2, 3))
    (1, 2, 3)
    >>> make_tuple('abc')
    ('a', 'b', 'c')
    >>> make_tuple([4, 5, 6])
    (4, 5, 6)
    >>> make_tuple(None)
    (None,)

    """
    if isinstance(value, tuple):
        return value
    if isinstance(value, Sequence):
        return tuple(value)
    return (value,)


class Pattern(APattern):
    """Wrap tuple to extend addition operator.

    >>> Pattern()
    Pattern()
    >>> Pattern([1, 2, 3])
    Pattern(1, 2, 3)
    >>> Pattern() + [1, 2, 3]
    Pattern(1, 2, 3)
    >>> None + Pattern()
    Pattern(None)
    >>> list(Pattern(4, 5, 6))
    [4, 5, 6]

    """

    def __init__(self, *args):
        self._details = make_tuple(args[0] if len(args) == 1 else args)

    def __getitem__(self, index):
        return self._details[index]

    def __len__(self):
        return len(self._details)

    def __add__(self, that):
        return Pattern(self._details + make_tuple(that))

    def __radd__(self, that):
        return Pattern(make_tuple(that) + self._details)

    def __repr__(self):
        args = ', '.join(repr(value) for value in self._details)
        return '%s(%s)' % (type(self).__name__, args)


class PatternMixin(APattern):
    """Abstract base class to wrap a tuple to extend multiplication and
    addition.

    """

    def __getitem__(self, index):
        if index == 0:
            return self
        raise IndexError

    def __len__(self):
        return 1

    def __add__(self, that):
        return Pattern(self) + that

    def __radd__(self, that):
        return that + Pattern(self)

    def __mul__(self, that):
        return that.__rmul__(self)

    def __getattr__(self, name):
        if name.startswith('__'):
            raise AttributeError(name)
        details = object.__getattribute__(self, '_details')
        return getattr(details, name)

    def __repr__(self):
        pairs = zip(self._details._fields, self._details)
        tokens = ('%s=%s' % (name, repr(value)) for name, value in pairs)
        return '%s(%s)' % (type(self).__name__, ', '.join(tokens))


###############################################################################
# Match Case: anyone
###############################################################################


class Anyone(PatternMixin):
    """Match any one thing.

    >>> Anyone()
    anyone
    >>> bool(match('blah', Anyone()))
    True
    >>> anyone + [1, 2, 3]
    Pattern(anyone, 1, 2, 3)
    >>> (4, 5) + anyone + None
    Pattern(4, 5, anyone, None)

    """

    def __init__(self):
        self._details = ()

    def __match__(self, matcher, value):
        "Pass because `anyone` matches any one thing."

    def __repr__(self):
        return 'anyone'


anyone = Anyone()


###############################################################################
# Match Case: repeat
###############################################################################


def sequence(value):
    """Return value as sequence.

    >>> sequence('abc')
    'abc'
    >>> sequence(1)
    (1,)
    >>> sequence([1])
    [1]

    """
    return value if isinstance(value, Sequence) else (value,)


_Repeat = namedtuple('_Repeat', ('pattern', 'min', 'max', 'greedy'))


class Repeat(PatternMixin):
    """Pattern specifying repetition with min/max count and greedy parameters.

    Inherits from `PatternMixin` which defines multiplication operators to
    capture patterns.

    >>> Repeat()
    Repeat(pattern=(), min=0, max=inf, greedy=True)
    >>> repeat = Repeat()
    >>> repeat(max=1)
    Repeat(pattern=(), min=0, max=1, greedy=True)
    >>> maybe = repeat(max=1)
    >>> Repeat(anyone)
    Repeat(pattern=anyone, min=0, max=inf, greedy=True)
    >>> anyone * repeat
    Repeat(pattern=anyone, min=0, max=inf, greedy=True)
    >>> anything = anyone * repeat
    >>> anyone * repeat(min=1)
    Repeat(pattern=anyone, min=1, max=inf, greedy=True)
    >>> something = anyone * repeat(min=1)
    >>> padding = anyone * repeat(greedy=False)

    """

    def __init__(self, pattern=(), min=0, max=infinity, greedy=True):
        if not isinstance(min, int) or (max != infinity and not isinstance(max, int)):
            raise TypeError('repeat bounds must be integers or an infinite maximum')
        if min < 0 or max < min:
            raise ValueError('repeat requires 0 <= min <= max')
        self._details = _Repeat(sequence(pattern), min, max, greedy)

    def __rmul__(self, that):
        return type(self)(sequence(that), *tuple(self._details)[1:])

    def __call__(self, min=0, max=infinity, greedy=True, pattern=()):
        return type(self)(pattern, min, max, greedy)


repeat = Repeat()
maybe = repeat(max=1)
anything = anyone * repeat
something = anyone * repeat(min=1)
padding = anyone * repeat(greedy=False)


###############################################################################
# Match Case: groups
###############################################################################


_Group = namedtuple('_Group', ('pattern', 'name'))


class Group(PatternMixin):
    """Pattern specifying a group with name parameter.

    Inherits from `PatternMixin` which defines multiplication operators to
    capture patterns.

    >>> Group()
    Group(pattern=(), name=None)
    >>> Group(['red', 'blue', 'yellow'], 'color')
    Group(pattern=['red', 'blue', 'yellow'], name='color')
    >>> group = Group()
    >>> ['red', 'blue', 'yellow'] * group('color')
    Group(pattern=['red', 'blue', 'yellow'], name='color')

    """

    def __init__(self, pattern=(), name=None):
        self._details = _Group(sequence(pattern), name)

    def __rmul__(self, that):
        return type(self)(sequence(that), *tuple(self._details)[1:])

    def __call__(self, name=None, pattern=()):
        return type(self)(pattern, name)


group = Group()


###############################################################################
# Match Case: options
###############################################################################


_Options = namedtuple('_Options', ('options',))


class Options(PatternMixin):
    "Pattern specifying a sequence of options to match."

    def __init__(self, *options):
        self._details = _Options(tuple(map(sequence, options)))

    def __call__(self, *options):
        return type(self)(*options)

    def __rmul__(self, that):
        return type(self)(*sequence(that))

    def __repr__(self):
        args = ', '.join(map(repr, self._details.options))
        return '%s(%s)' % (type(self).__name__, args)


class Either(Options):
    "Pattern specifying that any of options may match."


either = Either()


class Exclude(Options):
    "Pattern specifying that none of options may match."


exclude = Exclude()


###############################################################################
# Match Case: names
###############################################################################


class Name(_Record):
    """Name objects simply wrap a `value` to be used as a name.

    >>> bool(match([1, 2, 3], [Name('head'), 2, 3]))
    True
    >>> bound.head == 1
    True

    """

    __slots__ = ('value',)

    def __match__(self, matcher, value):
        "Store `value` in `matcher` with `name` and return `value`."
        name_store(matcher.names, self.value, value)


def name_store(names, name, value):
    """Store `value` in `names` with given `name`.

    If `name` is already present in `names` then raise `Mismatch` on inequality
    between `value` and stored value.

    """
    if name in names:
        if value == names[name]:
            pass  # Prefer equality comparison to inequality.
        else:
            raise Mismatch
    names[name] = value


class Binder:
    """Binder objects return Name objects on attribute lookup.

    A few attributes behave specially:

    * `bind.any` returns an `Anyone` object.
    * `bind.push`, `bind.pop`, and `bind.reset` raise an AttributeError
      because the names would conflict with `Bounder` attributes.

    >>> bind = Binder()
    >>> bind.head
    Name('head')
    >>> bind.tail
    Name('tail')
    >>> bind.any
    anyone
    >>> bind.push
    Traceback (most recent call last):
        ...
    AttributeError

    """

    def __getattr__(self, name):
        if name == 'any':
            return anyone
        if name.startswith('__') or name in ('push', 'pop', 'reset'):
            raise AttributeError
        return Name(name)


bind = Binder()


###############################################################################
# Match Case: likes
###############################################################################

like_errors = (
    AttributeError,
    LookupError,
    NotImplementedError,
    TypeError,
    ValueError,
)


# An implicit predicate result participates in rollback like every capture,
# but it is not an equality constraint on subsequent unnamed predicates.
class _Implicit(Enum):
    LAST_LIKE = 'match'


class Like(_Record):
    """A regular expression or callable predicate and an optional capture."""

    __slots__ = 'pattern', '_name', 'strict'

    def __init__(self, pattern, name=_Implicit.LAST_LIKE, strict=False):
        if not isinstance(pattern, (str, bytes, re.Pattern)) and not callable(pattern):
            raise TypeError('like expects a regular expression or callable')
        super().__init__(pattern, name, strict)

    @property
    def name(self):
        return 'match' if self._name is _Implicit.LAST_LIKE else self._name

    @name.setter
    def name(self, value):
        self._name = value

    def __getitem__(self, index):
        # Keep unpacking a Like as the original (pattern, name) pair.
        return (self.pattern, self.name)[index]

    def __getstate__(self):
        return self.pattern, self._name, self.strict

    def __eq__(self, other):
        if not isinstance(other, Like):
            return NotImplemented
        return self.__getstate__() == other.__getstate__()

    def __repr__(self):
        strict = ', strict=True' if self.strict else ''
        return f'Like({self.pattern!r}, {self.name!r}{strict})'

    def __match__(self, matcher, value):
        """Apply `pattern` to `value` and store result in `matcher`.

        A falsy result raises `Mismatch`. By default exceptions listed in
        `like_errors` also count as a mismatch. Pass `strict=True` to let
        exceptions from a callable propagate.

        >>> bool(match('abcdef', like('abc.*')))
        True
        >>> bool(match(123, like(lambda num: num % 2 == 0)))
        False

        """
        pattern = self.pattern
        if isinstance(pattern, (str, bytes, re.Pattern)):
            regex = re.compile(pattern)
            if isinstance(regex.pattern, str):
                if not isinstance(value, str):
                    raise Mismatch
            elif not isinstance(value, (bytes, bytearray, memoryview)):
                raise Mismatch
            state = matcher._state
            result = (
                regex.fullmatch(value)
                if state.full and state.depth == 1
                else regex.match(value)
            )
            if result and state.depth == 1:
                state.end = result.end()
        else:
            try:
                result = pattern(value)
            except like_errors:
                if self.strict:
                    raise
                raise Mismatch from None

        if not result:
            raise Mismatch
        if self._name is _Implicit.LAST_LIKE:
            matcher.names[_Implicit.LAST_LIKE] = result
        elif self.name is not None:
            name_store(matcher.names, self.name, result)


def like(pattern, name=_Implicit.LAST_LIKE, *, strict=False):
    """Match a regex or predicate and optionally bind the truthy result.

    By default the last unnamed result is available as `bound.match`.
    Explicit names require equality on reuse. Use `name=None` to skip
    binding or `strict=True` to propagate errors from the callable.

    >>> like('abc.*')
    Like('abc.*', 'match')
    >>> like('abc.*', 'prefix')
    Like('abc.*', 'prefix')

    """
    return Like(pattern, name, strict)


###############################################################################
# Match Case: records and explicit equality
###############################################################################


class RecordPattern:
    """Pattern matching selected attributes of an object.

    Positional patterns use the class's ``__match_args__`` names. Keyword
    patterns name attributes directly, matching Python class-pattern behavior.

    """

    __slots__ = 'cls', 'attributes', 'positional_count'

    def __init__(self, cls, patterns, attributes):
        if not isinstance(cls, type):
            raise TypeError('record type must be a class')

        match_args = getattr(cls, '__match_args__', ())
        if not isinstance(match_args, tuple) or not all(
            isinstance(name, str) for name in match_args
        ):
            raise TypeError('__match_args__ must be a tuple of strings')
        if len(patterns) > len(match_args):
            raise TypeError(
                '%s accepts %d positional record pattern%s (%d given)'
                % (
                    cls.__name__,
                    len(match_args),
                    '' if len(match_args) == 1 else 's',
                    len(patterns),
                )
            )

        pairs = list(zip(match_args, patterns))
        positional_names = {name for name, _ in pairs}
        duplicates = positional_names.intersection(attributes)
        if duplicates:
            name = sorted(duplicates)[0]
            raise TypeError('record attribute %r specified more than once' % name)
        pairs.extend(attributes.items())

        self.cls = cls
        self.attributes = tuple(pairs)
        self.positional_count = len(patterns)

    def __match__(self, matcher, value):
        if not isinstance(value, self.cls):
            raise Mismatch

        names = matcher.names
        names.push()
        try:
            for name, pattern in self.attributes:
                try:
                    attribute = getattr(value, name)
                except AttributeError:
                    raise Mismatch from None
                matcher.visit(attribute, pattern)
        except BaseException:
            names.undo()
            raise
        else:
            names.pull()

    def __repr__(self):
        args = [self.cls.__name__]
        for index, (name, pattern) in enumerate(self.attributes):
            token = pattern.__name__ if isinstance(pattern, type) else repr(pattern)
            if index < self.positional_count:
                args.append(token)
            else:
                args.append('%s=%s' % (name, token))
        return 'record(%s)' % ', '.join(args)


def record(cls, *patterns, **attributes):
    """Return a pattern matching an object's type and selected attributes."""
    return RecordPattern(cls, patterns, attributes)


class Equal:
    """Pattern forcing ordinary equality rather than structural matching."""

    __slots__ = ('value',)

    def __init__(self, value):
        self.value = value

    def __match__(self, matcher, value):
        try:
            matches = bool(value == self.value)
        except Exception:
            matches = False
        if not matches:
            raise Mismatch

    def __repr__(self):
        return 'equal(%r)' % (self.value,)


def equal(value):
    """Return a pattern matching `value` by ordinary equality."""
    return Equal(value)


###############################################################################
# Match Case: types
###############################################################################


def type_predicate(matcher, value, pattern):
    "Return True if `pattern` is an instance of `type`."
    return isinstance(pattern, type)


def type_action(matcher, value, pattern):
    """Match `value` as subclass or instance of `pattern`.

    >>> bool(match(1, int))
    True
    >>> bool(match(True, bool))
    True
    >>> bool(match(True, int))
    True
    >>> bool(match(bool, int))
    True
    >>> bool(match(0.0, int))
    False
    >>> bool(match(float, int))
    False

    """
    if isinstance(value, type) and issubclass(value, pattern):
        return value
    if isinstance(value, pattern):
        return value
    raise Mismatch


default_cases.append(Case('types', type_predicate, type_action))


###############################################################################
# Match Case: literals
###############################################################################

literal_types = (type(None), bool, int, float, complex, str, bytes)


def literal_predicate(matcher, value, pattern):
    "Return True if `value` and `pattern` instance of `literal_types`."
    literal_pattern = isinstance(pattern, literal_types)
    return literal_pattern and isinstance(value, literal_types)


def literal_action(matcher, value, pattern):
    """Match `value` as equal to `pattern`.

    >>> bool(match(1, 1))
    True
    >>> bool(match('abc', 'abc'))
    True
    >>> bool(match(1, 1.0))
    True
    >>> bool(match(1, True))
    True

    """
    if value == pattern:
        return value
    raise Mismatch


default_cases.append(Case('literals', literal_predicate, literal_action))


###############################################################################
# Match Case: mappings
###############################################################################


def mapping_predicate(matcher, value, pattern):
    "Return True when both value and pattern are mappings."
    return isinstance(pattern, Mapping) and isinstance(value, Mapping)


def mapping_action(matcher, value, pattern):
    """Recursively match the keys present in a mapping pattern.

    Additional keys in the value are ignored. Use `equal(mapping)` to require
    ordinary mapping equality.

    """
    names = matcher.names
    names.push()
    try:
        for key, item_pattern in pattern.items():
            try:
                item = value[key]
            except KeyError:
                raise Mismatch from None
            matcher.visit(item, item_pattern)
    except BaseException:
        names.undo()
        raise
    else:
        names.pull()
    return value


default_cases.append(Case('mappings', mapping_predicate, mapping_action))


###############################################################################
# Match Case: equality
###############################################################################


def equality_predicate(matcher, value, pattern):
    "Return True if `value` equals `pattern`."
    try:
        return bool(value == pattern)
    except Exception:
        return False


def equality_action(matcher, value, pattern):
    """Match `value` as equal to `pattern`.

    >>> identity = lambda value: value
    >>> bool(match(identity, identity))
    True
    >>> bool(match('abc', 'abc'))
    True
    >>> bool(match(1, 1.0))
    True
    >>> bool(match(1, True))
    True

    """
    return value


###############################################################################
# Match Case: sequences
###############################################################################


def sequence_predicate(matcher, value, pattern):
    """Return True if `pattern` is instance of Sequence and `value` is instance of
    type of `pattern`.

    """
    return isinstance(pattern, Sequence) and isinstance(value, type(pattern))


def sequence_action(matcher, value, pattern):
    """Iteratively match items of `pattern` with `value` in sequence.

    Return tuple of results of matches.

    >>> bool(match([0, 'abc', {}], [int, str, dict]))
    True
    >>> bool(match((0, True, bool), (0.0, 1, int)))
    True
    >>> bool(match([], ()))
    False

    """
    if len(value) != len(pattern):
        raise Mismatch

    pairs = zip(value, pattern)
    return tuple(matcher.visit(item, iota) for item, iota in pairs)


default_cases.append(Case('sequences', sequence_predicate, sequence_action))
default_cases.append(Case('equality', equality_predicate, equality_action))
_BUILTIN_CASES = tuple((case.predicate, case.action) for case in default_cases)


def _uses_builtin_cases(matcher):
    """Optimizations must respect edits to a matcher's case list."""
    return (
        type(matcher) is Matcher
        and len(matcher.cases) == len(_BUILTIN_CASES)
        and all(
            type(case) is Case and case.predicate is predicate and case.action is action
            for case, (predicate, action) in zip(matcher.cases, _BUILTIN_CASES)
        )
    )


###############################################################################
# Native regular-expression backend for string and bytes sequence patterns.
###############################################################################


class _NativeUnsupported(Exception):
    pass


class _NativeFragment:
    __slots__ = 'source', 'nullable'

    def __init__(self, source, nullable):
        self.source = source
        self.nullable = nullable


class _NativePlan:
    __slots__ = 'regex', 'bindings'

    def __init__(self, regex, bindings):
        self.regex = regex
        self.bindings = tuple(bindings)

    def apply(self, matcher, value, *, full):
        result = self.regex.fullmatch(value) if full else self.regex.match(value)
        if result is None:
            raise Mismatch

        for key, group_name, binding_type in self.bindings:
            start, end = result.span(group_name)
            if start < 0:
                continue
            if binding_type == 'item':
                bound_value = value[start]
            else:
                bound_value = value[start:end]
            name_store(matcher.names, key, bound_value)
        return result.end()


class _NativeCompiler:
    """Translate the semantics-preserving text subset to Python `re`."""

    def __init__(self, kind):
        self.kind = kind
        self.bindings = []
        self.binding_groups = {}

    def token(self, value):
        return value if self.kind is str else value.encode('ascii')

    def join(self, values):
        return ('' if self.kind is str else b'').join(values)

    def group(self, source):
        return self.token('(?:') + source + self.token(')')

    def compile(self, pattern):
        fragment = self.compile_sequence(pattern)
        return _NativePlan(re.compile(fragment.source), self.bindings)

    def compile_sequence(self, pattern, *, allow_bindings=True, under_repeat=False):
        if isinstance(pattern, self.kind):
            return _NativeFragment(re.escape(pattern), not pattern)

        if isinstance(pattern, PatternMixin):
            return self.compile_atom(
                pattern,
                allow_bindings=allow_bindings,
                under_repeat=under_repeat,
            )

        if not isinstance(pattern, Sequence):
            return self.compile_atom(
                pattern,
                allow_bindings=allow_bindings,
                under_repeat=under_repeat,
            )

        fragments = [
            self.compile_atom(
                item,
                allow_bindings=allow_bindings,
                under_repeat=under_repeat,
            )
            for item in pattern
        ]
        return _NativeFragment(
            self.join(fragment.source for fragment in fragments),
            all(fragment.nullable for fragment in fragments),
        )

    def compile_atom(self, pattern, *, allow_bindings, under_repeat):
        if isinstance(pattern, Anyone):
            return _NativeFragment(self.token('(?s:.)'), False)

        if isinstance(pattern, Repeat):
            # Keep nested repetitions on the iterative engine.
            if under_repeat:
                raise _NativeUnsupported
            repeated = self.compile_sequence(
                pattern.pattern,
                allow_bindings=allow_bindings,
                under_repeat=True,
            )
            if repeated.nullable:
                raise _NativeUnsupported
            quantifier = self.quantifier(pattern.min, pattern.max)
            if not pattern.greedy:
                quantifier += '?'
            source = self.group(repeated.source) + self.token(quantifier)
            return _NativeFragment(source, pattern.min == 0)

        if isinstance(pattern, Group):
            grouped = self.compile_sequence(
                pattern.pattern,
                allow_bindings=allow_bindings,
                under_repeat=under_repeat,
            )
            if pattern.name is None:
                return _NativeFragment(self.group(grouped.source), grouped.nullable)
            if (
                not allow_bindings
                or under_repeat
                or pattern.name in self.binding_groups
            ):
                raise _NativeUnsupported
            group_name = self.new_group(pattern.name, 'slice')
            source = (
                self.token('(?P<%s>' % group_name) + grouped.source + self.token(')')
            )
            return _NativeFragment(source, grouped.nullable)

        if isinstance(pattern, Either):
            # Repeated overlapping options can produce exponentially many
            # backtracking paths in re. The generic search can merge paths.
            if under_repeat:
                raise _NativeUnsupported
            options = [
                self.compile_sequence(option, allow_bindings=False)
                for option in pattern.options
            ]
            if not options:
                return _NativeFragment(self.token('(?!)'), False)
            source = (
                self.token('(?:')
                + self.token('|').join(option.source for option in options)
                + self.token(')')
            )
            return _NativeFragment(source, any(option.nullable for option in options))

        if isinstance(pattern, Exclude):
            options = [
                self.compile_sequence(option, allow_bindings=False)
                for option in pattern.options
            ]
            if not options:
                return _NativeFragment(self.token('(?s:.)'), False)
            alternatives = self.token('|').join(option.source for option in options)
            assertion = self.token('(?!(?:') + alternatives + self.token('))')
            return _NativeFragment(assertion + self.token('(?s:.)'), False)

        if isinstance(pattern, Name):
            if not allow_bindings:
                raise _NativeUnsupported
            previous = self.binding_groups.get(pattern.value)
            if previous is not None:
                group_name, binding_type = previous
                if binding_type != 'item':
                    raise _NativeUnsupported
                return _NativeFragment(
                    self.token('(?P=%s)' % group_name),
                    False,
                )
            if under_repeat:
                raise _NativeUnsupported
            group_name = self.new_group(pattern.value, 'item')
            source = self.token('(?P<%s>(?s:.))' % group_name)
            return _NativeFragment(source, False)

        if isinstance(pattern, Equal):
            # Equal wraps a mutable value and compares classes as literals.
            raise _NativeUnsupported

        if isinstance(pattern, type):
            if self.kind is str and pattern in (str, object):
                return _NativeFragment(self.token('(?s:.)'), False)
            if self.kind is bytes and pattern in (int, object):
                return _NativeFragment(self.token('(?s:.)'), False)
            raise _NativeUnsupported

        if self.kind is str and isinstance(pattern, str) and len(pattern) == 1:
            return _NativeFragment(re.escape(pattern), False)

        if self.kind is bytes and isinstance(pattern, int) and 0 <= pattern <= 255:
            return _NativeFragment(re.escape(bytes((pattern,))), False)

        raise _NativeUnsupported

    def new_group(self, key, binding_type):
        try:
            hash(key)
        except TypeError:
            raise _NativeUnsupported from None
        group_name = '_pm_%d' % len(self.bindings)
        self.bindings.append((key, group_name, binding_type))
        self.binding_groups[key] = (group_name, binding_type)
        return group_name

    @staticmethod
    def quantifier(minimum, maximum):
        if not isinstance(minimum, int) or minimum < 0:
            raise _NativeUnsupported
        if maximum != infinity and (not isinstance(maximum, int) or maximum < minimum):
            raise _NativeUnsupported
        if minimum == 0 and maximum == infinity:
            return '*'
        if minimum == 1 and maximum == infinity:
            return '+'
        if minimum == 0 and maximum == 1:
            return '?'
        if maximum == infinity:
            return '{%d,}' % minimum
        if minimum == maximum:
            return '{%d}' % minimum
        return '{%d,%d}' % (minimum, maximum)


def _compile_native_uncached(pattern, kind):
    try:
        return _NativeCompiler(kind).compile(pattern)
    except (_NativeUnsupported, re.error, OverflowError, RecursionError):
        return None


@functools.lru_cache(maxsize=128)
def _compile_native_cached(pattern, kind):
    return _compile_native_uncached(pattern, kind)


def _compile_native(pattern, kind):
    try:
        return _compile_native_cached(pattern, kind)
    except RecursionError:
        return None
    except TypeError:
        # An unhashable pattern may contain mutable lists or bindings.
        return _compile_native_uncached(pattern, kind)


###############################################################################
# Successful matches and context-local binding history.
###############################################################################


class Match(Mapping):
    """Immutable bindings produced by a successful match.

    Successful matches are always truthy, including matches with no bindings.
    Bindings support both mapping and attribute access.

    >>> result = Match({'foo': 1})
    >>> result.foo
    1
    >>> result['foo']
    1
    >>> bool(Match())
    True

    """

    __slots__ = ('_bindings',)

    def __init__(self, bindings=()):
        self._bindings = MappingProxyType(dict(bindings))

    def __getattr__(self, attr):
        try:
            return object.__getattribute__(self, '_bindings')[attr]
        except KeyError:
            raise AttributeError(attr) from None

    def __getitem__(self, key):
        return self._bindings[key]

    def __iter__(self):
        return iter(self._bindings)

    def __len__(self):
        return len(self._bindings)

    def __bool__(self):
        return True

    def __eq__(self, that):
        if isinstance(that, Mapping):
            return dict(self) == dict(that)
        return NotImplemented

    def __repr__(self):
        return '%s(%r)' % (type(self).__name__, dict(self._bindings))

    def __reduce__(self):
        return type(self), (dict(self._bindings),)


@dataclass(frozen=True, slots=True)
class MatchResult:
    """Bindings and exclusive end offset for a match. Scalars have no offset."""

    bindings: Match
    end: int | None


# Contexts keep strong references to their variables. A shared variable with
# weak keys lets short-lived matchers release their history in long-lived tasks.
class _HistoryKey:
    pass


_histories = ContextVar('patternmatching_histories', default=None)
_scopes = ContextVar('patternmatching_scopes', default=())


class _BoundScope(ContextDecorator):
    """Restore a Bounder's history when a dynamic scope exits."""

    def __init__(self, bounder):
        self.bounder = bounder

    def __enter__(self):
        _scopes.set(_scopes.get() + (self.bounder._history,))
        return self.bounder

    def __exit__(self, *exc):
        stack = _scopes.get()
        _scopes.set(stack[:-1])
        if self.bounder._history is not stack[-1]:
            self.bounder._history = stack[-1]
        return False

    def _recreate_cm(self):
        return type(self)(self.bounder)

    def __call__(self, func):
        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def inner(*args, **kwargs):
                with self._recreate_cm():
                    return await func(*args, **kwargs)

            return inner
        return super().__call__(func)


class Bounder:
    """Bounded, context-local history of successful `Match` objects.

    >>> history = Bounder([{'foo': 0}], limit=10)
    >>> history.foo
    0
    >>> history.push({'bar': 1})
    Match({'bar': 1})
    >>> history.pop()
    Match({'bar': 1})
    >>> history.foo
    0

    """

    def __init__(self, matches=(), *, limit=10):
        if limit is not None and (not isinstance(limit, int) or limit < 1):
            raise ValueError('limit must be a positive integer or None')
        self.limit = limit
        initial = tuple(
            item if isinstance(item, Match) else Match(item) for item in matches
        )
        if limit is not None:
            initial = initial[-limit:]
        self._initial = initial
        self._key = _HistoryKey()

    @property
    def _history(self):
        histories = _histories.get()
        if histories is None:
            return self._initial
        return histories.get(self._key, self._initial)

    @_history.setter
    def _history(self, matches):
        # A new task inherits the current context. Copy before modifying it.
        previous = _histories.get()
        histories = WeakKeyDictionary() if previous is None else previous.copy()
        if matches is self._initial:
            histories.pop(self._key, None)
        else:
            histories[self._key] = matches
        _histories.set(histories)

    def __getstate__(self):
        return self._history, self.limit

    def __setstate__(self, state):
        matches, limit = state
        self.__init__(matches, limit=limit)

    def _current(self):
        try:
            return self._history[-1]
        except IndexError:
            raise LookupError('no successful match is bound') from None

    def __getattr__(self, attr):
        try:
            if attr.startswith('__') or attr in ('_key', '_initial', '_history'):
                raise AttributeError(attr)
            return getattr(self._current(), attr)
        except (LookupError, AttributeError):
            raise AttributeError(attr) from None

    def __getitem__(self, key):
        try:
            return self._current()[key]
        except LookupError:
            raise KeyError(key) from None

    def __eq__(self, that):
        try:
            return self._current() == that
        except LookupError:
            return False

    def __ne__(self, that):
        return not self == that

    def __iter__(self):
        try:
            return iter(self._current())
        except LookupError:
            return iter(())

    def __len__(self):
        return len(self._history)

    def push(self, match):
        """Push a successful match, discarding the oldest at the limit."""
        if not isinstance(match, Match):
            match = Match(match)
        matches = self._history + (match,)
        if self.limit is not None:
            matches = matches[-self.limit :]
        self._history = matches
        return match

    def pop(self):
        """Pop and return the most recent match."""
        matches = self._history
        if not matches:
            raise IndexError('pop from empty Bounder')
        self._history = matches[:-1]
        return matches[-1]

    def reset(self):
        """Clear all matches in the current execution context."""
        self._history = ()

    def scope(self):
        """Return a context manager/decorator that restores prior history."""
        return _BoundScope(self)

    def __repr__(self):
        return '%s(%r, limit=%r)' % (
            type(self).__name__,
            list(self._history),
            self.limit,
        )


###############################################################################
# Stack of mappings.
###############################################################################


class MapStack(Mapping):
    """Working bindings with checkpoints for backtracking."""

    def __init__(self, maps=()):
        self._maps = list(maps) or [{}]

    def checkpoint(self):
        """Remember the current frame before trying alternatives."""
        return len(self._maps)

    def rollback(self, depth):
        """Drop all frames created after a checkpoint."""
        del self._maps[depth:]

    def commit(self, depth):
        """Merge the winning path into its caller's frame."""
        frame = self._maps[depth - 1]
        for mapping in self._maps[depth:]:
            frame.update(mapping)
        self.rollback(depth)

    def push(self):
        self._maps.append({})

    def pull(self):
        mapping = self.undo()
        self._maps[-1].update(mapping)

    def undo(self):
        """Discard a pushed frame, retaining the base mapping."""
        if len(self._maps) == 1:
            raise IndexError('cannot remove the base binding frame')
        return self._maps.pop()

    def __getitem__(self, key):
        for mapping in reversed(self._maps):
            if key in mapping:
                return mapping[key]
        raise KeyError(key)

    def __setitem__(self, key, value):
        self._maps[-1][key] = value

    def __delitem__(self, key):
        del self._maps[-1][key]

    def pop(self, key, default=None):
        return self._maps[-1].pop(key, default)

    def __iter__(self):
        return iter(self.copy())

    def __len__(self):
        return len(self.copy())

    def __repr__(self):
        return '%s(%r)' % (type(self).__name__, self._maps)

    def __contains__(self, key):
        return any(key in mapping for mapping in reversed(self._maps))

    def __bool__(self):
        return any(self._maps)

    def copy(self):
        snapshot = {}
        for mapping in self._maps:
            snapshot.update(mapping)
        return snapshot

    def reset(self):
        del self._maps[1:]
        self._maps[0].clear()


###############################################################################
# Matcher objects put it all together.
###############################################################################


class MatchLimitError(RuntimeError):
    """The search exhausted its step budget before deciding the match."""


class _State:
    def __init__(self, full=None, remaining=None):
        # Standalone visit() calls need the action's return value. Only
        # peek() sets a prefix/full mode and collects the end offset.
        self.names = MapStack()
        self.depth = 0
        self.full = full
        self.end = None
        self.remaining = remaining

    def tick(self):
        if self.remaining is not None:
            if not self.remaining:
                raise MatchLimitError('match step limit exceeded')
            self.remaining -= 1


class Matcher:
    """Container for match function state with list of pattern cases.

    >>> matcher = Matcher()
    >>> bool(matcher.match(None, None))
    True
    >>> bool(matcher.match(0, int))
    True
    >>> match = matcher.match
    >>> bool(match([1, 2, 3], [1, bind.middle, 3]))
    True
    >>> matcher.bound.middle
    2
    >>> bound = matcher.bound
    >>> bool(match([(1, 2, 3), 4, 5], [bind.any, 4, bind.tail]))
    True
    >>> bound.tail
    5

    """

    def __init__(self, cases=None, *, bound_limit=10, native=True, max_steps=None):
        if max_steps is not None and (not isinstance(max_steps, int) or max_steps < 1):
            raise ValueError('max_steps must be a positive integer or None')
        self.max_steps = max_steps
        self.cases = (
            [Case(*case) for case in default_cases] if cases is None else list(cases)
        )
        self.bound = Bounder(limit=bound_limit)
        self.native = native and cases is None
        self._names = ContextVar('patternmatching_names', default=None)

    def __getstate__(self):
        state = vars(self).copy()
        del state['_names']
        return state

    def __setstate__(self, state):
        vars(self).update(state)
        self._names = ContextVar('patternmatching_names', default=None)

    @property
    def _state(self):
        state = self._names.get()
        if state is None:
            raise RuntimeError('no match is currently in progress')
        return state

    @property
    def names(self):
        return self._state.names

    def match(self, value, pattern):
        """Match from the beginning and return `Match` or `None`."""
        return self._publish(self.peek(value, pattern))

    def fullmatch(self, value, pattern):
        """Require the whole input and return `Match` or `None`."""
        return self._publish(self.peek(value, pattern, full=True))

    def _publish(self, result):
        if result is not None:
            return self.bound.push(result.bindings)
        return None

    def peek(self, value, pattern, *, full=False):
        """Return bindings and the exclusive end offset without changing history.

        The offset is None for scalars. A mismatch returns None. Use full=True
        to require complete consumption by a sequence expression or regex.
        """
        state = _State(full=bool(full), remaining=self.max_steps)
        token = self._names.set(state)
        try:
            # A predicate can re-enter this matcher and publish its own result.
            with self.bound.scope():
                native_plan = None
                if (
                    self.native
                    and self.max_steps is None
                    and type(value) in (str, bytes)
                    and isinstance(pattern, APattern)
                    and not isinstance(pattern, Anyone)
                    and _uses_builtin_cases(self)
                ):
                    native_plan = _compile_native(pattern, type(value))

                if native_plan is not None:
                    state.end = native_plan.apply(self, value, full=full)
                else:
                    self.visit(value, pattern)
                if state.end is None and isinstance(value, Sequence):
                    state.end = len(value)
                bindings = state.names.copy()
                if _Implicit.LAST_LIKE in bindings:
                    bindings.setdefault('match', bindings.pop(_Implicit.LAST_LIKE))
                return MatchResult(Match(bindings), state.end)
        except Mismatch:
            return None
        finally:
            self._names.reset(token)

    def visit(self, value, pattern):
        """Dispatch a subpattern, raising Mismatch on failure."""
        state = self._names.get()
        if state is None:
            # Direct visits return the action's value without publishing it.
            token = self._names.set(_State(remaining=self.max_steps))
            try:
                return self.visit(value, pattern)
            finally:
                self._names.reset(token)
        state.tick()
        # A hook may handle a failed subpattern and try something else.
        # Commit only after its action has returned successfully.
        names = state.names
        mark = names.checkpoint()
        names.push()
        state.depth += 1
        try:
            for _, predicate, action in self.cases:
                if predicate(self, value, pattern):
                    result = action(self, value, pattern)
                    names.commit(mark)
                    return result
            raise Mismatch
        finally:
            names.rollback(mark)
            state.depth -= 1


matcher = Matcher()
match = matcher.match
fullmatch = matcher.fullmatch
peek = matcher.peek
bound = matcher.bound


###############################################################################
# Pattern Matching
###############################################################################

# fmt: off
__all__ = [
    'Matcher', 'Case', 'Mismatch', 'MatchLimitError',
    'Match', 'MatchResult', 'match', 'fullmatch', 'peek',
    'Name', 'Binder', 'bind', 'Bounder', 'bound',
    'Like', 'like', 'like_errors',
    'RecordPattern', 'record', 'Equal', 'equal',
    'literal_types',
    'Anyone', 'anyone',
    'Pattern', 'Exclude', 'exclude', 'Either', 'either', 'Group', 'group',
    'Repeat', 'repeat', 'maybe', 'anything', 'something', 'padding',
]
# fmt: on

__title__ = 'patternmatching'
__version__ = '4.1.0'
__build__ = 0x040100
__author__ = 'Grant Jenks'
__license__ = 'Apache 2.0'
__copyright__ = '2015-2026, Grant Jenks'
