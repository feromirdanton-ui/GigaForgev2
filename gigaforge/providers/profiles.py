"""Provider-specific, immutable runtime selections. No network or file access.

Only the custom profile accepts an arbitrary OpenAI-compatible base URL. A
named profile's key must never be repurposed as credentials for a gateway.
"""
from __future__ import annotations

import ipaddress
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from gigaforge.providers.base import ProviderNotConfigured


@dataclass(frozen=True)
class ProviderPreset:
    provider: str
    label: str
    base_url: str
    protocol: str
    needs_key: bool

    @property
    def key_env(self) -> str:
        if self.provider == "giga":
            return "GIGAFORGE_AUTH_KEY"
        return f"GIGAFORGE_{self.provider.upper()}_API_KEY"


@dataclass(frozen=True)
class ProviderProfile(ProviderPreset):
    model: str
    api_key: str = field(repr=False)
    transport: str = ""

    @property
    def has_key(self) -> bool:
        return bool(self.api_key)


PROVIDER_PRESETS = (
    ProviderPreset("giga", "GigaChat", "https://api.giga.chat/v1", "giga", True),
    ProviderPreset("openai", "OpenAI", "https://api.openai.com/v1", "openai", True),
    ProviderPreset("anthropic", "Anthropic", "https://api.anthropic.com/v1", "anthropic", True),
    ProviderPreset("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "openai", True),
    ProviderPreset("deepseek", "DeepSeek", "https://api.deepseek.com", "openai", True),
    ProviderPreset("groq", "Groq", "https://api.groq.com/openai/v1", "openai", True),
    ProviderPreset("mistral", "Mistral", "https://api.mistral.ai/v1", "openai", True),
    ProviderPreset("gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "openai", True),
    ProviderPreset("ollama", "Ollama", "http://127.0.0.1:11434/v1", "openai", False),
    ProviderPreset("lmstudio", "LM Studio", "http://127.0.0.1:1234/v1", "openai", False),
    ProviderPreset("custom", "Custom (OpenAI compatible)", "", "openai", True),
)
_PRESETS = {preset.provider: preset for preset in PROVIDER_PRESETS}
_GIGA_ALIASES = {"", "auto", "gigachat", "gigachat-sdk", "gigachat_sdk", "sdk"}
_INVALID_URL = "Invalid provider base URL; use HTTPS or keyless HTTP on loopback."


def validate_base_url(value: str, *, allow_loopback: bool = False) -> str:
    """Parse once, constrain the grammar, then use that exact canonical URL.

    No URL credentials, parameters, fragments, ambiguous authorities, encoded
    separators or dot segments. HTTP never relies on a DNS lookup for safety.
    """
    if not value or len(value) > 1024 or not re.fullmatch(r"[!-~]+", value):
        raise ProviderNotConfigured(_INVALID_URL)
    if any(char in value for char in "\\?#@%"):
        raise ProviderNotConfigured(_INVALID_URL)
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        port = parts.port
    except ValueError:
        raise ProviderNotConfigured(_INVALID_URL) from None
    if not host or port == 0:
        raise ProviderNotConfigured(_INVALID_URL)
    if ":" in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            raise ProviderNotConfigured(_INVALID_URL) from None
        authority = f"[{host}]"
    else:
        if len(host) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        ):
            raise ProviderNotConfigured(_INVALID_URL)
        authority = host
    suffix = f":{port}" if port is not None else ""
    if parts.netloc.lower() != authority + suffix:
        raise ProviderNotConfigured(_INVALID_URL)
    if parts.scheme == "http" and allow_loopback and host in {"127.0.0.1", "::1", "localhost"}:
        if host == "localhost":
            authority = "127.0.0.1"
    elif parts.scheme != "https":
        raise ProviderNotConfigured(_INVALID_URL)
    if not re.fullmatch(r"(?:/[a-zA-Z0-9_.:~-]+)*/?", parts.path):
        raise ProviderNotConfigured(_INVALID_URL)
    if any(part in {".", ".."} for part in parts.path.split("/")):
        raise ProviderNotConfigured(_INVALID_URL)
    path = parts.path.rstrip("/")
    return f"{parts.scheme}://{authority}{suffix}{path}"


def resolve_profile(
    provider: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    base_url: str | None = None,
    model: str | None = None,
    api_key: str | None = None,
    require_ready: bool = True,
) -> ProviderProfile:
    """Resolve one provider without cross-provider fallback or network probes.

    Missing fields are read only from the selected provider's namespace.
    Pass empty strings to avoid reading the environment for those fields.
    The non-ready form supports offline setup and keyless diagnostics; it
    never relaxes validation of supplied values.
    """
    source = os.environ if env is None else env
    selected = source.get("GIGAFORGE_PROVIDER", "auto") if provider is None else provider
    selected = selected.strip().lower()
    name = "giga" if selected in _GIGA_ALIASES else selected
    preset = _PRESETS.get(name)
    if preset is None:
        raise ProviderNotConfigured("Unknown provider. Select a supported GIGAFORGE_PROVIDER.")
    giga = name == "giga"
    prefix = "GIGAFORGE_" if giga else f"GIGAFORGE_{name.upper()}_"
    env_url = source.get(prefix + "BASE_URL", "")
    url = (env_url if base_url is None else base_url) or preset.base_url
    if url:
        url = validate_base_url(url, allow_loopback=name in {"custom", "ollama", "lmstudio"})
        if name not in {"custom", "giga"} and url != preset.base_url:
            raise ProviderNotConfigured("Preset endpoint is fixed. Use custom with a separate key for a gateway.")
    elif require_ready:
        raise ProviderNotConfigured(f"{prefix}BASE_URL is required")

    key = source.get(preset.key_env, "") if api_key is None else api_key
    if key and (len(key) > 8192 or not re.fullmatch(r"[ -~]+" if giga else r"[!-~]+", key)):
        raise ProviderNotConfigured(f"Invalid {preset.key_env}")
    if key and name == "custom" and api_key is None and base_url is not None:
        if not env_url or validate_base_url(env_url, allow_loopback=True) != url:
            raise ProviderNotConfigured("Custom endpoint changed. Configure its own API key explicitly.")
    needs_key = not url.startswith("http://")
    if key and not needs_key:
        raise ProviderNotConfigured("HTTP loopback providers must not receive API keys")
    if require_ready and needs_key and not key.strip():
        raise ProviderNotConfigured(f"{preset.key_env} is required")
    if model is None:
        model = source.get("GIGAFORGE_MODEL_CODE", "GigaChat-2-Pro") if giga else source.get(prefix + "MODEL", "")
    if model and not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9._+:/@-]{0,255}", model):
        raise ProviderNotConfigured("Invalid provider model ID")
    if require_ready and not model:
        raise ProviderNotConfigured(f"{prefix}MODEL is required")
    if len(key) >= 8 and (key in url or key in model):
        raise ProviderNotConfigured("Do not put credentials in the base URL or model ID")
    return ProviderProfile(
        provider=name, label=preset.label, protocol=preset.protocol, base_url=url,
        needs_key=needs_key, model=model, api_key=key, transport=selected or "auto",
    )


def profile_env(profile: ProviderProfile) -> dict[str, str]:
    """Only non-credential fields suitable for persistence by a UI."""
    updates = {"GIGAFORGE_PROVIDER": profile.provider}
    if profile.provider != "giga":
        prefix = f"GIGAFORGE_{profile.provider.upper()}_"
        updates[prefix + "BASE_URL"] = profile.base_url
        updates[prefix + "MODEL"] = profile.model
    return updates
