"""One place that builds the SparkSession, so every script and test starts Spark the same way."""

from pyspark.sql import SparkSession

# Local mode: the driver and the executors are threads inside one process on this machine.
# On a cluster the executors are separate machines. The code below does not change.
DEFAULT_MASTER = "local[2]"
SHUFFLE_PARTITIONS = 4  # the default is 200, far too many for a few thousand rows


def build_session(
    app_name: str = "meridian-workbench", master: str = DEFAULT_MASTER
) -> SparkSession:
    session = (
        SparkSession.builder.master(master)
        .appName(app_name)
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", str(SHUFFLE_PARTITIONS))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.adaptive.enabled", "false")  # the plans in class stay short and stable
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("ERROR")
    return session
