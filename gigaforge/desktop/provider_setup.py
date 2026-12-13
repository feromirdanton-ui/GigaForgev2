"""Public Qt provider metadata and validation; no network, storage or secret fields."""

from __future__ import annotations

import os

from gigaforge.providers.base import ProviderNotConfigured
from gigaforge.providers.profiles import PROVIDER_PRESETS, resolve_profile, validate_base_url


def provider_options() -> list[dict]:
    # Deliberately allowlist fields. Never expose a profile, environment mapping
    # or asdict(profile) across the QObject boundary: they can contain a key.
    return [
        {
            "id": item.provider,
            "label": item.label,
            "baseUrl": item.base_url,
            "protocol": item.protocol,
            "keyName": item.key_env,
            "hasKey": bool(os.environ.get(item.key_env, "").strip()),
        }
        for item in PROVIDER_PRESETS
    ]


def provider_issue(provider: str, url: str, model: str) -> str:
    """Return a stable reason code, never the entered data or an exception."""
    preset = next((p for p in PROVIDER_PRESETS if p.provider == provider), None)
    if preset is None:
        return "provider"
    if provider == "giga":
        # The GigaChat OAuth form is separate. This action just switches back.
        return "provider" if url or model else ""
    if not url:
        return "url"
    try:
        draft = resolve_profile(
            provider, env={}, base_url=url, model="", api_key="", require_ready=False
        )
    except ProviderNotConfigured:
        return "url"
    if draft.base_url.lower().endswith("/chat/completions"):
        return "suffix"
    if not model:
        return "model"
    try:
        resolve_profile(provider, env={}, base_url=url, model=model, api_key="", require_ready=False)
    except ProviderNotConfigured:
        return "model"
    if not draft.needs_key:
        return ""
    if not os.environ.get(preset.key_env, "").strip():
        return "key"
    if provider == "custom":
        # Never repurpose an existing key for a newly typed server. The runtime
        # independently checks this binding when applying the profile.
        try:
            bound = validate_base_url(os.environ.get("GIGAFORGE_CUSTOM_BASE_URL", ""))
        except ProviderNotConfigured:
            return "binding"
        if bound != draft.base_url:
            return "binding"
    return ""
