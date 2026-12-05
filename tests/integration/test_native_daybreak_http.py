from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.modules.proxy.api as proxy_api
import app.modules.proxy.service as proxy_service
from app.core.auth import generate_unique_account_id
from app.core.clients.proxy import ProxyResponseError
from app.core.errors import openai_error
from app.core.openai.model_registry import get_model_registry
from app.core.openai.models import CompactResponsePayload
from app.db.models import Account, ApiKey, ApiKeyUsageReservation
from app.db.session import SessionLocal
from tests.integration.compact_test_helpers import _make_auth_json

pytestmark = pytest.mark.integration

ROUTES = [
    "/backend-api/codex/responses",
    "/backend-api/codex/v1/responses",
    "/v1/responses",
    "/backend-api/codex/responses/compact",
    "/v1/responses/compact",
]


async def _setup(client, *, scoped_to_ordinary=False, enabled=True, allow_second_blue=False, with_limit=False):
    ids = {}
    for name in ("ordinary", "blue-in", "blue-out"):
        email = name + "@example.com"
        result = await client.post(
            "/api/accounts/import",
            files={"auth_json": ("auth.json", json.dumps(_make_auth_json(name, email)), "application/json")},
        )
        assert result.status_code == 200
        ids[name] = generate_unique_account_id(name, email)
    async with SessionLocal() as session:
        for account in (await session.scalars(select(Account))).all():
            account.security_work_authorized = account.id != ids["ordinary"]
        await session.commit()
    settings = await client.put("/api/settings", json={"apiKeyAuthEnabled": True, "stickyThreadsEnabled": False})
    assert settings.status_code == 200
    assigned = [ids["ordinary"]] if scoped_to_ordinary else [ids["ordinary"], ids["blue-in"]]
    if allow_second_blue:
        assigned.append(ids["blue-out"])
    result = await client.post(
        "/api/api-keys/",
        json={
            "name": "one-key",
            "automaticDaybreakRouting": enabled,
            "assignedAccountIds": assigned,
            **(
                {"limits": [{"limitType": "total_tokens", "limitWindow": "weekly", "maxValue": 100000}]}
                if with_limit
                else {}
            ),
        },
    )
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["key"]}


def _install_upstream(monkeypatch, *, reject=False, forbid_sources=True, reject_first_account=False):
    calls = []

    async def keep_fresh(self, account, *args, **kwargs):
        return account

    async def stream(payload, headers, access_token, account_id, **kwargs):
        calls.append((account_id, payload.to_payload()))
        if reject_first_account and account_id == calls[0][0]:
            raise ProxyResponseError(429, openai_error("rate_limit_exceeded", "Test account quota exhausted"))
        if reject:
            raise ProxyResponseError(403, openai_error("model_not_found", "The model is unavailable for this account"))
        for kind in ("response.created", "response.completed"):
            event = {
                "type": kind,
                "response": {
                    "id": "resp_native_http",
                    "object": "response",
                    "status": "completed" if kind.endswith("completed") else "in_progress",
                    "output": [],
                },
            }
            yield "data: " + json.dumps(event) + "\n\n"

    async def compact(payload, headers, access_token, account_id, **kwargs):
        calls.append((account_id, payload.to_payload()))
        if reject_first_account and account_id == calls[0][0]:
            raise ProxyResponseError(429, openai_error("rate_limit_exceeded", "Test account quota exhausted"))
        if reject:
            raise ProxyResponseError(403, openai_error("model_not_found", "The model is unavailable for this account"))
        return CompactResponsePayload.model_validate(
            {
                "id": "resp_native_compact",
                "object": "response.compaction",
                "output": [{"type": "compaction", "encrypted_content": "opaque-test-content"}],
            }
        )

    async def forbid_source(*args, **kwargs):
        pytest.fail("Daybreak must not dispatch to an external model source")

    monkeypatch.setattr(proxy_service.ProxyService, "_ensure_fresh_with_budget", keep_fresh)
    monkeypatch.setattr(proxy_service, "core_stream_responses", stream)
    monkeypatch.setattr(proxy_service, "core_compact_responses", compact)
    if forbid_sources:
        monkeypatch.setattr(proxy_api, "_select_responses_model_source_with_continuity", forbid_source)
    return calls


