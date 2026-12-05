## Context

See proposal.md. The existing selected-account formatter already covers HTTP, compact, bridge and direct WebSocket failures. HTTP response headers and WebSocket handshake headers are currently discarded before that formatter runs.

## Goals / Non-Goals

Expose useful support evidence with explicit provenance. Keep current routing, retry, ownership and settlement behavior. Do not expose secret keys or arbitrary headers, add settings, or change external model-source handling.

## Decisions

- Add one typed, attempt-owned provider response metadata object containing the actual returned `x-request-id`, parsed HTTP `Date`, HTTP status and metadata source. Thread it explicitly through HTTP streaming and compact transports. Carry handshake failure metadata on the existing proxy exception. Use the existing WebSocket response-header interface for established sockets.
- Keep provider and proxy identifiers in distinct blocks. Provider timestamp means the provider's HTTP response date; WebSocket metadata is explicitly identified as handshake metadata, not a per-turn request ID. Missing provider values are `unavailable`. Existing response IDs remain in their error envelopes, separate from provider request IDs.
- Expose upstream account/workspace ID and account email under the provider block as the operator requested. Keep the stable local account ID in the CodexLB block. This intentionally changes the earlier email exclusion.
- Identify the proxy API key using its internal ID and name only. Include proxy request ID, UTC error-observation timestamp, model and downstream transport path. Do not serialize an API-key object or request headers.
- Preserve a failure's fully formatted diagnostic text across retries. Metadata belongs to one dispatch, not a shared session or context variable.
- Clear capture state when a new HTTP attempt begins, including WebSocket-to-HTTP fallback, so an attempt that receives no headers cannot inherit earlier response metadata.
- Keep idle-session pruning with the existing session-registry implementation to preserve the bridge module's architecture size limit. The pruning behavior is unchanged and has dedicated regression coverage.

## Risks / Trade-offs

- Account emails are now visible to callers receiving these errors by explicit operator request. Tokens, API-key secrets and arbitrary headers remain excluded.
- A persistent socket's request ID/date belongs to its handshake. Label this scope; do not use response IDs as request IDs.
- Some failures have no provider response. Report unavailable metadata; never invent a provider request ID or time.
