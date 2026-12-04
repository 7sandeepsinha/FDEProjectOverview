"""The same three changes, shipped two ways. Builds two throwaway git repos and prints each history.

Run anywhere with git:  python scratch/s6_flows.py
"""

import subprocess
import tempfile
from pathlib import Path


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=Student", "-c", "user.email=s@example.com", *args],
        cwd=repo, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return done.stdout.strip()


def commit(repo: Path, name: str, message: str) -> None:
    (repo / name).write_text(message + "\n")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)


def fresh(label: str) -> Path:
    repo = Path(tempfile.mkdtemp(prefix=label)) / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    commit(repo, "README", "start")
    return repo


# Trunk-based: short branches, merged to main the same day, unfinished work hidden by a flag.
trunk = fresh("trunk-")
for n, title in enumerate(["add source port", "add file adapter", "add memory fake"], 1):
    git(trunk, "switch", "-q", "-c", f"change-{n}")
    commit(trunk, f"f{n}", title)
    git(trunk, "switch", "-q", "main")
    git(trunk, "merge", "-q", "--no-ff", f"change-{n}", "-m", f"merge: {title}")
    git(trunk, "branch", "-q", "-d", f"change-{n}")  # short-lived: gone once merged
print("TRUNK-BASED: three short branches, each merged to main the same day")
print(git(trunk, "log", "--graph", "--oneline"))

# GitFlow: long-lived develop, feature branches, a release branch, then main.
flow = fresh("gitflow-")
git(flow, "switch", "-q", "-c", "develop")
for n, title in enumerate(["add source port", "add file adapter", "add memory fake"], 1):
    git(flow, "switch", "-q", "-c", f"feature/{n}")
    commit(flow, f"f{n}", title)
    git(flow, "switch", "-q", "develop")
    git(flow, "merge", "-q", "--no-ff", f"feature/{n}", "-m", f"merge: {title}")
    git(flow, "branch", "-q", "-d", f"feature/{n}")
git(flow, "switch", "-q", "-c", "release/0.9")
commit(flow, "VERSION", "bump version to 0.9")
git(flow, "switch", "-q", "main")
git(flow, "merge", "-q", "--no-ff", "release/0.9", "-m", "release 0.9")
git(flow, "switch", "-q", "develop")
git(
    flow,
    "merge",
    "-q",
    "--no-ff",
    "release/0.9",
    "-m",
    "merge release 0.9 back to develop",
)
print()
git(flow, "branch", "-q", "-d", "release/0.9")  # the release branch is finished
print("GITFLOW: the same three changes, through develop and a release branch")
print(git(flow, "log", "--graph", "--oneline"))
print()
print(
    "long-lived branches, trunk-based:",
    git(trunk, "branch", "--format=%(refname:short)").split(),
)
print(
    "long-lived branches, gitflow:",
    git(flow, "branch", "--format=%(refname:short)").split(),
)
for label, repo in (("trunk-based", trunk), ("gitflow", flow)):
    total = int(git(repo, "rev-list", "--count", "--all"))
    print(f"commits besides the first, {label}:", total - 1)