def _payload(identifier):
    payload = {"model": "gpt-5.1", "instructions": "", "input": "test", "stream": True}
    if identifier == "legacy":
        payload["model"] = "gpt-daybreak-blue-latest"
    else:
        payload["access_programs"] = {"cyber": "daybreak_blue"}
    return payload


@pytest.mark.parametrize("path", ROUTES + [path + "/" for path in ROUTES])
@pytest.mark.parametrize("identifier", ["native", "legacy"])
async def test_http_daybreak_uses_eligible_account_within_key_scope(async_client, monkeypatch, path, identifier):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch)
    payload = _payload(identifier)
    response = await async_client.post(path, json=payload, headers=headers, follow_redirects=True)
    assert response.status_code == 200, response.text
    assert [account for account, _ in calls] == ["blue-in"]
    assert calls[0][1]["model"] == payload["model"]
    if identifier == "native":
        assert calls[0][1]["access_programs"] == payload["access_programs"]


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize(
    "catalog_state",
    ["never_advertised", "advertised", "withdrawn", "restored", "outside_key_scope"],
)
async def test_http_daybreak_legacy_model_catalog_reproduction(async_client, monkeypatch, path, enabled, catalog_state):
    headers = await _setup(async_client, enabled=enabled)
    calls = _install_upstream(monkeypatch, forbid_sources=enabled)
    registry = get_model_registry()
    ordinary_model = replace(registry.get_models_with_fallback()["gpt-5.4"], slug="gpt-5.1")
    blue_model = replace(ordinary_model, slug="gpt-daybreak-blue-latest")
    async with SessionLocal() as session:
        accounts = list((await session.scalars(select(Account))).all())
    active_plans = {account.id: account.plan_type for account in accounts}

    async def refresh_catalog(*, advertise_blue: bool) -> None:
        per_account = {
            account.id: (
                account.plan_type,
                [ordinary_model, blue_model]
                if advertise_blue and (catalog_state != "outside_key_scope" or account.id == "blue-out")
                else [ordinary_model],
            )
            for account in accounts
        }
        await registry.update(
            {"plus": [ordinary_model, blue_model] if advertise_blue else [ordinary_model]},
            per_account_results=per_account,
            active_account_plans=active_plans,
        )

    if catalog_state in {"withdrawn", "restored"}:
        await refresh_catalog(advertise_blue=True)
        await refresh_catalog(advertise_blue=False)
    await refresh_catalog(advertise_blue=catalog_state not in {"never_advertised", "withdrawn"})

    response = await async_client.post(path, json=_payload("legacy"), headers=headers)
    if catalog_state in {"withdrawn", "outside_key_scope"}:
        assert "no_plan_support_for_model" in response.text, response.text
        assert "No accounts with a plan supporting model 'gpt-daybreak-blue-latest'" in response.text
        assert calls == [], "The rejected request must never reach upstream"
    else:
        assert response.status_code == 200, response.text
        assert len(calls) == 1
        assert calls[0][1]["model"] == blue_model.slug
        if enabled:
            assert calls[0][0] == "blue-in"

    calls.clear()
    native_response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert native_response.status_code == 200, native_response.text
    assert len(calls) == 1
    assert calls[0][1]["access_programs"] == {"cyber": "daybreak_blue"}
    if enabled:
        assert calls[0][0] == "blue-in"


