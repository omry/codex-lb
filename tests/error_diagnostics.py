from __future__ import annotations

import json
from datetime import datetime
from typing import Any


def assert_error_diagnostics(value: Any) -> Any:
    """Validate diagnostic blocks and return the original error for contract checks."""
    messages = 0

    def original(item: Any) -> Any:
        nonlocal messages
        if isinstance(item, dict):
            return {key: original(member) for key, member in item.items()}
        if isinstance(item, list):
            return [original(member) for member in item]
        if not isinstance(item, str) or "--- Upstream provider diagnostics ---" not in item:
            return item
        messages += 1
        assert item.count("--- Upstream provider diagnostics ---") == 1
        assert item.count("--- CodexLB diagnostics (added by proxy) ---") == 1
        text, encoded = item.split("\n\n--- Upstream provider diagnostics ---\n", 1)
        provider_encoded, local_encoded = encoded.split(
            "\n--- End upstream provider diagnostics ---\n\n--- CodexLB diagnostics (added by proxy) ---\n", 1
        )
        assert local_encoded.endswith("\n--- End CodexLB diagnostics ---")
        provider = json.loads(provider_encoded)
        local = json.loads(local_encoded.removesuffix("\n--- End CodexLB diagnostics ---"))
        assert set(provider) in (
            {"provider", "request_id", "timestamp", "metadata_source", "account_id", "account_email"},
            {"provider", "request_id", "timestamp", "metadata_source", "account_id", "account_email", "http_status"},
        )
        assert provider["provider"] == "OpenAI"
        assert provider["metadata_source"] in {"unavailable", "http_response", "websocket_handshake"}
        for key in ("request_id", "timestamp", "account_id", "account_email"):
            assert isinstance(provider[key], str) and provider[key]
        if "http_status" in provider:
            assert type(provider["http_status"]) is int
        if provider["timestamp"] != "unavailable":
            provider_offset = datetime.fromisoformat(provider["timestamp"]).utcoffset()
            assert provider_offset is not None and provider_offset.total_seconds() == 0
        assert set(local) == {"account_id", "request_id", "timestamp", "api_key", "model", "transport"}
        for key in ("account_id", "request_id", "timestamp", "model", "transport"):
            assert isinstance(local[key], str) and local[key]
        local_offset = datetime.fromisoformat(local["timestamp"]).utcoffset()
        assert local_offset is not None and local_offset.total_seconds() == 0
        if local["api_key"] != "unauthenticated":
            assert set(local["api_key"]) == {"id", "name"}
            assert isinstance(local["api_key"]["id"], str) and local["api_key"]["id"]
            assert local["api_key"]["name"] is None or isinstance(local["api_key"]["name"], str)
        return text

    result = original(value)
    assert messages, "Expected an upstream error with provider and CodexLB diagnostics"
    return result
