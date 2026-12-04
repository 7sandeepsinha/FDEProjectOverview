"""The pipeline job: python -m meridian_workbench.spark.job   (Class 12 starter: the shell only)

One class, six stages, in this order: read, validate, transform, join, quality_check, write.
Each stage takes what the one before it returned and returns something new. You write the stages
during the session; each stub says which section fills it in. The job calls no model.
"""

from typing import Any


class CasePipelineJob:
    """The run() order is fixed. The stage bodies are yours."""

    def __init__(self, spark: Any, config: Any) -> None:
        self.spark = spark
        self.config = config

    def read(self) -> Any:
        raise NotImplementedError("Section 3: read every declared source with an explicit schema")

    def validate(self, raw: Any) -> Any:
        raise NotImplementedError("Section 3: accepted rows, quarantined rows with a reason")

    def transform(self, validated: Any) -> Any:
        raise NotImplementedError("Section 4: attention, one row per key")

    def join(self, transformed: Any) -> Any:
        raise NotImplementedError("Section 4: aggregate first, then LEFT JOIN, then flags")

    def quality_check(self, validated: Any, transformed: Any, joined: Any) -> Any:
        raise NotImplementedError("Section 5: measure, then decide with the thresholds")

    def write(self, validated: Any, joined: Any, report: Any) -> Any:
        raise NotImplementedError("Section 6: stage, write the manifest last, swap into current/")

    def run(self) -> Any:
        raw = self.read()
        validated = self.validate(raw)
        transformed = self.transform(validated)
        joined = self.join(transformed)
        report = self.quality_check(validated, transformed, joined)
        return self.write(validated, joined, report)
