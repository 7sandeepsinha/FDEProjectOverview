"""The prompt is part of the contract with the model, so it is versioned like one.

A PromptContract is one version of the words we send and the keys we expect back. Its fingerprint
is a short hash of both. tests/test_prompt_contract.py pins the fingerprint of every version, so
a changed word, or a changed reply key, fails a check until someone adds a new version on purpose.

The old way was a label: prompt_version = "v2" in settings.toml, and the text in a function.
Nothing tied the two together, so the label could say v3 while the text still said v2.
"""

import hashlib
from dataclasses import dataclass

from meridian_workbench.contracts import SuggestionContract
from meridian_workbench.domain import IssueFamily, SourceEvidence

V2_TEMPLATE = (
    "You help a support team triage delivery problems. "
    "Read the note and return ONE JSON object and nothing else.\n"
    "Keys:\n"
    "  issue_family: one of {families}, or null\n"
    "  summary: one sentence that uses only facts stated in the note, or null\n"
    "  evidence_span: an exact quote copied from the note that supports issue_family, or null\n"
    "  source_note_id: the note id, exactly: {note_id}\n"
    "  review_required: true if you are unsure or more than one family fits\n"
    "If the note does not say what the problem is, set issue_family, summary and "
    "evidence_span to null and review_required to true. Do not guess.\n"
    "Note: {text}"
)


class UnknownPromptVersion(ValueError):
    pass


@dataclass(frozen=True)
class PromptContract:
    version: str
    template: str

    def render(self, note: SourceEvidence) -> str:
        families = ", ".join(family.value for family in IssueFamily)
        return self.template.format(families=families, note_id=note.note_id, text=note.text)

    @property
    def reply_keys(self) -> tuple[str, ...]:
        """The keys a reply may hold, read from the contract that checks the reply."""
        return tuple(sorted(SuggestionContract.model_fields))

    @property
    def fingerprint(self) -> str:
        """A hash of the wording, the allowed families and the reply keys."""
        digest = hashlib.sha256()
        digest.update(self.template.encode("utf-8"))
        digest.update(b"\0")
        digest.update(",".join(family.value for family in IssueFamily).encode("utf-8"))
        digest.update(b"\0")
        digest.update(",".join(self.reply_keys).encode("utf-8"))
        return digest.hexdigest()[:12]


PROMPTS: dict[str, PromptContract] = {"v2": PromptContract("v2", V2_TEMPLATE)}
CURRENT = "v2"


def get_prompt(version: str) -> PromptContract:
    try:
        return PROMPTS[version]
    except KeyError:
        known = ", ".join(sorted(PROMPTS))
        raise UnknownPromptVersion(
            f"prompt version {version!r} is not registered (known: {known})"
        ) from None


def check_prompt_version(version: str) -> None:
    """Stop at start-up when settings name a prompt the code does not render."""
    get_prompt(version)
    if version != CURRENT:
        raise UnknownPromptVersion(
            f"settings say prompt {version}, but the code renders {CURRENT}; "
            "change CURRENT in prompt_contract.py or fix the setting"
        )
