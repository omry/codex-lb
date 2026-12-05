from __future__ import annotations

import json
from datetime import datetime
from types import SimpleNamespace
from typing import cast

import aiohttp
import pytest
from multidict import CIMultiDict

from app.core.clients import proxy as client
from app.core.clients import proxy_websocket as websocket_client
from app.core.clients.native_egress import NativeEgressTransportError
from app.core.clients.proxy import ProxyResponseError
from app.core.clients.response_metadata import UpstreamResponseMetadata
from app.core.errors import openai_error
from app.core.openai.requests import ResponsesCompactRequest, ResponsesRequest
from app.modules.proxy.error_diagnostics import UpstreamErrorDiagnostics
from tests.unit.test_proxy_utils import _make_account, _SsePostResponse, _SseSession

pytestmark = pytest.mark.unit

PROVIDER_HEADERS = {
    "X-Request-ID": "req_from_provider",
    "Date": "Sat, 05 Dec 2026 06:00:00 GMT",
    "Authorization": "provider-secret-must-not-escape",
}


class ProviderErrorResponse(_SsePostResponse):
    def __init__(self, *, in_band: bool):
        error = openai_error("invalid_request_error", "Provider denied this request", "invalid_request_error")
        super().__init__(
            [
                (
                    "data: "
                    + json.dumps({"type": "response.failed", "response": {"id": "resp_provider", **error}})
                    + "\n\n"
                ).encode()
            ]
        )
        self.status = 200 if in_band else 403
        self.reason = "OK" if in_band else "Forbidden"
        self.headers.update(PROVIDER_HEADERS)

    async def json(self, **kwargs):
        return openai_error("invalid_request_error", "Provider denied this request", "invalid_request_error")


@pytest.mark.parametrize("compact", [False, True])
@pytest.mark.parametrize("in_band", [False, True])
@pytest.mark.asyncio
async def test_real_response_headers_reach_attempt_metadata(monkeypatch, compact, in_band):
    monkeypatch.setattr(client, "discover_native_egress_client", lambda: None)
    response = ProviderErrorResponse(in_band=in_band)
    session = cast(aiohttp.ClientSession, _SseSession(response))
    metadata = UpstreamResponseMetadata()
    args = {"model": "gpt-5.4", "instructions": "", "input": []}
    if compact:
        with pytest.raises(ProxyResponseError) as caught:
            await client.compact_responses(
                ResponsesCompactRequest.model_validate(args),
                {},
                "access-secret",
                "workspace",
                session=session,
            )
        assert caught.value.response_metadata is not None
        metadata = caught.value.response_metadata
    else:
        stream = client.stream_responses(
            ResponsesRequest.model_validate(args),
            {"x-request-id": "req_proxy_sent"},
            "access-secret",
            "workspace",
            session=session,
            response_metadata=metadata,
            upstream_stream_transport_override="http",
            raise_for_status=True,
        )
        if in_band:
            events = [event async for event in stream]
            assert "Provider denied this request" in events[-1]
        else:
            with pytest.raises(ProxyResponseError):
                _ = [event async for event in stream]
    assert metadata.request_id == "req_from_provider"
    assert metadata.request_id != "req_proxy_sent"
    assert metadata.timestamp == "2026-12-05T06:00:00Z"
    assert metadata.http_status == (200 if in_band else 403)
    assert metadata.source == "http_response"


@pytest.mark.parametrize("date", [None, "invalid", "Sat, 05 Dec 2026 06:00:00"])
def test_missing_provider_metadata_never_uses_proxy_identity(monkeypatch, date):
    monkeypatch.setattr("app.modules.proxy.error_diagnostics.utcnow", lambda: datetime(2026, 12, 5, 6, 1))
    headers = {"date": date} if date is not None else {}
    provider = UpstreamResponseMetadata.from_headers(headers, 403)
    diagnostics = UpstreamErrorDiagnostics.for_account(_make_account("local_account"), "req_proxy", provider=provider)
    text = diagnostics.message("Original error")
    original, rest = text.split("\n\n--- Upstream provider diagnostics ---\n")
    upstream = json.loads(rest.split("\n--- End upstream provider diagnostics ---")[0])
    assert original == "Original error"
    assert upstream["request_id"] == "unavailable"
    assert upstream["timestamp"] == "unavailable"
    local = json.loads(
        text.split("--- CodexLB diagnostics (added by proxy) ---\n")[1].split("\n--- End CodexLB diagnostics ---")[0]
    )
    assert local["request_id"] == "req_proxy"
    assert local["timestamp"] == "2026-12-05T06:01:00Z"
    assert local["api_key"] == "unauthenticated"


def test_response_metadata_does_not_leak_between_attempts():
    first = UpstreamResponseMetadata.from_headers(PROVIDER_HEADERS, 403)
    second = UpstreamResponseMetadata.from_headers({}, 429)
    assert first.request_id == "req_from_provider"
    assert second.request_id is None
    first.record({}, 500)
    assert first.request_id is None and first.timestamp is None


@pytest.mark.parametrize("header_container", ["websockets", "multidict"])
def test_response_metadata_record_ignores_repeated_unrelated_headers(header_container):
    if header_container == "websockets":
        from websockets.datastructures import Headers

        headers = Headers(PROVIDER_HEADERS)
        headers["Set-Cookie"] = "session=first; Path=/"
        headers["Set-Cookie"] = "session=second; Path=/"
    else:
        headers = CIMultiDict(PROVIDER_HEADERS)
        headers.add("Set-Cookie", "session=first; Path=/")
        headers.add("Set-Cookie", "session=second; Path=/")

    metadata = UpstreamResponseMetadata.from_headers(headers, 403)

    assert metadata.request_id == "req_from_provider"
    assert metadata.timestamp == "2026-12-05T06:00:00Z"
    assert metadata.http_status == 403
    assert metadata.source == "http_response"


