"""Splits the code of a project to functions, to see later which of them changed.

It compares the code and not the text, so a new comment or a moved line changes nothing.
"""

import ast
import builtins
import hashlib
import subprocess
from pathlib import Path

MODULE = ""  # everything in a file that is not inside a function
DOCS = {".md", ".rst"}


def take(folder: Path) -> dict:
    """{file: {function: its hash}}, and for a file that is not Python {"": its hash}"""
    snapshot = {}
    for name in list_files(folder):
        content = (folder / name).read_bytes()
        if name.endswith(".py"):
            snapshot[name] = read_functions(content)
        elif Path(name).suffix not in DOCS:
            snapshot[name] = {MODULE: make_hash(content)}
    return snapshot


def list_files(folder: Path) -> list[str]:
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True)
        names = done.stdout.split("\0") if done.returncode == 0 else []
    except OSError:
        names = []
    if not any(names):
        virtual = [file.parent for file in folder.rglob("pyvenv.cfg")]
        names = [
            str(file.relative_to(folder))
            for file in folder.rglob("*")
            if not any(parent in virtual for parent in file.parents)
        ]
    hidden = lambda name: any(part[0] == "." or part == "__pycache__" for part in Path(name).parts)  # noqa: E731
    return sorted(n for n in names if n and not hidden(n) and (folder / n).is_file())


def make_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()[:16]


def read_functions(content: bytes) -> dict:
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return {MODULE: make_hash(content), "imports": {}}
    functions, imports = {}, {}

    def visit(body: list, prefix: str) -> list:
        """Takes the functions out, and returns what is left."""
        rest = []
        for node in body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                name = prefix + node.name  # a property can have two functions with one name
                functions[name] = functions.get(name, "") + make_hash(ast.dump(node).encode())
            elif isinstance(node, ast.ClassDef):
                node.body = visit(node.body, f"{prefix}{node.name}.")
                rest.append(node)
            elif isinstance(node, ast.Import | ast.ImportFrom) and not prefix:
                for alias in node.names:
                    source = f"{'.' * getattr(node, 'level', 0)}{getattr(node, 'module', '')}"
                    imports[alias.asname or alias.name] = f"{source} {alias.name}"
            else:
                rest.append(node)
        return rest

    rest = visit(tree.body, "")
    left = make_hash("".join(ast.dump(node) for node in rest).encode())
    return functions | {MODULE: left, "imports": imports}


def imports_are_safe(old: dict, new: dict) -> bool:
    """An import of a new name can't change the code that was there before."""
    added = set(new) - set(old)
    kept = all(new.get(name) == source for name, source in old.items())
    return kept and not added & set(dir(builtins)) and "*" not in added
