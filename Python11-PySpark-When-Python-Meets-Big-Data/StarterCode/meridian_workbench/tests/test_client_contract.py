"""The LlmClient contract: one set of promises that every adapter must keep.

The same checks run on each adapter. A new provider is ready when it passes them, and not before.
No key, no network: the Anthropic adapter is given a fake SDK, and the Northwind adapter a
simulated transport.
"""

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from meridian_workbench.config import Settings
from meridian_workbench.llm_client import CallerClient, as_caller, request_from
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
from meridian_workbench.providers import (
    AnthropicAdapter,
    NorthwindAdapter,
    ProviderAdapter,
    UnknownProvider,
    build_client,
)
from meridian_workbench.vendor_sim import NorthwindSimulator, expand

pytestmark = pytest.mark.contract

KEY = "sk-secret-123456789"
SECRET_PROMPT = "Note: the customer lives at 12 Hidden Street"
REPLY_TEXT = '{"issue_family": null}'
REQUEST = LlmRequest(SECRET_PROMPT, "some-model", 300, 20.0)
Factory = Callable[[str | None, str | None], LlmClient]  # (fault, key) -> client

_REQ = httpx2.Request("POST", "https://example.invalid/v1/messages")


def _sdk_error(cls: type[anthropic.APIStatusError], status: int) -> anthropic.APIStatusError:
    # the message holds the key and the prompt on purpose: an adapter must not pass them on
    return cls(
        f"failed with {KEY} for {SECRET_PROMPT}",
        response=httpx2.Response(status, request=_REQ),
        body=None,
    )


def anthropic_client(fault: str | None, key: str | None = KEY) -> LlmClient:
    stop = {"cut": "max_tokens", "filtered": "refusal"}.get(fault or "", "end_turn")

    def create(**kwargs: Any) -> Any:
        if fault == "timeout":
            raise anthropic.APITimeoutError(request=_REQ)
        if fault == "429":
            raise _sdk_error(anthropic.RateLimitError, 429)
        if fault == "503":
            raise _sdk_error(anthropic.InternalServerError, 503)
        if fault == "400":
            raise _sdk_error(anthropic.BadRequestError, 400)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=REPLY_TEXT)],
            model=kwargs["model"],
            usage=SimpleNamespace(input_tokens=11, output_tokens=7),
            stop_reason=stop,
        )

    sdk = SimpleNamespace(messages=SimpleNamespace(create=create))
    return AnthropicAdapter(key, sdk_factory=lambda request, api_key: sdk)


def northwind_client(fault: str | None, key: str | None = KEY) -> LlmClient:
    return NorthwindAdapter(key, NorthwindSimulator("pro", fault=fault))


FACTORIES = [
    pytest.param(anthropic_client, id="anthropic"),
    pytest.param(northwind_client, id="northwind"),
]
FAILURES = [
    pytest.param("timeout", LlmTimeout, id="timeout"),
    pytest.param("429", LlmRateLimited, id="rate-limit"),
    pytest.param("503", LlmServerError, id="server-error"),
    pytest.param("400", LlmCallFailed, id="other-failure"),
]
NORTHWIND_PROMPT = (
    "Keys:\n  source_note_id: the note id, exactly: N-01\nNote: Held at depot awaiting address"
)
NORTHWIND_REQUEST = LlmRequest(NORTHWIND_PROMPT, "northwind-pro", 300, 20.0)


def _request_for(make: Factory) -> LlmRequest:
    return NORTHWIND_REQUEST if make is northwind_client else REQUEST


# ---- what every adapter promises ----


@pytest.mark.parametrize("make", FACTORIES)
def test_a_good_call_returns_a_reply_with_whole_number_counts(make: Factory) -> None:
    reply = make(None, KEY).complete(_request_for(make))
    assert isinstance(reply, LlmReply)
    assert reply.text and reply.model
    assert isinstance(reply.input_tokens, int) and isinstance(reply.output_tokens, int)
    assert reply.finish_reason == "end_turn"


@pytest.mark.parametrize("make", FACTORIES)
@pytest.mark.parametrize(("fault", "ours"), FAILURES)
def test_every_vendor_failure_becomes_one_of_our_errors(
    make: Factory, fault: str, ours: type[LlmError]
) -> None:
    with pytest.raises(ours) as caught:
        make(fault, KEY).complete(_request_for(make))
    assert type(caught.value) is ours  # exactly that class, not a vendor class or a parent


