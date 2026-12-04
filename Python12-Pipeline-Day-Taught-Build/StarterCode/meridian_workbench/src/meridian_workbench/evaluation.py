"""A repeatable evaluation report for the golden set.

Four measures stay separate, because one score would hide the others:
  structural_validity   did the reply have the right shape?
  category_correct      did it pick an acceptable issue family?
  grounded              is the quoted evidence really in the note?
  abstention_correct    did it stop exactly when it should?
The report has no clock in it, so the same inputs always give the same file.
"""

import hashlib
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from meridian_workbench.ai_client import Caller, get_suggestion
from meridian_workbench.batch import write_json_atomic
from meridian_workbench.config import Settings, load_settings
from meridian_workbench.contracts import NOT_JSON
from meridian_workbench.domain import SuggestionStatus
from meridian_workbench.golden import GoldenItem, load_golden
from meridian_workbench.rules import needs_attention


def eval_set_version(path: Path) -> str:
    """A short fingerprint of the golden file. Change one case and the version changes."""
    return "eval-" + hashlib.sha256(path.read_bytes()).hexdigest()[:8]


_REASON_CODES = (
    (NOT_JSON, "not_json"),
    ("evidence_span does not appear in the note", "quote_not_in_note"),
    ("source_note_id must be", "wrong_note"),
)


def reason_code(reason: str | None) -> str:
    """Name the cause of an invalid reply. Fixed codes only, so the report never holds note text."""
    for fragment, code in _REASON_CODES:
        if reason and fragment in reason:
            return code
    return "other"


def _rate(good: int, total: int) -> dict[str, Any]:
    return {"correct": good, "of": total, "share": round(good / total, 2) if total else None}


def evaluate(
    items: list[GoldenItem],
    settings: Settings,
    eval_version: str,
    caller: Caller | None = None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for item in items:
        if not needs_attention(item.case, settings.batch_date).needs_attention:
            continue  # the rules close this case, so the model is never asked
        s = get_suggestion(item.case.case_id, item.note, settings, caller)
        grounded = (
            s.status is SuggestionStatus.OK
            and s.evidence_span is not None
            and s.evidence_span in item.note.text
        )
        rows.append(
            {
                "golden_id": item.golden_id,
                "kind": item.kind,
                "status": str(s.status),
                "valid_shape": s.status in (SuggestionStatus.OK, SuggestionStatus.ABSTAINED),
                "invalid_reason": reason_code(s.reason)
                if s.status is SuggestionStatus.INVALID_REPLY
                else None,
                "family_ok": s.issue_family in item.acceptable_issue_families
                if s.issue_family
                else False,
                "grounded": grounded,
                "abstained": s.status is SuggestionStatus.ABSTAINED,
                "should_abstain": item.should_abstain,
            }
        )
    called = [r for r in rows if r["status"] != str(SuggestionStatus.UNAVAILABLE)]
    answerable = [r for r in called if not r["should_abstain"] and r["status"] == "OK"]
    invalid = Counter(r["invalid_reason"] for r in called if r["invalid_reason"])
    return {
        "eval_set_version": eval_version,
        "model": settings.model,
        "prompt_version": settings.prompt_version,
        "mode": settings.ai_mode,
        "cases_evaluated": len(rows),
        "structural_validity": _rate(sum(bool(r["valid_shape"]) for r in called), len(called)),
        "category_correct": _rate(sum(bool(r["family_ok"]) for r in answerable), len(answerable)),
        "grounded": _rate(sum(bool(r["grounded"]) for r in answerable), len(answerable)),
        "abstention_correct": _rate(
            sum(r["abstained"] == r["should_abstain"] for r in called), len(called)
        ),
        "invalid_reasons": dict(sorted(invalid.items())),
        "rows": rows,
    }


def main() -> int:
    settings = load_settings()
    path = settings.golden_dir / "golden_set.json"
    report = evaluate(load_golden(path), settings, eval_set_version(path))
    settings.output_dir.mkdir(exist_ok=True)
    write_json_atomic(settings.output_dir / "evaluation_report.json", report)
    print(
        f"eval set {report['eval_set_version']}, prompt {report['prompt_version']}, "
        f"mode {report['mode']}, {report['cases_evaluated']} cases"
    )
    for name in ("structural_validity", "category_correct", "grounded", "abstention_correct"):
        m = report[name]
        print(f"{name}: {m['correct']} of {m['of']}")
    reasons = ", ".join(f"{k} {v}" for k, v in report["invalid_reasons"].items())
    print(f"invalid replies: {reasons or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
