## 1. Reproduce
- [x] 1.1 Confirm native Blue selection fails on release beta.9 and passes with the patch.

## 2. Implement
- [x] 2.1 Persist a per-key toggle, default off, through API/cache and dashboard create/edit.
- [x] 2.2 Recognize legacy Blue model and native Blue selector using existing Trusted Cyber eligibility.
- [x] 2.3 Preserve native fields and existing scope, lineage, ownership and retry constraints.
- [x] 2.4 Support HTTP Responses and compact with mandatory eligible selection, safe retries, ownership, native forwarding and lineage. Reject malformed/duplicate/conflicting/unsupported selectors.
- [x] 2.5 Update normative specs, context and client documentation.

## 3. Verify and ship
- [x] 3.1 Complete initial routing, replay, eligibility and migration regression checks, lint/type and OpenSpec validation.
- [x] 3.2 Build the initial fork wheel with dashboard assets and unchanged dependency pins.
- [ ] 3.3 Validate the final candidate after the separately approved minimum security dependency updates.
- [ ] 3.4 Rebuild final wheel/source artifacts from the reviewed commit and verify code, assets and the approved dependency delta.
- [ ] 3.5 Publish the tested fork patch and prepare a pinned deployment with rollback.
- [ ] 3.6 Deploy and verify real client acceptance through the existing proxy with one all-accounts key.

## Verification notes

The fork targets v1.25.0-beta.9. The migration graph passes against that release. Routing repairs passed retained independent review; dashboard validation passed 1572 tests in 179 files. These checks preceded the security dependency update.

Full validation found security advisories in the unchanged release dependencies. The owner approved minimum security updates as a separate commit. Final validation and the final pinned artifact rebuild remain pending for that updated candidate. The initial wheel is historical evidence and must not be deployed for the updated source.

An upstream submission would require a separate port to current main.