@pytest.mark.parametrize("enabled", [False, True])
def test_websocket_daybreak_withdrawn_model_catalog_reproduction(app_instance, monkeypatch, enabled):
    async def forbid_upstream(*args, **kwargs):
        pytest.fail("A catalog-rejected WebSocket request must never connect upstream")

    async def seed_withdrawn_catalog():
        async with SessionLocal() as session:
            account = (await session.scalars(select(Account))).one()
            account.security_work_authorized = True
            await session.commit()
            active_plans = {account.id: account.plan_type}
        registry = get_model_registry()
        ordinary = registry.get_models_with_fallback()["gpt-5.4"]
        blue = replace(ordinary, slug="gpt-daybreak-blue-latest")
        for models in ([ordinary, blue], [ordinary]):
            await registry.update(
                {"plus": models},
                per_account_results={account.id: (account.plan_type, models)},
                active_account_plans=active_plans,
            )

    monkeypatch.setattr(proxy_service.ProxyService, "_try_open_websocket_connect_attempt", forbid_upstream)
    with TestClient(app_instance, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        imported = client.post(
            "/api/accounts/import",
            files={"auth_json": ("auth.json", json.dumps(_make_auth_json("blue", "blue@example.com")))},
        )
        assert imported.status_code == 200, imported.text
        settings = client.put("/api/settings", json={"apiKeyAuthEnabled": True, "stickyThreadsEnabled": False})
        assert settings.status_code == 200, settings.text
        key = client.post("/api/api-keys/", json={"name": "ws-repro", "automaticDaybreakRouting": enabled})
        assert key.status_code == 200, key.text
        assert client.portal is not None
        client.portal.call(seed_withdrawn_catalog)
        with client.websocket_connect(ROUTES[0], headers={"Authorization": "Bearer " + key.json()["key"]}) as ws:
            ws.send_json({"type": "response.create", **_payload("legacy")})
            event = ws.receive_json()
            if enabled:
                assert event["type"] == "codex_lb.warning", event
                assert event["warning"]["code"] == "no_security_work_authorized_accounts", event
                event = ws.receive_json()
        assert event["type"] == "error", event
        expected_code = "no_security_work_authorized_accounts" if enabled else "no_plan_support_for_model"
        assert event["error"]["code"] == expected_code, event
        if not enabled:
            assert event["error"]["message"] == "No accounts with a plan supporting model 'gpt-daybreak-blue-latest'"


@pytest.mark.parametrize("path", ROUTES)
async def test_http_daybreak_empty_eligible_scope_never_uses_ordinary_or_outside_account(
    async_client, monkeypatch, path
):
    headers = await _setup(async_client, scoped_to_ordinary=True)
    calls = _install_upstream(monkeypatch)
    response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert response.status_code >= 400 or "response.failed" in response.text, response.text
    assert calls == []
    assert "no_security_work_authorized_accounts" in response.text


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
async def test_http_daybreak_model_rejection_never_retries_ordinary_or_outside_account(async_client, monkeypatch, path):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch, reject=True)
    response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert response.status_code >= 400 or "response.failed" in response.text
    assert [account for account, _ in calls] == ["blue-in"]


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
async def test_http_daybreak_previous_response_keeps_constraint(async_client, monkeypatch, path):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch)
    response = await async_client.post(ROUTES[0], json=_payload("native"), headers=headers)
    assert response.status_code == 200, response.text
    payload = {"model": "gpt-5.1", "instructions": "", "input": "continue", "stream": True}
    payload["previous_response_id"] = "resp_native_http"
    response = await async_client.post(path, json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert [account for account, _ in calls] == ["blue-in", "blue-in"]


@pytest.mark.parametrize("path", ROUTES[:3])
async def test_http_daybreak_non_streaming_collection(async_client, monkeypatch, path):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch)
    payload = _payload("native")
    payload["stream"] = False
    response = await async_client.post(path, json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["id"] == "resp_native_http"
    assert [account for account, _ in calls] == ["blue-in"]


async def test_http_daybreak_terminal_compaction_preserves_native_selection(async_client, monkeypatch):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch)
    payload = _payload("native")
    payload["input"] = [{"role": "user", "content": "summarize"}, {"type": "compaction_trigger"}]
    response = await async_client.post(ROUTES[0], json=payload, headers=headers)
    assert response.status_code == 200, response.text
    assert "compaction" in response.text
    assert [account for account, _ in calls] == ["blue-in"]
    assert calls[0][1]["access_programs"] == payload["access_programs"]


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
async def test_http_daybreak_disabled_key_keeps_ordinary_scope(async_client, monkeypatch, path):
    headers = await _setup(async_client, scoped_to_ordinary=True, enabled=False)
    calls = _install_upstream(monkeypatch, forbid_sources=False)
    response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert response.status_code == 200, response.text
    assert [account for account, _ in calls] == ["ordinary"]


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
@pytest.mark.parametrize(
    "selectors",
    [
        '"access_programs":{"cyber":"daybreak_blue"},"access_programs":{"cyber":"standard"}',
        '"access_programs":{"cyber":"daybreak_blue","cyber":"standard"}',
        '"model":"gpt-daybreak-blue-latest","model":"gpt-5.1"',
    ],
)
async def test_http_daybreak_duplicate_native_selectors_fail_before_dispatch(
    async_client, monkeypatch, path, selectors
):
    headers = await _setup(async_client)
    calls = _install_upstream(monkeypatch)
    body = '{"instructions":"","input":"test","model":"gpt-5.1",' + selectors + "}"
    response = await async_client.post(path, content=body, headers={**headers, "Content-Type": "application/json"})
    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "unsupported_access_program"
    assert calls == []


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
async def test_http_daybreak_retries_only_another_eligible_account(async_client, monkeypatch, path):
    headers = await _setup(async_client, allow_second_blue=True)
    calls = _install_upstream(monkeypatch, reject_first_account=True)
    response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert response.status_code == 200, response.text
    assert "response.failed" not in response.text
    assert {account for account, _ in calls} == {"blue-in", "blue-out"}
    assert calls[-1][0] != calls[0][0]
    assert all(payload["access_programs"] == {"cyber": "daybreak_blue"} for _, payload in calls)


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
async def test_http_daybreak_lineage_failure_releases_reservation_without_ordinary_fallback(
    async_client, monkeypatch, path
):
    from app.modules.proxy.capability_routing import CapabilityRouter, _capability_lineage_unavailable_error

    headers = await _setup(async_client, with_limit=True)
    calls = _install_upstream(monkeypatch)
    original_route = CapabilityRouter.route
    original_stream = proxy_service.core_stream_responses
    closed = []
    route_calls = 0

    async def fail_response_registration(self, *args, **kwargs):
        nonlocal route_calls
        route_calls += 1
        if route_calls > 1:
            raise _capability_lineage_unavailable_error()
        return await original_route(self, *args, **kwargs)

    async def closing_stream(*args, **kwargs):
        try:
            async for block in original_stream(*args, **kwargs):
                yield block
        finally:
            closed.append(True)

    monkeypatch.setattr(CapabilityRouter, "route", fail_response_registration)
    monkeypatch.setattr(proxy_service, "core_stream_responses", closing_stream)
    response = await async_client.post(path, json=_payload("native"), headers=headers)
    assert response.status_code >= 400 or "response.failed" in response.text, response.text
    assert "capability_lineage_unavailable" in response.text
    assert [account for account, _ in calls] == ["blue-in"]
    if not path.endswith("compact"):
        assert closed == [True]
    async with SessionLocal() as session:
        reservations = (await session.scalars(select(ApiKeyUsageReservation))).all()
        assert reservations
        assert all(reservation.status != "reserved" for reservation in reservations)


