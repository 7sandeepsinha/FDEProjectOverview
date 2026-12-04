"""Does Spark clean a text the way Python's str.strip does? Old pattern, new pattern, F.trim.

Usage: python scratch/s10_whitespace.py
"""

from pyspark.sql import functions as F

from meridian_workbench.spark.judge import strip
from meridian_workbench.spark.session import build_session

spark = build_session("s10-whitespace")
samples = {
    "tab then text": "\tdone",
    "non-breaking space": " C-1000 ",
    "ideographic space": "　x　",
    "plain spaces": "  ok  ",
}
frame = spark.createDataFrame([(k, v) for k, v in samples.items()], "kind string, v string")
rows = frame.select(
    "kind",
    "v",
    F.trim("v").alias("trim"),
    F.regexp_replace("v", r"^\s+|\s+$", "").alias("ascii_pattern"),
).collect()
from_class = frame.select("kind", strip("v").alias("fixed")).collect()
fixed = {r["kind"]: r["fixed"] for r in from_class}
header = ("text", "python strip", "F.trim", "ascii \\s", "strip() in judge.py")
print(f"{header[0]:20} {header[1]:14} {header[2]:10} {header[3]:10} {header[4]}")
for r in rows:
    py = r["v"].strip()
    print(
        f"{r['kind']:20} {'(reference)':14} "
        f"{'same' if r['trim'] == py else 'DIFFERENT':10} "
        f"{'same' if r['ascii_pattern'] == py else 'DIFFERENT':10} "
        f"{'same' if fixed[r['kind']] == py else 'DIFFERENT'}"
    )
spark.stop()
