"""Provider boundary contracts. Only HTTP and the goal's author run are synthetic."""
from __future__ import annotations

import asyncio
import json
import ssl
from unittest.mock import Mock

import httpx
import pytest
from typer.testing import CliRunner

from gigaforge import runtime
from gigaforge.agents.schemas import plan_response_format
from gigaforge.cli import app
from gigaforge.cli.app import state
from gigaforge.client.errors import AuthError, NetworkError, UpstreamError
from gigaforge.config import get_settings
from gigaforge.desktop.context import AppContext
from gigaforge.providers import registry
from gigaforge.providers.base import ProviderError, ProviderNotConfigured
from gigaforge.providers.openai_compat import OpenAICompatProvider
from gigaforge.providers.profiles import PROVIDER_PRESETS, profile_env, resolve_profile


KEY = "synthetic-only-bearer"
URL = "https://gateway.invalid/service/v1"
MODEL = "local-org/demo-model:7b"
TURNS = [{"role": "user", "content": "Describe the layout"}]
PRESETS = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com",
    "groq": "https://api.groq.com/openai/v1",
    "mistral": "https://api.mistral.ai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "lmstudio": "http://127.0.0.1:1234/v1",
    "ollama": "http://127.0.0.1:11434/v1",
    "custom": URL,
    "anthropic": "https://api.anthropic.com/v1",
}


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    for key in ("REACT", "SUBAGENT", "GOAL"):
        monkeypatch.delenv(f"GIGAFORGE_{key}_ENGINE", raising=False)
    monkeypatch.setenv("GIGAFORGE_PROVIDER", "giga")
    monkeypatch.setenv("GIGAFORGE_AUTH_KEY", "")
    monkeypatch.setenv("GIGAFORGE_CA_CERT", "")
    monkeypatch.setenv("GIGAFORGE_TLS_VERIFY_OFF", "0")
    for item in PROVIDER_PRESETS:
        if item.provider != "giga":
            monkeypatch.delenv(item.key_env, raising=False)
            for suffix in ("BASE_URL", "MODEL", "MAX_CONTEXT"):
                monkeypatch.delenv(f"GIGAFORGE_{item.provider.upper()}_{suffix}", raising=False)
    monkeypatch.setattr(registry, "_singleton", None)
    monkeypatch.setattr(registry, "_giga_client_holder", [])
    monkeypatch.setattr(runtime, "TokenProvider", lambda *_: pytest.fail("unexpected OAuth initialization"))
    monkeypatch.setitem(state, "runtime", None)
    get_settings.cache_clear()
    yield
    if state.get("runtime"):
        state["runtime"].aclose()
    get_settings.cache_clear()


def _configure(monkeypatch, name="custom"):
    prefix = "GIGAFORGE_" + name.upper() + "_"
    monkeypatch.setenv("GIGAFORGE_PROVIDER", name)
    monkeypatch.setenv(prefix + "MODEL", MODEL)
    if name == "custom":
        monkeypatch.setenv(prefix + "BASE_URL", URL + "/")
    if name not in ("lmstudio", "ollama"):
        monkeypatch.setenv(prefix + "API_KEY", KEY)


