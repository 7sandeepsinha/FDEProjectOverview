"""A stand-in for the live model, for measuring and teaching. No key, no network, no cost.

It answers from the recorded responses when it has one for the note id, and from a small
keyword table for the notes that make_export writes. Anything else is an abstain.
Token counts are ESTIMATES from text length (about four characters per token), not a real
tokenizer, so cost figures built on them show the arithmetic, not a real bill.
"""

import json
from pathlib import Path

from meridian_workbench.config import PROJECT_ROOT, Settings
from meridian_workbench.llm_client import LlmReply
from meridian_workbench.make_export import NOTES

RECORDED = PROJECT_ROOT / "fixtures" / "recorded_responses.json"
KEYWORDS = {
    NOTES[0]: ("ADDRESS_CONFIRMATION", "awaiting address confirmation"),
    NOTES[1]: ("CARRIER_DELAY", "a delay at the sorting hub"),
    NOTES[2]: ("DAMAGED_IN_TRANSIT", "the box was crushed"),
    NOTES[3]: ("FAILED_DELIVERY_ATTEMPT", "was not home"),
    NOTES[4]: ("STOCK_SHORTAGE", "Out of stock"),
}


def _recorded(path: Path = RECORDED) -> dict[str, dict[str, object]]:
    data: dict[str, dict[str, object]] = json.loads(path.read_text(encoding="utf-8"))
    return data


_RECORDS = _recorded()


def _abstain(note_id: str) -> dict[str, object]:
    return {
        "issue_family": None,
        "summary": None,
        "evidence_span": None,
        "source_note_id": note_id,
        "review_required": True,
        "abstained": True,
        "abstain_reason": "the note does not say what the problem is",
    }


def demo_body(prompt: str) -> dict[str, object]:
    """The answer, as a dict, that the stand-in gives for one prompt. Class 10 reuses it."""
    note_id = prompt.split("exactly: ", 1)[1].split("\n", 1)[0]
    text = prompt.split("Note: ", 1)[1]
    body = _RECORDS.get(note_id)
    if body is None and text in KEYWORDS:
        family, span = KEYWORDS[text]
        body = {
            "issue_family": family,
            "summary": "Short summary.",
            "evidence_span": span,
            "source_note_id": note_id,
            "review_required": False,
        }
    return body if body is not None else _abstain(note_id)


def demo_model(prompt: str, settings: Settings) -> LlmReply:
    reply = json.dumps(demo_body(prompt))
    return LlmReply(reply, settings.model, len(prompt) // 4, len(reply) // 4, "end_turn")
