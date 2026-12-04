"""Make a real merge conflict on one line of settings.toml.

Usage: python scratch/s6_conflict.py DIR

DIR must not exist yet. It is a throwaway repo. s6_resolve.py then finishes the merge.
"""

import subprocess
import sys
from pathlib import Path

repo = Path(sys.argv[1])
repo.mkdir(parents=True)


def git(*args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=Student", "-c", "user.email=s@example.com", *args],
        cwd=repo, capture_output=True, text=True, check=check,
    )  # fmt: skip
    return (done.stdout + done.stderr).strip()


def set_line(value: int, message: str) -> None:
    path = repo / "settings.toml"
    text = path.read_text().replace(
        path.read_text().split("max_concurrency = ")[1].split("\n")[0], str(value)
    )
    path.write_text(text)
    git("commit", "-q", "-am", message)


git("init", "-q", "-b", "main")
(repo / "settings.toml").write_text(
    "# calls in flight at once\nmax_concurrency = 8\n"
    "# calls started per second\nrequests_per_second = 0\n"
)
git("add", ".")
git("commit", "-q", "-m", "base settings")

git("switch", "-q", "-c", "ana/slow-vendor")
set_line(4, "lower concurrency to 4: the vendor limit is low")
git("switch", "-q", "main")
git("switch", "-q", "-c", "ben/big-batch")
set_line(16, "raise concurrency to 16: the nightly batch is large")
git("switch", "-q", "main")
git("merge", "-q", "ana/slow-vendor")
print("$ git merge ben/big-batch")
print(git("merge", "ben/big-batch", check=False))
print("\n$ git status --short")
print(git("status", "--short"))
print("\n$ cat settings.toml")
print((repo / "settings.toml").read_text(), end="")
