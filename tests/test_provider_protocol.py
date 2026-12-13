"""Offline CLI and adapter contracts. Only the HTTP boundaries are synthetic."""

from __future__ import annotations

import json
from uuid import UUID

import httpx
import pytest
from typer.testing import CliRunner

from gigaforge import runtime_dependencies
from gigaforge.cli import app
from gigaforge.client import transport
from gigaforge.client.errors import UpstreamError
from gigaforge.config import get_settings
from gigaforge.core.sync_adapter import SyncChatClient
from gigaforge.providers import registry
from gigaforge.providers.base import ProviderError
from gigaforge.providers.openai_compat import OpenAICompatProvider

MODEL = {"id": "test-model", "owned_by": "fixture"}
USAGE = {"prompt_tokens": 7, "completion_tokens": 1, "total_tokens": 8}


def completion(content):
    return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": USAGE}


@pytest.fixture
def mock_http(monkeypatch):
    """Keep normal client ownership/cleanup but replace every async network transport."""
    clients = []
    init = httpx.AsyncClient.__init__

    def install(handler):
        def offline_init(client, *args, **kwargs):
            kwargs.update(transport=httpx.MockTransport(handler), trust_env=False)
            init(client, *args, **kwargs)
            clients.append(client)

        monkeypatch.setattr(httpx.AsyncClient, "__init__", offline_init)

    yield install
    assert clients and all(client.is_closed for client in clients)


@pytest.fixture
def giga_cli(monkeypatch, tmp_path, mock_http):
    """Exercise the actual Typer → runtime → sync adapter → client path."""
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "GIGAFORGE_RUNTIME_PROFILE": "native",
        "GIGAFORGE_PROVIDER": "giga",
        "GIGAFORGE_AUTH_KEY": "Basic synthetic-credential",
        "GIGAFORGE_AUTH_URL": "https://auth.invalid/oauth",
        "GIGAFORGE_BASE_URL": "https://api.invalid/v1",
        "GIGAFORGE_SCOPE": "fixture",
        "GIGAFORGE_TLS_VERIFY_OFF": "0",
        "GIGAFORGE_CA_CERT": "",
        "GIGAFORGE_SKIP_MODEL_PROBE": "1",
        "GF_CORE__CHEAP_MODEL": MODEL["id"],
    }.items():
        monkeypatch.setenv(name, value)

    monkeypatch.setattr(registry, "_singleton", None)
    monkeypatch.setattr(registry, "_giga_client_holder", [])
    monkeypatch.setattr(runtime_dependencies, "_install", lambda *a, **k: pytest.fail("installer"))
    get_settings.cache_clear()

    statuses = []
    events = []
    ids = set()
    chats = []

    def next_status(stage):
        events.append(stage)
        if not statuses:
            pytest.fail(f"unexpected provider request: {stage}")
        return statuses.pop(0)

    class OAuth:
        def request(self, method, url, *, headers, data, **kwargs):
            uid = UUID(headers["RqUID"])
            assert uid not in ids
            ids.add(uid)
            assert (method, url) == ("POST", "https://auth.invalid/oauth")
            assert headers["Authorization"] == "Basic synthetic-credential"
            assert headers["Content-Type"] == "application/x-www-form-urlencoded"
            assert data == {"scope": "fixture"}
            status = next_status("oauth")
            token = {"access_token": f"synthetic-token-{len(ids)}", "expires_in": 1200}
            body = token if status == 200 else {"error": "scope denied"}
            return transport.Response(status=status, _body=json.dumps(body).encode())

    def respond(request):
        assert request.headers["Authorization"] == f"Bearer synthetic-token-{len(ids)}"
        if request.method == "GET":
            assert str(request.url) == "https://api.invalid/v1/models"
            status = next_status("models")
            body = {"data": [MODEL]}
        else:
            assert request.method == "POST"
            assert str(request.url) == "https://api.invalid/v1/chat/completions"
            status = next_status("chat")
            chats.append(json.loads(request.content))
            body = completion("pong")
        return httpx.Response(status, json=body if status == 200 else {"error": "rejected"})

    monkeypatch.setattr(transport, "RequestsTransport", lambda config: OAuth())
    mock_http(respond)

    def invoke(command, responses, expected_events, code=0):
        statuses.extend(responses)
        result = CliRunner().invoke(app, [command])
        assert result.exit_code == code, result.output
        assert events == expected_events.split(), result.output
        assert not statuses
        assert "synthetic-" not in result.output
        return result.output, chats

    yield invoke
    get_settings.cache_clear()


