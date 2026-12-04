"""429s: a simulated provider that refuses more than 100 call STARTS per second."""

import json
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from meridian_workbench.config import load_settings
from meridian_workbench.pipeline import run_batch
from meridian_workbench.simulated import RateLimitedProvider, provider_limit

DATA = Path("scratch/export5k")
base = load_settings()
limit = provider_limit(base.model)
print(f"the simulated provider allows {limit} call starts per second\n")
print(f"{'in flight':>10} {'starts/s gate':>14} {'seconds':>9} {'429s':>6} {'usable':>8} {'rate limited':>13}")

for in_flight, gate in ((1, 0), (8, 0), (16, 0), (16, 80)):
    provider = RateLimitedProvider(limit)
    settings = replace(
        base,
        ai_mode="live",
        api_key="demo-key",
        output_dir=Path(tempfile.mkdtemp(prefix="rate-")),
        max_calls_per_run=0,  # the cap off, so it cannot hide anything
        min_note_words=3,
        source_workers=1,
        max_concurrency=in_flight,
        requests_per_second=gate,
    )
    start = time.perf_counter()
    summary = run_batch(DATA, settings, provider, provider.acall)
    took = time.perf_counter() - start
    folder = settings.output_dir / "batches" / summary["batch_id"]
    report = json.loads((folder / "attention_report.json").read_text(encoding="utf-8"))
    suggestions = [r["suggestion"] for r in report if r["suggestion"]]
    usable = sum(1 for s in suggestions if s["status"] == "OK")
    limited = sum(1 for s in suggestions if (s["reason"] or "").startswith("rate limited"))
    print(
        f"{in_flight:>10} {'off' if not gate else gate:>14} {took:>9.2f} "
        f"{provider.rejected:>6} {usable:>8} {limited:>13}"
    )
