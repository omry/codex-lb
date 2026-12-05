## Purpose

Provide two readable support blocks while retaining the original error message.

## Provenance and privacy

Provider IDs and times come from response headers. Account identity comes from the selected imported account. Proxy IDs, API-key name/ID and observation time come from codex-lb. The human explicitly requested account email in downstream diagnostics. API-key secrets and tokens are excluded.

## Example

```text
Original OpenAI error text.

--- Upstream provider diagnostics ---
{"provider":"OpenAI","request_id":"req_openai","timestamp":"2026-12-05T06:00:00Z","metadata_source":"http_response","account_id":"workspace_123","account_email":"operator@example.com","http_status":403}
--- End upstream provider diagnostics ---

--- CodexLB diagnostics (added by proxy) ---
{"account_id":"local_123","api_key":{"id":"key_123","name":"personal"},"request_id":"req_proxy","timestamp":"2026-12-05T06:00:01Z","model":"gpt-6-sol","transport":"http"}
--- End CodexLB diagnostics ---
```

## Failure modes

Missing returned IDs/dates display `unavailable`. WebSocket metadata is labelled `websocket_handshake`. An exhausted retry retains the originating account's provider metadata. No diagnostics are added to successful responses.
