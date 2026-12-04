"""The direction of dependencies, written as a check.

The core may know the ports. It may not know an adapter, a vendor's SDK or a simulator. The check
reads the source of each module with ast and looks at every import, including those written
inside a function. Break the rule and the check names the file and the line.
"""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[1] / "src" / "meridian_workbench"

# The business core and the code it is built from. None of it may name an adapter.
CORE = [
    "domain", "errors", "rules", "contracts", "eligibility", "results", "context", "parsing",
    "reconcile", "judge", "prompt_contract", "ports", "ai_client", "async_ai", "aio", "gateway",
    "retry", "decorators", "cost", "report", "streams", "logs",
]  # fmt: skip
ADAPTERS = ["file_adapters", "memory_adapters", "providers", "vendor_sim", "llm_client"]
PREFIX = "meridian_workbench."


def imports_of(module: str) -> list[tuple[str, int]]:
    """Every module this file imports, with the line, whether at the top or inside a function."""
    tree = ast.parse((SRC / f"{module}.py").read_text(encoding="utf-8"))
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(alias.name, node.lineno) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "meridian_workbench":
                found += [(PREFIX + alias.name, node.lineno) for alias in node.names]
            else:
                found.append((node.module, node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.level > 0 and node.module is None:
            found += [(PREFIX + alias.name, node.lineno) for alias in node.names]
    return found


@pytest.mark.parametrize("module", CORE)
def test_the_core_does_not_import_an_adapter(module: str) -> None:
    for name, line in imports_of(module):
        short = name.removeprefix(PREFIX)
        assert short not in ADAPTERS, f"{module}.py line {line} imports the adapter {short}"
        assert not name.startswith("anthropic"), f"{module}.py line {line} imports the SDK"


def test_the_vendor_sdk_is_imported_in_one_file_only() -> None:
    holders = [
        path.stem
        for path in sorted(SRC.glob("*.py"))
        if any(name.split(".")[0] == "anthropic" for name, _ in imports_of(path.stem))
    ]
    assert holders == ["providers"]


def test_only_two_files_read_the_environment() -> None:
    readers = [
        path.stem
        for path in sorted(SRC.glob("*.py"))
        if "os.environ" in path.read_text(encoding="utf-8")
        or "getenv" in path.read_text(encoding="utf-8")
    ]
    # config.py is the right place. operator_view.py is a finding we left for later (ADR 0001).
    assert readers == ["config", "operator_view"]


def test_no_core_function_takes_an_adapter_as_its_default() -> None:
    for module in CORE:
        tree = ast.parse((SRC / f"{module}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                defaults = [*node.args.defaults, *node.args.kw_defaults]
                names = {d.id for d in defaults if isinstance(d, ast.Name)}
                assert "call_model" not in names, f"{module}.{node.name} defaults to call_model"


def test_the_rules_import_only_the_domain() -> None:
    allowed = {"datetime", "meridian_workbench.domain"}
    assert {name for name, _ in imports_of("rules")} <= allowed


def test_the_ports_import_only_plain_vocabulary() -> None:
    allowed = {"meridian_workbench.domain", "meridian_workbench.logs"}
    inside = {n for n, _ in imports_of("ports") if n.startswith(PREFIX)}
    assert inside <= allowed
