# Fall back to a second provider on timeout

**Author:** Ana · **Branch:** ana/fallback-provider · **Target:** main

## Why

The nightly batch misses its window when the vendor is slow. If the primary provider times out,
we should ask a second one instead of marking the case UNAVAILABLE.

## What changed

- `fallback.py`: `FallbackClient(primary, secondary)`. Tries the primary; on a timeout, asks the secondary.
- `ai_client.py`: a small `default_client(settings)` helper so callers can build the primary.
- `tests/test_fallback.py`: a test for the timeout path.

## Checks

All checks pass locally. Added a test.

## Not in this PR

Wiring `FallbackClient` into `build_client`. Next PR.
