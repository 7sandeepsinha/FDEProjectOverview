"""The run report: what happened to every case, in numbers an operator can read in a minute.

It holds counts, statuses and versions. It never holds note text, evidence quotes or keys.
"""

from collections import Counter
from typing import Any

from meridian_workbench.config import Settings
from meridian_workbench.contracts import freshness
from meridian_workbench.domain import SuggestionStatus

COUNT_ORDER = ["accepted", "quarantined", "incomplete", "suggested", "abstained", "failed"]
FAILED_STATUSES = {str(SuggestionStatus.INVALID_REPLY), str(SuggestionStatus.UNAVAILABLE)}


def build_run_report(
    summary: dict[str, Any],
    results: list[dict[str, Any]],
    settings: Settings,
    newest_scan: Any,
) -> dict[str, Any]:
    flagged = [r for r in results if r["needs_attention"]]
    suggestions = [r["suggestion"] for r in flagged if r["suggestion"] is not None]
    status_counts = Counter(s["status"] for s in suggestions)
    reasons = Counter(r["category"] for r in summary["rejected"])
    return {
        "batch_id": summary["batch_id"],
        "attempt_id": summary["attempt_id"],
        "batch_date": summary["batch_date"],
        "outcome": "COMPLETED",
        "counts": {
            "accepted": summary["files"][0]["accepted"],
            "quarantined": len(summary["rejected"]),
            "incomplete": sum(1 for r in flagged if r["suggestion"] is None),
            "suggested": status_counts.get(str(SuggestionStatus.OK), 0),
            "abstained": status_counts.get(str(SuggestionStatus.ABSTAINED), 0),
            "failed": sum(status_counts.get(name, 0) for name in FAILED_STATUSES),
        },
        "needs_attention": len(flagged),
        "cases_total": summary["cases_total"],
        "files": summary["files"],
        "quarantine_by_category": dict(sorted(reasons.items())),
        "freshness": freshness(newest_scan, settings.batch_date, settings.max_scan_age_days),
        "ai": {
            "mode": settings.ai_mode,
            "model": settings.model,
            "prompt_version": settings.prompt_version,
            "status_counts": dict(sorted(status_counts.items())),
            "review_required": sum(1 for s in suggestions if s["review_required"]),
            "input_tokens": sum(s["meta"]["input_tokens"] for s in suggestions if s["meta"]),
            "output_tokens": sum(s["meta"]["output_tokens"] for s in suggestions if s["meta"]),
        },
        "cases": [
            {
                "case_id": r["case_id"],
                "reason": r["reason"],
                "days_overdue": r["days_overdue"],
                "suggestion_status": r["suggestion"]["status"] if r["suggestion"] else None,
                "issue_family": r["suggestion"]["issue_family"] if r["suggestion"] else None,
                "review_required": r["suggestion"]["review_required"] if r["suggestion"] else None,
            }
            for r in flagged
        ],
    }
