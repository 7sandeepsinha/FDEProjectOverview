"""Why a model call must not live inside a Spark transformation. SIMULATED: no money, no network.

Usage: python scratch/s8_fake_model.py
fake_model() stands in for a paid call. Each call appends one line to a file, so the calls can be
counted from outside Spark. It fails once for one note, the way a real call can time out.
"""

import tempfile
from pathlib import Path

from pyspark import TaskContext
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.functions import udf
from pyspark.sql.types import StringType

LOG = Path(tempfile.mkdtemp()) / "paid_calls.txt"
LOG.write_text("")


def fake_model(note_id: str) -> str:
    with open(LOG, "a") as paid:  # one line per call, written by whichever executor ran it
        paid.write(note_id + "\n")
    context = TaskContext.get()
    if note_id == "N-07" and context is not None and context.attemptNumber() == 0:
        raise TimeoutError("simulated timeout on the first attempt")
    return "SUGGESTION"


def paid_calls() -> int:
    return len(LOG.read_text().splitlines())


spark = (
    SparkSession.builder.master("local[2,3]").appName("s8-fake-model")  # 3 attempts per task
    .config("spark.ui.enabled", "false").getOrCreate()
)  # fmt: skip
spark.sparkContext.setLogLevel("OFF")
notes = spark.createDataFrame([(f"N-{i:02d}",) for i in range(1, 13)], "note_id string").repartition(2)
ask = udf(fake_model, StringType())
suggested = notes.withColumn("suggestion", ask("note_id"))
print(f"notes: {notes.count()}; the UDF is only planned so far; paid calls: {paid_calls()}")
print(f"after count():                 {suggested.count()} rows, paid calls: {paid_calls()}")
LOG.write_text("")
suggested.collect()
first = paid_calls()
print(f"after one collect():           paid calls: {first}   ({first - 12} more than the 12 notes)")
LOG.write_text("")
suggested.collect()
suggested.write.mode("overwrite").parquet(str(LOG.parent / "out"))
print(f"after collect() + a write:     paid calls: {paid_calls()}   (two actions, two rounds of paying)")
ids = LOG.read_text().split()
print(f"calls for N-07 alone:          {ids.count('N-07')}   (a failed task reruns all its rows)")
print("\nWhere the calls ran: on executors, in parallel, in no order the driver controls.")
print("Nothing here can enforce a cap, a rate limit, a key rule or a cache. Class 12 does it outside Spark.")
spark.stop()
