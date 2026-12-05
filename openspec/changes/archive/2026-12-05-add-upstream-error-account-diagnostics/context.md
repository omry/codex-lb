## Purpose and scope

Identify the account responsible for subscription Responses and compact failures when contacting support. This does not add diagnostics for external model-source credentials.

## Decision

Clients often display only error messages. An appended message suffix makes the correlation visible without a new setting or client integration. Existing retry and continuity handling still decides whether a failure is returned.

## Privacy and failure modes

The suffix includes identifiers, not account email, authentication material or prompt content. A missing OpenAI account ID is omitted. A failed attempt retained during retry exhaustion keeps its own diagnostics.

## Example



```text
This content was flagged for possible cybersecurity risk. ...

--- CodexLB diagnostics (added by proxy) ---
{
  "account_id": "acc_123",
  "chatgpt_account_id": "workspace_456",
  "request_id": "req_789"
}
--- End CodexLB diagnostics ---
```

`account_id` maps to the account in codex-lb. `chatgpt_account_id` is the OpenAI account/workspace identifier. `request_id` correlates with codex-lb request logs; it is not presented as an OpenAI-generated support ID.
