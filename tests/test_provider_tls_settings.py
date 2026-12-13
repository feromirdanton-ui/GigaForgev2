"""TLS regressions checked with synthetic settings and no network."""

from __future__ import annotations

import asyncio
import sys
from types import SimpleNamespace

import pytest

from gigaforge.client.config import ClientConfig
from gigaforge.client.transport import RequestsTransport
from gigaforge.config import get_settings
from gigaforge.providers.gigachat_sdk_adapter import GigaChatSDKProvider
from gigaforge.runtime import client_config_from_settings


@pytest.fixture
def settings_env(monkeypatch):
    for name in ("GIGAFORGE_AUTH_KEY", "GIGAFORGE_CA_CERT", "GIGAFORGE_TLS_VERIFY_OFF"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_get_settings_and_client_verify_tls_by_default(settings_env):
    settings_env.setenv("GIGAFORGE_AUTH_KEY", "fixture-credential-not-for-network")
    settings = get_settings()
    cfg = client_config_from_settings(settings)
    assert settings.verify is True and cfg.tls_verify and ClientConfig().tls_verify
    for value in (settings, cfg):
        assert "fixture-credential-not-for-network" not in repr(value)


def test_same_ca_applies_to_async_and_sync_paths(settings_env, tmp_path):
    ca = str(tmp_path / "fixture-ca.pem")
    settings_env.setenv("GIGAFORGE_CA_CERT", ca)
    settings_env.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    settings = get_settings()
    assert settings.verify == ca
    assert client_config_from_settings(settings).ca_bundle == ca
    assert ClientConfig.from_env({"GF_CLIENT__CA_BUNDLE": ca}).ca_bundle == ca
    assert ClientConfig.from_env({"GIGAFORGE_CA_CERT": ca, "GF_CLIENT__CA_BUNDLE": "old"}).ca_bundle == ca


def test_explicit_development_opt_out_keeps_existing_behavior(settings_env):
    settings_env.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    assert get_settings().verify is False
    assert ClientConfig.from_env({"GIGAFORGE_TLS_VERIFY_OFF": "1"}).tls_verify is False


@pytest.mark.parametrize("ca, flag, expected", [("", True, True), ("ca.pem", False, "ca.pem")])
def test_requests_oauth_keeps_tls_and_does_not_follow_redirect(monkeypatch, ca, flag, expected):
    calls = []

    class Session:
        headers = {}

        def mount(self, *args):
            pass

        def request(self, *args, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(status_code=307, headers={"Location": "https://other.invalid"})

    fake = SimpleNamespace(Session=Session, adapters=SimpleNamespace(HTTPAdapter=lambda **_: object()))
    monkeypatch.setitem(sys.modules, "requests", fake)
    cfg = ClientConfig(ca_bundle=ca, tls_verify=flag)
    transport = RequestsTransport(cfg)
    reply = transport.request("POST", "https://fixture.invalid/oauth", headers={"authorization": "Basic FAKE"})
    assert reply.status == 307
    assert calls[0]["verify"] == expected
    assert calls[0]["allow_redirects"] is False


def test_sdk_provider_passes_app_ca_and_keeps_verification_on(monkeypatch):
    created = []
    provider = GigaChatSDKProvider(credentials="fixture", verify_ssl=False, ca_bundle="ca.pem")

    def build(**kwargs):
        created.append(kwargs)
        return object()

    monkeypatch.setattr(provider, "_sdk", lambda: SimpleNamespace(GigaChatAsyncClient=build))

    async def probe():
        provider._ensure_client()

    asyncio.run(probe())
    assert created[0]["ca_bundle_file"] == "ca.pem"
    assert created[0]["verify_ssl_certs"] is True


def test_cli_auth_failure_does_not_print_provider_body_or_suggest_insecure_tls(monkeypatch):
    from typer.testing import CliRunner

    from gigaforge.cli.app import app
    from gigaforge.client.errors import AuthError

    def reject():
        raise AuthError("credential-from-upstream-body", status=401)

    runtime = SimpleNamespace(token_provider=SimpleNamespace(get_token=reject), aclose=lambda: None)
    monkeypatch.setattr("gigaforge.runtime.build_runtime", lambda **_: runtime)
    result = CliRunner().invoke(app, ["smoke"])
    assert result.exit_code == 3
    assert "HTTP 401" in result.output and "GIGAFORGE_CA_CERT" in result.output
    assert "credential-from-upstream-body" not in result.output
    assert "GIGAFORGE_TLS_VERIFY_OFF" not in result.output


def test_async_client_uses_verified_context_with_explicit_bundle(settings_env, monkeypatch):
    import ssl

    from certifi import where

    from gigaforge.client.giga_client import GigaClient

    settings_env.setenv("GIGAFORGE_CA_CERT", where())
    settings_env.setenv("GIGAFORGE_TLS_VERIFY_OFF", "1")
    supplied = []
    monkeypatch.setattr("httpx.AsyncClient", lambda **kw: supplied.append(kw) or object())
    GigaClient(token_provider=object(), ratelimiter=object(), settings=get_settings())
    context = supplied[0]["verify"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert context.get_ca_certs()
