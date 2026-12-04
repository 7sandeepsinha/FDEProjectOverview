"""LSP: two fakes that both look like an LlmClient. Only one keeps the error promise.

Run from a tree that has ports.py (Class 10, section 4 onward):  python scratch/s4_lsp.py
"""

import random
from dataclasses import replace

from meridian_workbench.config import load_settings
from meridian_workbench.gateway import ModelGateway
from meridian_workbench.llm_client import as_caller
from meridian_workbench.ports import LlmReply, LlmRequest, LlmServerError

GOOD = '{"issue_family": null}'


class FaithfulFake:
    """Fails twice with the promised error, then answers."""

    name = "faithful"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: LlmRequest) -> LlmReply:
        self.calls += 1
        if self.calls <= 2:
            raise LlmServerError("simulated 503")
        return LlmReply(GOOD, request.model, 10, 5, "end_turn")


class LoudFake:
    """Same shape. Same two failures. But it raises ValueError, which the port never promised."""

    name = "loud"

    def __init__(self) -> None:
        self.calls = 0

    def complete(self, request: LlmRequest) -> LlmReply:
        self.calls += 1
        if self.calls <= 2:
            raise ValueError("503 from the vendor")
        return LlmReply(GOOD, request.model, 10, 5, "end_turn")


def attempts_for(fake) -> str:
    settings = replace(load_settings(), api_key="k", retry_max_attempts=3)
    gateway = ModelGateway(settings, as_caller(fake), sleep=lambda s: None, rng=random.Random(1))
    try:
        gateway.call("hello")
        result = "answered"
    except Exception as error:
        result = f"raised {type(error).__name__}"
    return f"{fake.name:9} attempts={gateway.traces[-1].attempts}  {result}"


print(attempts_for(FaithfulFake()))
print(attempts_for(LoudFake()))
