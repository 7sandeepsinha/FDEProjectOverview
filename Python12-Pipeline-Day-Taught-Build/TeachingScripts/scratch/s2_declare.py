"""Print everything the job declares before Spark starts."""

from datetime import date

from meridian_workbench.spark.job_config import CASE_GRAIN, IDENTIFIERS, SOURCES, load_config, rules_version

config = load_config(as_of=date(2025, 3, 10))
print(f"{'source':10} {'file':20} {'kind':8} {'required':9} grain")
for s in SOURCES:
    print(f"{s.name:10} {s.file:20} {s.kind:8} {str(s.required):9} {s.grain}  keys={','.join(s.keys)}")
print()
print("case grain:  ", CASE_GRAIN)
print("identifiers: ", ", ".join(IDENTIFIERS))
print("data folder: ", config.data_dir.relative_to(config.data_dir.parents[1]))
print("history:     ", config.history.relative_to(config.data_dir.parents[1]))
print("output root: ", config.out_root.relative_to(config.data_dir.parents[1]))
print("batch id:    ", config.batch_id, " (the hash of the three input files, history and the date)")
print("attempt id:  ", config.attempt_id, " (counted from attempts.jsonl)")
print("rules:       ", rules_version(config), " (mapping, candidate order, hold states, limits)")
t = config.thresholds
print(f"thresholds:   quarantine share <= {t.max_quarantine_share:.0%}; join amplification <= x{t.max_join_amplification:.1f}")
print(f"              shipment coverage >= {t.min_shipment_coverage:.0%}; stale share <= {t.max_stale_share:.0%};"
      f" stale means older than {t.max_scan_age_days} days; held states {list(t.hold_shipment_states)}")
print(f"candidates:   note of at least {config.min_note_words} words, at most {config.max_candidates}")
