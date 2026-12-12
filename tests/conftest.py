import pytest

from patternmatching import bound


@pytest.fixture(autouse=True)
def isolate_bindings():
    with bound.scope():
        bound.reset()
        yield
