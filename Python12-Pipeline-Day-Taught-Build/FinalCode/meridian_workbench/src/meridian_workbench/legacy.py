"""The old case system's status codes, and the one place that maps them to today's statuses.

The historical Parquet file comes from the system we replaced. Its codes are not ours. Both the
Python proof and the Spark job read this one table, so they cannot drift apart.
"""

LEGACY_STATUS_MAP: dict[str, str] = {
    "OPEN": "PROCESSING",
    "SENT": "SHIPPED",
    "DONE": "DELIVERED",
    "VOID": "CANCELLED",
    "LOST": "CANCELLED",
}


def map_legacy_status(code: str | None) -> str | None:
    """Trim, upper-case, then map.

    A code we do not know is passed on unchanged, so the judge rejects it with a reason instead of
    the mapping hiding it. A missing code stays missing.
    """
    if code is None:
        return None
    cleaned = code.strip().upper()
    return LEGACY_STATUS_MAP.get(cleaned, cleaned)
