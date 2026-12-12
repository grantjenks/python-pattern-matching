"""Behavior of the expression engine, including failed and abandoned paths."""

import re
from collections import deque
from collections.abc import Sequence
from itertools import product

import pytest

import patternmatching as pm


def test_exclude_consumes_exactly_one_element():
    assert not pm.match('', pm.exclude('x'))
    assert not pm.match('a', 'a' + pm.exclude('x'))
    assert not pm.match('ab', pm.exclude('ab'))
    assert pm.peek('ac', pm.exclude('ab')).end == 1


def test_exclusion_never_binds():
    choice = pm.either(pm.exclude(pm.bind.x), pm.anyone)
    assert pm.match('a', choice)
    assert pm.bound == {}
    assert pm.match('ab', choice + pm.bind.x)
    assert pm.bound == {'x': 'b'}
    assert pm.match('ab', pm.exclude([pm.bind.x, 'z']) + pm.bind.x)
    assert pm.bound == {'x': 'b'}


def test_failed_parent_discards_a_successful_child():
    inner = pm.Pattern(pm.bind.x, pm.anyone)
    pattern = pm.either([inner, 0], pm.anyone) + pm.bind.x
    assert pm.match(['ab', 'c'], pattern)
    assert pm.bound == {'x': 'c'}
    assert pm.match(['ab', 0, 'a'], pattern)
    assert pm.bound == {'x': 'a'}


def test_fullmatch_backtracks_and_preserves_only_winning_captures():
    pattern = pm.either('a' * pm.group('short'), 'ab' * pm.group('long'))
    assert pm.match('ab', pattern)
    assert pm.bound == {'short': 'a'}
    assert pm.fullmatch('ab', pattern)
    assert pm.bound == {'long': 'ab'}
    assert pm.fullmatch('abc', pattern) is None
    assert pm.bound == {'long': 'ab'}
    assert pm.fullmatch('abc', pm.padding)
    assert pm.peek('abc', pm.padding).end == 0


@pytest.mark.parametrize('greedy', [False, True])
def test_nullable_repeat_and_empty_input(greedy):
    repeat = pm.repeat(greedy=greedy)
    assert pm.fullmatch('ab', pm.either('', 'a') * repeat + 'b')
    assert not pm.match('b', pm.Group('a' * pm.maybe) * repeat + 'c')
    assert pm.fullmatch('', pm.Group('') * pm.repeat(2, 3, greedy))
    assert pm.fullmatch('', '' * repeat)
    assert pm.peek('ab', '' * repeat).end == 0


@pytest.mark.parametrize('greedy', [False, True])
def test_upper_bound_prevents_callback(greedy):
    seen = []

    def observe(value):
        seen.append(value)
        return True

    predicate = pm.like(observe, name=None)
    assert pm.match('a', predicate * pm.repeat(0, 0, greedy))
    assert not seen
    assert pm.fullmatch('ab', predicate * pm.repeat(1, 1, greedy) + 'b')
    assert seen == ['a']


@pytest.mark.parametrize('low,high', [(-1, 2), (3, 2), (0, -1)])
def test_invalid_repeat_range(low, high):
    with pytest.raises(ValueError):
        pm.repeat(low, high)


@pytest.mark.parametrize('low,high', [(1.1, 2), (1, '2'), (None, 1)])
def test_invalid_repeat_type(low, high):
    with pytest.raises(TypeError):
        pm.repeat(low, high)


def test_long_inputs_and_flat_patterns():
    value = 'a' * 5000
    for pattern in (pm.anything, pm.Pattern(value), pm.padding + 'a'):
        assert pm.fullmatch(value, pattern)
    assert not pm.match(value, pm.anything + 'z')


def test_ambiguous_failure_is_bounded():
    # The literal-only search can share repeated suffixes. With arbitrary
    # predicates it must keep all paths and respect the configured limit.
    matcher = pm.Matcher(max_steps=10_000)
    pattern = pm.either('a', 'aa') * pm.repeat + 'b'
    assert pm.match('a' * 200, pattern) is None
    assert not matcher.match('a' * 200, pattern)
    assert not matcher.match(['a'] * 200, pattern)
    predicate = pm.like(lambda x: x == 'b', name=None)
    with pytest.raises(pm.MatchLimitError):
        matcher.match('a' * 40, pm.either('a', 'aa') * pm.repeat + predicate)
    assert matcher.match(1, int)
    assert pm.Matcher(max_steps=None).match('ab', pattern)
    with pytest.raises(ValueError):
        pm.Matcher(max_steps=0)