def _answer(request):
    if request.url.path.endswith("/messages"):
        return httpx.Response(200, json={
            "type": "message", "role": "assistant", "stop_reason": "end_turn",
            "content": [{"type": "text", "text": "answer"}],
            "usage": {"input_tokens": 7, "output_tokens": 1},
        })
    return httpx.Response(200, json={
        "choices": [{"message": {"content": "answer"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 1, "total_tokens": 8},
    })


@pytest.fixture
def wire(monkeypatch):
    calls = []
    clients = []
    init = httpx.AsyncClient.__init__

    def respond(request):
        calls.append(request)
        return _answer(request)

    def offline_init(client, *args, **kwargs):
        assert kwargs["trust_env"] is kwargs["follow_redirects"] is False
        assert kwargs["verify"] is True or kwargs["verify"].verify_mode == ssl.CERT_REQUIRED
        init(client, *args, **kwargs, transport=httpx.MockTransport(respond))
        clients.append(client)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", offline_init)
    yield calls
    assert all(c.is_closed for c in clients)


@pytest.mark.parametrize("name,endpoint", PRESETS.items())
def test_every_external_profile_uses_only_its_own_model_origin_and_auth(monkeypatch, tmp_path, wire, name, endpoint):
    _configure(monkeypatch, name)
    monkeypatch.setenv("GIGAFORGE_AUTH_KEY", "not-the-selected-provider")
    monkeypatch.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    with runtime.build_runtime(repo_root=tmp_path, require_provider=True) as rt:
        assert not wire  # Explicit model, no automatic /models probe.
        assert rt.raw_client is rt.token_provider is None
        assert rt.provider_name == rt.describe()["provider"] == name
        assert rt.provider_profile.key_env == f"GIGAFORGE_{name.upper()}_API_KEY"
        assert KEY not in repr(rt.provider_profile) + repr(rt.settings) + json.dumps(rt.describe())
        assert KEY not in json.dumps(profile_env(rt.provider_profile))
        assert not rt.client.capabilities().streaming and not rt.client.capabilities().function_calling
        assert rt.pipeline.router.route("code").candidates == (MODEL,)
        assert rt.pipeline.router.route("new-phase").model == MODEL
        assert all(route.model == MODEL and not route.fallbacks for route in rt.core_config.routes.values())
        assert rt.pipeline.router.complete("code", TURNS, max_tokens=50).content == "answer"
    request, = wire
    assert request.method == "POST"
    assert str(request.url) == endpoint + ("/messages" if name == "anthropic" else "/chat/completions")
    assert json.loads(request.content)["model"] == MODEL
    assert "not-the-selected-provider" not in repr(dict(request.headers))
    if name == "anthropic":
        assert request.headers["x-api-key"] == KEY and "authorization" not in request.headers
    elif endpoint.startswith("http:"):
        assert not ({"authorization", "cookie", "x-api-key"} & request.headers.keys())
    else:
        assert request.headers["authorization"] == "Bearer " + KEY


def test_cli_chat_uses_selected_gateway_instead_of_giga_defaults(monkeypatch, wire):
    _configure(monkeypatch)
    result = CliRunner().invoke(app, ["chat", "--json", "-m", "Describe the layout"])
    assert result.exit_code == 0, result.output
    assert KEY not in result.output
    assert json.loads(result.stdout.splitlines()[-1])["text"] == "answer"
    request, = wire
    assert str(request.url) == URL + "/chat/completions"
    assert json.loads(request.content)["model"] == MODEL


def test_first_setup_chat_agent_goal_and_workspace_rebuild_keep_the_window_profile(monkeypatch, tmp_path, wire):
    from gigaforge.core import langgraph_goal

    ctx = AppContext.create(repo_root=str(tmp_path))
    try:
        rt = ctx.runtime
        assert rt.offline and rt.pipeline.router is None
        original_scope = rt.pipeline._cache_scope()
        profile = rt.configure_provider("custom", base_url=URL, model=MODEL, api_key=KEY)
        assert not wire and rt.can_run and rt.provider_profile == profile
        assert rt.pipeline._cache_scope() != original_scope
        assert rt.chat_engine(search=False).handle("Describe the layout")[-1].text == "answer"

        # Change the ambient configuration after the window's explicit choice.
        _configure(monkeypatch, "openai")
        monkeypatch.setenv("GIGAFORGE_OPENAI_API_KEY", "different-profile")
        monkeypatch.setenv("GIGAFORGE_CUSTOM_BASE_URL", "https://elsewhere.invalid/v1")
        monkeypatch.setenv("GIGAFORGE_CUSTOM_API_KEY", "also-not-selected")
        assert rt.provider_name == "custom"
        target = tmp_path / "next"
        target.mkdir()
        (target / "layout.txt").write_text("demo", encoding="utf-8")
        ctx.switch_workspace(target)
        rt = ctx.runtime
        assert rt.provider_profile == profile and rt.can_run
        gate = Mock(return_value=False)

        # Do not execute a task, tool or verifier. Exercise the real selected
        # model route in each engine, including the isolated Goal runtime.
        def author(pipeline, **kwargs):
            assert kwargs["approve"] is gate
            assert pipeline.router.complete(
                "plan", TURNS, response_format=plan_response_format(), max_tokens=80,
            ).content == "answer"
            return {"status": "needs_attention", "accepted": False}

        def goal(pipeline, **kwargs):
            assert pipeline is not rt.pipeline
            assert pipeline.config.provider_scope == rt.core_config.provider_scope
            return author(pipeline, **kwargs)

        monkeypatch.setattr(rt.pipeline, "run", lambda prompt, **kw: author(rt.pipeline, **kw))
        monkeypatch.setattr(langgraph_goal, "run_goal_graph", goal)
        for mode in ("agent", "goal"):
            engine = rt.chat_engine(mode=mode)
            engine.backend.approve = gate
            outcome = engine.backend.run_blocking("Describe the layout")
            assert outcome["status"] == "needs_attention"
        assert len(wire) == 3
        for request in wire:
            assert str(request.url) == URL + "/chat/completions"
            assert request.headers["authorization"] == "Bearer " + KEY
            assert json.loads(request.content)["model"] == MODEL
        for request in wire[1:]:
            payload = json.loads(request.content)
            assert "response_format" not in payload  # no GigaChat-only schema envelope
            assert "steps" in payload["messages"][-1]["content"]
        assert TURNS == [{"role": "user", "content": "Describe the layout"}]
        rt.configure_provider("giga")
        assert rt.offline and rt.pipeline.client is rt.pipeline.router.client is None
        assert not rt.core_config.provider_scope
    finally:
        ctx.close()


@pytest.mark.parametrize("name", ["custom", "openai", "unknown"])
def test_missing_or_unknown_profile_cannot_fall_back_to_existing_giga_key(monkeypatch, tmp_path, wire, name):
    monkeypatch.setenv("GIGAFORGE_PROVIDER", name)
    monkeypatch.setenv("GIGAFORGE_AUTH_KEY", "giga-only")
    with runtime.build_runtime(repo_root=tmp_path) as rt:
        assert rt.offline and rt.provider_name == "none"
        assert "giga-only" not in repr(rt.describe())
    with pytest.raises(RuntimeError, match="no model provider"):
        runtime.build_runtime(repo_root=tmp_path, require_provider=True)
    with pytest.raises(ProviderNotConfigured):
        registry.default_registry().default()
    assert not wire


def test_failed_switch_is_atomic_and_model_selection_stays_pinned(monkeypatch, tmp_path, wire):
    _configure(monkeypatch)
    with runtime.build_runtime(repo_root=tmp_path, require_provider=True) as rt:
        old_client = rt.client
        prior_scope = rt.pipeline._cache_scope()
        with pytest.raises(ProviderNotConfigured):
            rt.configure_provider("openai", base_url="https://other.invalid", api_key=KEY, model=MODEL)
        with pytest.raises(ProviderNotConfigured):
            rt.configure_provider("custom", base_url="https://other.invalid", model=MODEL)
        assert rt.provider_name == "custom" and rt.client is old_client
        rt.set_model("new-model")
        assert rt.provider_profile.model == rt.pipeline.router.route("classify").model == "new-model"
        assert rt.pipeline._cache_scope() != prior_scope
        assert not rt.core_config.route_for("code").fallbacks
        assert not wire


@pytest.mark.parametrize("value", [
    "http://example.invalid/v1", "http://127.0.0.1.example.invalid/v1", "http://0.0.0.0/v1",
    "http://127.1/v1", "http://[::ffff:127.0.0.1]/v1", "http://[::2]/v1", "ftp://localhost/v1",
    "https://one.invalid/v1?key=hidden", "https://one.invalid#hidden", "https://user:hidden@one.invalid",
    "https://one.invalid:65536/v1", "https://one.invalid:/v1", "https://one.invalid/a/../b",
    "https://one.invalid/%2f", "https://one.invalid\\hidden", "https://one.invalid\nhidden",
    "https://one.invalid//v1", "https://one.invalid/" + KEY, "https://[::1]other.invalid/v1",
])
def test_reject_ambiguous_endpoints_and_hide_values(value):
    with pytest.raises(ProviderNotConfigured) as caught:
        resolve_profile("custom", env={}, api_key=KEY, base_url=value, model=MODEL)
    assert KEY not in str(caught.value) and "hidden" not in str(caught.value)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_loopback_requires_no_auth_and_never_uses_ambient_openai_or_giga_keys(host):
    url = f"http://{host}:8765/v1"
    env = {"GIGAFORGE_OPENAI_API_KEY": KEY, "GIGAFORGE_AUTH_KEY": KEY}
    profile = resolve_profile("custom", env=env, base_url=url, model=MODEL)
    assert not profile.has_key and not profile.needs_key
    assert profile.base_url == url.replace("localhost", "127.0.0.1")
    with pytest.raises(ProviderNotConfigured):
        resolve_profile("custom", env=env, base_url=url, model=MODEL, api_key=KEY)


def test_injected_client_cannot_inherit_auth_cookies_or_follow_redirects():
    calls = []

    def respond(request):
        calls.append(request)
        return httpx.Response(307, headers={"location": "https://elsewhere.invalid/" + KEY}, text=KEY)

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(respond), follow_redirects=True, auth=("name", KEY),
            headers={"Authorization": KEY}, cookies={"identity": KEY}, params={"secret": KEY},
        ) as client:
            provider = OpenAICompatProvider(base_url="http://127.0.0.1:1234/v1", model=MODEL, http_client=client)
            for response in (provider.chat(TURNS), provider.list_models()):
                with pytest.raises(UpstreamError) as caught:
                    await response
                assert caught.value.status == 307 and KEY not in str(caught.value)
            await provider.aclose()
            assert not client.is_closed

    asyncio.run(exercise())
    assert len(calls) == 2
    for request in calls:
        assert "authorization" not in request.headers and "cookie" not in request.headers
        assert request.url.host == "127.0.0.1" and not request.url.query


@pytest.mark.parametrize("status,error", [(401, AuthError), (422, UpstreamError), (200, ProviderError), (0, NetworkError)])
def test_bad_responses_do_not_echo_secrets_or_succeed(status, error):
    def respond(request):
        if not status:
            raise httpx.ReadError(KEY)
        return httpx.Response(status, json={"error": KEY})

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            p = OpenAICompatProvider(base_url=URL, api_key=KEY, model=MODEL, http_client=http)
            with pytest.raises(error) as caught:
                await p.chat(TURNS)
            assert KEY not in repr(caught.value) and KEY not in str(caught.value.to_dict())
            with pytest.raises(NotImplementedError):
                await p.chat(TURNS, functions=[])
            with pytest.raises(NotImplementedError):
                await p.chat(TURNS, stream=True)

    asyncio.run(exercise())


def test_custom_ca_and_invalid_bundle_never_disable_tls(monkeypatch, tmp_path):
    import certifi

    monkeypatch.setenv("GIGAFORGE_CA_CERT", certifi.where())
    monkeypatch.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    provider = OpenAICompatProvider(base_url=URL, api_key=KEY, model=MODEL)
    assert provider._verify.verify_mode == ssl.CERT_REQUIRED and provider._verify.check_hostname
    monkeypatch.setenv("GIGAFORGE_CA_CERT", str(tmp_path / "missing.pem"))
    with pytest.raises(ProviderNotConfigured):
        OpenAICompatProvider(base_url=URL, api_key=KEY, model=MODEL)
