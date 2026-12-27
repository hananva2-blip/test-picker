"""A pytest plugin that records which functions every test runs, and which data files are read.

It must not import anything from this project, because it runs in the tested project's Python.
"""

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = os.getcwd()
OUT = Path(os.environ["TEST_PICKER_OUT"])
OUTSIDE = "outside programs"  # what a test does there can't be seen

runs = defaultdict(set)  # who ran: a test, a shared fixture, or "" for before the tests
passed, files = set(), set()
running = [""]  # who runs now. A shared fixture can start inside a test


def watch_function(code, offset):
    path = os.path.abspath(code.co_filename)
    if path.startswith(ROOT + os.sep):
        name = code.co_qualname.split(".<locals>")[0]
        runs[running[-1]].add(f"{os.path.relpath(path, ROOT)}::{name}")
    return sys.monitoring.DISABLE  # once is enough, until the next test


def watch_system(event, args):
    if event in ("subprocess.Popen", "socket.connect"):
        runs[running[-1]].add(OUTSIDE)
    elif event == "open" and isinstance(args[0], str | os.PathLike):
        path = os.path.abspath(os.fspath(args[0]))
        if isinstance(path, str) and path.startswith(ROOT + os.sep):
            files.add(os.path.relpath(path, ROOT))


def start(name):
    running.append(name)
    sys.monitoring.restart_events()


def stop():
    running.pop()
    sys.monitoring.restart_events()


def pytest_configure():
    monitoring = sys.monitoring
    monitoring.use_tool_id(monitoring.PROFILER_ID, "test-picker")
    event = monitoring.events.PY_START
    monitoring.register_callback(monitoring.PROFILER_ID, event, watch_function)
    monitoring.set_events(monitoring.PROFILER_ID, event)
    sys.addaudithook(watch_system)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    start(item.nodeid)
    try:
        return (yield)
    finally:
        stop()
        # A shared fixture runs once, but every test that uses it depends on it
        for fixtures in item._fixtureinfo.name2fixturedefs.values():
            for fixture in fixtures:
                runs[item.nodeid] |= runs[fixture]


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef):
    if fixturedef.scope == "function":
        return (yield)
    start(fixturedef)
    try:
        return (yield)
    finally:
        stop()


def pytest_runtest_logreport(report):
    if report.when == "call" and report.passed and not hasattr(report, "wasxfail"):
        passed.add(report.nodeid)
    if report.when == "teardown" and report.failed:
        passed.discard(report.nodeid)


def pytest_sessionfinish(session):
    tests = {item.nodeid: sorted(runs[item.nodeid]) for item in session.items}
    data = {"tests": tests, "always": sorted(runs[""]), "passed": sorted(passed)}
    OUT.write_text(json.dumps(data | {"files": sorted(files)}), encoding="utf-8")
