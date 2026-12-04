"""How many model calls would the big export create, and what would they cost? No call is made.

Usage: python scratch/s9_estimate.py scratch/export
Spark counts and sums; the driver does the arithmetic. Prices are config/prices.toml, a dated
assumption. Tokens are estimated as characters / 4, as in demo_model.py.
"""

import sys
from datetime import date
from pathlib import Path

from pyspark.sql import functions as F

from meridian_workbench.config import load_settings
from meridian_workbench.cost import load_prices
from meridian_workbench.spark.candidates import all_flagged
from meridian_workbench.spark.estimate import estimate_cost, prompt_fixed_chars, typical_reply_tokens
from meridian_workbench.spark.judge import judge_cases, judge_notes, judge_shipments
from meridian_workbench.spark.readers import read_cases_csv, read_notes_json, read_shipments_csv
from meridian_workbench.spark.session import build_session

folder, settings = Path(sys.argv[1]), load_settings()
spark = build_session("s9-estimate")
cases, _ = judge_cases(read_cases_csv(spark, folder / "cases.csv"), "cases.csv")
notes, _ = judge_notes(read_notes_json(spark, folder / "notes.json"), "notes.json")
ships, _ = judge_shipments(read_shipments_csv(spark, folder / "shipments.csv"), "shipments.csv")
flagged = all_flagged(cases, notes, ships, as_of=date(2025, 3, 10), min_words=settings.min_note_words)
by_state = {r["eligibility"]: r["n"] for r in flagged.groupBy("eligibility").agg(F.count("*").alias("n")).collect()}
eligible = flagged.filter("eligibility = 'ELIGIBLE'").agg(F.count("*").alias("n"), F.sum(F.length("note_text")).alias("chars")).first()
assert eligible is not None
print("flagged cases by what happens to them:", dict(sorted(by_state.items())))
print(f"fixed prompt text: {prompt_fixed_chars(settings.prompt_version)} characters per call")

prices = load_prices(Path("config/prices.toml"))
typical = typical_reply_tokens(Path("fixtures/recorded_responses.json"))
print(f"typical recorded reply: {typical} tokens; the cap on one reply: {settings.max_tokens} tokens\n")
print(f"{'plan':32} {'calls':>7} {'input tok':>10} {'typical $':>10} {'ceiling $':>10}")
for label, calls, chars in (
    (f"capped at {settings.max_calls_per_run} (settings.toml)", settings.max_calls_per_run, int(eligible["chars"] * settings.max_calls_per_run / eligible["n"])),
    ("every eligible note", int(eligible["n"]), int(eligible["chars"])),
):
    e = estimate_cost(candidates=calls, note_chars=chars, prompt_version=settings.prompt_version, model=settings.model, prices=prices, typical_output_tokens=typical, max_output_tokens=settings.max_tokens)
    print(f"{label:32} {e.candidates:>7} {e.input_tokens:>10} {e.typical_cost:>10.4f} {e.ceiling_cost:>10.4f}")
print(f"\nprice table as of {prices.as_of}: a teaching assumption, not a quote")
spark.stop()
