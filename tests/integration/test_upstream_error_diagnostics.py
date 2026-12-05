from __future__ import annotations

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core.auth import generate_unique_account_id
from app.core.clients.proxy import ProxyResponseError
from app.core.clients.proxy_websocket import UpstreamWebSocketMessage
from app.core.clients.response_metadata import UpstreamResponseMetadata
from app.core.config.settings import get_settings
from app.core.errors import openai_error
from app.core.openai.models import OpenAIError, OpenAIEvent
from app.core.utils.sse import parse_sse_data_json
from app.modules.proxy import service as proxy_service
from tests.integration.test_native_daybreak_http import ROUTES, _setup
from tests.integration.test_proxy_affinity_websocket_observation import SyntheticUpstream, seed_account

pytestmark = pytest.mark.integration

CYBER_MESSAGE = (
    "This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing your request. "
    "If you’re doing authorized security work that requires more cyber permissive safeguards, apply for Daybreak "
    "access via https://platform.openai.com/settings/organization/status-and-access before retrying."
)


def _assert_diagnostics(
    message,
    *,
    account_id,
    chatgpt_account_id,
    email,
    request_id=None,
    upstream_request_id="unavailable",
    upstream_timestamp="unavailable",
    source="unavailable",
    api_key_name=None,
):
    assert message.endswith("\n--- End CodexLB diagnostics ---")
    assert message.count("--- CodexLB diagnostics (added by proxy) ---") == 1
    original, provider_encoded = message.split("\n\n--- Upstream provider diagnostics ---\n", 1)
    assert original == CYBER_MESSAGE
    provider_encoded = provider_encoded.split("\n--- End upstream provider diagnostics ---", 1)[0]
    provider = json.loads(provider_encoded)
    assert provider["provider"] == "OpenAI"
    assert provider["account_id"] == chatgpt_account_id
    assert provider["account_email"] == email
    assert provider["request_id"] == upstream_request_id
    assert provider["timestamp"] == upstream_timestamp
    assert provider["metadata_source"] == source
    _, encoded = message.split("\n\n--- CodexLB diagnostics (added by proxy) ---\n", 1)
    diagnostics = json.loads(encoded.removesuffix("\n--- End CodexLB diagnostics ---"))
    assert diagnostics["account_id"] == account_id
    assert "chatgpt_account_id" not in diagnostics
    offset = datetime.fromisoformat(diagnostics["timestamp"]).utcoffset()
    assert offset is not None and offset.total_seconds() == 0
    if api_key_name is not None:
        assert diagnostics["api_key"]["name"] == api_key_name
        assert diagnostics["api_key"]["id"]
    if request_id is not None:
        assert diagnostics["request_id"] == request_id
    assert "@" not in encoded
    assert "synthetic-access" not in message
    assert "synthetic-refresh" not in message


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("in_band", [False, True])
@pytest.mark.asyncio
async def test_subscription_error_identifies_selected_account(async_client, monkeypatch, path, in_band):
    headers = await _setup(async_client)
    headers["x-request-id"] = "diagnostic-request"

    async def fresh(self, account, *args, **kwargs):
        return account

    async def stream(*args, **kwargs):
        if not in_band:
            raise ProxyResponseError(400, openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"))
        yield "data: " + json.dumps({"type": "response.created", "response": {"id": "resp_diagnostic"}}) + "\n\n"
        yield (
            "data: "
            + json.dumps(
                {
                    "type": "response.failed",
                    "response": {
                        "id": "resp_diagnostic",
                        "status": "failed",
                        **openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"),
                    },
                }
            )
            + "\n\n"
        )

    async def compact(*args, **kwargs):
        raise ProxyResponseError(400, openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"))

    monkeypatch.setattr(proxy_service.ProxyService, "_ensure_fresh_with_budget", fresh)
    monkeypatch.setattr(proxy_service, "core_stream_responses", stream)
    monkeypatch.setattr(proxy_service, "core_compact_responses", compact)
    response = await async_client.post(
        path,
        headers=headers,
        json={"model": "gpt-daybreak-blue-latest", "input": "diagnostic test", "stream": True}
        if not path.endswith("compact")
        else {"model": "gpt-daybreak-blue-latest", "input": [], "instructions": "diagnostic test"},
    )
    if "text/event-stream" in response.headers.get("content-type", ""):
        events = [parse_sse_data_json(block) for block in response.text.split("\n\n") if block.strip()]
        failure = next(event for event in events if event and event.get("type") == "response.failed")
        parsed = OpenAIEvent.model_validate(failure)
        assert parsed.response is not None and parsed.response.error is not None
        error = parsed.response.error.model_dump()
    else:
        assert response.status_code == 400, response.text
        error = response.json()["error"]
    assert error["code"] == "invalid_request_error"
    assert error["type"] == "invalid_request_error"
    _assert_diagnostics(
        error["message"],
        account_id=generate_unique_account_id("blue-in", "blue-in@example.com"),
        chatgpt_account_id="blue-in",
        email="blue-in@example.com",
        api_key_name="one-key",
        request_id="diagnostic-request",
    )
    assert headers["Authorization"].removeprefix("Bearer ") not in error["message"]
    assert '"model": "gpt-daybreak-blue-latest"' in error["message"]


class CyberRejectedUpstream(SyntheticUpstream):
    def __init__(self, shape="response.failed"):
        super().__init__()
        self.shape = shape

    def response_header(self, name):
        return {"x-request-id": "req_openai_socket", "date": "Sat, 05 Dec 2026 06:00:00 GMT"}.get(name.lower())

    async def send_text(self, text: str) -> None:
        for kind in ("response.created", "response.failed"):
            if kind == "response.failed" and self.shape == "typeless_error":
                self.messages.put_nowait(
                    UpstreamWebSocketMessage(
                        kind="text",
                        text=json.dumps(
                            {
                                "status": 400,
                                **openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"),
                            }
                        ),
                    )
                )
                continue
            self.messages.put_nowait(
                UpstreamWebSocketMessage(
                    kind="text",
                    text=json.dumps(
                        {
                            "type": kind,
                            "response": {
                                "id": "resp_diagnostic_ws",
                                "status": "failed" if kind.endswith("failed") else "in_progress",
                                **(
                                    openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error")
                                    if kind.endswith("failed")
                                    else {}
                                ),
                            },
                        }
                    ),
                )
            )


@pytest.mark.parametrize(
    "bridge,handshake,shape",
    [
        (False, False, "response.failed"),
        (True, False, "response.failed"),
        (False, True, "response.failed"),
        (True, True, "response.failed"),
        (False, False, "typeless_error"),
        (True, False, "typeless_error"),
    ],
)
def test_socket_error_identifies_selected_account(app_instance, monkeypatch, bridge, handshake, shape):
    monkeypatch.setenv("CODEX_LB_HTTP_RESPONSES_SESSION_BRIDGE_ENABLED", str(bridge).lower())
    monkeypatch.setenv("CODEX_LB_HTTP_RESPONSES_SESSION_BRIDGE_CODEX_PREWARM_ENABLED", "false")
    get_settings.cache_clear()

    async def connect(*args, **kwargs):
        if handshake:
            raise ProxyResponseError(
                400,
                openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"),
                response_metadata=UpstreamResponseMetadata.from_headers(
                    {"x-request-id": "req_openai_socket", "date": "Sat, 05 Dec 2026 06:00:00 GMT"},
                    400,
                    source="websocket_handshake",
                ),
            )
        return CyberRejectedUpstream(shape)

    monkeypatch.setattr(proxy_service, "connect_responses_websocket", connect)
    try:
        with TestClient(app_instance, client=("127.0.0.1", 50000)) as client:
            assert client.portal is not None
            key = client.portal.call(seed_account)
            headers = {"authorization": f"Bearer {key}", "x-request-id": "socket-diagnostic-request"}
            if bridge:
                response = client.post(
                    "http://localhost/backend-api/codex/responses",
                    headers=headers,
                    json={
                        "model": "gpt-5.1",
                        "input": "diagnostic test",
                        "stream": True,
                        "prompt_cache_key": "diagnostic-bridge",
                    },
                )
                if handshake:
                    assert response.status_code == 400, response.text
                    error = response.json()["error"]
                else:
                    assert response.status_code == 200, response.text
                    events = [parse_sse_data_json(block) for block in response.text.split("\n\n") if block.strip()]
                    failure = next(
                        event
                        for event in events
                        if event and (event.get("type") == "response.failed" or isinstance(event.get("error"), dict))
                    )
                    if shape == "typeless_error":
                        error = OpenAIError.model_validate(failure["error"]).model_dump()
                    else:
                        parsed = OpenAIEvent.model_validate(failure)
                        assert parsed.response is not None and parsed.response.error is not None
                        error = parsed.response.error.model_dump()
            else:
                with client.websocket_connect(
                    "ws://localhost/backend-api/codex/responses", headers=headers
                ) as websocket:
                    websocket.send_json({"type": "response.create", "model": "gpt-5.1", "input": "diagnostic test"})
                    if handshake:
                        failed = websocket.receive_json()
                        assert failed["type"] == "error"
                        assert failed["status"] == 400
                        error = failed["error"]
                    else:
                        assert websocket.receive_json()["type"] == "response.created"
                        failed = websocket.receive_json()
                        if shape == "typeless_error":
                            error = failed["error"]
                        else:
                            assert failed["type"] == "response.failed"
                            error = failed["response"]["error"]
            _assert_diagnostics(
                error["message"],
                account_id="affinity-ws",
                chatgpt_account_id="affinity-ws",
                email="synthetic@example.invalid",
                request_id="socket-diagnostic-request" if bridge else None,
                upstream_request_id="req_openai_socket",
                upstream_timestamp="2026-12-05T06:00:00Z",
                source="websocket_handshake",
            )
    finally:
        get_settings.cache_clear()
