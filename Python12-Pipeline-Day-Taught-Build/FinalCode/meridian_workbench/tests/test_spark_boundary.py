"""Spark prepares data. It never calls a model, and no model code may be reachable from it."""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[1] / "src" / "meridian_workbench"
SPARK_FILES = sorted((SRC / "spark").glob("*.py"))
FORBIDDEN = {
    "providers", "llm_client", "vendor_sim", "gateway", "async_ai", "aio", "retry",
    "enrich", "publish", "batch_model", "pipeline_day", "ai_client", "simulated",
}  # fmt: skip
AFTER_SPARK = ["enrich.py", "publish.py", "operator_view.py", "run_files.py", "batch_model.py"]
PREFIX = "meridian_workbench."


def own_imports(path: Path) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found += [(a.name, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "meridian_workbench":
                found += [(PREFIX + a.name, node.lineno) for a in node.names]
            else:
                found.append((node.module, node.lineno))
    return found


@pytest.mark.parametrize("path", SPARK_FILES, ids=lambda p: p.name)
def test_a_spark_module_imports_no_model_code(path: Path) -> None:
    for name, line in own_imports(path):
        short = name.removeprefix(PREFIX).split(".")[0]
        assert short not in FORBIDDEN, f"{path.name} line {line} imports {name}"
        assert not name.startswith("anthropic"), f"{path.name} line {line} imports the SDK"


def test_no_module_the_spark_package_reaches_imports_the_sdk() -> None:
    """Follow every meridian_workbench import from the spark package, however deep."""
    seen: set[str] = set()
    todo = [p for p in SPARK_FILES]
    while todo:
        path = todo.pop()
        for name, line in own_imports(path):
            if name.split(".")[0] == "anthropic":
                raise AssertionError(f"{path.name} line {line} reaches the vendor SDK")
            if name.startswith(PREFIX):
                parts = name.removeprefix(PREFIX).split(".")
                target = SRC.joinpath(*parts).with_suffix(".py")
                if target.is_file() and target.stem not in seen:
                    seen.add(target.stem)
                    todo.append(target)
    assert "providers" not in seen
    assert "cost" in seen  # the check really follows imports: spark.estimate uses cost.py


@pytest.mark.parametrize("name", AFTER_SPARK)
def test_the_steps_after_spark_never_reach_pyspark(name: str) -> None:
    """The AI step, the gate and the operator view run with no Spark session, and need none."""
    seen: set[str] = set()
    todo = [SRC / name]
    while todo:
        path = todo.pop()
        for found, line in own_imports(path):
            assert found.split(".")[0] != "pyspark", f"{path.name} line {line} imports pyspark"
            if found.startswith(PREFIX):
                target = SRC.joinpath(*found.removeprefix(PREFIX).split(".")).with_suffix(".py")
                if target.is_file() and target.stem not in seen and target.parent == SRC:
                    seen.add(target.stem)
                    todo.append(target)
    assert seen or name == "run_files.py"  # the walk followed imports (run_files has none)
