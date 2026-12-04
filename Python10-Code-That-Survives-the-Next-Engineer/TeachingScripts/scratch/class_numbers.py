"""The before/after numbers for the closing table.

Usage: python scratch/class_numbers.py BEFORE_TREE AFTER_TREE

Counts source files, tests, defaults to call_model, and where the SDK is imported. Every figure
is counted from the files; nothing is typed in.
"""

import ast
import sys
from pathlib import Path


def py_files(tree: Path, folder: str) -> list[Path]:
    return sorted((tree / folder).rglob("*.py"))


def count_tests(tree: Path) -> int:
    total = 0
    for path in py_files(tree, "tests"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                total += 1
    return total


def sdk_files(tree: Path) -> list[str]:
    found = []
    for path in py_files(tree, "src"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(n.split(".")[0] == "anthropic" for n in names):
                found.append(path.name)
    return sorted(set(found))


def call_model_defaults(tree: Path) -> int:
    count = 0
    for path in py_files(tree, "src"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef):
                args = node.args
                defaults = list(args.defaults) + [d for d in args.kw_defaults if d is not None]
                if any(isinstance(d, ast.Name) and d.id == "call_model" for d in defaults):
                    count += 1
    return count


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


rows = []
for label, arg in (("before", sys.argv[1]), ("after", sys.argv[2])):
    tree = Path(arg)
    rows.append(
        (
            label,
            len(py_files(tree, "src")),
            len(py_files(tree, "tests")),
            count_tests(tree),
            call_model_defaults(tree),
            sdk_files(tree),
        )
    )
print(
    f"{'':7} {'src files':>9} {'test files':>10} {'test fns':>8} "
    f"{'call_model defaults':>19}  SDK imported in"
)
for label, src, tf, tn, cm, sdk in rows:
    print(f"{label:7} {src:>9} {tf:>10} {tn:>8} {cm:>19}  {', '.join(sdk)}")

after = Path(sys.argv[2])
north = ast.parse((after / "src/meridian_workbench/providers.py").read_text(encoding="utf-8"))
for node in ast.walk(north):
    if isinstance(node, ast.ClassDef) and node.name == "NorthwindAdapter":
        print(f"NorthwindAdapter: {node.end_lineno - node.lineno + 1} lines")
    if isinstance(node, ast.ClassDef) and node.name == "AnthropicAdapter":
        print(f"AnthropicAdapter: {node.end_lineno - node.lineno + 1} lines")
