## 1. Reproduce
- [x] 1.1 Confirm native Blue selection fails on release beta.9 and passes with the patch.

## 2. Implement
- [x] 2.1 Persist a per-key toggle, default off, through API/cache and dashboard create/edit.
- [x] 2.2 Recognize legacy Blue model and native Blue selector using existing Trusted Cyber eligibility.
- [x] 2.3 Preserve native fields and existing scope, lineage, ownership and retry constraints.
- [x] 2.4 Support HTTP Responses and compact with mandatory eligible selection, safe retries, ownership, native forwarding and lineage. Reject malformed/duplicate/conflicting/unsupported selectors.
- [x] 2.5 Update normative specs, context and client documentation.

## 3. Finalize on fork main
- [x] 3.1 Rebase the DBB routing work onto current fork main; preserve upstream interfaces and reparent the unmerged migration to the current single head.
- [x] 3.2 Pass lint, formatting, typing, strict main specs, migration topology, 111 backend smoke checks and 61 frontend checks after the rebase.
- [ ] 3.3 Finish the full review loop and final validation for the exact main-based candidate.
- [ ] 3.4 Open the fork PR and complete its PR review cycle.

## Visual evidence

`screenshots/before.png` uses the exact fork-main frontend snapshot; `screenshots/after.png` uses the rebased candidate. Both use the repository's synthetic screenshot fixtures at 1440×1100. The capture checks the actual create dialog and verifies that the new toggle is absent before and visible after.

## Verification context

The original beta.9 build and review are historical evidence. The current candidate is based on `omry/codex-lb` main at `72630bbfeee9e3b0d9acfb95e2b1e706b8b0188e`. Its unmerged migration follows `20260918_000000_merge_scim_and_overflow_heads`, keeping one upgrade head. It preserves main's newer dependencies alongside the previously approved security updates.

The fork aims to remain compatible with upstream. Fork PRs, local review and validation are in scope. Publication to upstream, merging, releases, installation and deployment are deferred and are not prerequisites for this change's review completion. Native selector delivery by the actual Codex/T3 client remains a separate operational acceptance check.