def test_models_never_sends_chat(giga_cli):
    output, _ = giga_cli("models", [200, 200], "oauth models")
    assert "test-model\tfixture" in output


@pytest.mark.parametrize("refresh", [False, True])
def test_smoke_sends_one_bounded_chat_and_only_replays_after_refresh(giga_cli, refresh):
    statuses = [200, 200] + ([401, 200] if refresh else []) + [200]
    expected = "oauth models chat" + (" oauth chat" if refresh else "")
    output, chats = giga_cli("smoke", statuses, expected)
    assert "chat ok: 'pong'" in output
    assert "'total_tokens': 8" in output
    assert chats == [
        {
            "model": MODEL["id"],
            "messages": [{"role": "user", "content": "Say 'pong' and nothing else."}],
            "stream": False,
            "temperature": 0.0,
            "max_tokens": 10,
        }
    ] * (2 if refresh else 1)


@pytest.mark.parametrize(
    ("responses", "events", "exit_code"),
    [
        ([403], "oauth", 3),
        ([200, 404], "oauth models", 1),
        ([200, 200, 422], "oauth models chat", 1),
        ([200, 200, 401, 200, 401], "oauth models chat oauth chat", 3),
    ],
)
def test_smoke_stops_at_failed_stage(giga_cli, responses, events, exit_code):
    output, _ = giga_cli("smoke", responses, events, exit_code)
    assert "chat ok" not in output
    assert ("auth error" if exit_code == 3 else "upstream error") in output


def compat_client():
    return SyncChatClient(
        OpenAICompatProvider(
            base_url="https://compat.invalid/v1/", api_key="fixture-bearer", model=MODEL["id"]
        )
    )


def test_compatible_provider_sends_bearer_and_preserves_structured_content(mock_http):
    messages = [{"role": "user", "content": "Счёт № 00001, ред 03301: 40,00 EUR"}]
    fmt = {"type": "json_object"}
    calls = []

    def respond(request):
        calls.append((request.method, str(request.url)))
        assert request.headers["Authorization"] == "Bearer fixture-bearer"
        if request.method == "GET":
            return httpx.Response(200, json={"data": [MODEL]})
        assert json.loads(request.content) == {
            "model": MODEL["id"],
            "messages": messages,
            "response_format": fmt,
            "temperature": 0.0,
            "max_tokens": 32,
        }
        parts = [{"text": '{"номера":["00001","03301"],'}, {"text": '"сума":"40,00 EUR"}'}]
        return httpx.Response(200, json=completion(parts))

    mock_http(respond)
    with compat_client() as client:
        assert client.list_models() == [MODEL]
        result = client.complete(messages, temperature=0.0, max_tokens=32, response_format=fmt)
        assert json.loads(result.content) == {"номера": ["00001", "03301"], "сума": "40,00 EUR"}
        assert (client.calls, client.usage_in, client.usage_out) == (1, 7, 1)
    assert calls == [
        ("GET", "https://compat.invalid/v1/models"),
        ("POST", "https://compat.invalid/v1/chat/completions"),
    ]


@pytest.mark.parametrize(("status", "error"), [(200, ProviderError), (429, UpstreamError)])
def test_compatible_provider_rejects_bad_responses_without_counting_usage(mock_http, status, error):
    mock_http(lambda request: httpx.Response(status, content=b"not JSON"))
    with compat_client() as client:
        with pytest.raises(error):
            client.complete([{"role": "user", "content": "ping"}])
        assert (client.calls, client.usage_in, client.usage_out) == (1, 0, 0)


