## ADDED Requirements

### Requirement: Forwarded subscription errors identify the selected account

When a selected subscription account produces an error returned downstream by Responses or compact, the proxy MUST preserve the upstream message text and append a separate diagnostic block headed `--- CodexLB diagnostics (added by proxy) ---` and closed by `--- End CodexLB diagnostics ---`, containing `account_id`, `chatgpt_account_id` when available, and `request_id` when available. The diagnostics MUST refer to the account that produced that failure, including when a retained error is returned after retry exhaustion. The proxy MUST preserve error code, type, status and event shape and MUST NOT expose account emails, credentials or request content in the suffix. Existing continuity-error masking and retry suppression MUST remain in force. This behavior MUST cover HTTP JSON, HTTP SSE, HTTP bridge and direct Responses WebSocket failures.

#### Scenario: Cybersecurity denial identifies its account
- **WHEN** OpenAI returns a cybersecurity-risk denial for a selected account
- **AND** that failure is forwarded downstream
- **THEN** the displayed error retains the original denial text and identifies the local account, available OpenAI account ID and request ID
- **AND** its code, type and HTTP status or terminal event shape remain unchanged

#### Scenario: Exhausted retry retains failure attribution
- **WHEN** a failed upstream attempt is retained and later returned after selection or retry exhaustion
- **THEN** the diagnostics identify the account that produced that retained failure
- **AND** they do not name a replacement account

#### Scenario: Successful requests do not gain diagnostics
- **WHEN** an upstream attempt succeeds or a failed attempt is suppressed for a safe retry
- **THEN** the proxy does not introduce a downstream error or diagnostic event for that attempt

## MODIFIED Requirements

### Requirement: Preserve raw backend stream error frames when contract mode is disabled

The proxy MUST preserve raw backend stream error frame shapes when contract mode is disabled. When serving `POST /backend-api/codex/responses` with `enforce_openai_sdk_contract=False`, it MUST retain upstream HTTP SSE `type: "error"` events instead of synthesizing `response.failed` before yielding them. It MUST preserve upstream fields and the original message text, with the account-diagnostic suffix required for forwarded subscription errors.

#### Scenario: Raw backend error passthrough
- **GIVEN** an upstream SSE event with `type="error"`, `sequence_number="error"`, `error_type="server_error"` and a message
- **AND** request handling sets `enforce_openai_sdk_contract=False`
- **WHEN** the proxy forwards the event downstream
- **THEN** it remains an `error` event with the original sequence number, error type and original message text
- **AND** only the required diagnostic suffix is appended to its message
- **AND** it is not rewritten into `response.failed` in the same stream step
