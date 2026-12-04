"""Read the Workbench like a stranger: long functions, who knows what, repeated names.

Usage: python scratch/s2_audit.py src/meridian_workbench
Only the standard library. It reads the code with ast; it never runs it.
"""

import ast
import sys
from collections import defaultdict
from pathlib import Path

root = Path(sys.argv[1])
modules = {p.stem: ast.parse(p.read_text(encoding="utf-8")) for p in sorted(root.glob("*.py"))}
SOURCE_FILES = {"cases.csv", "notes.json", "shipments.csv", "inventory.csv"}

# ---- 1. long functions ----
lengths = []
for name, tree in modules.items():
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            lengths.append((node.end_lineno - node.lineno + 1, f"{name}.{node.name}"))
lengths.sort(reverse=True)
print("1. LONGEST FUNCTIONS (lines)")
for size, where in lengths[:5]:
    print(f"   {size:>4}  {where}")

# ---- 2. who knows what ----
sdk, env, defaults, files = [], [], [], defaultdict(int)
for name, tree in modules.items():
    text = (root / f"{name}.py").read_text(encoding="utf-8")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            first = (node.module or "").split(".")[0] if isinstance(node, ast.ImportFrom) else ""
            names = (
                [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else []
            )
            if "anthropic" in (first, *names) and name not in sdk:
                sdk.append(name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in [*node.args.defaults, *node.args.kw_defaults]:
                if isinstance(d, ast.Name) and d.id == "call_model":
                    defaults.append(f"{name}.{node.name}")
        if isinstance(node, ast.Constant) and node.value in SOURCE_FILES:
            files[name] += 1
    if "os.environ" in text or "getenv" in text:
        env.append(name)
print("\n2. WHO KNOWS WHAT")
print(f"   imports the vendor SDK:            {', '.join(sdk) or 'none'}")
print(f"   defaults an argument to call_model: {len(defaults)}  ({', '.join(defaults) or '-'})")
print(f"   reads the environment:             {', '.join(env)}")

# ---- 3. repeated configuration ----
reads = defaultdict(int)
spelled = defaultdict(set)
for name, tree in modules.items():
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value in SOURCE_FILES:
            spelled[node.value].add(name)
        if isinstance(node, ast.Attribute) and node.attr in ("model", "prompt_version"):
            if isinstance(node.value, ast.Name) and node.value.id == "settings":
                reads[node.attr] += 1
            if isinstance(node.value, ast.Attribute) and node.value.attr == "settings":
                reads[node.attr] += 1
print("\n3. REPEATED CONFIGURATION")
for literal in sorted(SOURCE_FILES):
    where = sorted(spelled[literal])
    print(f"   {literal!r:<18} spelled in {len(where)} modules: {', '.join(where)}")
for attr in ("model", "prompt_version"):
    print(f"   settings.{attr:<15} read in {reads[attr]} places")

# ---- 4. Settings as a bag ----
fields = 0
for node in ast.walk(modules["config"]):
    if isinstance(node, ast.ClassDef) and node.name == "Settings":
        fields = sum(isinstance(item, ast.AnnAssign) for item in node.body)
takers = []
for name, tree in modules.items():
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [
            a.arg
            for a in node.args.args + node.args.kwonlyargs
            if isinstance(a.annotation, ast.Name) and a.annotation.id == "Settings"
        ]
        for param in params:
            used = {
                n.attr
                for n in ast.walk(node)
                if isinstance(n, ast.Attribute)
                and isinstance(n.value, ast.Name)
                and n.value.id == param
            }
            takers.append((len(used), f"{name}.{node.name}"))
takers.sort()
silent = sum(1 for used, _ in takers if used == 0)
few = [t for t in takers if 0 < t[0] <= 3]
print(f"\n4. SETTINGS AS A BAG: Settings has {fields} fields")
print(
    f"   {len(takers)} functions take it; {silent} only pass it on; {len(few)} read 1 to 3 fields"
)
for used, where in [t for t in takers if t[0] > 0][:4]:
    print(f"   {where:<34} takes all {fields}, reads {used}")
