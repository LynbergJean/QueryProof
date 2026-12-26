import traceback

import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    try:
        return (yield)
    except NotImplementedError as error:
        frame = list(traceback.walk_tb(error.__traceback__))[-1][0]
        pytest.skip(f"{frame.f_code.co_qualname} is not written yet.")


@pytest.fixture
def anyio_backend():
    return "asyncio"
