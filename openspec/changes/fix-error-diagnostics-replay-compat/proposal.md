## Why

Rebasing error diagnostics onto current fork main exposes a replay fallback that retains the original provider error before its diagnostics are attached. Existing regression assertions and account doubles also need to exercise the new message contract without weakening routing or health checks.

## What Changes

Retain the original diagnostic message in the existing model-rejection fallback. Validate both diagnostic blocks in affected error-envelope regressions and complete the Account test doubles. Keep original errors available for internal decisions and render diagnostic errors only at downstream emission. Preserve all existing account scope, replacement selection, health, reservation settlement, and success behavior.

## Capabilities

### Modified Capabilities
- `responses-api-compat`: retain failed-attempt diagnostics when replay has no replacement.

## Impact

Responses HTTP, bridge and WebSocket replay, raw error classification, error-message contract checks, and tests. No new configuration, persistence, routing path, or deployment action.
