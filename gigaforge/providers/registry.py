"""Provider registration, explicit selection and per-runtime transport factories.

User-registered factories cache their instances by default. Built-in remote
profiles bind to a fresh client per lookup: they must never resurrect another
runtime's closed HTTP client or a previously configured credential.
"""
from __future__ import annotations

import importlib
import logging
import os
from collections.abc import Callable
from typing import Any

from gigaforge.providers.base import Provider, ProviderError, ProviderNotConfigured
from gigaforge.providers.gigachat import GigaChatProvider
from gigaforge.providers.profiles import PROVIDER_PRESETS, ProviderProfile, resolve_profile

__all__ = ["ProviderRegistry", "default_registry", "DEFAULT_PROVIDER_NAME"]

log = logging.getLogger(__name__)

DEFAULT_PROVIDER_NAME = "giga"

# Factory signature: takes no args, returns a constructed Provider (or raises
# ProviderNotConfigured). The registry holds factories so the provider isn't
# constructed until first use — keeps test start-up cheap and lets us lazy-load
# the OpenAICompatProvider only when its env vars are set.
ProviderFactory = Callable[[], Provider]


class ProviderRegistry:
    """Register providers by name; look up by name or env-selected default.

    The registry stores FACTORIES (not instances) so a provider is only
    constructed on first use. Once constructed, the instance is cached for
    the lifetime of the registry — callers get the same Provider back on
    subsequent ``get()`` / ``default()`` calls.
    """

    def __init__(self) -> None:
        self._factories: dict[str, ProviderFactory] = {}
        self._instances: dict[str, Provider] = {}
        self._default_name: str = DEFAULT_PROVIDER_NAME
        self._transient: set[str] = set()

    # --- registration ------------------------------------------------------

    def register(self, name: str, factory: ProviderFactory, *, cache: bool = True) -> None:
        """Register a provider factory under *name*.

        If *name* is already registered, the new factory replaces the old
        and any cached instance under that name is cleared.
        """
        if not name:
            raise ValueError("provider name must be non-empty")
        if cache:
            self._transient.discard(name)
        else:
            self._transient.add(name)
        self._factories[name] = factory
        self._instances.pop(name, None)

    def register_instance(self, name: str, provider: Provider) -> None:
        """Register an already-constructed provider instance under *name*."""
        if not name:
            raise ValueError("provider name must be non-empty")
        self._transient.discard(name)
        self._factories[name] = lambda: provider  # factory returns cached instance
        self._instances[name] = provider

    def names(self) -> list[str]:
        return sorted(self._factories)

    def set_default(self, name: str) -> None:
        if name not in self._factories:
            raise KeyError(f"cannot set default to unknown provider: {name!r}")
        self._default_name = name

    # --- lookup ------------------------------------------------------------

    def get(self, name: str) -> Provider:
        if name not in self._factories:
            raise KeyError(f"unknown provider: {name!r} (registered: {self.names()})")
        if name in self._transient:
            return self._factories[name]()
        if name not in self._instances:
            self._instances[name] = self._factories[name]()
        return self._instances[name]

    def default(self) -> Provider:
        """A missing or invalid explicit selection does not authorize a fallback."""
        return self.get(self.default_name())

    def default_name(self) -> str:
        selected = os.environ.get("GIGAFORGE_PROVIDER", "").strip().lower() or self._default_name
        if selected in {"auto", "gigachat", "gigachat-sdk", "gigachat_sdk", "sdk"}:
            selected = "giga"
        if selected not in self._factories:
            raise ProviderNotConfigured("Unknown GIGAFORGE_PROVIDER")
        return selected

    # --- introspection -----------------------------------------------------

    def is_registered(self, name: str) -> bool:
        return name in self._factories

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and name in self._factories

    def __len__(self) -> int:
        return len(self._factories)

    def describe(self) -> list[dict[str, Any]]:
        """Return a list of ``{name, capabilities}`` for every provider that
        can be constructed without raising."""
        out: list[dict[str, Any]] = []
        for name in self.names():
            try:
                prov = self.get(name)
                caps = prov.capabilities()
                out.append({"name": name, "capabilities": caps.model_dump()})
            except ProviderNotConfigured as exc:
                out.append({"name": name, "error": str(exc)})
            except ProviderError as exc:
                out.append({"name": name, "error": str(exc)})
        return out


