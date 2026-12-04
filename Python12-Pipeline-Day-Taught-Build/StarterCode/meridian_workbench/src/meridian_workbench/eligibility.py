"""Decide, with plain Python, whether a note is worth a model call. No model is involved.

The check is cheap and the same every time. A note too short to carry a problem gets a fixed
abstain answer without a call, so we pay for no tokens on it.
"""

from meridian_workbench.domain import SourceEvidence

SKIPPED_SHORT = "skipped before any model call: the note is too short to interpret"


def skip_reason(note: SourceEvidence, min_words: int) -> str | None:
    """Return a fixed reason code when the note should not be sent, otherwise None."""
    if min_words > 0 and len(note.text.split()) < min_words:
        return SKIPPED_SHORT
    return None
