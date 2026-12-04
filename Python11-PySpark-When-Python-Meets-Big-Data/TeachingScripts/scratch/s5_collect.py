"""Why an unrestricted collect() is unsafe: it moves every row to the driver.

Usage: python scratch/s5_collect.py scratch/export/cases.csv
The driver's limit is set low here (2 MB) so that the failure shows on 200,000 rows. The default
limit is 1 GB, and the real limit is the driver's memory.
"""

import sys

from pyspark.sql import SparkSession

spark = (
    SparkSession.builder.master("local[2]").appName("s5-collect")
    .config("spark.ui.enabled", "false").config("spark.driver.maxResultSize", "2m")
    .getOrCreate()
)  # fmt: skip
spark.sparkContext.setLogLevel("OFF")
df = spark.read.csv(sys.argv[1], header=True)
print("count():          ", df.count(), "rows, one number comes back")
print("take(3):          ", [r["case_id"] for r in df.take(3)])
print("limit(1000):      ", len(df.limit(1000).collect()), "rows come back")
try:
    print("collect():        ", len(df.collect()))
except Exception as error:
    text = str(error)
    print("collect():         FAILED")
    print("   ", text[text.index("Total size") :].splitlines()[0])
spark.stop()