# ---------------------------------------------------------------------------
# Module-level singleton registry + helpers
# ---------------------------------------------------------------------------

def _build_default_registry() -> ProviderRegistry:
    """Construct the singleton registry with built-in factories.

    The ``"giga"`` factory is LAZY — it reads the runtime-attached GigaClient
    via :func:`_attach_giga_client`. Until the runtime attaches one, asking
    for ``"giga"`` raises ProviderNotConfigured (so tests that never touch
    the runtime can construct a fresh registry without credentials).
    """
    reg = ProviderRegistry()

    # The giga factory delegates to a holder that the runtime populates.
    reg.register("giga", _giga_factory)
    for preset in PROVIDER_PRESETS:
        if preset.provider != "giga":
            reg.register(
                preset.provider,
                lambda name=preset.provider: build_external_provider(resolve_profile(name)),
                cache=False,
            )
    return reg


# Holder for the runtime-attached GigaClient. Set by Runtime.build_runtime().
_giga_client_holder: list[Any] = []  # 0 or 1 items


def attach_giga_client(client: Any) -> None:
    """Wire the live :class:`GigaClient` into the default registry.

    Called once by :func:`gigaforge.runtime.build_runtime` after the client
    is constructed. After this, ``default_registry().get("giga")`` returns a
    :class:`GigaChatProvider` wrapping that client.
    """
    _giga_client_holder.clear()
    _giga_client_holder.append(client)


def _giga_factory() -> Provider:
    """Default ``"giga"`` factory: wrap the runtime-attached GigaClient.

    Raises :class:`ProviderNotConfigured` if no GigaClient has been attached
    (e.g. in tests that never call :func:`build_runtime`).
    """
    if not _giga_client_holder:
        raise ProviderNotConfigured(
            "GigaChatProvider requires the runtime to be built first "
            "(call gigaforge.runtime.build_runtime() or pass an explicit "
            "GigaClient to GigaChatProvider())"
        )
    return GigaChatProvider(_giga_client_holder[0])


def build_external_provider(
    profile: ProviderProfile, *, timeout: float = 300.0, max_context: int | None = None,
) -> Provider:
    """Bind the selected endpoint explicitly, without consulting other profiles."""
    options = dict(
        base_url=profile.base_url, api_key=profile.api_key, model=profile.model,
        timeout=timeout, max_context=max_context,
    )
    if profile.protocol == "anthropic":
        from gigaforge.providers.anthropic import AnthropicProvider

        return AnthropicProvider(**options)
    if profile.protocol == "openai":
        from gigaforge.providers.openai_compat import OpenAICompatProvider

        return OpenAICompatProvider(provider=profile.provider, **options)
    raise ProviderNotConfigured("Unsupported external provider protocol")


_singleton: ProviderRegistry | None = None


def default_registry() -> ProviderRegistry:
    """Return the module-level singleton registry.

    The singleton is created on first call. Use ``ProviderRegistry()`` in
    tests that want isolation; use this in production code.
    """
    global _singleton
    if _singleton is None:
        _singleton = _build_default_registry()
    return _singleton


def reset_default_registry() -> None:
    """For tests: clear the singleton so the next call rebuilds it."""
    global _singleton
    _singleton = None
    _giga_client_holder.clear()


def load_extra_providers(registry: ProviderRegistry, env: str | None = None) -> list[str]:
    """Load extra providers from a comma-separated module path env.

    ``GIGAFORGE_PROVIDERS=custom_providers.my_provider,other_pkg.other``
    imports each module path and calls its ``register(registry)`` function
    if present. Returns the list of successfully loaded module paths (so
    tests can assert). Errors are logged and do NOT raise.
    """
    raw = env if env is not None else os.environ.get("GIGAFORGE_PROVIDERS", "")
    loaded: list[str] = []
    if not raw.strip():
        return loaded
    for tok in raw.split(","):
        path = tok.strip()
        if not path:
            continue
        try:
            mod = importlib.import_module(path)
        except Exception as exc:  # noqa: BLE001 — best-effort discovery
            log.warning("failed to import provider module %r: %s", path, exc)
            continue
        register_fn = getattr(mod, "register", None)
        if callable(register_fn):
            try:
                register_fn(registry)
            except Exception as exc:  # noqa: BLE001
                log.warning("provider module %r register() failed: %s", path, exc)
                continue
        loaded.append(path)
    return loaded
