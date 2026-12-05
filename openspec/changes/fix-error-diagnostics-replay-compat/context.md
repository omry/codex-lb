## Purpose and decision

Preserve the original failed attempt's support evidence through the existing replay fallback. The failure message is already retained in request state; attach its diagnostics there rather than introducing another state field or lookup. For example, a model rejection from account A with handshake request ID req_A must retain A/req_A if the eligible pool is exhausted. A selected replacement B still owns its own connection failure.

## Regression compatibility

Validate the two appended JSON blocks before comparing the original message and envelope. Complete test account identities so health/retry checks reach their original behavior. The new public WebSocket regression fails on the uncorrected implementation because its retained message has no diagnostics. Stale assertion failures and fixture AttributeError failures are recorded separately from product defects.

## Limits

These are local corrections within the requested fork review. No new setting, database field, account-routing mechanism, upstream publication, merge, release, or deployment is introduced.

## Raw decisions and downstream display

Keep `ProxyResponseError.payload` and retry-wrapper errors unchanged for policy decisions. Keep the rendered downstream payload separately on the same attempt. This prevents exact entitlement classifiers from missing errors and prevents a key named `selected model is at capacity` from influencing health policy. Bridge retry overrides keep raw lifecycle text and downstream display text separately for the same reason. No classifier parses formatted diagnostics back out.
