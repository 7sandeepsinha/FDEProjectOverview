"""Measure one batch run: python -m meridian_workbench.bench --data scratch/export --mode live

Run it once for time and once for memory (--measure time|memory|profile), each on a fresh
output folder, because a finished batch is reused and a reused batch does no work.
"""

import argparse
import cProfile
import json
import pstats
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

from meridian_workbench.config import load_settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.measure import peak_memory_mb, time_it
from meridian_workbench.pipeline import run_batch


def run_once(data: Path, mode: str, out: Path | None = None, **changes: Any) -> dict[str, Any]:
    """One full batch, by default in a brand-new output folder. Live mode uses the demo model."""
    settings = replace(
        load_settings(),
        output_dir=out or Path(tempfile.mkdtemp(prefix="bench-")),
        ai_mode=mode,
        api_key="demo-key",
        **changes,
    )
    summary: dict[str, Any] = (
        run_batch(data, settings, demo_model) if mode == "live" else run_batch(data, settings)
    )
    return summary


def _print_cost(args: argparse.Namespace) -> None:
    """After a live run in a named folder, show what the run cost."""
    if args.mode != "live" or args.out is None:
        return
    for path in sorted(
        (args.out / "batches").glob("*/cost_report.json"), key=lambda p: p.stat().st_mtime
    )[-1:]:
        c = json.loads(path.read_text(encoding="utf-8"))
        print(
            f"model calls {c['model_calls']}, cache hits {c['cache_hits']}, "
            f"skipped short {c['skipped_short_note']}, over the cap {c['skipped_by_cap']}, "
            f"usable suggestions {c['usable_suggestions']}"
        )
        print(
            f"tokens in {c['input_tokens']}, out {c['output_tokens']}, cost {c['cost']} "
            f"{c['price_table']['currency']} (prices as of {c['price_table']['as_of']}, assumed)"
        )
        print(
            f"per processed case {c['cost_per_processed_case']:.8f}, "
            f"per usable suggestion {c['cost_per_usable_suggestion']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure one batch run.")
    parser.add_argument("--data", type=Path, required=True, help="folder with the four files")
    parser.add_argument("--mode", choices=["recorded", "live"], default="recorded")
    parser.add_argument("--measure", choices=["time", "memory", "profile"], default="time")
    parser.add_argument("--cap", type=int, help="live: max model calls (0 = no cap)")
    parser.add_argument("--min-words", type=int, help="live: skip notes with fewer words")
    parser.add_argument("--out", type=Path, help="reuse this output folder (keeps the cache)")
    parser.add_argument("--top", type=int, default=8, help="profile: how many lines to show")
    args = parser.parse_args()
    changes: dict[str, Any] = {}
    if args.cap is not None:
        changes["max_calls_per_run"] = args.cap
    if args.min_words is not None:
        changes["min_note_words"] = args.min_words

    if args.measure == "time":
        summary, seconds = time_it(lambda: run_once(args.data, args.mode, args.out, **changes))
        print(f"rows {summary['cases_total']}  seconds {seconds:.2f}")
        _print_cost(args)
    elif args.measure == "memory":
        summary, peak = peak_memory_mb(lambda: run_once(args.data, args.mode, args.out, **changes))
        print(f"rows {summary['cases_total']}  peak memory {peak:.1f} MB")
    else:
        profile = cProfile.Profile()
        summary = profile.runcall(run_once, args.data, args.mode, args.out, **changes)
        stats = pstats.Stats(profile).sort_stats("cumulative")
        stats.print_stats(args.top)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
