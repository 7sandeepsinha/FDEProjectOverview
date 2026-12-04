"""A stand-in model for the Class 12 batch. EVERYTHING here is SIMULATED.

It reads a note, looks for a phrase it knows, and answers in the shape the contract wants. It also
misbehaves on purpose, at fixed rates, so that every status the client can produce really happens:

  not_json   1 note in 100   the reply is not JSON, and neither is the repair
  bad_quote  2 notes in 100  valid JSON, but the quoted evidence is not in the note
  timeout    1 note in 100   the call never answers (LlmTimeout, retried, then UNAVAILABLE)
  refusal    1 note in 100   the model declines

Which note misbehaves is decided by a checksum of the note id, so the same batch gives the same
misbehaviour on every run. No network, no key, no cost. Token counts are ESTIMATES (text length
divided by four, as in demo_model.py). The wait per call is SIMULATED_MODEL_SECONDS.

DRIFT=True makes the stand-in invent quotes for one note in four. It plays a model whose behaviour
changed after an upgrade, so the publish gate has something to catch.
"""

import json
import time
import zlib
from collections.abc import Callable

from meridian_workbench.config import Settings
from meridian_workbench.llm_client import LlmReply, LlmTimeout
from meridian_workbench.simulated import SIMULATED_MODEL_SECONDS

# phrase -> issue family. The phrase that matches is also the quote that the reply gives.
PHRASES: list[tuple[str, str]] = [
    ("address confirmation", "ADDRESS_CONFIRMATION"),
    ("address needs to be confirmed", "ADDRESS_CONFIRMATION"),
    ("delay at the sorting hub", "CARRIER_DELAY"),
    ("stuck at the regional hub", "CARRIER_DELAY"),
    ("the box was crushed", "DAMAGED_IN_TRANSIT"),
    ("arrived damaged", "DAMAGED_IN_TRANSIT"),
    ("was not home", "FAILED_DELIVERY_ATTEMPT"),
    ("nobody was home", "FAILED_DELIVERY_ATTEMPT"),
    ("out of stock", "STOCK_SHORTAGE"),
    ("not in stock", "STOCK_SHORTAGE"),
    ("delayed at the depot", "CARRIER_DELAY"),
    ("was damaged", "DAMAGED_IN_TRANSIT"),
    ("not at home", "FAILED_DELIVERY_ATTEMPT"),
]
REPAIR_MARK = "could not be read as JSON"


def fault_for(note_id: str, *, drift: bool = False, faults: bool = True) -> str | None:
    """not_json, bad_quote, timeout, refusal or None, from a checksum of the note id.

    faults=False switches the fixed-rate misbehaviour off (the held-out evaluation measures what
    the model says, not how the network behaves). drift still applies.
    """
    slot = zlib.crc32(note_id.encode("utf-8")) % 100
    if not faults:
        return "bad_quote" if drift and slot % 4 == 0 else None
    if slot < 1:
        return "not_json"
    if slot < 3:
        return "bad_quote"
    if slot < 4:
        return "timeout"
    if slot < 5:
        return "refusal"
    if drift and slot % 4 == 0:
        return "bad_quote"
    return None


def _answer(note_id: str, text: str, fault: str | None) -> dict[str, object]:
    lowered = text.lower()
    for phrase, family in PHRASES:
        at = lowered.find(phrase)
        if at >= 0:
            quote = text[at : at + len(phrase)]
            if fault == "bad_quote":
                quote = "the courier confirmed the parcel is lost"  # not in the note
            return {
                "issue_family": family,
                "summary": "Short summary.",
                "evidence_span": quote,
                "source_note_id": note_id,
                "review_required": False,
            }
    return {
        "issue_family": None,
        "summary": None,
        "evidence_span": None,
        "source_note_id": note_id,
        "review_required": True,
        "abstained": True,
        "abstain_reason": "the note does not say what the problem is",
    }


def make_caller(
    *, drift: bool = False, faults: bool = True, wait: float = SIMULATED_MODEL_SECONDS
) -> Callable[[str, Settings], LlmReply]:
    """A Caller (prompt, settings) -> LlmReply, the shape the Class 8 to 10 client expects."""

    def caller(prompt: str, settings: Settings) -> LlmReply:
        time.sleep(wait)
        if REPAIR_MARK in prompt:  # the repair question: a model that cannot answer in JSON again
            text = "Sorry, here is the answer: not really sure"
            return LlmReply(text, settings.model, len(prompt) // 4, len(text) // 4, "end_turn")
        note_id = prompt.split("exactly: ", 1)[1].split("\n", 1)[0]
        text = prompt.split("Note: ", 1)[1]
        fault = fault_for(note_id, drift=drift, faults=faults)
        if fault == "timeout":
            raise LlmTimeout("no reply within the timeout")
        if fault == "refusal":
            return LlmReply(
                "I cannot help with that.", settings.model, len(prompt) // 4, 6, "refusal"
            )
        if fault == "not_json":
            body = "The issue seems to be with delivery, I think."
        else:
            body = json.dumps(_answer(note_id, text, fault))
        return LlmReply(body, settings.model, len(prompt) // 4, len(body) // 4, "end_turn")

    return caller
