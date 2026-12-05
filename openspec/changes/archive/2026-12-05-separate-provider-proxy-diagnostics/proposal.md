## Why

OpenAI support needs the provider's own request ID and account identity. The existing proxy-only block cannot distinguish those from local correlation identifiers.

## What Changes

- Preserve the error text and render separate upstream-provider and CodexLB diagnostic blocks.
- Capture actual provider response request IDs, response dates and HTTP statuses at transport boundaries.
- Include the selected upstream account/workspace ID and email, as requested by the operator.
- Include local account ID, API-key name/internal ID, proxy request ID, observation time, model and transport.
- Mark absent provider metadata unavailable instead of substituting proxy identifiers or timestamps. Never include API-key secrets, access/refresh tokens or arbitrary headers.

## Capabilities

### Modified Capabilities
- `responses-api-compat`: distinct provider and proxy diagnostic provenance and secret-safe API-key identification.

## Impact

Subscription Responses, compact and WebSocket error diagnostics, transport metadata capture and regression coverage. No settings, schema changes, publication or deployment.
