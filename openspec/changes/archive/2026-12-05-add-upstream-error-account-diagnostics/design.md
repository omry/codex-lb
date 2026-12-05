## Context

See proposal.md. Subscription failures use JSON errors, SSE events, direct WebSockets and HTTP bridge queues. Retry classifiers must continue to inspect original upstream messages. Account selection can change after a failure.

## Goals / Non-Goals

Expose account and request correlation in displayed error messages. Do not change routing, retries, settlement, authentication, deployment or external model-source errors.

## Decisions

Use one message formatter and a copy-on-write error-payload formatter. Append a separate, clearly labelled diagnostic block containing the local account ID, the OpenAI account ID when present, and the proxy request ID when available. A body suffix works for streams and clients that display only `error.message`; headers or extra JSON fields alone do not.

Format stream retry errors at the selected attempt after continuity classification. Format compact exceptions after their continuity classification. Format direct WebSocket messages after processing and bridge messages before downstream queue/persistence delivery. Capture the bridge account before processing so a replacement cannot relabel the failed attempt. Preserve upstream code, type, status, fields and original message text. Existing synthetic continuity masking remains in force.

Keep the existing stream entry method with its retry implementation so the streaming attempt module stays within its architecture size limit. The method's signature and behavior stay unchanged.

## Risks / Trade-offs

- Account identifiers become visible to proxy clients by design. Do not include email, tokens or request content.
- An upstream denial can be retried successfully. Suppressed attempt errors remain suppressed; final failures must identify their originating account.
- Backend raw-error passthrough now adds the diagnostic message suffix while preserving the upstream event shape and fields.
