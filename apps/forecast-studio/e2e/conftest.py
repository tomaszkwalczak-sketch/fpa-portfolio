import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_db  # noqa: E402  (also puts the database tools on the path)
import stack  # noqa: E402
from fake_claude import FakeClaude  # noqa: E402


@pytest.fixture(scope="session")
def database() -> str:
    return build_db.build()


@pytest.fixture(scope="session")
def claude():
    server = FakeClaude()
    yield server
    server.stop()


@pytest.fixture(scope="session")
def site(database, claude):
    """The whole app, running: the website build and the API, on the throw-away database."""
    stack.build_web()
    with stack.running(database, claude.url) as address:
        yield address


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Lets the page fixture know the test failed, so it keeps the screenshot and the trace."""
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        item.report = report