def test_keyless_probe_ignores_dev_tls_off_and_never_authenticates(monkeypatch, tmp_path):
    import ssl

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIGAFORGE_AUTH_KEY", "synthetic-secret")
    monkeypatch.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    monkeypatch.setenv("GIGAFORGE_AUTH_URL", "https://auth.invalid/oauth")
    monkeypatch.setenv("GIGAFORGE_BASE_URL", "https://api.invalid/v1")
    monkeypatch.delenv("GIGAFORGE_CA_CERT", raising=False)
    calls = []

    def respond(request):
        assert request.method == "HEAD"
        assert not {"authorization", "proxy-authorization", "cookie"} & set(request.headers)
        calls.append(str(request.url))
        if request.url.host == "auth.invalid":
            # Never follow this redirect, accept its cookies, or display its target.
            return httpx.Response(302, headers={"location": "https://other.invalid/private",
                                                "set-cookie": "trace=synthetic-secret"})
        return httpx.Response(401, content=b"synthetic-secret")

    init = httpx.Client.__init__

    def guarded_init(self, *args, **kwargs):
        assert kwargs["verify"].verify_mode == ssl.CERT_REQUIRED
        assert kwargs["verify"].check_hostname
        assert kwargs["trust_env"] is kwargs["follow_redirects"] is False
        init(self, *args, **kwargs, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx.Client, "__init__", guarded_init)
    get_settings.cache_clear()
    try:
        probe = CliRunner().invoke(app, ["smoke", "--probe"])
        blocked = CliRunner().invoke(app, ["smoke"])
    finally:
        get_settings.cache_clear()

    assert calls == ["https://auth.invalid/oauth", "https://api.invalid/v1/models"]
    assert probe.exit_code == 1
    assert "redirect not followed (HTTP 302)" in probe.output
    assert "models: reachable (HTTP 401)" in probe.output
    assert "synthetic-secret" not in probe.output and "other.invalid" not in probe.output
    assert blocked.exit_code == 3 and "requires certificate verification" in blocked.output


@pytest.mark.parametrize("bad_url", [
    "http://auth.invalid/oauth",
    "https://user:synthetic-secret@auth.invalid/oauth",
    "https://auth.invalid/oauth?secret=synthetic-secret",
    "https://auth.invalid:99999/oauth",
])
def test_probe_rejects_bad_endpoint_before_io(monkeypatch, bad_url):
    monkeypatch.setenv("GIGAFORGE_AUTH_URL", bad_url)
    monkeypatch.setattr(httpx.Client, "__init__", lambda *a, **k: pytest.fail("unexpected client"))
    get_settings.cache_clear()
    try:
        probe = CliRunner().invoke(app, ["smoke", "--probe"])
        live = CliRunner().invoke(app, ["smoke"])
    finally:
        get_settings.cache_clear()

    assert probe.exit_code == 1 and "invalid HTTPS endpoint" in probe.output
    assert live.exit_code == 3 and "config error" in live.output
    assert "synthetic-secret" not in (live.output + probe.output)


def test_typed_certificate_error_is_distinct_from_upstream_failure(monkeypatch):
    import ssl

    def respond(request):
        if request.url.host == "auth.invalid":
            try:
                raise ssl.SSLCertVerificationError("local-path-and-synthetic-secret")
            except ssl.SSLCertVerificationError as exc:
                raise httpx.ConnectError("synthetic-secret", request=request) from exc
        return httpx.Response(503, content=b"synthetic-secret")

    init = httpx.Client.__init__
    monkeypatch.setattr(httpx.Client, "__init__", lambda self, *a, **k: init(
        self, *a, **k, transport=httpx.MockTransport(respond)))
    monkeypatch.setenv("GIGAFORGE_AUTH_URL", "https://auth.invalid/oauth")
    monkeypatch.setenv("GIGAFORGE_BASE_URL", "https://api.invalid/v1")
    monkeypatch.delenv("GIGAFORGE_CA_CERT", raising=False)
    get_settings.cache_clear()
    try:
        result = CliRunner().invoke(app, ["smoke", "--probe"])
    finally:
        get_settings.cache_clear()

    assert result.exit_code == 1
    assert "OAuth: certificate verification failed" in result.output
    assert "models: upstream unavailable (HTTP 503)" in result.output
    assert "GIGAFORGE_CA_CERT" in result.output and "synthetic-secret" not in result.output


