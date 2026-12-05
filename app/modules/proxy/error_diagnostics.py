from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC

from app.core.clients.response_metadata import UpstreamResponseMetadata
from app.core.errors import OpenAIErrorEnvelope
from app.core.types import JsonValue
from app.core.utils.time import utcnow
from app.db.models import Account
from app.modules.api_keys.service import ApiKeyData


@dataclass(slots=True)
class UpstreamErrorDiagnostics:
    """Keep provider evidence and local correlation separate for one failed attempt."""

    account_id: str
    chatgpt_account_id: str | None
    request_id: str | None
    account_email: str | None = None
    api_key_id: str | None = None
    api_key_name: str | None = None
    model: str | None = None
    transport: str | None = None
    provider: UpstreamResponseMetadata = field(default_factory=UpstreamResponseMetadata)
    observed_at: str | None = field(default=None, init=False)

    @classmethod
    def for_account(
        cls,
        account: Account,
        request_id: str | None,
        *,
        api_key: ApiKeyData | None = None,
        model: str | None = None,
        transport: str | None = None,
        provider: UpstreamResponseMetadata | None = None,
    ) -> UpstreamErrorDiagnostics:
        return cls(
            account.id,
            account.chatgpt_account_id,
            request_id,
            account_email=account.email,
            api_key_id=api_key.id if api_key is not None else None,
            api_key_name=api_key.name if api_key is not None else None,
            model=model,
            transport=transport,
            provider=provider if provider is not None else UpstreamResponseMetadata(),
        )

    def message(self, original: str) -> str:
        if self.observed_at is None:
            self.observed_at = utcnow().replace(tzinfo=UTC).isoformat().replace("+00:00", "Z")
        upstream: dict[str, JsonValue] = {
            "provider": "OpenAI",
            "request_id": self.provider.request_id or "unavailable",
            "timestamp": self.provider.timestamp or "unavailable",
            "metadata_source": self.provider.source or "unavailable",
            "account_id": self.chatgpt_account_id or "unavailable",
            "account_email": self.account_email or "unavailable",
        }
        if self.provider.http_status is not None:
            upstream["http_status"] = self.provider.http_status
        local: dict[str, JsonValue] = {
            "account_id": self.account_id,
            "request_id": self.request_id or "unavailable",
            "timestamp": self.observed_at,
            "api_key": {"id": self.api_key_id, "name": self.api_key_name}
            if self.api_key_id is not None
            else "unauthenticated",
            "model": self.model or "unavailable",
            "transport": self.transport or "unavailable",
        }
        return (
            f"{original}\n\n--- Upstream provider diagnostics ---\n"
            f"{json.dumps(upstream, ensure_ascii=True, indent=2)}\n"
            "--- End upstream provider diagnostics ---\n\n"
            "--- CodexLB diagnostics (added by proxy) ---\n"
            f"{json.dumps(local, ensure_ascii=True, indent=2)}\n"
            "--- End CodexLB diagnostics ---"
        )

    def envelope(self, payload: OpenAIErrorEnvelope) -> OpenAIErrorEnvelope:
        result = payload.copy()
        result["error"] = payload["error"].copy()
        message = result["error"].get("message")
        if isinstance(message, str):
            result["error"]["message"] = self.message(message)
        return result

    def payload(self, payload: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        """Copy error-bearing containers while preserving the error envelope."""
        result = dict(payload)
        response = payload.get("response")
        if isinstance(response, dict):
            result["response"] = self.payload(response)
        error = payload.get("error")
        if isinstance(error, dict):
            result["error"] = self.payload(error)
        elif isinstance(message := payload.get("message"), str):
            result["message"] = self.message(message)
        return result
