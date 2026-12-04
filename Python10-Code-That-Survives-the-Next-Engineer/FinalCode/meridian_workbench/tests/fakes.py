"""Fake model clients for tests. No key, no network, no waiting."""

import json

from meridian_workbench.config import Settings
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.gateway import Caller
from meridian_workbench.llm_client import LlmReply

NOTE = SourceEvidence("N-01", "C-1002", "Held at depot awaiting address confirmation")

GOOD = json.dumps(
    {
        "issue_family": "ADDRESS_CONFIRMATION",
        "summary": "Held until the address is confirmed.",
        "evidence_span": "awaiting address confirmation",
        "source_note_id": "N-01",
        "review_required": False,
    }
)
ABSTAIN = json.dumps(
    {
        "issue_family": None,
        "summary": None,
        "evidence_span": None,
        "source_note_id": "N-01",
        "review_required": True,
        "abstained": True,
        "abstain_reason": "the note does not say what the problem is",
    }
)
UNSUPPORTED_LABEL = GOOD.replace("ADDRESS_CONFIRMATION", "WEATHER")
CUT_OFF = '{"issue_family": "ADDRESS_CONF'
REFUSAL_TEXT = "I can't help with that request."


def reply(text: str, finish_reason: str = "end_turn") -> LlmReply:
    """One model reply, with fixed token counts so tests can check the arithmetic."""
    return LlmReply(text, "test-model", 120, 40, finish_reason)


def scripted(*steps: LlmReply | Exception) -> tuple[Caller, list[str]]:
    """A fake model. Call n does step n; the last step repeats. Also returns the prompts it saw."""
    prompts: list[str] = []

    def caller(prompt: str, settings: Settings) -> LlmReply:
        prompts.append(prompt)
        step = steps[min(len(prompts), len(steps)) - 1]
        if isinstance(step, Exception):
            raise step
        return step

    return caller, prompts
