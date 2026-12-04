"""A timeout stops the waiting, not the work. One note's model call hangs; the others finish."""

import threading
import time
from dataclasses import replace

from meridian_workbench.ai_client import CallBudget, SuggestionCache
from meridian_workbench.async_ai import SuggestRequest, suggest_batch
from meridian_workbench.config import load_settings
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.make_export import NOTES
from meridian_workbench.simulated import FlakyModel

settings = replace(
    load_settings(),
    ai_mode="live",
    api_key="demo-key",
    max_concurrency=4,
    timeout_seconds=0.1,  # how long one attempt may take
    retry_base_seconds=0.01,
    retry_cap_seconds=0.02,
    requests_per_second=0,
)
requests = [
    SuggestRequest(f"C-{1000 + i}", SourceEvidence(f"T-{i}", f"C-{1000 + i}", NOTES[i % 5]))
    for i in range(6)
]
model = FlakyModel({}, wait=0.0)
slow = FlakyModel({}, wait=0.6)  # every call to this one takes 0.6 s: longer than the timeout


def mixed(prompt, s):
    return (slow if "exactly: T-2\n" in prompt else model)(prompt, s)


cache = SuggestionCache(settings.output_dir / "t.json")
start = time.perf_counter()
answers = suggest_batch(
    requests, settings, caller=mixed, acaller=None, cache=cache, budget=CallBudget(0)
)
print(f"batch returned after {time.perf_counter() - start:.2f} s")
for a in answers:
    print(f" {a.suggestion.case_id} {a.suggestion.status.value:<12} {a.suggestion.reason or ''}")
print("threads still alive right after the batch:", threading.active_count() - 1)
time.sleep(1.0)
print("threads still alive one second later:    ", threading.active_count() - 1)
print("calls the slow note really received:", slow.calls["T-2"], "(one per attempt)")