@pytest.mark.parametrize("path", [ROUTES[0], ROUTES[3]])
@pytest.mark.parametrize("case", ["eligible", "empty_scope", "standard_conflict", "disabled"])
async def test_http_enforced_daybreak_model_obeys_eligibility(async_client, monkeypatch, path, case):
    headers = await _setup(
        async_client, scoped_to_ordinary=case in {"empty_scope", "disabled"}, enabled=case != "disabled"
    )
    async with SessionLocal() as session:
        key = (await session.scalars(select(ApiKey))).one()
        key_id = key.id
    update = await async_client.patch("/api/api-keys/" + key_id, json={"enforcedModel": "gpt-daybreak-blue-latest"})
    assert update.status_code == 200, update.text
    calls = _install_upstream(monkeypatch, forbid_sources=case != "disabled")
    payload = {"model": "gpt-5.1", "instructions": "", "input": "test", "stream": True}
    if case == "standard_conflict":
        payload["access_programs"] = {"cyber": "standard"}
    response = await async_client.post(path, json=payload, headers=headers)
    if case == "empty_scope":
        assert "no_security_work_authorized_accounts" in response.text
        assert calls == []
    elif case == "standard_conflict":
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "unsupported_access_program"
        assert calls == []
    else:
        assert response.status_code == 200, response.text
        assert [account for account, _ in calls] == ["ordinary" if case == "disabled" else "blue-in"]
        assert calls[0][1]["model"] == "gpt-daybreak-blue-latest"
