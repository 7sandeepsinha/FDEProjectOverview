"""A CPU-heavy transform for measuring processes. It is a STAND-IN, not a real business rule.

note_signature chains SHA-256 many times over a note's text. The answer is the same every time
for the same text and rounds, it needs no network and no disk, and it keeps one CPU core busy
for as long as `rounds` says. That is exactly what we need to see what a process pool costs
and what it buys. Nothing in the pipeline calls it.
"""

import hashlib


def note_signature(text: str, rounds: int = 20_000) -> str:
    """A short fingerprint of a note, made by hashing `rounds` times. Pure CPU work."""
    digest = text.encode("utf-8")
    for _ in range(rounds):
        digest = hashlib.sha256(digest).digest()
    return digest.hex()[:12]

## hash(abc) -> 1+2+3 -> 6
## hash(abc) -> 6
## hash(xyz) -> 75