## Context

The proxy already stores a pre-created model-rejection message for the case where account selection cannot find a replacement. Diagnostics are normally appended later, after replay processing. See proposal.md for the observed gap.

## Goals / Non-Goals

Keep the stored error text and its account/provider evidence together without a new request-state field. Preserve the existing replacement-selection behavior, health classification, reservation finalization, and successful responses. Do not change the policy for selecting accounts or interpreting security access programs.

## Decisions

- After processing a model rejection, attach the captured original-attempt diagnostics to its existing retained message. Clearing that existing fallback when a replacement is selected also clears the retained evidence. This is smaller than adding parallel account/header state or reconstructing the original account later.
- If the retained fallback is emitted, do not decorate it with another attempt's diagnostics. Its original formatted text already contains exactly one block pair.
- Use a test-only validator to check the two JSON block schemas before comparing the original text/envelope. Complete partial Account doubles rather than adding speculative missing-field fallbacks to production ORM handling.
- Retain Cargo's required Tokio-macros resolution for the previously approved security pin. Do not update unrelated dependencies.

## Risks / Trade-offs

A retained error now contains formatted support text in the existing override field. The public regression verifies its originating account and actual handshake request ID. Existing selected-replacement regressions verify that replacing the account still clears that fallback. Original codes, statuses, parameters, and envelopes stay under their existing assertions.
