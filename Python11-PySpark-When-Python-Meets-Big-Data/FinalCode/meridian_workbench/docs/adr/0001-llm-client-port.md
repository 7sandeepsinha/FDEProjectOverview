# ADR 0001: Put every model call behind one narrow client port

Status: accepted
Date: 2026-11-13
Deciders: Workbench engineer, Meridian ops lead

## Context

Until Class 9 the Workbench called one vendor through `call_model`, which took the whole `Settings`
object and was named as a default argument in three places (`get_suggestion`, `ModelGateway`,
`run_batch`). The ops lead asked whether a second provider could be tried without risking Friday's
run. The cases, quarantine and reports must not change when the provider does. Notes can hold
customer names and addresses, so region and retention matter as much as quality.

## Decision

We define `LlmClient` (one method, `complete(request) -> reply`) in `ports.py`, keep the vendor SDK
in `providers.py` only, and choose the adapter from `settings.provider` in one place. The prompt is
versioned as a `PromptContract` with a pinned fingerprint. A provider is accepted only if it passes
the client contract tests and the requirements in `config/providers.toml`.

## Alternatives considered

- Keep `call_model` and add an `if provider == ...` branch inside it. Rejected: the next vendor
  adds another branch, and the SDK stays tangled with retry and error code.
- Adopt a third-party abstraction layer over many vendors. Rejected for now: one more dependency
  to trust with customer notes, and our contract checks would still be needed.
- Move the whole core to `LlmClient` at once. Rejected: 19 test functions in 8 files
  (counted with a script) pass the older `Caller` seam, and the change would hide the one that
  matters. `as_caller` bridges the two.

## Trade-offs

- One more layer to read: a request object, an adapter and a bridge before the SDK call.
- Two seams for a while (`Caller` and `LlmClient`). A reader must know which is which.
- The simulated vendor shows the shape of a swap. It does not prove a real vendor behaves as its
  adapter assumes; that needs a real call.

## Consequences

- A new provider is one adapter class, one line in `build_client`, one line in the contract test
  list, and two config entries. The core and the rules are not edited.
- A prompt change needs a new version and a new pinned fingerprint, on purpose.
- Next, in this order: the price table, then the suggestion cache, then `MERIDIAN_OUTPUT_DIR`
  (each is a file or an environment read still inside the core), then the `Caller` seam itself.
- Look at this decision again when a provider needs streaming or tool calls, or when a vendor's
  error cannot be mapped to the five names we have.
