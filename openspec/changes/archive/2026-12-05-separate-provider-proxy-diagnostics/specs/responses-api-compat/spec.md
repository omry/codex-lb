## MODIFIED Requirements

### Requirement: Forwarded subscription errors identify the selected account

When a selected subscription account produces an error returned downstream by Responses or compact, the proxy MUST preserve the upstream message text and append two separate diagnostic blocks. The upstream block MUST be headed `--- Upstream provider diagnostics ---`, closed by `--- End upstream provider diagnostics ---`, and contain provider name, the actual returned provider `request_id`, provider response `timestamp`, `metadata_source`, upstream account/workspace `account_id`, and `account_email`. Returned HTTP status MUST be included when known. Missing provider IDs or timestamps MUST be represented as `unavailable`; proxy correlation IDs and locally generated timestamps MUST NOT be substituted. WebSocket handshake IDs/dates MUST be labelled as `websocket_handshake` metadata, not per-turn identifiers.

The CodexLB block MUST be headed `--- CodexLB diagnostics (added by proxy) ---`, closed by `--- End CodexLB diagnostics ---`, and contain the stable local `account_id`, proxy `request_id` when available, UTC error-observation `timestamp`, API-key internal ID and name when authenticated, and model and transport path when known. It MUST NOT contain API-key secrets, access or refresh tokens, arbitrary headers or request content. Account email exposure in the provider block is intentional. The diagnostics MUST refer to the account and provider response that produced that failure, including retained errors returned after retry exhaustion. The proxy MUST preserve error code, type, status and event shape. Existing continuity-error masking and retry suppression MUST remain in force. This behavior MUST cover HTTP JSON, HTTP SSE, HTTP bridge and direct Responses WebSocket failures.

#### Scenario: Cybersecurity denial identifies its account
- **WHEN** OpenAI returns a cybersecurity-risk denial for a selected account
- **AND** that failure is forwarded downstream
- **THEN** the original denial is followed by distinct provider and CodexLB blocks
- **AND** the provider block identifies the upstream account and email while the proxy block identifies the local account and API key without its secret
- **AND** the code, type and HTTP status or terminal event shape remain unchanged

#### Scenario: Exhausted retry retains failure attribution
- **WHEN** a failed upstream attempt is retained and later returned after selection or retry exhaustion
- **THEN** the diagnostics retain the account, provider response metadata and observation timestamp of that failure
- **AND** they do not name a replacement account or use its response headers

#### Scenario: Successful requests do not gain diagnostics
- **WHEN** an upstream attempt succeeds or a failed attempt is suppressed for a safe retry
- **THEN** the proxy does not introduce a downstream error or diagnostic event for that attempt

#### Scenario: Missing provider metadata is not fabricated
- **WHEN** an upstream failure has no returned request ID or response date
- **THEN** those upstream fields display `unavailable`
- **AND** the CodexLB block still supplies its own request correlation and UTC observation time

#### Scenario: Persistent socket metadata identifies the handshake scope
- **WHEN** a response error arrives over an established upstream WebSocket
- **THEN** returned handshake request ID and date are labelled `websocket_handshake`
- **AND** the proxy does not present a local correlation or response ID as the provider request ID
