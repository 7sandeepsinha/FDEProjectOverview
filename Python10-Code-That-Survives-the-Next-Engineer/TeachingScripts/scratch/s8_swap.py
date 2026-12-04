"""Swap the provider. Same cases, same rules, same checks.

Runs `python -m meridian_workbench` three times, changing only environment variables, then once
more with a provider that is down. Run from a Class 10 tree:  python scratch/s8_swap.py
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from meridian_workbench.config import load_settings
from meridian_workbench.llm_client import as_caller
from meridian_workbench.pipeline import run_batch
from meridian_workbench.providers import NorthwindAdapter
from meridian_workbench.vendor_sim import NorthwindSimulator

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "src" / "meridian_workbench" / "rules.py"
KEEP = (
    "C-",
    "suggestion (",
    "cases need attention",
    "run report",
    "cost report",
    "batch B-",
)

print("rules.py sha256:", hashlib.sha256(RULES.read_bytes()).hexdigest()[:12], "(before)")

LITE = {"MERIDIAN_LLM_PROVIDER": "northwind", "MERIDIAN_LLM_MODEL": "northwind-lite"}
PRO = {"MERIDIAN_LLM_PROVIDER": "northwind", "MERIDIAN_LLM_MODEL": "northwind-pro"}
CONFIGS = [
    ("recorded (no model call)", {}),
    ("live, northwind-lite", LITE),
    ("live, northwind-pro", PRO),
]

for label, extra in CONFIGS:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    if extra:
        env.update(extra, MERIDIAN_AI_MODE="live", MERIDIAN_LLM_API_KEY="demo-key-not-real")
    out = subprocess.run(
        [sys.executable, "-m", "meridian_workbench"],
        cwd=ROOT, env=env, capture_output=True, text=True,
    )  # fmt: skip
    print(f"\n=== {label}")
    for line in (out.stdout + out.stderr).splitlines():
        if line.lstrip().startswith(KEEP) or re.match(r"^C-\d+", line):
            print(" ", line.strip())

# A provider that is down: every call fails with a 503 from the vendor.
settings = replace(
    load_settings(),
    ai_mode="live",
    api_key="demo-key-not-real",
    model="northwind-pro",
    output_dir=Path(tempfile.mkdtemp()) / "outputs",
    retry_max_attempts=2,
    retry_base_seconds=0.0,
    retry_cap_seconds=0.0,
)
down = as_caller(NorthwindAdapter(settings.api_key, NorthwindSimulator("pro", fault="503")))
summary = run_batch(settings.data_dir, settings, down)
print("\n=== live, northwind-pro, vendor answering 503 to everything")
for item in summary["flagged"]:
    s = item["suggestion"]
    print(
        " ",
        item["case_id"],
        "flagged:",
        item["reason"],
        "| suggestion:",
        s["status"] if s else None,
    )
shutil.rmtree(settings.output_dir.parent, ignore_errors=True)
print("\nrules.py sha256:", hashlib.sha256(RULES.read_bytes()).hexdigest()[:12], "(after)")