def _custom_profile(monkeypatch, *, base="https://gateway.invalid/v1", key=""):
    monkeypatch.setenv("GIGAFORGE_PROVIDER", "custom")
    monkeypatch.setenv("GIGAFORGE_CUSTOM_BASE_URL", base)
    monkeypatch.setenv("GIGAFORGE_CUSTOM_MODEL", "fixture/chat")
    monkeypatch.setenv("GIGAFORGE_CUSTOM_API_KEY", key)


def test_provider_inventory_is_static_and_does_not_expose_configured_secrets(monkeypatch):
    from gigaforge import runtime

    _custom_profile(monkeypatch, key="synthetic-secret")
    monkeypatch.setattr(runtime, "build_runtime", lambda **kw: pytest.fail("runtime created"))
    monkeypatch.setattr(httpx.Client, "__init__", lambda *a, **k: pytest.fail("network transport"))
    monkeypatch.setattr(httpx.AsyncClient, "__init__", lambda *a, **k: pytest.fail("async network transport"))
    result = CliRunner().invoke(app, ["providers", "--json"])
    assert result.exit_code == 0, result.output
    info = json.loads(result.output)
    assert info["live"]["provider"] == "custom"
    assert info["live"]["status"] == "configured"
    assert info["live"]["network_checked"] is False
    assert {row["name"] for row in info["registry"]} >= {
        "giga", "openai", "custom", "openrouter", "groq", "deepseek", "mistral",
        "gemini", "ollama", "lmstudio", "anthropic",
    }
    assert "synthetic-secret" not in result.output and "gateway.invalid" not in result.output


def test_non_giga_catalog_probe_is_single_keyless_request(monkeypatch):
    import ssl

    from gigaforge import runtime

    _custom_profile(monkeypatch, base="http://127.0.0.1:1234/v1")
    monkeypatch.setattr(runtime, "build_runtime", lambda **kw: pytest.fail("runtime created"))
    monkeypatch.delenv("GIGAFORGE_CA_CERT", raising=False)
    calls = []

    def respond(request):
        calls.append((request.method, str(request.url)))
        assert not {"authorization", "cookie", "x-api-key"} & set(request.headers)
        return httpx.Response(405, content=b"should never display")

    init = httpx.Client.__init__

    def guarded(self, *args, **kwargs):
        assert kwargs["verify"].verify_mode == ssl.CERT_REQUIRED
        assert kwargs["follow_redirects"] is kwargs["trust_env"] is False
        return init(self, *args, **kwargs, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx.Client, "__init__", guarded)
    get_settings.cache_clear()
    try:
        result = CliRunner().invoke(app, ["smoke", "--probe"])
    finally:
        get_settings.cache_clear()
    assert result.exit_code == 0, result.output
    assert calls == [("HEAD", "http://127.0.0.1:1234/v1/models")]
    assert "models: reachable (HTTP 405)" in result.output and "OAuth" not in result.output
    assert "should never display" not in result.output


def test_chat_only_for_gateway_uses_configured_model_never_giga_oauth_or_models(monkeypatch):
    from types import SimpleNamespace
    from gigaforge import runtime

    _custom_profile(monkeypatch, key="synthetic-key-for-smoke")
    events = []

    def complete(messages, **kwargs):
        assert kwargs["model"] == "fixture/chat" and kwargs["max_tokens"] == 10
        assert messages == [{"role": "user", "content": "Say 'pong' and nothing else."}]
        events.append("chat")
        return SimpleNamespace(content="pong", usage={"total_tokens": 2, "arbitrary": 17})

    fake = SimpleNamespace(
        token_provider=None,
        client=SimpleNamespace(
            complete=complete,
            list_models=lambda: pytest.fail("chat-only should never list the catalog"),
        ),
        aclose=lambda: events.append("closed"),
    )
    monkeypatch.setattr(runtime, "build_runtime", lambda **kw: fake)
    result = CliRunner().invoke(app, ["smoke", "--chat-only"])
    assert result.exit_code == 0, result.output
    assert events == ["chat", "closed"]
    assert result.output.strip() == "[1/1] chat ok: 'pong' usage={'total_tokens': 2}"


