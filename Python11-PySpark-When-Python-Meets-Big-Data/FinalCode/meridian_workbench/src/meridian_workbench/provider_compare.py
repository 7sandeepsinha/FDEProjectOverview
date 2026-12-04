"""Compare model providers on the same golden set, and read the result against written requirements.

Run it: python -m meridian_workbench.provider_compare

One demo cannot choose a provider. This compares candidates on the same ten golden cases, with the
same prompt contract, and keeps three kinds of fact apart:

  measured    quality, grounding and abstention (the evaluation), tokens, and the cost they imply
  simulated   seconds per call: a named constant in config/providers.toml, not a measurement
  asserted    region, retention, training and limits: what a vendor says, checked by nobody here

The requirements are written in config/providers.toml before any result is read. A candidate that
fails one is out, however good its other numbers are. The report has no clock in it, so the same
inputs give the same file.
"""

import sys
import tempfile
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from meridian_workbench.batch import write_json_atomic
from meridian_workbench.config import PROJECT_ROOT, Settings, load_settings
from meridian_workbench.cost import load_prices, token_cost
from meridian_workbench.demo_model import demo_model
from meridian_workbench.evaluation import eval_set_version, evaluate
from meridian_workbench.golden import load_golden
from meridian_workbench.llm_client import CallerClient, as_caller
from meridian_workbench.ports import LlmClient, LlmReply, LlmRequest
from meridian_workbench.prompt_contract import CURRENT, get_prompt
from meridian_workbench.providers import NorthwindAdapter
from meridian_workbench.vendor_sim import NorthwindSimulator

PROVIDERS_FILE = PROJECT_ROOT / "config" / "providers.toml"


class MeteredClient:
    """A client that counts what passes through it, and otherwise behaves exactly like it.

    The decorator pattern: same port in, same port out, one extra duty. Tokens are what the
    provider's reply says it used; the cost is worked out later, from a dated price table.
    """

    def __init__(self, inner: LlmClient) -> None:
        self.name = inner.name
        self._inner = inner
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def complete(self, request: LlmRequest) -> LlmReply:
        reply = self._inner.complete(request)
        self.calls += 1
        self.input_tokens += reply.input_tokens
        self.output_tokens += reply.output_tokens
        return reply


@dataclass(frozen=True)
class Candidate:
    key: str  # the name used in config/providers.toml
    model: str
    client: LlmClient


def load_profiles(path: Path = PROVIDERS_FILE) -> dict[str, Any]:
    with open(path, "rb") as f:
        data: dict[str, Any] = tomllib.load(f)
    return data


def default_candidates(settings: Settings, profiles: dict[str, Any]) -> list[Candidate]:
    """The three SIMULATED candidates: the stand-in for today's model, and two Northwind ones."""
    models = {key: p["model"] for key, p in profiles["providers"].items()}
    return [
        Candidate(
            "incumbent",
            models["incumbent"],
            CallerClient("incumbent", demo_model, settings),
        ),
        Candidate(
            "northwind-lite",
            models["northwind-lite"],
            NorthwindAdapter("demo-key", NorthwindSimulator("lite")),
        ),
        Candidate(
            "northwind-pro",
            models["northwind-pro"],
            NorthwindAdapter("demo-key", NorthwindSimulator("pro")),
        ),
    ]


def check_requirements(row: dict[str, Any], requirements: dict[str, Any]) -> list[str]:
    """Every requirement this candidate does not meet, each as one plain sentence."""
    m, a = row["measured"], row["asserted"]
    failures: list[str] = []
    for name, floor in (
        ("structural_validity", requirements["min_structural_validity"]),
        ("grounded", requirements["min_grounded"]),
        ("abstention_correct", requirements["min_abstention_correct"]),
    ):
        score = m[name]
        if score["of"] == 0 or score["correct"] / score["of"] < floor:
            failures.append(f"{name} {score['correct']} of {score['of']} is below {floor}")
    if a["data_region"] != requirements["data_region"]:
        failures.append(f"data region is {a['data_region']}, we need {requirements['data_region']}")
    if a["retention_days"] > requirements["max_retention_days"]:
        failures.append(
            f"keeps prompts {a['retention_days']} days, our limit is "
            f"{requirements['max_retention_days']}"
        )
    if a["training_on_inputs"] and not requirements["allow_training_on_inputs"]:
        failures.append("trains on inputs, which we do not allow")
    return failures


