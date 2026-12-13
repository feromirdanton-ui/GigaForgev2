"""Public Provider and SyncChatClient contracts. No live model or credential."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from gigaforge.agents.schemas import plan_response_format
from gigaforge.client.errors import (
    AuthError,
    BudgetExceeded,
    GigaForgeError,
    NetworkError,
    RateLimitError,
    RequestTimeout,
)
from gigaforge.core.sync_adapter import SyncChatClient
from gigaforge.energetics import ID_ENV, PATH_ENV, EnergyBudget, allocation_units
from gigaforge.providers.anthropic import AnthropicProvider
from gigaforge.providers.base import Provider, ProviderError, ProviderNotConfigured

BASE = "https://api.anthropic.com/v1"
KEY = "synthetic-claude-key"
MODEL = "fixture-model"
TURNS = [{"role": "user", "content": "Счёт № 00001, ред 03301: 40,00 EUR"}]


def message(**fields):
    return {
        "type": "message",
        "role": "assistant",
        "content": [{"type": "text", "text": "pong"}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 7, "output_tokens": 2},
        **fields,
    }


@pytest.fixture(autouse=True)
def synthetic(monkeypatch):
    monkeypatch.setenv("GIGAFORGE_ANTHROPIC_API_KEY", KEY)
    monkeypatch.setenv("GIGAFORGE_ANTHROPIC_MODEL", MODEL)
    monkeypatch.delenv("GIGAFORGE_ANTHROPIC_BASE_URL", raising=False)
    monkeypatch.delenv("GIGAFORGE_CA_CERT", raising=False)
    monkeypatch.delenv(PATH_ENV, raising=False)
    monkeypatch.delenv(ID_ENV, raising=False)


@pytest.fixture
def offline(monkeypatch):
    clients = []
    original = httpx.AsyncClient.__init__

    def install(handler):
        def init(client, **kwargs):
            assert kwargs["trust_env"] is kwargs["follow_redirects"] is False
            assert kwargs.get("verify", True) is True
            original(client, **kwargs, transport=httpx.MockTransport(handler))
            clients.append(client)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", init)

    yield install
    assert all(c.is_closed for c in clients)


def test_native_http_contract_and_usage(offline):
    requests = []

    def respond(request):
        assert request.headers["x-api-key"] == KEY
        assert request.headers["anthropic-version"] == "2026-10-21"
        assert not {"authorization", "cookie", "proxy-authorization"} & set(request.headers)
        requests.append((request.method, str(request.url)))
        if request.method == "GET":
            if request.url.params.get("after_id") == "first":
                return httpx.Response(200, json={"data": [{"id": MODEL}], "has_more": False})
            return httpx.Response(200, json={"data": [{"id": "first"}], "last_id": "first", "has_more": True})
        expected = {"system": "Keep IDs\n\nUse Cyrillic", "model": MODEL, "messages": TURNS}
        if request.url.path.endswith("count_tokens"):
            assert json.loads(request.content) == expected
            return httpx.Response(200, json={"input_tokens": 19})
        assert json.loads(request.content) == {**expected, "max_tokens": 32, "stream": False}
        parts = [
            {"type": "thinking", "thinking": "private"},
            {"type": "text", "text": "00001 + "},
            {"type": "redacted_thinking"},
            {"type": "text", "text": "03301: 40,00 EUR"},
        ]
        usage = {"input_tokens": 7, "output_tokens": 2, "cache_read_input_tokens": 9,
                 "cache_creation_input_tokens": 3, "cache_creation": {"ephemeral_5m_input_tokens": 3}}
        return httpx.Response(200, json=message(content=parts, usage=usage))

    offline(respond)
    provider = AnthropicProvider(base_url=BASE + "/", max_context=100_000)
    assert isinstance(provider, Provider)
    assert KEY not in repr(provider)
    assert provider.capabilities().default_model == MODEL
    assert provider.capabilities().max_context == 100_000
    assert not provider.capabilities().streaming and not provider.capabilities().function_calling
    turns = [{"role": "system", "content": "Keep IDs"}, {"role": "developer", "content": "Use Cyrillic"}, *TURNS]
    with SyncChatClient(provider) as client:
        assert client.list_models() == [
            {"id": "first", "owned_by": "anthropic"}, {"id": MODEL, "owned_by": "anthropic"}
        ]
        assert client.count_tokens(turns) == 19
        result = client.complete(turns, max_tokens=32, temperature=0.1)
        assert result.content == "00001 + 03301: 40,00 EUR"
        assert result.finish_reason == "stop"
        assert result.usage == {"prompt_tokens": 19, "completion_tokens": 2, "total_tokens": 21}
        assert (client.calls, client.usage_in, client.usage_out) == (1, 19, 2)
    assert requests == [
        ("GET", BASE + "/models"), ("GET", BASE + "/models?after_id=first"),
        ("POST", BASE + "/messages/count_tokens"), ("POST", BASE + "/messages"),
    ]


def test_reject_unsafe_origins_and_missing_credentials(monkeypatch):
    for url in ("http://api.anthropic.com/v1", BASE + "?secret=" + KEY, BASE + "/other",
                "https://gateway.invalid/v1", "https://api.anthropic.com:444/v1"):
        with pytest.raises(ProviderNotConfigured) as error:
            AnthropicProvider(base_url=url)
        assert KEY not in str(error.value)
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    monkeypatch.setenv("GIGAFORGE_OPENAI_API_KEY", KEY)
    monkeypatch.delenv("GIGAFORGE_ANTHROPIC_API_KEY")
    with pytest.raises(ProviderNotConfigured):
        AnthropicProvider()
    with pytest.raises(ProviderNotConfigured):
        AnthropicProvider(api_key=KEY, model="")


def test_client_auth_and_redirects_never_propagate():
    requests = []

    def respond(request):
        requests.append(str(request.url))
        assert not {"authorization", "cookie"} & set(request.headers)
        assert request.headers["x-api-key"] == KEY
        return httpx.Response(307, headers={"location": "https://other.invalid/" + KEY}, text=KEY)

    async def run():
        async with httpx.AsyncClient(
            follow_redirects=True, transport=httpx.MockTransport(respond),
            auth=("other", "other"), headers={"Authorization": "Bearer other"},
            cookies={"client": "other"}, params={"query": "other"},
        ) as http:
            p = AnthropicProvider(http_client=http)
            for call in (p.chat(TURNS), p.list_models(), p.count_tokens(TURNS)):
                with pytest.raises(GigaForgeError) as error:
                    await call
                assert error.value.status == 307 and not error.value.retryable
                assert KEY not in str(error.value.to_dict())
            await p.aclose()
            assert not http.is_closed
            with pytest.raises(ProviderError, match="closed"):
                await p.chat(TURNS)

    asyncio.run(run())
    assert requests == [BASE + "/messages", BASE + "/models", BASE + "/messages/count_tokens"]


@pytest.mark.parametrize(("status", "error"), [
    (401, AuthError), (403, AuthError), (429, RateLimitError), (200, ProviderError),
    ("timeout", RequestTimeout), ("network", NetworkError),
])
def test_sanitized_typed_failure(offline, status, error):
    def respond(request):
        if status == "timeout":
            raise httpx.ReadTimeout(KEY, request=request)
        if status == "network":
            raise httpx.ConnectError(KEY, request=request)
        return httpx.Response(status, content=KEY, headers={"retry-after": "9"})

    offline(respond)
    with SyncChatClient(AnthropicProvider()) as client, pytest.raises(error) as failure:
        client.complete(TURNS)
    assert KEY not in str(failure.value.to_dict())
    assert (client.calls, client.usage_in, client.usage_out) == (1, 0, 0)
    if status == 429:
        assert failure.value.retry_after == 9
    if status in (401, 403):
        assert not failure.value.retryable


@pytest.mark.parametrize("data", [
    message(stop_reason="max_tokens"), message(stop_reason="refusal"), message(stop_reason="tool_use"),
    message(stop_reason="pause_turn"), message(stop_reason="model_context_window_exceeded"),
    message(usage={"input_tokens": True, "output_tokens": 1}),
    message(content=[{"type": "thinking", "thinking": "private"}]),
    message(content=[{"type": "text", "text": "partial"}, {"type": "tool_use"}]),
])
def test_incomplete_or_invalid_turn_fails_closed(offline, data):
    offline(lambda req: httpx.Response(200, json=data))
    with SyncChatClient(AnthropicProvider()) as client, pytest.raises(ProviderError):
        client.complete(TURNS)


def test_unsupported_features_rejected_before_io(offline):
    offline(lambda req: pytest.fail("unexpected HTTP call"))
    p = AnthropicProvider()
    with pytest.raises(NotImplementedError):
        p.stream_chat(TURNS)
    with SyncChatClient(p) as client:
        for kwargs in ({"functions": []}, {"function_name_hint": "x"}, {"stream": True}):
            with pytest.raises(NotImplementedError):
                client.complete(TURNS, **kwargs)
        with pytest.raises(ProviderError):
            client.complete(TURNS, max_tokens=0)
        with pytest.raises(ProviderError):
            client.complete([{"role": "user", "content": [{"type": "image"}]}])


def test_schema_formats_do_not_narrow_tool_arguments(offline):
    payloads = []

    def respond(req):
        payloads.append(json.loads(req.content))
        return httpx.Response(200, json=message())

    offline(respond)
    closed = {"type": "object", "properties": {"x": {"type": "string"}}, "additionalProperties": False}
    with SyncChatClient(AnthropicProvider()) as client:
        client.complete(TURNS, response_format={"type": "json_schema", "schema": closed})
        client.complete(TURNS, response_format=plan_response_format())
    assert payloads[0]["output_config"]["format"] == {"type": "json_schema", "schema": closed}
    assert "output_config" not in payloads[1] and '"args": {"type": "object"}' in payloads[1]["system"]
    assert all("response_format" not in p and p["max_tokens"] == 4096 for p in payloads)


def test_ledger_admits_each_request_and_accounts_for_invalid_answers(monkeypatch, tmp_path, offline):
    payload = {"model": MODEL, "messages": TURNS, "stream": False, "max_tokens": 50}
    units = allocation_units(payload)
    budget = EnergyBudget.initialize(tmp_path / "ledger.sqlite", units)
    monkeypatch.setenv(PATH_ENV, str(budget.path))
    monkeypatch.setenv(ID_ENV, budget.identity)
    calls = []

    def respond(req):
        calls.append(json.loads(req.content))
        assert budget.summary()["pending_attempts"] == 1
        usage = {"input_tokens": units + 1, "output_tokens": 2, "cache_read_input_tokens": 7}
        return httpx.Response(200, json=message(stop_reason="max_tokens", usage=usage))

    offline(respond)
    with SyncChatClient(AnthropicProvider()) as client:
        assert client.count_tokens(TURNS) is None
        with pytest.raises(BudgetExceeded):
            client.complete(TURNS)
        with pytest.raises(ProviderError):
            client.complete(TURNS, max_tokens=50)
        with pytest.raises(BudgetExceeded):
            client.complete(TURNS, max_tokens=50)
    assert calls == [payload]
    assert budget.summary()["overdrawn"] == 10
    assert budget.summary()["pending_attempts"] == budget.summary()["unknown_attempts"] == 0


def test_transport_uses_verified_ca_override_and_rejects_bad_bundle(monkeypatch, tmp_path):
    import ssl

    import certifi

    monkeypatch.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    monkeypatch.setenv("GIGAFORGE_CA_CERT", certifi.where())
    original = httpx.AsyncClient.__init__

    def init(client, **kwargs):
        context = kwargs["verify"]
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        assert context.cert_store_stats()["x509_ca"] > 0
        transport = httpx.MockTransport(lambda req: httpx.Response(200, json=message()))
        original(client, **kwargs, transport=transport)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
    with SyncChatClient(AnthropicProvider()) as client:
        assert client.complete(TURNS).content == "pong"

    bad_ca = tmp_path / "synthetic-bundle.pem"
    bad_ca.write_text("invalid PEM file", encoding="ascii")
    monkeypatch.setenv("GIGAFORGE_CA_CERT", str(bad_ca))
    with pytest.raises(ProviderNotConfigured, match="GIGAFORGE_CA_CERT") as error:
        AnthropicProvider()
    assert str(bad_ca) not in str(error.value)
