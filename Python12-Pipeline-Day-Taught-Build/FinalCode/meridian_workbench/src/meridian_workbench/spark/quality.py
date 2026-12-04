"""The quality checks, as plain functions on plain numbers. No Spark in here.

The job measures (counts, with Spark). This file decides (compare each number with its threshold).
Keeping the two apart means every rule can be tested with a dictionary, and the report is the same
shape whether the run passed, warned or halted. A BLOCK check that fails stops the batch. A WARN
check that fails is written down and the batch goes on. An INFO line is a number worth seeing.
"""

from dataclasses import asdict, dataclass
from typing import Any

from meridian_workbench.spark.job_config import Thresholds

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"
BLOCK = "block"


@dataclass(frozen=True)
class Check:
    name: str
    severity: str  # block, warn or info
    status: str  # PASS, WARN, FAIL or INFO
    observed: str
    threshold: str
    detail: str = ""


def _share(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def _verdict(ok: bool, severity: str) -> str:
    return PASS if ok else (FAIL if severity == BLOCK else WARN)


def evaluate_checks(m: dict[str, Any], t: Thresholds) -> list[Check]:
    """m holds the measured numbers. See job.CasePipelineJob.measure for where each comes from."""
    checks = [
        Check(
            "required sources", BLOCK, _verdict(not m["missing_sources"], BLOCK),
            "all present" if not m["missing_sources"] else ", ".join(m["missing_sources"]),
            "every required source",
        )
    ]  # fmt: skip
    for s in m["sources"]:
        name, total, bad = s["source"], s["input"], s["quarantined"]
        checks.append(
            Check(
                f"reconciled: {name}", BLOCK,
                _verdict(s["accepted"] + bad == total, BLOCK),
                f"{s['accepted']} accepted + {bad} quarantined = {s['accepted'] + bad}",
                f"input {total}",
            )
        )  # fmt: skip
        share = _share(bad, total)
        checks.append(
            Check(
                f"quarantine share: {name}", BLOCK,
                _verdict(total > 0 and share <= t.max_quarantine_share, BLOCK),
                f"{share:.1%} ({bad} of {total})", f"at most {t.max_quarantine_share:.0%}",
                "an empty source is a problem, not a quiet success" if total == 0 else "",
            )
        )  # fmt: skip
    rows, distinct = m["case_rows"], m["case_distinct"]
    checks.append(
        Check(
            "case grain", BLOCK, _verdict(rows == distinct, BLOCK),
            f"{rows} rows, {distinct} distinct case_id", "one row per case_id",
        )
    )  # fmt: skip
    before, after = m["rows_before_join"], m["rows_after_join"]
    amp = after / before if before else 0.0
    checks.append(
        Check(
            "join amplification", BLOCK, _verdict(amp <= t.max_join_amplification, BLOCK),
            f"{before} cases in, {after} rows out (x{amp:.2f})",
            f"at most x{t.max_join_amplification:.2f}",
            f"after notes: {m['rows_after_notes']}, after shipments: {after}",
        )
    )  # fmt: skip
    flagged = m["flagged"]
    coverage = _share(m["flagged_with_shipment"], flagged)
    checks.append(
        Check(
            "shipment coverage (flagged cases)", "warn",
            _verdict(coverage >= t.min_shipment_coverage, "warn"),
            f"{coverage:.1%} ({m['flagged_with_shipment']} of {flagged})",
            f"at least {t.min_shipment_coverage:.0%}",
        )
    )  # fmt: skip
    stale = _share(m["flagged_stale"], m["flagged_with_shipment"])
    checks.append(
        Check(
            "shipment freshness (flagged cases)", "warn",
            _verdict(stale <= t.max_stale_share, "warn"),
            f"{stale:.1%} stale ({m['flagged_stale']} of {m['flagged_with_shipment']})",
            f"at most {t.max_stale_share:.0%} older than {t.max_scan_age_days} days",
        )
    )  # fmt: skip
    checks.append(
        Check("orphan notes", "info", INFO, str(m["orphan_notes"]), "none",
              "notes whose case_id is not in the curated cases")
    )  # fmt: skip
    return checks


def outcome_of(checks: list[Check]) -> str:
    if any(c.status == FAIL for c in checks):
        return "HALTED"
    return "PASSED_WITH_WARNINGS" if any(c.status == WARN for c in checks) else "PASSED"


def blocking(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.status == FAIL]


def checks_as_dicts(checks: list[Check]) -> list[dict[str, Any]]:
    return [asdict(c) for c in checks]
