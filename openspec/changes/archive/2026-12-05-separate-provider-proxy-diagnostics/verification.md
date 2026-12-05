# Verification

| Dimension | Result |
| --- | --- |
| Completeness | All five tasks complete; requirements/context synchronized and change archived |
| Correctness | All five scenarios in the modified requirement covered |
| Coherence | Attempt-owned capture, explicit provider/proxy provenance, unchanged routing and settlement |

## Results

- 128 selected metadata/error regressions pass across HTTP, compact, direct WebSockets and bridge paths. They include actual Python/native handshake-header conversion, response-header capture, malformed/absent provider dates, transport header shapes, typeless errors, retained failure attribution and secret exclusion.
- Two additional HTTP route regressions pass. They verify that the metadata capture object reaches the stream client and that captured provider request IDs remain distinct from proxy correlation IDs in final client responses. They check account email, API-key internal ID/name and exclusion of the secret key and arbitrary Authorization header.
- Five idle-session pruning regressions pass after relocating that unchanged method into the existing registry mixin to satisfy the architecture size limit.
- WebSocket-to-HTTP fallback is exercised with an initial returned provider ID/date and a subsequent HTTP connection failure. The final capture contains no stale provider ID, timestamp or status.
- Ruff app/tests lint, changed-file formatting, full typing, proxy architecture, cancellation safety, timing seams and settings-tier checks pass. Strict change validation and all 65 synchronized main specifications pass.

## Provenance and scope

Provider request ID/date are taken only from returned response headers. Successful WebSocket metadata is labelled as handshake-scoped. Proxy observation time is explicitly UTC. Local account identity and API-key name/ID are captured from the selected request context. The email disclosure is an explicit operator requirement; the implementation never serializes whole account/API-key objects or arbitrary headers.

The original error text and envelope remain intact apart from the two appended blocks. Response IDs remain in their existing envelopes and are not substituted for provider request IDs.

No new setting, dependency or database migration was introduced. The previously observed beta.9 branch migration divergence from `origin/main` remains a separate inherited limitation; the migration topology check was not rerun for this metadata change.

## Delivery

This is a local behavior fix. No commit, push, PR, release or deployment was made. The verified change is archived as `2026-12-05-separate-provider-proxy-diagnostics`.
