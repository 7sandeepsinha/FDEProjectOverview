"""Which history rows carry a status code that the map does not know yet?"""

import pyarrow.parquet as pq

rows = [r for r in pq.read_table("history/cases_2024.parquet").to_pylist()
        if (r["statusCode"] or "").strip().upper() == "LOST"]
print(len(rows), "history rows carry the code LOST:", [r["caseId"] for r in rows])