@pytest.mark.parametrize("make", FACTORIES)
@pytest.mark.parametrize("fault", ["timeout", "429", "503", "400"])
def test_an_error_never_carries_the_key_or_the_prompt(make: Factory, fault: str) -> None:
    client = make(fault, KEY)
    with pytest.raises(LlmError) as caught:
        client.complete(_request_for(make))
    shown = f"{caught.value!s} {caught.value!r}"
    assert KEY not in shown
    assert "Hidden Street" not in shown and "awaiting address" not in shown
    assert KEY not in repr(client)


@pytest.mark.parametrize("make", FACTORIES)
@pytest.mark.parametrize("key", [None, ""])
def test_a_missing_key_is_named_and_not_retried_as_a_vendor_error(
    make: Factory, key: str | None
) -> None:
    with pytest.raises(MissingApiKeyError, match="MERIDIAN_LLM_API_KEY is not set"):
        make(None, key).complete(_request_for(make))


@pytest.mark.parametrize("make", FACTORIES)
def test_a_reply_cut_short_says_so_in_our_words(make: Factory) -> None:
    assert make("cut", KEY).complete(_request_for(make)).finish_reason == "max_tokens"


@pytest.mark.parametrize("make", FACTORIES)
def test_a_refused_reply_says_so_in_our_words(make: Factory) -> None:
    assert make("filtered", KEY).complete(_request_for(make)).finish_reason == "refusal"


# ---- ABC and Protocol: two tools, two jobs ----


def test_the_base_class_cannot_be_used_on_its_own() -> None:
    with pytest.raises(TypeError, match="abstract"):
        ProviderAdapter(KEY)  # type: ignore[abstract]


def test_an_adapter_that_forgets_a_method_fails_when_it_is_made_not_when_it_is_used() -> None:
    class Half(ProviderAdapter):
        name = "half"

        def _send(self, request: LlmRequest, api_key: str) -> Any:
            return None

    with pytest.raises(TypeError, match="_translate"):
        Half(KEY)  # type: ignore[abstract]


def test_a_class_with_no_base_class_is_a_client_if_it_has_the_right_shape() -> None:
    class Canned:  # no base class, no import from providers.py
        name = "canned"

        def complete(self, request: LlmRequest) -> LlmReply:
            return LlmReply("hello", request.model, 1, 1, "end_turn")

    client: LlmClient = Canned()  # mypy checks the shape here
    assert isinstance(client, LlmClient)


def test_isinstance_on_a_protocol_checks_names_and_not_signatures() -> None:
    class WrongShape:
        name = "wrong"

        def complete(self) -> str:  # takes no request and returns no reply
            return "not a reply"

    assert isinstance(WrongShape(), LlmClient)  # True, and misleading: only mypy sees the problem


# ---- the bridge between the older Caller seam and the port ----


def test_a_client_runs_inside_the_older_caller_seam(settings_for: Callable[..., Settings]) -> None:
    settings = settings_for(model="the-model", max_tokens=123, timeout_seconds=9.0)
    seen: list[LlmRequest] = []

    class Spy:
        name = "spy"

        def complete(self, request: LlmRequest) -> LlmReply:
            seen.append(request)
            return LlmReply("ok", request.model, 1, 1, "end_turn")

    reply = as_caller(Spy())("a prompt", settings)
    assert reply.text == "ok"
    assert seen == [LlmRequest("a prompt", "the-model", 123, 9.0)]
    assert KEY not in repr(seen[0]) and "api_key" not in repr(seen[0])  # a request holds no key


def test_an_older_caller_can_be_seen_as_a_client(settings_for: Callable[..., Settings]) -> None:
    settings = settings_for()
    client = CallerClient(
        "old", lambda prompt, s: LlmReply(prompt, s.model, 1, 1, "end_turn"), settings
    )
    reply = client.complete(request_from("hello", settings))
    assert (reply.text, reply.model) == ("hello", settings.model)


def test_build_client_follows_the_provider_setting(settings_for: Callable[..., Settings]) -> None:
    assert build_client(settings_for(provider="anthropic")).name == "anthropic"
    assert build_client(settings_for(provider="northwind", model="northwind-lite")).name == (
        "northwind"
    )
    with pytest.raises(UnknownProvider, match="not one of: anthropic, northwind"):
        build_client(settings_for(provider="nowhere"))


# ---- the simulated vendor itself ----


def test_the_simulator_is_the_same_every_time() -> None:
    one = NorthwindSimulator("lite")(
        {"model": "m", "input": [{"role": "user", "text": NORTHWIND_PROMPT}]}
    )
    two = NorthwindSimulator("lite")(
        {"model": "m", "input": [{"role": "user", "text": NORTHWIND_PROMPT}]}
    )
    assert one == two


def test_lite_writes_abbreviations_out_and_so_misquotes() -> None:
    assert expand("cust n/a x2, rtn to dpt") == "customer not available x2, return to depot"
