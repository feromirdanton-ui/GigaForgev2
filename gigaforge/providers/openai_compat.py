"""Text-only OpenAI Chat Completions and model discovery.

The adapter sends no OAuth requests, follows no redirects and makes no probes
during construction. It neither owns retries nor implements tools or streaming.
"""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

from gigaforge.client.errors import AuthError, NetworkError, RequestTimeout, UpstreamError
from gigaforge.client.giga_client import ChatResult, StreamAccumulator
from gigaforge.energetics import EnergyBudget, model_attempt
from gigaforge.provider_probe import verified_context
from gigaforge.providers.base import ProviderCapabilities, ProviderError, ProviderNotConfigured
from gigaforge.providers.profiles import resolve_profile

__all__ = ["OpenAICompatProvider"]


class OpenAICompatProvider:
    """One endpoint and one provider-specific secret for the adapter's lifetime."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        max_context: int | None = None,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 300.0,
        provider: str | None = None,
    ) -> None:
        # An explicitly supplied URL never inherits a different provider's key.
        name = provider or ("custom" if base_url is not None else "openai")
        profile = resolve_profile(
            name, base_url=base_url, api_key=api_key, model=model, require_ready=False,
            env={} if provider is None and base_url is not None else None,
        )
        if profile.protocol != "openai" or not profile.base_url:
            raise ProviderNotConfigured("Expected an OpenAI-compatible provider and base URL")
        if profile.needs_key and not profile.has_key:
            raise ProviderNotConfigured(f"{profile.key_env} is required")
        self.name = profile.provider
        self._base_url = profile.base_url
        self._api_key = profile.api_key
        self._model = profile.model
        # A configurable planning ceiling, not a claim about a remote model.
        try:
            self._max_context = int(
                os.getenv(f"GIGAFORGE_{self.name.upper()}_MAX_CONTEXT", "8192")
                if max_context is None else max_context
            )
        except (ValueError, TypeError):
            raise ProviderNotConfigured("Invalid provider context limit") from None
        if self._max_context <= 0:
            raise ProviderNotConfigured("Provider context limit must be positive")
        bundle = os.getenv("GIGAFORGE_CA_CERT", "") if self._base_url.startswith("https://") else ""
        try:
            self._verify = verified_context(bundle) if bundle and http_client is None else True
        except (OSError, ValueError):
            raise ProviderNotConfigured("Could not load GIGAFORGE_CA_CERT") from None
        self._energy = EnergyBudget.from_env()
        self._timeout = timeout
        self._http = http_client
        self._closed = False

    async def _request(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if self._closed:
            raise ProviderError("Provider is closed")
        headers = {"Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        # Never inherit another endpoint's cookies, client auth, headers or query
        # params, even when using an injected client with a shared transport.
        request = httpx.Request(
            "GET" if payload is None else "POST", self._base_url + path,
            headers=headers, json=payload,
        )
        try:
            if self._http is None:
                # The sync bridge can also run callbacks on temporary event
                # loops. A connection pool must not outlive its owning loop.
                async with httpx.AsyncClient(
                    timeout=self._timeout, trust_env=False, follow_redirects=False, verify=self._verify,
                ) as client:
                    response = await client.send(request, follow_redirects=False, auth=None)
            else:
                response = await self._http.send(request, follow_redirects=False, auth=None)
        except httpx.TimeoutException:
            raise RequestTimeout("Provider request timed out") from None
        except (httpx.HTTPError, httpx.InvalidURL, OSError):
            raise NetworkError("Provider request failed") from None

        status = response.status_code
        if status in {401, 403}:
            raise AuthError("Provider rejected credentials", status=status, retryable=False)
        if status != 200:
            # Do not log bodies, response headers, redirect targets or request URLs.
            error = UpstreamError(status, f"Provider returned HTTP {status}")
            error.retryable = status == 429 or 500 <= status < 600
            raise error
        try:
            data = response.json()
        except (ValueError, RecursionError):
            raise ProviderError("Provider returned invalid JSON") from None
        if not isinstance(data, dict) or data.get("error"):
            raise ProviderError("Invalid provider response")
        return data

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        stream: bool = False,
        functions: list[dict[str, Any]] | None = None,
        function_name_hint: str | None = None,
        task_id: str = "",
        phase: str = "unknown",
        response_format: dict[str, Any] | None = None,
    ) -> ChatResult:
        if stream:
            raise NotImplementedError("Streaming is unavailable for OpenAI-compatible profiles")
        if functions is not None or function_name_hint is not None:
            raise NotImplementedError("Function calling is unavailable for OpenAI-compatible profiles")
        selected = model or self._model
        if not selected:
            raise ProviderNotConfigured("An explicit provider model is required")
        payload: dict[str, Any] = {
            "model": selected, "messages": messages, "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if response_format is not None:
            if response_format.get("type") == "json_schema" and "json_schema" not in response_format:
                # The harness uses GigaChat's flat envelope and open-ended
                # object schemas, not OpenAI's strict JSON Schema subset.
                # Preserve the schema as guidance and the agent's own local
                # validation. Do not silently restrict open argument objects.
                schema = response_format.get("schema") or response_format.get("schema_")
                if not isinstance(schema, dict) or schema.get("type") != "object":
                    raise ProviderError("Expected a JSON object schema")
                payload["messages"] = [*messages, {
                    "role": "user",
                    "content": "Return one JSON object matching: " + json.dumps(schema, ensure_ascii=False),
                }]
            else:
                payload["response_format"] = response_format

        with model_attempt(self._energy, payload) as receipt:
            data = await self._request("/chat/completions", payload)
            receipt.observe(data.get("usage"))
        return self._parse_chat_response(data)

    async def list_models(self) -> list[dict[str, Any]]:
        data = (await self._request("/models")).get("data")
        if not isinstance(data, list):
            raise ProviderError("Invalid provider model list")
        rows = []
        for item in data:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
                raise ProviderError("Invalid provider model ID")
            rows.append({"id": item["id"], "owned_by": item.get("owned_by") or self.name})
        return rows

    def stream_chat(self, *args: Any, **kwargs: Any) -> StreamAccumulator:
        raise NotImplementedError("Streaming is unavailable for OpenAI-compatible profiles")

    async def count_tokens(self, messages: list[dict[str, Any]], *, model: str = "") -> None:
        # There is no portable token-count endpoint for this protocol.
        return None

    async def aclose(self) -> None:
        self._closed = True  # injected clients remain owned by the caller

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            streaming=False, function_calling=False, max_context=self._max_context,
            default_model=self._model,
        )

    @staticmethod
    def _parse_chat_response(data: dict[str, Any]) -> ChatResult:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ProviderError("Expected a chat completion")
        choice = choices[0]
        msg = choice.get("message")
        if not isinstance(msg, dict) or msg.get("role", "assistant") != "assistant":
            raise ProviderError("Expected an assistant message")
        if msg.get("function_call") or msg.get("tool_calls") or msg.get("refusal"):
            raise ProviderError("Provider did not return a plain text answer")
        reason = choice.get("finish_reason")
        if reason not in (None, "stop"):
            raise ProviderError("Provider did not complete its answer")
        content = msg.get("content")
        if isinstance(content, list):
            if not all(
                isinstance(part, dict) and part.get("type", "text") == "text"
                and isinstance(part.get("text"), str) for part in content
            ):
                raise ProviderError("Expected text content parts")
            content = "".join(part["text"] for part in content)
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Provider returned no text")
        usage = data.get("usage")
        if usage is not None and (not isinstance(usage, dict) or any(
            type(usage[key]) is not int or not 0 <= usage[key] < 2**63
            for key in ("prompt_tokens", "completion_tokens", "total_tokens") if key in usage
        )):
            raise ProviderError("Invalid provider usage")
        return ChatResult(content=content, usage=usage, finish_reason=reason, estimated=False)
