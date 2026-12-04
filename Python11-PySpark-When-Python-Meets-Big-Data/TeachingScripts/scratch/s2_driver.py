"""Driver, executors, partitions, SparkSession: what they are, on this machine, with numbers.

Usage: python scratch/s2_driver.py scratch/export/cases.csv
Local mode puts the driver and the executors on one machine. The roles are the same as on a cluster.
"""

import os
import sys
import time

from pyspark.sql import functions as F

from meridian_workbench.spark.session import build_session

started = time.perf_counter()
spark = build_session("s2-driver")
print(f"the session was ready in {time.perf_counter() - started:.1f} seconds (a JVM had to start)")
sc = spark.sparkContext
print(f"Spark {spark.version}, master {sc.master}, application {sc.appName}")
print(f"default parallelism (tasks that can run at once): {sc.defaultParallelism}")
shuffle = spark.conf.get("spark.sql.shuffle.partitions")
print(f"shuffle partitions after a group-by or join:      {shuffle}")

df = spark.read.csv(sys.argv[1], header=True)
print(f"\nthe file as read: {df.rdd.getNumPartitions()} partition(s)")
spread = df.repartition(4)
print(f"after repartition(4): {spread.rdd.getNumPartitions()} partitions")
print("rows in each partition (this is the work each task gets):")
spread.groupBy(F.spark_partition_id().alias("partition")).count().orderBy("partition").show()

driver_pid = os.getpid()
worker_pids = sorted(set(spread.rdd.mapPartitions(lambda rows: [os.getpid()]).collect()))
print(f"driver process id: {driver_pid}")
print(f"python worker process ids that ran the 4 tasks: {worker_pids}")
print(f"any worker is the driver itself: {driver_pid in worker_pids}")
spark.stop()
