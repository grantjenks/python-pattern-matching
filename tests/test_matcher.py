"""Public matching APIs, bindings, extension hooks and object protocols."""

import asyncio
import copy
import gc
import pickle
import re
import weakref
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

import patternmatching as pm


def test_result_distinguishes_empty_success_from_failure():
    assert pm.match(3, pm.bind.original)
    assert pm.peek('', pm.Pattern()) == pm.MatchResult({}, 0)
    assert pm.peek(None, None) == pm.MatchResult({}, None)
    assert pm.peek(1, str) is None
    assert pm.peek('ab', 'a') is None
    assert pm.peek('ab', pm.Pattern('a')) == pm.MatchResult({}, 1)
    assert pm.peek('ab', pm.Pattern('a'), full=True) is None
    assert pm.peek([1, 2], [int, pm.bind.x]) == pm.MatchResult({'x': 2}, 2)
    assert pm.bound == {'original': 3}


def test_history_and_result_snapshots():
    m = pm.Matcher()
    assert m.match(1, pm.bind.x)
    result = m.peek(2, pm.bind.x)
    assert m.match(3, pm.bind.x)
    assert not m.match(4, str)
    assert len(m.bound) == 2
    assert m.bound.pop() == {'x': 3}
    assert m.bound.x == 1
    assert result.bindings == {'x': 2}
    m.bound.reset()
    assert len(m.bound) == 0
    assert list(m.bound) == []
    with pytest.raises(KeyError):
        m.bound['x']
    with pytest.raises(AttributeError):
        _ = m.bound.x


def test_no_retention_of_previous_matches_or_temporary_matchers():
    class Payload:
        pass

    value = Payload()
    ref = weakref.ref(value)
    assert pm.match(value, pm.bind.x)
    del value
    for _ in range(1000):
        assert pm.match(1, int)
    gc.collect()
    assert ref() is None
    assert len(pm.bound) == 10
    assert pm.bound == {}
    assert not pm.match(1, str)
    assert len(pm.bound) == 10

    value = Payload()
    ref = weakref.ref(value)
    m = pm.Matcher()
    assert m.match(value, pm.bind.x)
    del m, value
    gc.collect()
    assert ref() is None


def test_reentry_keeps_working_and_published_bindings_separate():
    m = pm.Matcher()

    def guard(value):
        assert m.match(value, pm.bind.x)
        return m.bound.x == value

    pattern = [pm.bind.x, pm.like(guard, None), pm.bind.x]
    assert m.match(9, pm.bind.x)
    assert m.peek([1, 2, 3], pattern) is None
    assert m.bound.x == 9
    assert m.match([1, 2, 1], pattern)
    assert m.bound.x == 1

    nested = pm.like(lambda n: m.match(n, str), name=None)
    assert not m.match([1], pm.Pattern(nested))
    assert m.match(1, int)
    assert m.bound == {}


def test_bound_scope_restores_outer_bindings_after_error():
    assert pm.match(1, pm.bind.x)

    @pm.bound.scope()
    def fails():
        pm.bound.reset()
        assert pm.match(2, pm.bind.x)
        raise RuntimeError

    with pytest.raises(RuntimeError):
        fails()
    assert pm.bound.x == 1


def test_shared_scope_across_tasks():
    scope = pm.bound.scope()

    async def worker(value):
        assert pm.match(value, pm.bind.x)
        with scope:
            assert pm.match('inner', pm.bind.x)
            await asyncio.sleep(0)
            assert pm.bound.x == 'inner'
        return pm.bound.x

    async def run():
        return await asyncio.gather(worker(1), worker(2))

    assert asyncio.run(run()) == [1, 2]


def test_threads_do_not_share_working_state_or_results():
    barrier = Barrier(2, timeout=5)

    def wait(_):
        barrier.wait()
        return True

    def worker(n):
        pattern = [pm.bind.n, pm.like(wait, None), pm.bind.n]
        assert pm.match([n, 0, n], pattern)
        barrier.wait()
        return pm.bound.n

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(worker, [1, 2])) == [1, 2]


def test_cases_are_independent():
    first = pm.Matcher()
    second = pm.Matcher()
    first.cases[0].name = 'changed'
    assert second.cases[0].name == '__match__'
    first.cases.clear()
    assert not first.match(1, int)
    assert second.match(1, int)
    assert pm.match(1, int)


def test_dispatch_classes_instances_and_equal_containers():
    class Positive:
        def __match__(self, matcher, value):
            if value <= 0:
                raise pm.Mismatch
            matcher.visit(value, pm.bind.n)
            return False  # Any normal return signals success.

    assert pm.match(Positive(), Positive)
    assert pm.match(1, Positive())
    assert pm.bound.n == 1
    assert not pm.match(0, Positive())
    assert pm.match([pm.bind.y], [pm.bind.y])
    assert pm.bound.y == pm.bind.y
    assert pm.match(pm.bind.x, pm.Name)


