"""Run the checks, rebuild the trusted outputs, and print a short fingerprint of each."""

import hashlib
import subprocess
import sys
from pathlib import Path

BEFORE = Path("scratch/before.txt")


def run(*args: str) -> str:
    done = subprocess.run([sys.executable, *args], capture_output=True, text=True)
    return done.stdout + done.stderr


tests = run("-m", "pytest", "-q").strip().splitlines()[-1]
run("-m", "meridian_workbench.evaluation")
run("-m", "meridian_workbench")
lines = [tests]
for path in [
    Path("outputs/evaluation_report.json"),
    *sorted(Path("outputs/batches").glob("B-*/attention_report.json")),
    *sorted(Path("outputs/batches").glob("B-*/quarantine.csv")),
]:
    lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()[:12]} {path.as_posix()}")
fingerprints = [line.split()[0] for line in lines[1:]]
print("\n".join(lines))
if BEFORE.exists():
    same = BEFORE.read_text().split() == fingerprints
    print("fingerprints:", "SAME as before" if same else "DIFFERENT from before")
else:
    BEFORE.write_text(" ".join(fingerprints))
    print("saved: this is the before picture")
