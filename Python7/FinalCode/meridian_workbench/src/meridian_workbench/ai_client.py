"""The one place where the Workbench turns a note into a model suggestion.

The rules never import this file. The model only suggests, it never decides.
Every outcome ends in one SuggestionStatus. A missing answer is never replaced by an invented one.
"""

import json
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from meridian_workbench.batch import write_json_atomic
from meridian_workbench.config import Settings
from meridian_workbench.contracts import NOT_JSON, SuggestionContract, describe_errors
from meridian_workbench.domain import (
    CallMetadata,
    CaseSuggestion,
    IssueFamily,
    SourceEvidence,
    SuggestionStatus,
)
from meridian_workbench.errors import RuleFailure
from meridian_workbench.fileio import read_json
from meridian_workbench.gateway import Caller, ModelGateway
from meridian_workbench.llm_client import (
    LlmError,
    LlmRateLimited,
    LlmReply,
    LlmTimeout,
    call_model,
)
from meridian_workbench.logs import RunLogger

MODEL_DECLINED = "the model declined to answer"  # a fixed reason code: it never holds note text


def build_prompt(note: SourceEvidence) -> str:
    families = ", ".join(family.value for family in IssueFamily)
    return (
        "You help a support team triage delivery problems. "
        "Read the note and return ONE JSON object and nothing else.\n"
        "Keys:\n"
        f"  issue_family: one of {families}, or null\n"
        "  summary: one sentence that uses only facts stated in the note, or null\n"
        "  evidence_span: an exact quote copied from the note that supports issue_family, or null\n"
        f"  source_note_id: the note id, exactly: {note.note_id}\n"
        "  review_required: true if you are unsure or more than one family fits\n"
        "If the note does not say what the problem is, set issue_family, summary and "
        "evidence_span to null and review_required to true. Do not guess.\n"
        f"Note: {note.text}"
    )


def build_repair_prompt(previous_reply: str) -> str:
    """Asked at most once, and only when the reply was not JSON. It asks for format, not content."""
    return (
        "Your previous reply could not be read as JSON. Send the same answer again as ONE JSON "
        "object and nothing else. Do not add new facts.\nPrevious reply: " + previous_reply[:500]
    )


def _status(
    case_id: str,
    note: SourceEvidence,
    meta: CallMetadata,
    status: SuggestionStatus,
    reason: str,
) -> CaseSuggestion:
    return CaseSuggestion(
        case_id=case_id,
        source_note_id=note.note_id,
        status=status,
        review_required=True,
        reason=reason,
        meta=meta,
    )


def interpret_reply(
    text: str, case_id: str, note: SourceEvidence, meta: CallMetadata
) -> CaseSuggestion:
    """Turn the text of a reply into one status. The contract checks shape, values and source."""
    start, end = text.find("{"), text.rfind("}")
    candidate = text[start : end + 1] if 0 <= start < end else text
    try:
        reply = SuggestionContract.model_validate_json(
            candidate, strict=True, context={"note": note}
        )
    except ValidationError as error:
        return _status(case_id, note, meta, SuggestionStatus.INVALID_REPLY, describe_errors(error))

    if reply.issue_family is None:
        reason = reply.abstain_reason or "the note does not say what the problem is"
        return _status(case_id, note, meta, SuggestionStatus.ABSTAINED, reason)
    return CaseSuggestion(
        case_id=case_id,
        source_note_id=note.note_id,
        status=SuggestionStatus.OK,
        issue_family=reply.issue_family,
        summary=reply.summary,
        evidence_span=reply.evidence_span,
        review_required=reply.review_required,
        meta=meta,
    )


def read_recorded(case_id: str, note: SourceEvidence, settings: Settings) -> CaseSuggestion:
    responses = read_json(settings.fixtures_dir / "recorded_responses.json")
    meta = CallMetadata("recorded", "recorded", settings.prompt_version, 0, 0, "recorded")
    data = responses.get(note.note_id)
    if data is None:
        return _status(
            case_id,
            note,
            meta,
            SuggestionStatus.ABSTAINED,
            "no recorded response exists for this note",
        )
    # A recorded answer goes through the same parser as a live one, so the two cannot drift apart.
    return interpret_reply(json.dumps(data), case_id, note, meta)


def load_cache(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        data = read_json(path)
    except json.JSONDecodeError as error:
        raise RuleFailure(f"{path.name} is not valid JSON; delete it and run again") from error
    return data


def _unavailable(
    case_id: str, note: SourceEvidence, settings: Settings, reason: str
) -> CaseSuggestion:
    meta = CallMetadata("live", settings.model, settings.prompt_version, 0, 0, "unavailable")
    return _status(case_id, note, meta, SuggestionStatus.UNAVAILABLE, reason)


def get_suggestion(
    case_id: str,
    note: SourceEvidence,
    settings: Settings,
    caller: Caller = call_model,
    sleep: Callable[[float], None] = time.sleep,
    logger: RunLogger | None = None,
) -> CaseSuggestion:
    if settings.ai_mode == "recorded":
        return read_recorded(case_id, note, settings)

    key = f"{note.note_id}:{settings.model}:{settings.prompt_version}"
    cache = load_cache(settings.cache_path)
    if key in cache:
        meta = CallMetadata(
            "cached",
            settings.model,
            settings.prompt_version,
            0,
            0,
            "cache",
            "reused from an earlier successful run",
        )
        return interpret_reply(cache[key], case_id, note, meta)

    gateway = ModelGateway(settings, caller, logger=logger, sleep=sleep)
    prompt = build_prompt(note)
    try:
        reply = gateway.call(prompt)
    except LlmTimeout:
        return _unavailable(
            case_id, note, settings, f"model timed out after {settings.retry_max_attempts} attempts"
        )
    except LlmRateLimited:
        return _unavailable(
            case_id, note, settings, f"rate limited after {settings.retry_max_attempts} attempts"
        )
    except LlmError as error:
        return _unavailable(case_id, note, settings, str(error))

    def meta_for(r: LlmReply, detail: str | None = None) -> CallMetadata:
        return CallMetadata(
            "live",
            r.model,
            settings.prompt_version,
            r.input_tokens,
            r.output_tokens,
            r.finish_reason,
            detail,
        )

    if reply.finish_reason == "refusal":
        # A refusal is not a formatting failure, so asking again (a repair) cannot help.
        return _status(
            case_id, note, meta_for(reply), SuggestionStatus.INVALID_REPLY, MODEL_DECLINED
        )

    suggestion = interpret_reply(reply.text, case_id, note, meta_for(reply))
    if suggestion.status is SuggestionStatus.INVALID_REPLY and suggestion.reason == NOT_JSON:
        # One repair attempt for a formatting failure. Wrong values are never "repaired".
        try:
            fixed = gateway.call(build_repair_prompt(reply.text), purpose="repair")
        except LlmError as error:
            return _unavailable(case_id, note, settings, f"repair attempt failed: {error}")
        combined = LlmReply(
            fixed.text,
            fixed.model,
            reply.input_tokens + fixed.input_tokens,
            reply.output_tokens + fixed.output_tokens,
            fixed.finish_reason,
        )
        reply = combined
        suggestion = interpret_reply(
            reply.text, case_id, note, meta_for(reply, "one repair attempt used")
        )
    if suggestion.status in (SuggestionStatus.OK, SuggestionStatus.ABSTAINED):
        cache[key] = reply.text  # only valid, usable replies are kept for reuse
        write_json_atomic(settings.cache_path, cache)
    return suggestion
# new line added in master
# new line added in ftA