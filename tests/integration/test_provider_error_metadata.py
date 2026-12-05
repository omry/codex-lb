from __future__ import annotations

import json

import pytest

from app.core.auth import generate_unique_account_id
from app.core.clients.proxy import ProxyResponseError
from app.core.clients.response_metadata import UpstreamResponseMetadata
from app.core.errors import openai_error
from app.core.openai.models import OpenAIEvent
from app.core.utils.sse import parse_sse_data_json
from app.modules.proxy import service as proxy_service
from tests.integration.test_native_daybreak_http import _setup
from tests.integration.test_upstream_error_diagnostics import CYBER_MESSAGE, _assert_diagnostics

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("compact", [False, True])
async def test_provider_and_proxy_ids_remain_distinct_at_http_route(async_client, monkeypatch, compact):
    headers = await _setup(async_client)
    headers["x-request-id"] = "req_proxy_actual"
    returned_headers = {
        "x-request-id": "req_provider_actual",
        "date": "Sat, 05 Dec 2026 06:00:00 GMT",
        "Authorization": "upstream-header-secret",
    }

    async def fresh(self, account, *args, **kwargs):
        return account

    async def stream(*args, **kwargs):
        kwargs["response_metadata"].record(returned_headers, 200)
        yield 'data: {"type":"response.created","response":{"id":"resp_provider_failure"}}\n\n'
        yield (
            "data: "
            + json.dumps(
                {
                    "type": "response.failed",
                    "response": {
                        "id": "resp_provider_failure",
                        "status": "failed",
                        **openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"),
                    },
                }
            )
            + "\n\n"
        )

    async def compact_call(*args, **kwargs):
        raise ProxyResponseError(
            403,
            openai_error("invalid_request_error", CYBER_MESSAGE, "invalid_request_error"),
            response_metadata=UpstreamResponseMetadata.from_headers(returned_headers, 403),
        )

    monkeypatch.setattr(proxy_service.ProxyService, "_ensure_fresh_with_budget", fresh)
    monkeypatch.setattr(proxy_service, "core_stream_responses", stream)
    monkeypatch.setattr(proxy_service, "core_compact_responses", compact_call)
    response = await async_client.post(
        "/v1/responses/compact" if compact else "/v1/responses",
        headers=headers,
        json={"model": "gpt-daybreak-blue-latest", "input": [], "instructions": "", "stream": True},
    )
    if compact:
        assert response.status_code == 403
        message = response.json()["error"]["message"]
    else:
        assert response.status_code == 200
        events = [parse_sse_data_json(block) for block in response.text.split("\n\n") if block.strip()]
        event = OpenAIEvent.model_validate(
            next(value for value in events if value and value.get("type") == "response.failed")
        )
        assert event.response is not None and event.response.error is not None
        message = event.response.error.message
    assert isinstance(message, str)
    _assert_diagnostics(
        message,
        account_id=generate_unique_account_id("blue-in", "blue-in@example.com"),
        chatgpt_account_id="blue-in",
        email="blue-in@example.com",
        request_id="req_proxy_actual",
        upstream_request_id="req_provider_actual",
        upstream_timestamp="2026-12-05T06:00:00Z",
        source="http_response",
        api_key_name="one-key",
    )
    assert "upstream-header-secret" not in message
    assert headers["Authorization"].removeprefix("Bearer ") not in message
