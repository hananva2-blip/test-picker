"""Learns what every test runs, and later picks the tests that a change can affect."""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from snapshot import MODULE, imports_are_safe, take

HERE = Path(__file__).parent
OUTSIDE = "outside programs"
SETTINGS = {".toml", ".ini", ".cfg", ".lock"}


class LearnError(Exception):
    """pytest did not run, so nothing was learned."""


@dataclass
class Change:
    """What changed, and which tests it can affect."""

    text: str
    functions: set = field(default_factory=set)  # tests that ran one of these
    tests_of: str = ""  # all the tests in this file
    everything: bool = False


def learn(folder: Path, python: str = sys.executable) -> dict:
    """Runs all the tests once, and remembers the code as it is now."""
    before = take(folder)
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp) / "runs.json"
        path = os.pathsep.join(filter(None, [str(HERE), os.getenv("PYTHONPATH")]))
        env = os.environ | {"TEST_PICKER_OUT": str(out), "PYTHONPATH": path}
        command = [python, "-m", "pytest", "-q", "-p", "plugin", "--rootdir", "."]
        command += ["-p", "no:xdist", "-p", "no:cacheprovider"]
        done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True)
        if done.returncode not in (0, 1) or not out.exists():
            text = (done.stdout + done.stderr)[-1500:].strip()
            if "has no attribute 'monitoring'" in text:
                text = "The project needs Python 3.12 or newer"
            raise LearnError(text)
        return json.loads(out.read_text(encoding="utf-8")) | {"code": before}


def pick(folder: Path, learned: dict) -> tuple[dict[str, str], list[Change]]:
    """Returns {test: why it has to run}, and the changes. A test can also be a whole file."""
    code = take(folder)
    changes = find_changes(learned, code)
    if not changes:
        return {}, []
    # These are picked by name, because their [cases] can be new too
    picked = {change.tests_of: change.text for change in changes if change.tests_of}
    for change in changes:
        for name in filter(is_test, change.functions):
            file, _, function = name.partition("::")
            if function in code.get(file, {}) and file not in picked:
                picked[f"{file}::{function.replace('.', '::')}"] = change.text

    for test, ran in learned["tests"].items():
        file, _, function = test.split("[")[0].partition("::")
        function = function.replace("::", ".")
        deleted = function in learned["code"].get(file, {}) and function not in code.get(file, {})
        if deleted or {file, test.split("[")[0]} & set(picked):
            continue
        if reason := why(test, set(ran), changes, learned):
            picked[test] = reason
    return picked, changes


def why(test: str, ran: set, changes: list[Change], learned: dict) -> str:
    for change in changes:
        if change.everything or change.functions & ran:
            return change.text
    if OUTSIDE in ran:
        return "It uses another program or a server, so its code can't be seen"
    return "" if test in learned["passed"] else "It did not pass last time"


def is_test(name: str) -> bool:
    file, _, function = name.partition("::")
    in_test_file = Path(file).name.startswith("test_") or file.endswith("_test.py")
    return in_test_file and function.split(".")[-1].startswith("test")


def find_changes(learned: dict, new: dict) -> list[Change]:
    old = learned["code"]
    changes = []
    for file in sorted(old.keys() | new.keys()):
        if old.get(file) == new.get(file):
            continue
        if file.endswith(".py"):
            changes += code_changes(file, old.get(file), new.get(file), set(learned["always"]))
        elif Path(file).suffix in SETTINGS or Path(file).name.startswith("requirements"):
            changes.append(Change(f"{file} changed, and it holds settings", everything=True))
        elif file in learned["files"]:
            changes.append(Change(f"{file} changed, and the tests read it", everything=True))
    return changes


def code_changes(file: str, old: dict | None, new: dict | None, always: set) -> list[Change]:
    test_file = Path(file).name.startswith("test_") or file.endswith("_test.py")
    if new is None:
        return [Change(f"{file} was deleted", everything=not test_file)]
    if old is None:
        if Path(file).name == "conftest.py":
            return [Change(f"{file} is new", everything=True)]
        if not test_file:
            return []  # nothing used it before, so what uses it now has changed too
        old = {MODULE: new[MODULE], "imports": new["imports"]}

    changes = []
    if old[MODULE] != new[MODULE] or not imports_are_safe(old["imports"], new["imports"]):
        text = f"{file} changed outside its functions"
        changes.append(Change(text, tests_of=file) if test_file else Change(text, everything=True))
    for name in sorted((old.keys() | new.keys()) - {MODULE, "imports"}):
        if old.get(name) == new.get(name):
            continue
        full = f"{file}::{name}"
        verb = "is new" if name not in old else "was deleted" if name not in new else "changed"
        change = Change(f"{name}() in {file} {verb}", {full})
        added_or_deleted = verb != "changed" and not is_test(full)
        # A new method can replace the one of a parent class, and a fixture can replace another
        change.everything = full in always or (added_or_deleted and hides_another(file, name))
        changes.append(change)
    return changes


def hides_another(file: str, name: str) -> bool:
    return "." in name or Path(file).name == "conftest.py"