def test_regexes_and_predicate_errors():
    compiled = re.compile('a|ab', re.IGNORECASE)
    assert pm.peek('AB', pm.like(compiled)).end == 1
    assert pm.fullmatch('AB', pm.like(compiled))
    assert pm.bound.match.group() == 'AB'
    assert not pm.fullmatch('AB', pm.like('A'))
    assert pm.match(b'bytes', pm.like(re.compile(b'by')))
    assert not pm.match('text', pm.like(b't'))
    assert pm.match(['a', 'b'], [pm.like('a', None), pm.like('b', None)])
    assert pm.bound == {}
    assert not pm.match(1, pm.like(lambda n: n.unknown))
    with pytest.raises(AttributeError):
        pm.match(1, pm.like(lambda n: n.unknown, strict=True))
    with pytest.raises(TypeError):
        pm.like(3)


def test_pattern_equality_and_hash():
    assert pm.either('a') != pm.exclude('a')
    assert pm.Pattern() != pm.anyone
    assert pm.Pattern('a') != 1
    assert 'a' != pm.Pattern('a')
    assert {pm.either('abc'): 1}[pm.either('abc')] == 1
    assert hash('a' * pm.repeat) == hash(pm.Repeat('a'))
    with pytest.raises(TypeError):
        hash(pm.Group([1]))
    with pytest.raises(TypeError):
        pm.Name('x', 'y')


@pytest.mark.parametrize(
    'pattern',
    [pm.anything, pm.Group('a', 'x'), pm.either('a', 'b'), pm.like('a')],
)
def test_pattern_copy_and_pickle(pattern):
    assert copy.deepcopy(pattern) == pattern
    assert pickle.loads(pickle.dumps(pattern)) == pattern


def test_matcher_copy_and_pickle():
    m = pm.Matcher()
    assert m.match('v', pm.bind.x)
    for clone in (copy.deepcopy(m), pickle.loads(pickle.dumps(m))):
        assert clone.bound.x == 'v'
        assert clone.match(2, pm.bind.x)
        assert clone.bound.x == 2
        assert m.bound.x == 'v'


def test_implicit_predicate_results_do_not_constrain_each_other():
    assert pm.match(['a', 'b'], [pm.like('a'), pm.like('b')])
    assert pm.bound.match.group() == 'b'
    assert not pm.match(['a', 'b'], [pm.like('a', 'same'), pm.like('b', 'same')])
    assert pm.match([42, 'b'], [pm.bind.match, pm.like('b')])
    assert pm.bound.match == 42
    assert pm.match('ab', pm.either([pm.like('a'), 'c'], 'ab'))
    assert pm.bound == {}


def test_hook_can_try_a_subpattern_and_recover():
    class Fallback:
        def __match__(self, matcher, value):
            try:
                matcher.visit(value, [pm.bind.x, 0])
            except pm.Mismatch:
                matcher.visit(value, [pm.anyone, pm.bind.x])

    assert pm.match([1, 2], Fallback())
    assert pm.bound == {'x': 2}


def test_standalone_visit_and_matcher_state_cleanup():
    matcher = pm.Matcher()
    assert matcher.visit(42, int) == 42
    with pytest.raises(pm.Mismatch):
        matcher.visit([1, 2], [pm.bind.a, 0])
    with pytest.raises(RuntimeError):
        _ = matcher.names
    assert len(matcher.bound) == 0


def test_compiled_patterns_respect_later_changes():
    parts = ['a']
    pattern = pm.Group(parts)
    assert pm.match('a', pattern)
    parts[0] = 'b'
    assert pm.match('a', pattern) is None
    assert pm.match('b', pattern)

    item = pm.equal(str)
    pattern = pm.Pattern(item)
    assert pm.match('a', pattern) is None
    item.value = 'a'
    assert pm.match('a', pattern)

    matcher = pm.Matcher()
    matcher.cases.clear()
    assert matcher.match('a', pm.Pattern('a')) is None


def test_limits_and_exceptions_leave_history_intact():
    matcher = pm.Matcher(max_steps=10)
    saved = matcher.match('before', pm.bind.value)
    with pytest.raises(pm.MatchLimitError):
        matcher.fullmatch('x' * 100, pm.anything)
    assert matcher.bound.pop() is saved
    assert matcher.match(1, int)


def test_like_pair_and_explicit_names():
    predicate, name = pm.like('a')
    assert (predicate, name) == ('a', 'match')
    assert pm.like(str, strict=True) != pm.like(str)
    assert pm.peek(42, pm.like(str, name=...)).bindings == {Ellipsis: '42'}
    assert pm.match([1, 2], [pm.like(str, 'match'), pm.like(str, 'match')]) is None
