"""Direct, text-only Claude Messages adapter. No SDK, key forwarding or internal retries.

Pin the API version: 2026-10-21 rejects temperature, top_p and top_k even on
older models. The common temperature argument therefore stays off the wire.
See https://platform.claude.com/docs/en/api/versioning .
"""
from __future__ import annotations

import json
import os
from typing import Any

import httpx

from gigaforge.client.errors import (
    AuthError,
    BudgetExceeded,
    NetworkError,
    RequestTimeout,
    error_for_status,
)
from gigaforge.client.giga_client import ChatResult, StreamAccumulator
from gigaforge.energetics import EnergyBudget, model_attempt
from gigaforge.provider_probe import verified_context
from gigaforge.providers.base import ProviderCapabilities, ProviderError, ProviderNotConfigured
from gigaforge.providers.profiles import resolve_profile

__all__ = ["AnthropicProvider"]

_VERSION = "2026-10-21"
_MAX_PAGES = 20
_DEFAULT_OUTPUT = 4_096


def _text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list) and all(
        isinstance(block, dict)
        and block.get("type") == "text"
        and isinstance(block.get("text"), str)
        for block in content
    ):
        return "".join(block["text"] for block in content)
    raise ProviderError("Anthropic accepts text messages only.")


def _conversation(messages: list[dict[str, Any]], model: str) -> dict[str, Any]:
    turns = []
    instructions = []
    for msg in messages:
        if not isinstance(msg, dict) or msg.get("tool_calls") or msg.get("function_call"):
            raise ProviderError("Anthropic requires plain conversation turns.")
        role = msg.get("role")
        text = _text(msg.get("content"))
        if role in ("system", "developer"):
            if text.strip():
                instructions.append(text)
        elif role in ("user", "assistant") and text.strip():
            turns.append({"role": role, "content": text})
        else:
            raise ProviderError("Expected a non-empty user or assistant text turn.")
    if not turns or turns[0]["role"] != "user":
        raise ProviderError("Anthropic requires a user turn.")
    payload: dict[str, Any] = {"model": model, "messages": turns}
    if instructions:
        payload["system"] = "\n\n".join(instructions)
    return payload


def _closed_schema(node: Any) -> bool:
    """Claude's native JSON schemas cannot represent arbitrary object keys."""
    if isinstance(node, dict):
        if node.get("type") == "object" and node.get("additionalProperties") is not False:
            return False
        return all(_closed_schema(child) for child in node.values())
    if isinstance(node, list):
        return all(_closed_schema(child) for child in node)
    return True


def _format(payload: dict[str, Any], fmt: dict[str, Any]) -> None:
    if fmt.get("type") == "text":
        return
    hint = "Return only a JSON object."
    if fmt.get("type") == "json_schema":
        schema = fmt.get("schema") or fmt.get("schema_")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ProviderError("Expected an object JSON schema.")
        if _closed_schema(schema):
            payload["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
            return
        # The planner's open-ended args must not be restricted to {}. Keep the
        # agent's existing local validation path rather than silently narrowing.
        hint += " Follow this schema: " + json.dumps(schema, ensure_ascii=False)
    elif fmt.get("type") != "json_object":
        raise ProviderError("Unsupported Anthropic response format.")
    payload["system"] = "\n\n".join(filter(None, (payload.get("system"), hint)))


def _token_count(value: Any) -> int:
    if type(value) is not int or not 0 <= value < 2**63:
        raise ProviderError("Invalid Anthropic token count.")
    return value


def _usage(raw: Any) -> dict[str, int] | None:
    if raw is None:
        return None  # absence is not a report of zero
    if not isinstance(raw, dict):
        raise ProviderError("Invalid Anthropic usage.")
    # The two cache counters are disjoint from input_tokens. Nested cache_creation
    # details break down a subtotal and MUST NOT be counted a second time.
    prompt = (
        _token_count(raw.get("input_tokens"))
        + _token_count(raw.get("cache_creation_input_tokens", 0))
        + _token_count(raw.get("cache_read_input_tokens", 0))
    )
    completion = _token_count(raw.get("output_tokens"))
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": _token_count(prompt + completion),
    }


def _answer(data: dict[str, Any], usage: dict[str, int] | None) -> ChatResult:
    if data.get("type") != "message" or data.get("role") != "assistant":
        raise ProviderError("Expected an Anthropic assistant message.")
    if data.get("stop_reason") not in ("end_turn", "stop_sequence"):
        # A partial plan, refusal or pending tool turn is not a usable answer.
        raise ProviderError("Anthropic did not return a complete text turn.")
    blocks = data.get("content")
    if not isinstance(blocks, list) or not all(isinstance(part, dict) for part in blocks):
        raise ProviderError("Invalid Anthropic content blocks.")
    visible = [part for part in blocks if part.get("type") not in ("thinking", "redacted_thinking")]
    text = _text(visible)
    if not text.strip():
        raise ProviderError("Anthropic returned no visible text.")
    return ChatResult(content=text, usage=usage, finish_reason="stop")


