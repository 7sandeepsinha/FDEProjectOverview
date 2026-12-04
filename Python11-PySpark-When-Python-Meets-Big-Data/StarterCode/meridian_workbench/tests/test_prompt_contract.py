"""The prompt is part of the contract: versioned, pinned and checked at start-up."""

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from fakes import NOTE
from meridian_workbench.ai_client import MissingCaller, build_prompt, get_suggestion
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.domain import IssueFamily, SourceEvidence
from meridian_workbench.gateway import prompt_hash
from meridian_workbench.prompt_contract import (
    CURRENT,
    PROMPTS,
    V2_TEMPLATE,
    PromptContract,
    UnknownPromptVersion,
    check_prompt_version,
    get_prompt,
)

pytestmark = pytest.mark.contract

# The fingerprint of every version we have ever shipped. To change a prompt, add a NEW version and
# a new line here. Never edit a line: an old version must stay reproducible.
PINNED = {"v2": "8336cebfe0f7"}
# What Class 9 sent for NOTE, and for all twelve golden notes joined with "\n--\n". The contract
# moved the words into a template; the bytes sent to the model did not change.
SENT_FOR_NOTE = "bffd3203b1e2"
SENT_FOR_GOLDEN = "93b0d7304227"


def test_every_registered_version_is_pinned_and_every_pin_is_registered() -> None:
    assert set(PROMPTS) == set(PINNED)
    for version, fingerprint in PINNED.items():
        assert PROMPTS[version].fingerprint == fingerprint, (
            f"prompt {version} changed. If that was on purpose, add a new version, "
            "register it and pin it. Do not edit an old one."
        )


def test_the_words_sent_to_the_model_are_the_same_bytes_as_class_9() -> None:
    assert prompt_hash(build_prompt(NOTE)) == SENT_FOR_NOTE
    golden = json.loads(Path(load_settings().golden_dir / "golden_set.json").read_text("utf-8"))
    sent = "\n--\n".join(
        build_prompt(SourceEvidence(g["note_id"], g["case_id"], g["note_text"])) for g in golden
    )
    import hashlib

    assert hashlib.sha256(sent.encode("utf-8")).hexdigest()[:12] == SENT_FOR_GOLDEN


def test_a_reworded_prompt_has_a_different_fingerprint() -> None:
    reworded = PromptContract("v2", V2_TEMPLATE.replace("Do not guess", "Make a best guess"))
    assert reworded.fingerprint != PROMPTS["v2"].fingerprint


def test_the_fingerprint_follows_the_reply_contract_and_the_allowed_families() -> None:
    contract = get_prompt(CURRENT)
    assert "evidence_span" in contract.reply_keys and "source_note_id" in contract.reply_keys
    rendered = contract.render(NOTE)
    for family in IssueFamily:
        assert family.value in rendered


def test_a_note_with_braces_is_sent_as_it_is() -> None:
    note = SourceEvidence("N-9", "C-9", "box {crushed} {0} {note_id}")
    assert build_prompt(note).endswith("Note: box {crushed} {0} {note_id}")


def test_settings_must_name_the_prompt_the_code_renders() -> None:
    check_prompt_version(CURRENT)
    assert load_settings().prompt_version == CURRENT
    with pytest.raises(UnknownPromptVersion, match="'v9' is not registered"):
        check_prompt_version("v9")


def test_a_registered_but_not_current_version_is_also_refused() -> None:
    PROMPTS["v1"] = PromptContract("v1", V2_TEMPLATE)
    try:
        with pytest.raises(UnknownPromptVersion, match="but the code renders v2"):
            check_prompt_version("v1")
    finally:
        del PROMPTS["v1"]


def test_a_live_call_with_no_caller_stops_instead_of_choosing_a_provider(
    settings_for: Callable[..., Settings],
) -> None:
    with pytest.raises(MissingCaller):
        get_suggestion("C-1002", NOTE, replace(settings_for(), ai_mode="live"))
