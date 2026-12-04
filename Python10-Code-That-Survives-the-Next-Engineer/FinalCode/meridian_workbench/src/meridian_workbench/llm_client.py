"""The bridge between the older model seam and the LlmClient port.

Classes 6 to 9 call a model through a plain function, a Caller: (prompt, settings) -> reply. Class
10 adds the LlmClient port, whose request carries only what a call needs. Both are in use, so
this file converts in each direction:

  as_caller(client)       an LlmClient becomes a Caller, so the pipeline can run on any provider
  CallerClient(caller)    a Caller becomes an LlmClient, so an older fake can join a comparison

It also keeps the old import names (LlmReply, LlmTimeout and the others), which now live in
ports.py. They are the same objects, re-exported, so every older import still works.
call_model is the default Caller: the Anthropic adapter. The SDK itself is imported only in
providers.py.
"""

from meridian_workbench.config import Settings
from meridian_workbench.gateway import Caller
from meridian_workbench.ports import (
    LlmCallFailed,
    LlmClient,
    LlmError,
    LlmRateLimited,
    LlmReply,
    LlmRequest,
    LlmServerError,
    LlmTimeout,
    MissingApiKeyError,
)

__all__ = [
    "Caller",
    "CallerClient",
    "LlmCallFailed",
    "LlmError",
    "LlmRateLimited",
    "LlmReply",
    "LlmServerError",
    "LlmTimeout",
    "MissingApiKeyError",
    "as_caller",
    "call_model",
    "request_from",
]


def request_from(prompt: str, settings: Settings) -> LlmRequest:
    """Take from Settings only what one call needs. The key stays with the adapter."""
    return LlmRequest(
        prompt=prompt,
        model=settings.model,
        max_tokens=settings.max_tokens,
        timeout_seconds=settings.timeout_seconds,
    )


def as_caller(client: LlmClient) -> Caller:
    """Let the pipeline, which still speaks Caller, run on any LlmClient."""

    def caller(prompt: str, settings: Settings) -> LlmReply:
        return client.complete(request_from(prompt, settings))

    return caller


class CallerClient:
    """An older Caller, seen as an LlmClient. Settings are fixed when it is made."""

    def __init__(self, name: str, caller: Caller, settings: Settings) -> None:
        self.name = name
        self._caller = caller
        self._settings = settings

    def complete(self, request: LlmRequest) -> LlmReply:
        # The Caller reads model and limits from Settings, so we hand it the request's values.
        from dataclasses import replace

        settings = replace(
            self._settings,
            model=request.model,
            max_tokens=request.max_tokens,
            timeout_seconds=request.timeout_seconds,
        )
        return self._caller(request.prompt, settings)


def call_model(prompt: str, settings: Settings) -> LlmReply:
    """The default Caller: one call to Anthropic, through the adapter."""
    from meridian_workbench.providers import AnthropicAdapter

    return AnthropicAdapter(settings.api_key).complete(request_from(prompt, settings))
