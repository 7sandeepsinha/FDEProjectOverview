"""The model boundary: each way a reply can go wrong ends in one status and bounded calls.

Each scenario uses a fake model, so no key, no network and no waiting is needed.
"""

from collections.abc import Callable

import pytest

from fakes import (
    ABSTAIN,
    CUT_OFF,
    GOOD,
    NOTE,
    REFUSAL_TEXT,
    UNSUPPORTED_LABEL,
    reply,
    scripted,
)
from meridian_workbench.ai_client import MODEL_DECLINED, get_suggestion
from meridian_workbench.config import Settings
from meridian_workbench.domain import SuggestionStatus
from meridian_workbench.llm_client import LlmReply, LlmTimeout

pytestmark = pytest.mark.regression

SCENARIOS = [
    pytest.param([reply(GOOD)], SuggestionStatus.OK, 1, id="success"),
    pytest.param([reply(CUT_OFF)], SuggestionStatus.INVALID_REPLY, 2, id="malformed-output"),
    pytest.param(
        [reply(UNSUPPORTED_LABEL)], SuggestionStatus.INVALID_REPLY, 1, id="unsupported-label"
    ),
    pytest.param([LlmTimeout("no reply")], SuggestionStatus.UNAVAILABLE, 3, id="timeout"),
    pytest.param([reply(REFUSAL_TEXT, "refusal")], SuggestionStatus.INVALID_REPLY, 1, id="refusal"),
    pytest.param([reply(ABSTAIN)], SuggestionStatus.ABSTAINED, 1, id="abstention"),
]


@pytest.mark.parametrize(("steps", "status", "calls"), SCENARIOS)
def test_each_model_outcome_has_one_status_and_a_bounded_number_of_calls(
    settings_for: Callable[..., Settings],
    steps: list[LlmReply | Exception],
    status: SuggestionStatus,
    calls: int,
) -> None:
    caller, prompts = scripted(*steps)
    s = get_suggestion("C-1002", NOTE, settings_for(), caller, sleep=lambda seconds: None)
    assert s.status is status
    assert len(prompts) == calls


def test_a_refusal_is_not_repaired_and_is_never_saved(
    settings_for: Callable[..., Settings],
) -> None:
    settings = settings_for()
    caller, prompts = scripted(reply(REFUSAL_TEXT, "refusal"), reply(GOOD))
    s = get_suggestion("C-1002", NOTE, settings, caller, sleep=lambda seconds: None)
    assert s.status is SuggestionStatus.INVALID_REPLY
    assert s.reason == MODEL_DECLINED
    assert len(prompts) == 1  # asking again cannot turn a refusal into an answer
    assert not settings.cache_path.exists()  # only valid replies are kept for reuse
