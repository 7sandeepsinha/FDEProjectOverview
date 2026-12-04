import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

FILES = [
    "outputs/evaluation_report.json",
    "outputs/batches/B-866dbbe0ca3e/attention_report.json",
    "outputs/batches/B-866dbbe0ca3e/quarantine.csv",
]
SAVED = Path("scratch/before.txt")

def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)

shutil.rmtree("outputs", ignore_errors=True)  # a fresh start, so no old batch is reused
tests = run("-m", "pytest", "-q", *sys.argv[1:])
print(tests.stdout.strip().splitlines()[-1])
run("-m", "meridian_workbench.evaluation")
run("-m", "meridian_workbench")
now = [f"{hashlib.sha256(Path(f).read_bytes()).hexdigest()[:12]} {f}" for f in FILES]
print("\n".join(now))
if not SAVED.exists():
    SAVED.write_text("\n".join(now), encoding="utf-8")
    print("saved: this is the before picture")
else:
    same = SAVED.read_text(encoding="utf-8").split("\n") == now
    print("fingerprints:", "SAME as before" if same else "DIFFERENT from before")