class AnthropicProvider:
    """Native Messages, token counting and paginated models; no tools or SSE."""

    name = "anthropic"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        max_context: int | None = None,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 300.0,
    ) -> None:
        profile = resolve_profile(self.name, base_url=base_url, api_key=api_key, model=model)
        self._base_url = profile.base_url
        self._model = profile.model
        self._api_key = profile.api_key
        self._max_context = 200_000 if max_context is None else max_context
        if type(self._max_context) is not int or self._max_context < 1:
            raise ProviderNotConfigured("Anthropic max_context must be a positive integer.")
        self._energy = EnergyBudget.from_env()
        self._http = http_client
        bundle = os.environ.get("GIGAFORGE_CA_CERT", "").strip()
        try:
            self._verify = verified_context(bundle) if bundle and http_client is None else True
        except (OSError, ValueError):
            raise ProviderNotConfigured("Cannot load GIGAFORGE_CA_CERT for Anthropic.") from None
        self._timeout = timeout
        self._closed = False

    async def _request(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        after: str | None = None,
    ) -> dict[str, Any]:
        if self._closed:
            raise ProviderError("Anthropic provider is closed.")
        # Build an absolute, standalone request; a caller-supplied client may
        # carry default headers, params, cookies and auth for another service.
        request = httpx.Request(
            "GET" if payload is None else "POST",
            self._base_url + path,
            params={"after_id": after} if after else None,
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": _VERSION,
                "accept": "application/json",
                "content-type": "application/json",
            },
            json=payload,
        )
        try:
            if self._http is None:
                # The sync bridge can invoke us on different event loops. Own
                # and close the pool on the same loop that made the request.
                async with httpx.AsyncClient(
                    timeout=self._timeout, trust_env=False, follow_redirects=False, verify=self._verify
                ) as client:
                    response = await client.send(request, follow_redirects=False, auth=None)
            else:
                response = await self._http.send(request, follow_redirects=False, auth=None)
        except httpx.TimeoutException:
            raise RequestTimeout("Anthropic request timed out.") from None
        except (httpx.HTTPError, httpx.InvalidURL, OSError):
            raise NetworkError("Anthropic transport failed.") from None

        status = response.status_code
        if status != 200:
            # Raw error bodies, redirect locations and transport errors can echo secrets.
            message = f"Anthropic HTTP {status}"
            if status in (401, 403):
                raise AuthError(message, status=status, retryable=False)
            raw = response.headers.get("retry-after", "")
            delay = float(raw) if raw.isascii() and raw.isdecimal() and len(raw) <= 8 else None
            raise error_for_status(status, message, retry_after=delay)
        try:
            data = response.json()
        except (ValueError, RecursionError):
            raise ProviderError("Invalid Anthropic JSON response.") from None
        if not isinstance(data, dict):
            raise ProviderError("Expected an Anthropic JSON object.")
        return data

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str = "",
        temperature: float = 0.2,
        max_tokens: int | None = None,
        stream: bool = False,
        functions: list[dict[str, Any]] | None = None,
        function_name_hint: str | None = None,
        task_id: str = "",
        phase: str = "unknown",
        response_format: dict[str, Any] | None = None,
    ) -> ChatResult:
        if self._closed:
            raise ProviderError("Anthropic provider is closed.")
        if stream or functions is not None or function_name_hint is not None:
            raise NotImplementedError("Anthropic supports non-streaming text requests only.")
        if self._energy is not None and max_tokens is None:
            raise BudgetExceeded("energy admission requires an explicit positive max_tokens")
        ceiling = _DEFAULT_OUTPUT if max_tokens is None else max_tokens
        if type(ceiling) is not int or ceiling <= 0:
            raise ProviderError("Anthropic max_tokens must be a positive integer.")
        payload = _conversation(messages, model or self._model)
        payload.update(max_tokens=ceiling, stream=False)
        if response_format is not None:
            _format(payload, response_format)
        with model_attempt(self._energy, payload) as receipt:
            data = await self._request("/messages", payload)
            usage = _usage(data.get("usage"))
            receipt.observe(usage)
            return _answer(data, usage)

    async def list_models(self) -> list[dict[str, Any]]:
        result = []
        cursors: set[str] = set()
        cursor = None
        for _ in range(_MAX_PAGES):
            data = await self._request("/models", after=cursor)
            items = data.get("data")
            if not isinstance(items, list):
                raise ProviderError("Invalid Anthropic model list.")
            for item in items:
                name = item.get("id") if isinstance(item, dict) else None
                if not isinstance(name, str) or not name.strip() or not name.isprintable():
                    raise ProviderError("Invalid Anthropic model ID.")
                result.append({"id": name, "owned_by": self.name})
            if data.get("has_more", False) is False:
                return result
            cursor = data.get("last_id")
            if data.get("has_more") is not True or not isinstance(cursor, str) or not cursor or cursor in cursors:
                raise ProviderError("Invalid Anthropic pagination cursor.")
            cursors.add(cursor)
        raise ProviderError("Anthropic model pagination limit reached.")

    async def count_tokens(self, messages: list[dict[str, Any]], *, model: str = "") -> int | None:
        # Never send an extra copy of the conversation outside ledger admission.
        if self._energy is not None or EnergyBudget.from_env() is not None:
            return None
        data = await self._request("/messages/count_tokens", _conversation(messages, model or self._model))
        return _token_count(data.get("input_tokens"))

    def stream_chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> StreamAccumulator:
        raise NotImplementedError("Anthropic SSE streaming is not supported.")

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            streaming=False, function_calling=False, max_context=self._max_context,
            default_model=self._model,
        )

    async def aclose(self) -> None:
        self._closed = True  # injected clients remain caller-owned