def test_models_drops_terminal_control_sequences_and_closes_runtime(monkeypatch):
    from types import SimpleNamespace
    from gigaforge import runtime

    calls = []

    def build(**kwargs):
        assert kwargs == {"require_provider": True, "probe_models": False}
        return SimpleNamespace(
            aclose=lambda: calls.append("closed"),
            client=SimpleNamespace(list_models=lambda: [
                {"id": "safe\nmodel", "owned_by": "fixture\r"},
                {"id": 123}, None,
            ]),
        )

    monkeypatch.setattr(runtime, "build_runtime", build)
    result = CliRunner().invoke(app, ["models"])
    assert result.exit_code == 0, result.output
    assert result.output == "safemodel\tfixture\n"
    assert calls == ["closed"]


@pytest.mark.parametrize(("provider", "base", "model"), [
    ("custom", "https://gateway.invalid/v1", "fixture/chat"),
    ("anthropic", "https://api.anthropic.com/v1", "claude-fixture"),
])
def test_selected_provider_composes_actual_runtime_for_models_and_smoke(
    monkeypatch, tmp_path, mock_http, provider, base, model,
):
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "GIGAFORGE_RUNTIME_PROFILE": "native",
        "GIGAFORGE_PROVIDER": provider,
        f"GIGAFORGE_{provider.upper()}_BASE_URL": base,
        f"GIGAFORGE_{provider.upper()}_API_KEY": "synthetic-routed-key",
        f"GIGAFORGE_{provider.upper()}_MODEL": model,
        "GIGAFORGE_AUTH_KEY": "synthetic-wrong-provider-secret",
        "GIGAFORGE_SKIP_MODEL_PROBE": "1",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    monkeypatch.setattr(transport, "RequestsTransport", lambda *_: pytest.fail("GigaChat OAuth used"))
    monkeypatch.setattr(registry, "_singleton", None)
    monkeypatch.setattr(registry, "_giga_client_holder", [])
    monkeypatch.setattr(runtime_dependencies, "_install", lambda *a, **k: pytest.fail("installer"))
    events = []
    output = {"type": "message", "role": "assistant", "stop_reason": "end_turn",
              "content": [{"type": "text", "text": "pong"}],
              "usage": {"input_tokens": 7, "output_tokens": 1}}

    def respond(request):
        events.append((request.method, str(request.url)))
        headers = request.headers
        if provider == "anthropic":
            assert headers["x-api-key"] == "synthetic-routed-key"
            assert "authorization" not in headers and headers["anthropic-version"]
        else:
            assert headers["Authorization"] == "Bearer synthetic-routed-key"
            assert "x-api-key" not in headers
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": model, "display_name": model,
                                                      "owned_by": "fixture"}], "has_more": False})
        sent = json.loads(request.content)
        assert sent["model"] == model and sent["max_tokens"] == 10
        assert sent["messages"] == [{"role": "user", "content": "Say 'pong' and nothing else."}]
        return httpx.Response(200, json=output if provider == "anthropic" else completion("pong"))

    mock_http(respond)
    try:
        catalog = CliRunner().invoke(app, ["models"])
        smoke = CliRunner().invoke(app, ["smoke"])
    finally:
        get_settings.cache_clear()
    assert catalog.exit_code == smoke.exit_code == 0, (catalog.output, smoke.output)
    assert model in catalog.output and "[2/2] chat ok: 'pong'" in smoke.output
    assert "OAuth" not in smoke.output and "synthetic" not in (catalog.output + smoke.output)
    endpoint = "/messages" if provider == "anthropic" else "/chat/completions"
    assert events == [("GET", base + "/models"), ("GET", base + "/models"), ("POST", base + endpoint)]
