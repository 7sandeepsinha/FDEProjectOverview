"""The boundaries of the Workbench: what the core needs from the outside, and nothing more.

A port is a small promise written by the core, in the core's own words. An adapter is a piece of
code, outside the core, that keeps the promise with a real thing: a file, a folder, a vendor's
SDK. The core imports this file. It never imports an adapter.

Three sides, each as small as we could make it:
  RecordSource           one source of raw records: where they come from stays outside
  LlmClient              one call to a model: complete(request) -> reply
  ReportSink, RunJournal what the run says (results, documents) and what it remembers (attempts)

The model vocabulary (LlmReply and the Llm errors) lives here too, because both sides must agree
on it. meridian_workbench.llm_client still offers the old names, so older imports keep working.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from meridian_workbench.domain import RejectedRecord
from meridian_workbench.logs import RunLogger

# ---- the source side ----


class RecordSource(Protocol):
    """One source of raw records, for example cases.csv or notes.json.

    records() gives (position, raw record) pairs. The position is the line number for a CSV file
    and the place in the list for notes, so a quarantined record can say where it was. If the
    whole source cannot be read, records() raises UnreadableSource. Judging each record
    (accept or quarantine) is NOT the source's job; that stays in the core.
    """

    name: str  # for example "cases.csv": used in the books, the quarantine file and the batch ID

    def exists(self) -> bool: ...

    def records(self) -> Iterator[tuple[int, Any]]: ...

    def identity(self) -> bytes:
        """Bytes that change when the content changes. The batch ID is built from them."""
        ...


@dataclass(frozen=True)
class SourceSet:
    """The four sources of one run, and a short phrase that says where they live."""

    cases: RecordSource
    notes: RecordSource
    shipments: RecordSource
    inventory: RecordSource
    where: str

    def all(self) -> tuple[RecordSource, ...]:
        return (self.cases, self.notes, self.shipments, self.inventory)


# ---- the model side ----


@dataclass(frozen=True)
class LlmRequest:
    """Everything one model call needs, and nothing else. No Settings, no key, no file paths."""

    prompt: str
    model: str
    max_tokens: int
    timeout_seconds: float


@dataclass(frozen=True)
class LlmReply:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    finish_reason: str


class LlmError(Exception):
    """Base class for every model-call problem."""


class MissingApiKeyError(LlmError):
    """No key is configured. Waiting will not add one, so this is never retried."""


class LlmTimeout(LlmError):
    """The service did not answer in time. Retryable."""


class LlmRateLimited(LlmError):
    """The service said 429 Too Many Requests. Retryable."""


class LlmServerError(LlmError):
    """The service answered with a 5xx error. Retryable."""


class LlmCallFailed(LlmError):
    """Any other failure from the SDK. Not retried."""


@runtime_checkable
class LlmClient(Protocol):
    """The one thing the core asks of a model provider.

    A client must return an LlmReply, or raise one of the Llm errors above. It must not raise a
    vendor's own error type, and it must not put the key or the prompt in an error message.
    tests/test_client_contract.py holds these promises as checks that every adapter must pass.
    """

    name: str

    def complete(self, request: LlmRequest) -> LlmReply: ...


# ---- the output side ----


class ReportSink(Protocol):
    """Where the results of a batch go. The core says what; the sink decides where."""

    def write_quarantine(self, rejected: Sequence[RejectedRecord]) -> None: ...

    def write_results(self, results: Iterable[dict[str, Any]]) -> int:
        """Write every result, one at a time, and return how many. A failure half way must not
        leave a half-written report behind."""
        ...

    def write_document(self, name: str, data: Any) -> None: ...


class RunJournal(Protocol):
    """What a batch remembers about itself: its finished marker, its attempts and its log."""

    def read_document(self, name: str) -> Any | None: ...

    def log_attempt(self, attempt_id: str, outcome: str) -> None: ...

    def open_logger(self, batch_id: str, attempt_id: str) -> RunLogger: ...


class BatchStore(ReportSink, RunJournal, Protocol):
    """Both small ports in one object. The batch runner needs both; no other code does."""
