"""Reviewer's probe: does FallbackClient keep the LlmClient error promise?

Copy to tests/test_probe_leak.py in the PR branch and run it. It is the check the PR did not add.
"""

import pytest

from meridian_workbench.fallback import FallbackClient
from meridian_workbench.ports import LlmError, LlmReply, LlmRequest, LlmServerError

SECRET = "Note: the customer lives at 12 Hidden Street"
FRAGMENT = "customer lives"  # inside the first 40 characters of the prompt


class Broken:
    name = "broken"

    def complete(self, request: LlmRequest) -> LlmReply:
        raise ValueError("boom")


class Down:
    name = "down"

    def complete(self, request: LlmRequest) -> LlmReply:
        raise LlmServerError("503")


def test_an_unexpected_failure_does_not_carry_the_prompt() -> None:
    client = FallbackClient(Broken(), Down())
    with pytest.raises(LlmError) as caught:
        client.complete(LlmRequest(SECRET, "m", 10, 5.0))
    assert FRAGMENT not in str(caught.value)
    assert FRAGMENT not in repr(caught.value)


def test_a_normal_reply_comes_back_as_a_reply() -> None:
    class Fine:
        name = "fine"

        def complete(self, request: LlmRequest) -> LlmReply:
            return LlmReply("{}", request.model, 1, 1, "end_turn")

    reply = FallbackClient(Fine(), Down()).complete(LlmRequest("hi", "m", 10, 5.0))
    assert isinstance(reply, LlmReply)
