## Why

Clients receive upstream failures without enough information to identify the selected account for support. This includes OpenAI cybersecurity-risk denials.

## What Changes

- Append account and request correlation identifiers to forwarded Responses and compact error messages.
- Retain the upstream message, error code/type, status and event shape.
- Bind diagnostics to the account that produced each failure, including exhausted retries.
- Exclude account email, credentials and request content.

## Capabilities

### Modified Capabilities
- `responses-api-compat`: account diagnostics on downstream subscription failures across HTTP, SSE, bridge and WebSocket paths.

## Impact

Proxy error formatting and regression tests. No schema, setting, account-selection or deployment changes.
