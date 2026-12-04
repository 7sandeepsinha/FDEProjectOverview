"""Provider adapters: the only code that knows a vendor's SDK, wire format or error types.

Every adapter keeps the LlmClient promise (ports.py): return an LlmReply, or raise one of our own
Llm errors, and never put the key or the prompt in a message. The shared steps are written once
in ProviderAdapter, a base class we own. What differs per vendor is three small methods.

ABC or Protocol? ProviderAdapter is an ABC because we own this family and want shared code and
a loud failure at construction if a method is missing. LlmClient is a Protocol because the core
should not care how a client was made: a fake in a test needs no base class at all.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

from meridian_workbench.config import Settings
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
from meridian_workbench.vendor_sim import (
    NorthwindHttpError,
    NorthwindTimeout,
    Transport,
    simulator_for,
)


class ProviderAdapter(ABC):
    """Template method: check the key, send, translate failures, convert the reply."""

    name: str
    key_setting = "MERIDIAN_LLM_API_KEY"

    def __init__(self, api_key: str | None) -> None:
        self._api_key = api_key  # private, so repr(adapter) and error messages cannot show it

    def complete(self, request: LlmRequest) -> LlmReply:
        if not self._api_key:
            raise MissingApiKeyError(f"{self.key_setting} is not set")
        try:
            raw = self._send(request, self._api_key)
        except LlmError:
            raise  # already one of ours
        except Exception as error:
            # Name the kind of failure only. Never put the key or the request in the message.
            raise self._translate(error) from error
        return self._to_reply(raw)

    @abstractmethod
    def _send(self, request: LlmRequest, api_key: str) -> Any:
        """Make the vendor call and return the vendor's own response object."""

    @abstractmethod
    def _translate(self, error: Exception) -> LlmError:
        """Turn a vendor error into one of ours. Called only for errors that are not ours."""

    @abstractmethod
    def _to_reply(self, raw: Any) -> LlmReply:
        """Turn the vendor's response into an LlmReply."""


# ---- Anthropic: the real SDK ----

SdkFactory = Callable[[LlmRequest, str], Any]


def _anthropic_sdk(request: LlmRequest, api_key: str) -> Any:
    import anthropic

    return anthropic.Anthropic(
        api_key=api_key,
        timeout=request.timeout_seconds,
        max_retries=0,  # our own retry in retry.py decides; the SDK must not add its own
    )


class AnthropicAdapter(ProviderAdapter):
    name = "anthropic"

    def __init__(self, api_key: str | None, sdk_factory: SdkFactory = _anthropic_sdk) -> None:
        super().__init__(api_key)
        self._sdk_factory = sdk_factory

    def _send(self, request: LlmRequest, api_key: str) -> Any:
        sdk = self._sdk_factory(request, api_key)
        return sdk.messages.create(
            model=request.model,
            max_tokens=request.max_tokens,
            messages=[{"role": "user", "content": request.prompt}],
        )

    def _translate(self, error: Exception) -> LlmError:
        import anthropic

        if isinstance(error, anthropic.APITimeoutError):  # first: a timeout is also an APIError
            return LlmTimeout("no reply within the timeout")
        if isinstance(error, anthropic.RateLimitError):
            return LlmRateLimited("rate limit reached (429)")
        if isinstance(error, anthropic.InternalServerError):
            return LlmServerError(f"server error ({error.status_code})")
        return LlmCallFailed(type(error).__name__)

    def _to_reply(self, raw: Any) -> LlmReply:
        text = "".join(block.text for block in raw.content if block.type == "text")
        return LlmReply(
            text=text,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
            finish_reason=str(raw.stop_reason),
        )


# ---- Northwind: a SIMULATED second vendor with a different wire format ----

NORTHWIND_STOP = {"stop": "end_turn", "length": "max_tokens", "filtered": "refusal"}


class NorthwindAdapter(ProviderAdapter):
    """Speaks the Northwind wire format (vendor_sim.py). The transport is injected: a real
    adapter would pass an HTTP function here, and the tests and the demos pass a simulator."""

    name = "northwind"

    def __init__(self, api_key: str | None, transport: Transport) -> None:
        super().__init__(api_key)
        self._transport = transport

    def _send(self, request: LlmRequest, api_key: str) -> Any:
        return self._transport(
            {
                "model": request.model,
                "max_output": request.max_tokens,
                "deadline_s": request.timeout_seconds,
                "input": [{"role": "user", "text": request.prompt}],
            }
        )

    def _translate(self, error: Exception) -> LlmError:
        if isinstance(error, NorthwindTimeout):
            return LlmTimeout("no reply within the timeout")
        if isinstance(error, NorthwindHttpError):
            if error.status == 429:
                return LlmRateLimited("rate limit reached (429)")
            if error.status >= 500:
                return LlmServerError(f"server error ({error.status})")
        return LlmCallFailed(type(error).__name__)

    def _to_reply(self, raw: Any) -> LlmReply:
        text = "".join(block["text"] for block in raw["output"] if block["kind"] == "text")
        return LlmReply(
            text=text,
            model=raw["model"],
            input_tokens=int(raw["usage"]["prompt_tokens"]),
            output_tokens=int(raw["usage"]["completion_tokens"]),
            finish_reason=NORTHWIND_STOP.get(raw["stop"], str(raw["stop"])),
        )


# ---- choosing a provider: the one place that knows all the names ----


class UnknownProvider(ValueError):
    pass


def build_client(settings: Settings) -> LlmClient:
    """The composition point: settings.provider names an adapter. Nothing else picks one."""
    if settings.provider == "anthropic":
        return AnthropicAdapter(settings.api_key)
    if settings.provider == "northwind":
        return NorthwindAdapter(settings.api_key, simulator_for(settings.model))
    raise UnknownProvider(
        f"provider {settings.provider!r} is not one of: anthropic, northwind (see providers.py)"
    )