def test_long_non_text_subject():
    assert pm.fullmatch(list(range(5000)), pm.anything)


def test_alternatives_with_different_bindings_cannot_share_states():
    choice = pm.either(pm.Pattern(pm.bind.x, 'b'), pm.Pattern('a', pm.bind.x))
    assert pm.match('abb', choice + 'c' * pm.repeat + pm.bind.x)
    assert pm.bound == {'x': 'b'}


@pytest.mark.parametrize('value', [None, 1, {0: 'a'}, {'a'}, iter('abc')])
def test_sequence_pattern_on_incompatible_input(value):
    assert not pm.match(value, pm.Pattern('a'))
    assert not pm.match([value], [pm.anything])


def test_sequences_without_slice_support():
    class IntegerIndexed(Sequence):
        def __len__(self):
            return 3

        def __getitem__(self, i):
            if isinstance(i, slice):
                raise TypeError
            return 'abc'[i]

    for value in (deque('abc'), IntegerIndexed()):
        assert pm.match(value, 'ab' * pm.group('prefix'))
        assert pm.bound.prefix == ('a', 'b')
    assert pm.Matcher().visit('abc', pm.Pattern('ab')) == 'ab'
    assert pm.fullmatch([1], pm.Repeat(1))
    assert pm.fullmatch([1], pm.Group(1))


def _equivalent_patterns():
    bounds = [(0, 1), (1, 1), (1, 2), (2, 2)]
    literals = ('', 'a', 'b', 'aa')

    def quantifier(low, high, greedy):
        return f'{{{low},{high}}}' + ('' if greedy else '?')

    for greedy, outer_greedy in product((True, False), repeat=2):
        for (a, b), (c, d) in product(bounds, repeat=2):
            inner = 'a' * pm.repeat(a, b, greedy)
            outer = pm.repeat(c, d, outer_greedy)
            regex = f'(?:a{quantifier(a, b, greedy)}){quantifier(c, d, outer_greedy)}b'
            yield regex, inner * outer + 'b'
            yield regex, pm.Group(inner) * outer + 'b'

    for left, right in product(literals, repeat=2):
        yield left + '[^a]' + right, left + pm.exclude('a') + right
        for greedy in (True, False):
            for low, high in bounds:
                repeat = pm.repeat(low, high, greedy)
                regex = left + 'a' + quantifier(low, high, greedy) + right
                yield regex, left + 'a' * repeat + right


@pytest.mark.parametrize('native', [True, False])
def test_prefix_and_fullmatch_against_re(native):
    matcher = pm.Matcher(native=native)
    words = [''.join(word) for n in range(5) for word in product('ab', repeat=n)]
    for regex, pattern in _equivalent_patterns():
        compiled = re.compile(regex)
        for full, search in [
            (False, compiled.match),
            (True, compiled.fullmatch),
        ]:
            for value in words:
                expected = search(value)
                result = matcher.peek(value, pattern, full=full)
                assert (result.end if result else None) == (
                    expected.end() if expected else None
                ), (regex, value, pattern, full)


def test_deeply_nested_exclusions():
    pattern = 'a'
    for _ in range(1500):
        pattern = pm.exclude(pattern)
    assert pm.match('a', pattern)
    assert not pm.match('b', pattern)
    assert pm.match('bc', pm.either(pattern, 'bc'))


def test_custom_cases_are_never_memoized():
    m = pm.Matcher(max_steps=2000)
    m.cases.insert(0, pm.Case('trace', lambda *_: False, None))
    with pytest.raises(pm.MatchLimitError):
        m.match('a' * 20, pm.either('a', 'aa') * pm.repeat + 'b')


def test_prefix_does_not_inspect_unused_items():
    class UnusedType(type):
        def __eq__(cls, other):
            raise AssertionError('unexpected comparison')

    class Unused(metaclass=UnusedType):
        pass

    assert pm.peek([1, Unused()], pm.Pattern(1)).end == 1
