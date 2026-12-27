"""Does it ever skip a test that would fail? Breaks a project in many small ways and compares.

python evaluate.py [project folder] [--changes 40]
"""

import argparse
import ast
import os
import random
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from main import DEMO, project_python
from picker import learn, pick

SWAPS = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
SWAPS |= {ast.Lt: ast.GtE, ast.GtE: ast.Lt, ast.Gt: ast.LtE, ast.LtE: ast.Gt}
SWAPS |= {ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In}


def break_code(source: str) -> list[str]:
    """Every version of the code with one small bug."""
    versions = []
    for number, _ in enumerate(ast.walk(ast.parse(source))):
        tree = ast.parse(source)
        node = list(ast.walk(tree))[number]
        if isinstance(node, ast.BinOp) and type(node.op) in SWAPS:
            node.op = SWAPS[type(node.op)]()
        elif isinstance(node, ast.Compare) and type(node.ops[0]) in SWAPS:
            node.ops[0] = SWAPS[type(node.ops[0])]()
        elif isinstance(node, ast.Constant) and type(node.value) in (int, bool):
            node.value = not node.value if isinstance(node.value, bool) else node.value + 1
        elif isinstance(node, ast.Return) and node.value:
            node.value = ast.Constant(None)
        else:
            continue
        versions.append(ast.unparse(tree))
    return versions


def failed_tests(folder: Path, python: str) -> set[str]:
    command = [python, "-m", "pytest", "-q", "--tb=no", "-rfE", "-p", "no:cacheprovider"]
    env = os.environ | {"PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True, timeout=120)
    lines = [line for line in done.stdout.splitlines() if line.startswith(("FAILED ", "ERROR "))]
    return {line.split(" ", 1)[1].split(" - ")[0] for line in lines}


def main() -> int:
    command = argparse.ArgumentParser()
    command.add_argument("folder", type=Path, nargs="?", default=DEMO)
    command.add_argument("--changes", type=int, default=40)
    options = command.parse_args()
    project, python = options.folder.resolve(), project_python(options.folder.resolve())

    learned = learn(project, python)
    versions = [
        (name, code)
        for name in learned["code"]
        if name.endswith(".py") and "test" not in Path(name).parts[0] and name != "evaluate.py"
        for code in break_code((project / name).read_text(encoding="utf-8"))
    ]
    random.Random(1).shuffle(versions)
    ignore = shutil.ignore_patterns(".*", "__pycache__", "results", "generated")

    def check(version) -> tuple[int, int, set[str]]:
        name, code = version
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / project.name
            shutil.copytree(project, folder, ignore=ignore)
            (folder / name).write_text(code, encoding="utf-8")
            picked, _ = pick(folder, learned)
            failed = failed_tests(folder, python)
            if missed := {test for test in failed if "::" in test} - set(picked):
                print(f"MISSED in {name}: {sorted(missed)}")
            return len(picked), len(failed), missed

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, versions[: options.changes]))
    total = len(learned["tests"])
    breaking = sum(failed > 0 for _, failed, _ in results)
    missed = sum(bool(missed) for _, _, missed in results)
    share = sum(picked for picked, _, _ in results) / (len(results) * total)
    print(f"{len(results)} changes, {breaking} of them break at least one test")
    print(f"Changes with a failed test that was skipped: {missed}")
    print(f"Tests that run after a change: {share:.0%} on average")
    return int(missed > 0 or not breaking)


if __name__ == "__main__":
    sys.exit(main())
