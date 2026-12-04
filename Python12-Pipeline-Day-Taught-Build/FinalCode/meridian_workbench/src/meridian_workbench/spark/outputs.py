"""Write a run safely. A run is written into a staging folder, read back, and only then moved into
place as current/. manifest.json is written last, so a folder with no manifest is an unfinished run
and nothing may read it. Rerunning the same batch replaces current/ instead of adding to it, which
is what makes a rerun safe. Reading and hashing live in run_files.py (no Spark in that file).
"""

import shutil
from pathlib import Path

from pyspark.sql import Column, DataFrame

from meridian_workbench.run_files import table_facts, write_json

__all__ = ["replace_current", "table_facts", "write_json", "write_parquet"]


def write_parquet(df: DataFrame, path: Path, sort_by: list[str | Column]) -> None:
    """One sorted part file per table. overwrite replaces a folder; it never adds to it."""
    df.coalesce(1).orderBy(*sort_by).write.mode("overwrite").parquet(str(path))


def replace_current(staging: Path, current: Path) -> None:
    """Swap the finished staging folder in. A crash in between leaves no current/ and no manifest,
    which the readers refuse, instead of a half-new, half-old folder that they would believe."""
    if current.exists():
        shutil.rmtree(current)
    staging.rename(current)
