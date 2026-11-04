## 1. Reproduce
- [x] 1.1 Confirm native Blue selection fails on release beta.9 and passes with the patch.

## 2. Implement
- [x] 2.1 Persist a per-key toggle, default off, through API/cache and dashboard create/edit.
- [x] 2.2 Recognize legacy Blue model and native Blue selector using existing Trusted Cyber eligibility.
- [x] 2.3 Preserve native fields and existing scope, lineage, ownership and retry constraints.
- [x] 2.4 Support HTTP Responses and compact with mandatory eligible selection, safe retries, ownership, native forwarding and lineage. Reject malformed/duplicate/conflicting/unsupported selectors.
- [x] 2.5 Update normative specs, context and client documentation.

## 3. Verify and ship
- [x] 3.1 Complete routing, replay, eligibility and migration regression checks, lint/type and OpenSpec validation.
- [x] 3.2 Build a distinct fork wheel with dashboard assets and unchanged dependency pins.
- [ ] 3.3 Publish the tested fork patch and prepare a pinned deployment with rollback.
- [ ] 3.4 Deploy and verify real client acceptance through the existing proxy with one all-accounts key.

## Verification notes

The deployment baseline is v1.25.0-beta.9. Migration topology passes against that release. Full local CI passed frontend lint/type/build and 1572 tests, then stopped at the migration guard against newer origin/main. An upstream PR requires a port onto current main. HTTP extension checks: 45 public-path cases, 106 existing HTTP API cases, and 265 compact/security/replay cases passed. A broad routing run had only four compact trailing-slash failures; aliases were added and those cases now pass.
