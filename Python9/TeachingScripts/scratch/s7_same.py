"""Compare the three report files of two runs, byte for byte: python scratch/s7_same.py A B"""

import hashlib
import sys
from pathlib import Path

FILES = ["attention_report.json", "quarantine.csv", "cost_report.json"]


def fingerprint(folder: Path, name: str) -> str:
    (path,) = folder.glob(f"batches/*/{name}")  # one batch folder per output folder
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


one, two = Path(sys.argv[1]), Path(sys.argv[2])
for name in FILES:
    a, b = fingerprint(one, name), fingerprint(two, name)
    print(f"{name:<24}{a:<18}{b:<18}{'IDENTICAL' if a == b else 'DIFFERENT'}")
