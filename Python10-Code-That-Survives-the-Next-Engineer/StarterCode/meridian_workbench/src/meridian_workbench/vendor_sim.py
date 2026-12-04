"""A SIMULATED second model vendor, called Northwind. Nothing here is a real company or product.

Northwind exists so that the Workbench has a second provider to swap in without a network. It has
its own wire format (different field names, a list of output blocks, its own stop words) and its
own errors, so an adapter for it has real work to do. Two behaviours are scripted:

  lite  quotes the note with its abbreviations written out ("cust" becomes "customer"), so some
        quotes are no longer in the note. A cheap, fast model that tidies what it should copy.
  pro   checks its own quote against the note, and abstains when the quote is not there.

These behaviours are SCRIPTED stand-ins to show how a comparison reads a difference. They say
nothing about any real provider. Token counts are estimates from text length, as in demo_model.py.
The pipeline never imports this file. providers.py uses it to build a simulated client.
"""

import json
from collections.abc import Callable
from typing import Any

from meridian_workbench.demo_model import demo_body

Transport = Callable[[dict[str, Any]], dict[str, Any]]

ABBREVIATIONS = {
    "cust": "customer",
    "n/a": "not available",
    "rtn": "return",
    "dpt": "depot",
    "dmg": "damaged",
}
FAULTS = ("timeout", "429", "503", "400", "filtered", "cut")


class NorthwindError(Exception):
    """Base class for Northwind's own errors. The adapter must translate them."""


class NorthwindTimeout(NorthwindError):
    pass


class NorthwindHttpError(NorthwindError):
    def __init__(self, status: int) -> None:
        super().__init__(f"HTTP {status}")
        self.status = status


def expand(text: str) -> str:
    """Write abbreviations out in full, the way a model that 'tidies' a quote would."""
    return " ".join(ABBREVIATIONS.get(word, word) for word in text.split(" "))


def _note_text(prompt: str) -> str:
    return prompt.split("Note: ", 1)[1]


def _abstain_body(note_id: str) -> dict[str, Any]:
    return {
        "issue_family": None,
        "summary": None,
        "evidence_span": None,
        "source_note_id": note_id,
        "review_required": True,
        "abstained": True,
        "abstain_reason": "the quote could not be found in the note",
    }


def behave(behaviour: str, prompt: str) -> dict[str, Any]:
    """The scripted answer for one prompt. Same prompt, same answer, every time."""
    body: dict[str, Any] = dict(demo_body(prompt))
    span = body.get("evidence_span")
    if behaviour == "lite" and isinstance(span, str):
        body["evidence_span"] = expand(span)
    if behaviour == "pro" and isinstance(span, str) and span not in _note_text(prompt):
        return _abstain_body(str(body["source_note_id"]))
    return body


class NorthwindSimulator:
    """A transport: it takes Northwind's request dict and returns Northwind's response dict.

    `fault` makes every call fail in one chosen way, so a test can check how an adapter reacts.
    """

    def __init__(self, behaviour: str, *, fault: str | None = None) -> None:
        if behaviour not in ("lite", "pro"):
            raise ValueError("behaviour must be 'lite' or 'pro'")
        if fault is not None and fault not in FAULTS:
            raise ValueError(f"fault must be one of {FAULTS}")
        self.behaviour = behaviour
        self.fault = fault
        self.calls = 0

    def __call__(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if self.fault == "timeout":
            raise NorthwindTimeout("no answer before the deadline")
        if self.fault in ("429", "503", "400"):
            raise NorthwindHttpError(int(self.fault))
        prompt = payload["input"][0]["text"]
        text = json.dumps(behave(self.behaviour, prompt))
        stop = "stop"
        if self.fault == "cut":
            text, stop = text[: len(text) // 2], "length"
        if self.fault == "filtered":
            text, stop = "", "filtered"
        return {
            "model": payload["model"],
            "output": [{"kind": "text", "text": text}],
            "usage": {"prompt_tokens": len(prompt) // 4, "completion_tokens": len(text) // 4},
            "stop": stop,
        }


def simulator_for(model: str) -> Transport:
    """northwind-lite and northwind-pro name the two scripted behaviours."""
    behaviour = model.removeprefix("northwind-")
    return NorthwindSimulator(behaviour)
