"""OCP: add a provider and touch no core file.  Run: python scratch/s4_ocp.py"""

from dataclasses import replace

from meridian_workbench.ai_client import get_suggestion
from meridian_workbench.config import load_settings
from meridian_workbench.domain import SourceEvidence
from meridian_workbench.llm_client import as_caller
from meridian_workbench.ports import LlmClient, LlmReply, LlmRequest


class AlwaysAbstain:
    """A new 'provider' written in this file only. It never guesses."""

    name = "always-abstain"

    def complete(self, request: LlmRequest) -> LlmReply:
        body = (
            '{"issue_family": null, "summary": null, "evidence_span": null, '
            '"source_note_id": "N-01", "review_required": true, '
            '"abstained": true, "abstain_reason": "not enough evidence"}'
        )
        return LlmReply(body, request.model, 1, 1, "end_turn")


client: LlmClient = AlwaysAbstain()
settings = replace(load_settings(), ai_mode="live", api_key="k", min_note_words=0)
note = SourceEvidence("N-01", "C-1001", "Customer says the parcel arrived late and wants a refund.")
result = get_suggestion("C-1001", note, settings, as_caller(client))
print("is an LlmClient:", isinstance(client, LlmClient))
print("status:", result.status.value, "| reason:", result.reason)
print("core files edited to add it: 0")
