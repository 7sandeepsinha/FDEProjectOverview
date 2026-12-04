"""Finish the merge that s6_conflict.py left open.  Usage: python scratch/s6_resolve.py DIR"""

import subprocess
import sys
from pathlib import Path

repo = Path(sys.argv[1])


def git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=Student", "-c", "user.email=s@example.com", *args],
        cwd=repo, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return (done.stdout + done.stderr).strip()


# The decision is a human one: both people were right about different things.
# The vendor limit is the hard one, so 6 stays under it for now. Say why, in the file.
resolved = (
    "# calls in flight at once\n"
    "# 6: Ana's vendor limit wins for now; Ben's nightly batch can use rate_per_second instead\n"
    "max_concurrency = 6\n"
    "# calls started per second\nrate_per_second = 0\n"
)
(repo / "settings.toml").write_text(resolved)
git("add", "settings.toml")
git("commit", "-q", "-m", "merge ben/big-batch: concurrency 6, reasons in the file")
print("$ git log --graph --oneline")
print(git("log", "--graph", "--oneline"))
print("\n$ grep -c '<<<<<<<' settings.toml")
found = (repo / "settings.toml").read_text().count("<<<<<<<")
print(found)
