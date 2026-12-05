## ADDED Requirements

### Requirement: Retained model rejection diagnostics preserve the originating attempt

When a pre-created Responses WebSocket model rejection is retained because no replacement account is available, the proxy MUST preserve that attempt's provider and CodexLB diagnostic blocks with the original error. Selecting a replacement MUST retain the existing behavior of clearing the original model fallback before the replacement attempt starts. The proxy MUST NOT append duplicate diagnostic blocks.

#### Scenario: No replacement remains after a model rejection
- **GIVEN** an upstream account rejects a model before response creation
- **AND** no eligible replacement account remains
- **WHEN** the proxy returns the retained model rejection
- **THEN** its original message and diagnostic blocks identify the rejecting account and that socket's actual handshake metadata
- **AND** exactly one provider block and one CodexLB block are present

#### Scenario: A selected replacement fails
- **GIVEN** a model-rejecting account is replaced by another selected account
- **WHEN** the replacement connection fails
- **THEN** the terminal error and diagnostics belong to the selected replacement
- **AND** the earlier model-rejection fallback is not restored

### Requirement: Diagnostic formatting preserves provider error classification

The proxy MUST use the original provider error for retry, replay, settlement and account-health decisions. Diagnostic account, model and API-key metadata MUST NOT change those decisions. When a retained upstream failure is emitted, the proxy MUST render its own attempt's diagnostics exactly once.

#### Scenario: Exact model rejection remains retryable
- **GIVEN** an upstream account returns the exact model-entitlement rejection
- **AND** another eligible account is available
- **WHEN** the request retries before downstream output
- **THEN** diagnostic formatting does not prevent the existing bounded account replacement

#### Scenario: Metadata contains classifier keywords
- **GIVEN** the API-key name contains an upstream capacity-classification phrase
- **WHEN** a provider rejects a request without that phrase
- **THEN** account-health and retry decisions use only the original provider error
- **AND** downstream diagnostics still show the API-key name
