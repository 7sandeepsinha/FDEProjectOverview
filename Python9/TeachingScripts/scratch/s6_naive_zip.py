"""The quiet bug: collect answers in the order they FINISH, then pair them with cases in START order."""

import random
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

from meridian_workbench.ai_client import SuggestionCache, get_suggestion
from meridian_workbench.config import load_settings
from meridian_workbench.demo_model import demo_model
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.make_export import NOTES

settings = replace(
    load_settings(),
    ai_mode="live",
    api_key="demo-key",
    min_note_words=0,
    output_dir=Path(tempfile.mkdtemp(prefix="naive-")),
)
cases = [
    (f"C-{1000 + i}", SourceEvidence(f"T-{i}", f"C-{1000 + i}", NOTES[i % 5])) for i in range(20)
]
cache = SuggestionCache(settings.cache_path)


def jittery_model(prompt, s):
    time.sleep(random.uniform(0, 0.03))  # calls finish in a different order from the one they began in
    return demo_model(prompt, s)


def ask(case_id, note):
    return get_suggestion(case_id, note, settings, caller=jittery_model, cache=cache)


with ThreadPoolExecutor(max_workers=8) as pool:
    futures = [pool.submit(ask, case_id, note) for case_id, note in cases]
    naive = [f.result() for f in as_completed(futures)]  # finish order, not start order
wrong = sum(1 for (case_id, _), s in zip(cases, naive) if s.case_id != case_id)
print(f"naive as_completed + zip: {wrong} of {len(cases)} suggestions sit beside the wrong case")
first_case, _ = cases[0]
print(f"   e.g. the row for {first_case} holds the suggestion for {naive[0].case_id}")

with ThreadPoolExecutor(max_workers=8) as pool:
    futures = [pool.submit(ask, case_id, note) for case_id, note in cases]
    kept = [f.result() for f in futures]  # the list of futures is in start order, whatever finished first
wrong = sum(1 for (case_id, _), s in zip(cases, kept) if s.case_id != case_id)
print(f"results read in submit order: {wrong} of {len(cases)} wrong")
