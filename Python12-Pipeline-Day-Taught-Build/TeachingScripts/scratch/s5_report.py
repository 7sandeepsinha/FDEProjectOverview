"""Print the checks of a quality report as a table."""

import json
import sys
from pathlib import Path

report = json.loads(Path(sys.argv[1]).read_text())
print(f"outcome {report['outcome']}  batch {report['batch_id']}  attempt {report['attempt_id']}  rules {report['rules_version']}")
w = max(len(c["name"]) for c in report["checks"])
for c in report["checks"]:
    print(f"{c['status']:5} {c['severity']:5} {c['name']:{w}}  {c['observed']}  [{c['threshold']}]")
f = report["funnel"]
print()
print("candidate funnel:")
for key in ("cases", "flagged", "no_note", "short_note", "held_stale_shipment", "cleared", "written", "left_out_by_cap"):
    print(f"  {key:22}{f[key]:6}")
print(f"  historical, not scoped {f['historical_not_scoped']:6}")