@pytest.mark.parametrize("fallback", [False, True])
@pytest.mark.asyncio
async def test_response_metadata_is_cleared_before_an_attempt_without_headers(monkeypatch, fallback):
    monkeypatch.setattr(client, "discover_native_egress_client", lambda: None)
    attempts = {"websocket": 0, "http": 0}

    async def rejected_websocket(**kwargs):
        attempts["websocket"] += 1
        info = cast(aiohttp.RequestInfo, SimpleNamespace(real_url="wss://example.invalid/responses"))
        raise aiohttp.WSServerHandshakeError(
            info, (), status=426, message="Upgrade Required", headers=CIMultiDict(PROVIDER_HEADERS)
        )

    monkeypatch.setattr(client, "_open_upstream_websocket", rejected_websocket)
    monkeypatch.setattr(
        client,
        "get_model_registry",
        lambda: SimpleNamespace(
            get_snapshot=lambda: SimpleNamespace(models={"gpt-5.4": SimpleNamespace(prefer_websockets=True)})
        ),
    )

    class FailedSession:
        def post(self, *args, **kwargs):
            attempts["http"] += 1
            raise aiohttp.ClientConnectionError("No response headers received")

    metadata = UpstreamResponseMetadata.from_headers(PROVIDER_HEADERS, 403, source="websocket_handshake")
    stream = client.stream_responses(
        ResponsesRequest.model_validate({"model": "gpt-5.4", "instructions": "", "input": []}),
        {},
        "access-secret",
        "workspace",
        session=cast(aiohttp.ClientSession, FailedSession()),
        response_metadata=metadata,
        upstream_stream_transport_override="auto" if fallback else "http",
        raise_for_status=True,
    )
    events = [event async for event in stream]
    assert any("No response headers received" in event for event in events)
    assert metadata.request_id is None
    assert metadata.timestamp is None
    assert metadata.http_status is None
    assert metadata.source is None
    assert attempts == {"websocket": int(fallback), "http": 1}


@pytest.mark.parametrize("wrapper", ["headers", "response_headers", "_response", "response", "handshake_response"])
def test_websocket_response_metadata_supports_transport_header_shapes(wrapper):
    source = SimpleNamespace(
        **{
            wrapper: PROVIDER_HEADERS
            if wrapper in {"headers", "response_headers"}
            else SimpleNamespace(headers=PROVIDER_HEADERS)
        }
    )
    metadata = UpstreamResponseMetadata.from_websocket(source)
    assert metadata.request_id == "req_from_provider"
    assert metadata.timestamp == "2026-12-05T06:00:00Z"
    assert metadata.source == "websocket_handshake"


@pytest.mark.parametrize("wrapper", ["headers", "response_headers", "response"])
def test_websocket_response_metadata_ignores_repeated_unrelated_headers(wrapper):
    from websockets.datastructures import Headers

    response_headers = Headers(PROVIDER_HEADERS)
    response_headers["Set-Cookie"] = "session=first; Path=/"
    response_headers["Set-Cookie"] = "session=second; Path=/"
    if wrapper == "headers":
        source = SimpleNamespace(headers=response_headers)
    elif wrapper == "response_headers":
        source = SimpleNamespace(response_headers=response_headers)
    else:
        source = SimpleNamespace(response=SimpleNamespace(headers=response_headers))

    metadata = UpstreamResponseMetadata.from_websocket(source)

    assert metadata.request_id == "req_from_provider"
    assert metadata.timestamp == "2026-12-05T06:00:00Z"
    assert metadata.http_status == 101
    assert metadata.source == "websocket_handshake"


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.asyncio
async def test_websocket_handshake_failure_retains_provider_headers(monkeypatch, native):
    from websockets.datastructures import Headers
    from websockets.exceptions import InvalidStatus
    from websockets.http11 import Response

    body = json.dumps(openai_error("invalid_request_error", "Denied by provider")).encode()

    class NativeClient:
        async def websocket(self, request):
            raise NativeEgressTransportError(
                "Handshake failed",
                status_code=403,
                headers=tuple(PROVIDER_HEADERS.items()),
                body=body,
            )

    async def connect(*args, **kwargs):
        headers = Headers(PROVIDER_HEADERS)
        headers["Set-Cookie"] = "session=first; Path=/"
        headers["Set-Cookie"] = "session=second; Path=/"
        raise InvalidStatus(Response(403, "Forbidden", headers, body=bytearray(body)))

    monkeypatch.setattr(websocket_client, "discover_native_egress_client", lambda: NativeClient() if native else None)
    monkeypatch.setattr(websocket_client, "websocket_connect", connect)
    with pytest.raises(ProxyResponseError) as caught:
        await websocket_client.connect_responses_websocket({}, "access-secret", "workspace", allow_direct_egress=True)
    metadata = caught.value.response_metadata
    assert metadata is not None
    assert metadata.request_id == "req_from_provider"
    assert metadata.timestamp == "2026-12-05T06:00:00Z"
    assert metadata.http_status == 403
    assert metadata.source == "websocket_handshake"
    rendered = UpstreamErrorDiagnostics.for_account(_make_account("local"), "req_proxy", provider=metadata).message(
        "Denied"
    )
    assert "provider-secret-must-not-escape" not in rendered
    assert "access-secret" not in rendered