def measure(
    candidate: Candidate,
    items: list[Any],
    settings: Settings,
    eval_version: str,
    profiles: dict[str, Any],
    prices: Any,
) -> dict[str, Any]:
    """Run the golden set through one candidate, and collect measured, simulated and asserted."""
    profile = profiles["providers"][candidate.key]
    metered = MeteredClient(candidate.client)
    with tempfile.TemporaryDirectory(prefix="compare-") as scratch:
        run_settings = replace(
            settings,
            ai_mode="live",
            model=candidate.model,
            api_key="demo-key",
            output_dir=Path(scratch),
            min_note_words=0,
            max_calls_per_run=0,
            max_concurrency=1,
        )
        report = evaluate(items, run_settings, eval_version, as_caller(metered))
    usable = sum(1 for r in report["rows"] if r["status"] == "OK")
    cost = token_cost(prices, candidate.model, metered.input_tokens, metered.output_tokens)
    seconds = round(metered.calls * profile["simulated_seconds_per_call"], 2)
    return {
        "provider": candidate.key,
        "model": candidate.model,
        "measured": {
            "calls": metered.calls,
            "structural_validity": report["structural_validity"],
            "category_correct": report["category_correct"],
            "grounded": report["grounded"],
            "abstention_correct": report["abstention_correct"],
            "invalid_reasons": report["invalid_reasons"],
            "usable_suggestions": usable,
            "input_tokens": metered.input_tokens,
            "output_tokens": metered.output_tokens,
            "cost_assumed_usd": None if cost is None else round(cost, 6),
            "cost_per_usable_assumed_usd": (
                None if cost is None or usable == 0 else round(cost / usable, 8)
            ),
        },
        "simulated": {"seconds_for_these_calls": seconds},
        "asserted": {
            "data_region": profile["data_region"],
            "retention_days": profile["retention_days"],
            "training_on_inputs": profile["training_on_inputs"],
            "requests_per_minute": profile["requests_per_minute"],
        },
    }


def compare(
    settings: Settings,
    candidates: list[Candidate] | None = None,
    profiles: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profiles = profiles or load_profiles()
    prices = load_prices(settings.prices_path)
    path = settings.golden_dir / "golden_set.json"
    items = load_golden(path)
    version = eval_set_version(path)
    chosen = candidates or default_candidates(settings, profiles)
    rows = [measure(c, items, settings, version, profiles, prices) for c in chosen]
    for row in rows:
        row["failed_requirements"] = check_requirements(row, profiles["requirements"])
        row["verdict"] = "PASS" if not row["failed_requirements"] else "FAIL"
    return {
        "eval_set_version": version,
        "prompt_version": CURRENT,
        "prompt_fingerprint": get_prompt(CURRENT).fingerprint,
        "profiles_as_of": profiles["as_of"],
        "prices_as_of": prices.as_of,
        "requirements": profiles["requirements"],
        "providers": rows,
    }


def _of(score: dict[str, Any]) -> str:
    return f"{score['correct']}/{score['of']}"


def render(report: dict[str, Any]) -> str:
    lines = [
        f"eval set {report['eval_set_version']}, prompt {report['prompt_version']} "
        f"({report['prompt_fingerprint']}), profiles as of {report['profiles_as_of']}, "
        f"prices as of {report['prices_as_of']}",
        "",
        "MEASURED on the golden set (counts, not percentages: one case is 10 points)",
        f"{'provider':<16}{'valid':>7}{'category':>10}{'grounded':>10}{'abstain':>9}"
        f"{'usable':>8}{'cost USD':>11}",
    ]
    for row in report["providers"]:
        m = row["measured"]
        lines.append(
            f"{row['provider']:<16}{_of(m['structural_validity']):>7}"
            f"{_of(m['category_correct']):>10}{_of(m['grounded']):>10}"
            f"{_of(m['abstention_correct']):>9}{m['usable_suggestions']:>8}"
            f"{m['cost_assumed_usd']:>11.6f}"
        )
    lines += ["", "SIMULATED and ASSERTED (nobody measured these here)"]
    lines.append(f"{'provider':<16}{'sim s':>7}{'region':>8}{'keeps days':>12}{'rpm':>8}")
    for row in report["providers"]:
        a = row["asserted"]
        lines.append(
            f"{row['provider']:<16}{row['simulated']['seconds_for_these_calls']:>7.2f}"
            f"{a['data_region']:>8}{a['retention_days']:>12}{a['requests_per_minute']:>8}"
        )
    lines += ["", "REQUIREMENTS (written first, in config/providers.toml)"]
    for row in report["providers"]:
        lines.append(f"{row['provider']}: {row['verdict']}")
        lines.extend(f"    - {reason}" for reason in row["failed_requirements"])
    return "\n".join(lines)


def main() -> int:
    settings = load_settings()
    report = compare(settings)
    settings.output_dir.mkdir(exist_ok=True)
    write_json_atomic(settings.output_dir / "provider_comparison.json", report)
    print(render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
