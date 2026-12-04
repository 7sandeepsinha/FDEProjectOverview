"""What each adapter does with each fault. One table, real runs.

Run from a Class 10 tree (section 7):  python scratch/s7_error_map.py
"""

from types import SimpleNamespace

import anthropic
import httpx2

from meridian_workbench.ports import LlmRequest
from meridian_workbench.providers import AnthropicAdapter, NorthwindAdapter
from meridian_workbench.vendor_sim import FAULTS, NorthwindSimulator

PROMPT = "Keys:\n  source_note_id: the note id, exactly: N-01\nNote: Held at depot awaiting address"
REQUEST = LlmRequest(PROMPT, "northwind-pro", 300, 20.0)
HTTP = httpx2.Request("POST", "https://example.invalid/v1/messages")


def anthropic_sdk(fault: str):
    def create(**kwargs):
        def status(cls, code):
            return cls("x", response=httpx2.Response(code, request=HTTP), body=None)

        if fault == "timeout":
            raise anthropic.APITimeoutError(request=HTTP)
        if fault == "429":
            raise status(anthropic.RateLimitError, 429)
        if fault == "503":
            raise status(anthropic.InternalServerError, 503)
        if fault == "400":
            raise status(anthropic.BadRequestError, 400)
        stop = {"cut": "max_tokens", "filtered": "refusal"}.get(fault, "end_turn")
        block = SimpleNamespace(type="text", text="{}")
        usage = SimpleNamespace(input_tokens=3, output_tokens=2)
        return SimpleNamespace(content=[block], model="m", usage=usage, stop_reason=stop)

    sdk = SimpleNamespace(messages=SimpleNamespace(create=create))
    return lambda request, api_key: sdk


def outcome(client) -> str:
    try:
        reply = client.complete(REQUEST)
        return "reply, finish_reason=" + reply.finish_reason
    except Exception as error:
        return type(error).__name__


print(f"{'fault':9} {'anthropic adapter':32} northwind adapter")
for fault in FAULTS:
    a = AnthropicAdapter("k", sdk_factory=anthropic_sdk(fault))
    n = NorthwindAdapter("k", transport=NorthwindSimulator("pro", fault=fault))
    print(f"{fault:9} {outcome(a):32} {outcome(n)}")
