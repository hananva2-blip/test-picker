"""python main.py learn|pick|demo [project folder]"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from picker import LearnError, learn, pick

DEMO = Path(__file__).parent / "demo"


def project_python(folder: Path) -> str:
    own = folder / ".venv/bin/python"
    return str(own) if own.exists() else sys.executable


def show(folder: Path, learned: dict, out: Path | None) -> list[str] | None:
    """Returns what to run. None means that nothing has to run, and [] means everything."""
    picked, changes = pick(folder, learned)
    for change in changes:
        print(f"changed: {change.text}")
    for test, reason in picked.items():
        print(f"  {test}\n    {reason}")
    total = len(learned["tests"])
    print(f"Run {len(picked)} tests. All the tests: {total}")
    if out:
        tests = [{"name": test, "reason": reason} for test, reason in picked.items()]
        result = {"total": total, "tests": tests, "changes": [change.text for change in changes]}
        out.write_text(json.dumps(result), encoding="utf-8")
    if not picked:
        return None
    return [] if any(change.everything for change in changes) else list(picked)


def demo(out: Path | None) -> None:
    """Learns the demo shop, changes one function in a copy, and picks."""
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "shop"
        shutil.copytree(DEMO, folder, ignore=shutil.ignore_patterns("__pycache__"))
        learned = learn(folder)
        file = folder / "shop" / "discounts.py"
        file.write_text(file.read_text().replace("percent / 100", "percent / 10"))
        show(folder, learned, out)


def main() -> int:
    command = argparse.ArgumentParser(description="Run only the tests that a change can affect")
    command.add_argument("action", choices=["learn", "pick", "demo"])
    command.add_argument("folder", type=Path, nargs="?", default=Path("."))
    command.add_argument("--run", action="store_true", help="run the picked tests")
    command.add_argument("--map", type=Path, help="default: .test-picker.json in the project")
    command.add_argument("--json", type=Path, help="also save the picks for another program")
    options = command.parse_args()
    folder = options.folder.resolve()
    file = options.map or folder / ".test-picker.json"
    try:
        if options.action == "demo":
            demo(options.json)
            return 0
        if options.action == "learn":
            learned = learn(folder, project_python(folder))
            file.write_text(json.dumps(learned), encoding="utf-8")
            print(f"Learned {len(learned['tests'])} tests")
            return 0
    except (LearnError, OSError) as error:
        print(f"pytest did not run:\n{error}", file=sys.stderr)
        return 2
    if not file.exists():
        print("Nothing was learned yet. Run: python main.py learn", file=sys.stderr)
        return 2
    picked = show(folder, json.loads(file.read_text(encoding="utf-8")), options.json)
    if not options.run or picked is None:
        return 0
    return subprocess.run([project_python(folder), "-m", "pytest", *picked], cwd=folder).returncode


if __name__ == "__main__":
    sys.exit(main())
