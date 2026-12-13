"""Real SQLite, mock HTTP transport and SDK doubles; no live provider calls."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from gigaforge.client.errors import BudgetExceeded, UpstreamError
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV, allocation_units

MESSAGES = [{"role": "user", "content": "hello"}]
MODEL = "test-model"
CEILING = 50


def configure(monkeypatch, tmp_path, cap=100_000):
    budget = EnergyBudget.initialize(tmp_path / "energy.sqlite3", cap)
    monkeypatch.setenv(PATH_ENV, str(budget.path))
    monkeypatch.setenv(ID_ENV, budget.identity)
    return budget


class Token:
    async def aget_token(self):
        return "token"

    async def ainvalidate(self):
        pass


class Limiter:
    async def acquire(self, tokens):
        pass

    def update_retry_after(self, wait):
        pass


async def no_sleep(_):
    pass


def raw_client(handler):
    from gigaforge.client.giga_client import GigaClient
    return GigaClient(Token(), Limiter(), http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)), sleep_fn=no_sleep)


def response(usage=None):
    return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": usage})


def expected(stream=False):
    return allocation_units({"model": MODEL, "messages": MESSAGES, "temperature": .2,
                             "stream": stream, "max_tokens": CEILING})


def test_legacy_retries_are_separately_admitted(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, 2 * expected())
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(500 if len(calls) == 1 else 200, json={"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 1}})
    async def run():
        c = raw_client(handler)
        try:
            assert (await c.chat(MODEL, MESSAGES, max_tokens=CEILING)).content == "ok"
            with pytest.raises(BudgetExceeded):
                await c.chat(MODEL, MESSAGES, max_tokens=CEILING)
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert len(calls) == 2
    assert budget.summary() == {"capacity": 2*expected(), "charged": 2*expected(), "remaining": 0,
                               "overdrawn": 0, "pending_attempts": 0, "unknown_attempts": 1}


def test_legacy_deny_retry_before_network(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, expected())
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("uncertain", request=request)
    async def run():
        c = raw_client(handler)
        try:
            with pytest.raises(BudgetExceeded):
                await c.chat(MODEL, MESSAGES, max_tokens=CEILING)
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert len(calls) == 1 and budget.summary()["unknown_attempts"] == 1


def test_legacy_overrun_and_shared_clients(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, expected() * 2)
    calls = []
    def handler(request):
        calls.append(request)
        return response({"total_tokens": expected()*3})
    async def run():
        a, b = raw_client(handler), raw_client(handler)
        try:
            await a.chat(MODEL, MESSAGES, max_tokens=CEILING)
            with pytest.raises(BudgetExceeded):
                await b.chat(MODEL, MESSAGES, max_tokens=CEILING)
        finally:
            await a._http.aclose()
            await b._http.aclose()
    asyncio.run(run())
    assert len(calls) == 1 and budget.summary()["overdrawn"] == expected()


class BrokenStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n'
        raise httpx.ReadError("connection lost")


def test_stream_does_not_retry_after_output(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, stream=BrokenStream())
    async def run():
        c = raw_client(handler)
        try:
            parts = []
            with pytest.raises(UpstreamError):
                async for chunk in c.stream_chat(MODEL, MESSAGES, max_tokens=CEILING):
                    parts.append(chunk.content_delta)
            assert parts == ["partial"]
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert len(calls) == 1 and budget.summary()["unknown_attempts"] == 1


def test_stream_explicit_close_settles_without_release(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    async def run():
        c = raw_client(lambda req: httpx.Response(200, stream=BrokenStream()))
        try:
            it = c.stream_chat(MODEL, MESSAGES, max_tokens=CEILING).__aiter__()
            assert (await anext(it)).content_delta == "partial"
            assert budget.summary()["pending_attempts"] == 1
            await it.aclose()
            assert budget.summary()["pending_attempts"] == 0
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert budget.summary()["charged"] == expected(True)
    assert budget.summary()["unknown_attempts"] == 1


def test_stream_usage_overrun(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    async def run():
        data = b'data: {"choices":[{"delta":{"content":"hi"}}],"usage":{"total_tokens":10000}}\n\ndata: [DONE]\n\n'
        c = raw_client(lambda req: httpx.Response(200, content=data))
        try:
            parts = [chunk async for chunk in c.stream_chat(MODEL, MESSAGES, max_tokens=CEILING)]
            assert parts[0].content_delta == "hi"
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert budget.summary()["charged"] == 10000


def test_openai_response_format_and_missing_limit(monkeypatch, tmp_path):
    from gigaforge.providers.openai_compat import OpenAICompatProvider
    budget = configure(monkeypatch, tmp_path)
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        return response({"total_tokens": 1})
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            p = OpenAICompatProvider(base_url="https://example.test/v1", api_key="x", http_client=http)
            with pytest.raises(BudgetExceeded):
                await p.chat(MESSAGES, model=MODEL)
            await p.chat(MESSAGES, model=MODEL, max_tokens=CEILING, response_format={"type": "json_object"})
    asyncio.run(run())
    assert len(calls) == 1 and calls[0]["response_format"] == {"type": "json_object"}
    assert budget.summary()["charged"] == allocation_units(calls[0])


def test_sdk_retry_owner_and_reporting(monkeypatch, tmp_path):
    from gigaforge.providers.gigachat_sdk_adapter import GigaChatSDKProvider
    from gigaforge.providers.retrying import RetryingProvider
    from gigaforge.config import get_settings
    budget = configure(monkeypatch, tmp_path)
    with pytest.raises(BudgetExceeded):
        GigaChatSDKProvider(client=object())
    with pytest.raises(BudgetExceeded):
        GigaChatSDKProvider(credentials="x", retries="sdk")
    calls = []
    class SDK:
        async def achat(self, payload):
            calls.append(payload)
            if len(calls) == 1:
                raise httpx.ReadTimeout("uncertain")
            return SimpleNamespace(choices=[], usage=SimpleNamespace(total_tokens=10000))
    p = GigaChatSDKProvider(credentials="x")
    monkeypatch.setattr(p, "_ensure_client", lambda: SDK())
    monkeypatch.setattr(p, "_build_chat", lambda *a, **k: {"model": MODEL, "messages": MESSAGES, "max_tokens": CEILING})
    wrap = RetryingProvider(p, settings=get_settings())
    monkeypatch.setattr(wrap, "_sleep", no_sleep)
    asyncio.run(wrap.chat(MESSAGES, model=MODEL, max_tokens=CEILING))
    assert len(calls) == 2
    assert budget.summary()["charged"] == allocation_units(calls[0]) + 10000
    assert budget.summary()["unknown_attempts"] == 1


def test_sync_legacy_and_stream_share_budget(monkeypatch, tmp_path):
    from gigaforge.client.client import GigaClient
    from gigaforge.client.config import ClientConfig
    from gigaforge.client.transport import Response
    budget = configure(monkeypatch, tmp_path)
    class SyncToken:
        def get_token(self):
            return "x"
    class Transport:
        def request(self, method, url, **kw):
            if method == "GET":
                return Response(200, _body=json.dumps({"data": [{"id": MODEL}]}).encode())
            if kw["stream"]:
                return Response(200, _body=b'data: {"choices":[{"delta":{"content":"hi"}}],"usage":{"total_tokens":10000}}\n\ndata: [DONE]\n\n')
            return Response(200, _body=json.dumps({"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens":10000}}).encode())
        def close(self):
            pass
    c = GigaClient(ClientConfig(default_model=MODEL), transport=Transport(), token_provider=SyncToken(), validate=False)
    assert c.complete(MESSAGES, model=MODEL, max_tokens=CEILING).content == "ok"
    assert "".join(d.content for d in c.stream_deltas(MESSAGES, model=MODEL, max_tokens=CEILING)) == "hi"
    assert budget.summary()["charged"] == 20000


def test_configuration_change_cannot_bypass(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    calls = []
    async def run():
        c = raw_client(lambda req: calls.append(req) or response())
        monkeypatch.delenv(PATH_ENV)
        monkeypatch.delenv(ID_ENV)
        try:
            with pytest.raises(BudgetExceeded):
                await c.chat(MODEL, MESSAGES, max_tokens=CEILING)
        finally:
            await c._http.aclose()
    asyncio.run(run())
    assert not calls and budget.summary()["charged"] == 0


def test_continuity_identity_binds_ledger(monkeypatch, tmp_path):
    from gigaforge.core.continuity import environment_id
    monkeypatch.setenv("GIGAFORGE_CONTINUITY_ID", "a"*64)
    old = environment_id()
    budget = configure(monkeypatch, tmp_path)
    active = environment_id()
    assert active != old and active == environment_id()
    budget.path.unlink()
    with pytest.raises(BudgetExceeded):
        environment_id()


def test_native_react_frame_updates_with_real_transport(monkeypatch, tmp_path):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state
    budget = configure(monkeypatch, tmp_path, 10_000_000)
    monkeypatch.setenv("GIGAFORGE_COGNITIVE_BODY", "active")
    monkeypatch.setenv("GIGAFORGE_ADAPTIVE_REACT", "off")
    monkeypatch.delenv("GIGAFORGE_NATIVE_JOURNAL", raising=False)
    monkeypatch.setenv("GIGAFORGE_NATIVE_CHECKPOINTS", "off")
    answers = [json.dumps({"thought": "read", "action": "grep", "action_input": "x"}),
               json.dumps({"thought": "done", "action": "finish", "action_input": "[]"})]
    seen = []
    def handler(req):
        data = json.loads(req.content)
        frame, = [json.loads(m["content"].splitlines()[1]) for m in data["messages"]
                  if m.get("content", "").startswith("[GF_RUNTIME_FRAME v1;")]
        seen.append((frame["shared_energy"], allocation_units(data)))
        return httpx.Response(200, json={"choices": [{"message": {"content": answers[len(seen)-1]}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20}})
    runner = _react_runner(answers, [FakeTool("grep", "found")])
    async def run():
        runner._client = raw_client(handler)
        try:
            return await run_react_native_async(runner, "find x", _task_state(), ctx=_react_ctx(tmp_path))
        finally:
            await runner.client._http.aclose()
    result = asyncio.run(run())
    assert result.finished and result.llm_calls == 2
    assert seen[0][0]["charged"] == 0
    assert seen[1][0]["charged"] == seen[0][1]
    assert budget.summary()["charged"] == sum(n for _, n in seen)
    assert not any("GF_RUNTIME_FRAME" in m.get("content", "") for m in result.trajectory)


def test_concurrent_async_clients_do_not_double_spend(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, 2 * expected())
    calls = []
    async def handler(req):
        calls.append(req)
        await asyncio.sleep(.005)
        return response({"total_tokens": 1})
    async def run():
        clients = [raw_client(handler) for _ in range(5)]
        try:
            return await asyncio.gather(*(c.chat(MODEL, MESSAGES, max_tokens=CEILING) for c in clients), return_exceptions=True)
        finally:
            await asyncio.gather(*(c._http.aclose() for c in clients))
    results = asyncio.run(run())
    assert sum(isinstance(x, BudgetExceeded) for x in results) == 3
    assert len(calls) == 2 and budget.summary()["remaining"] == 0


def test_redirect_cannot_spawn_unmetered_chat_attempt(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    calls = []
    def handler(req):
        calls.append(req)
        return httpx.Response(307, headers={"Location": "https://example.test/other"})
    async def run():
        from gigaforge.client.giga_client import GigaClient
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as http:
            c = GigaClient(Token(), Limiter(), http_client=http)
            with pytest.raises(UpstreamError):
                await c.chat(MODEL, MESSAGES, max_tokens=CEILING)
    asyncio.run(run())
    assert len(calls) == 1 and budget.summary()["unknown_attempts"] == 1


def test_sdk_stream_and_unsupported_embeddings(monkeypatch, tmp_path):
    from gigaforge.providers.gigachat_sdk_adapter import GigaChatSDKProvider
    from gigaforge.providers.retrying import RetryingProvider
    from gigaforge.config import get_settings
    budget = configure(monkeypatch, tmp_path)
    class SDK:
        async def astream(self, payload):
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="hi"))], usage=SimpleNamespace(total_tokens=10000))
        async def aembeddings(self, *args, **kwargs):
            pytest.fail("unmetered embedding was allowed")
    p = GigaChatSDKProvider(credentials="x")
    monkeypatch.setattr(p, "_ensure_client", lambda: SDK())
    monkeypatch.setattr(p, "_build_chat", lambda *a, **k: {"model": MODEL, "messages": MESSAGES, "max_tokens": CEILING})
    wrap = RetryingProvider(p, settings=get_settings())
    async def run():
        stream = wrap.stream_chat(MESSAGES, model=MODEL, max_tokens=CEILING)
        assert [x.content_delta async for x in stream] == ["hi"]
        with pytest.raises(RuntimeError, match="single-use"):
            _ = [x async for x in stream]
        with pytest.raises(BudgetExceeded):
            await p.embeddings(["x"])
    asyncio.run(run())
    assert budget.summary()["charged"] == 10000


def test_runtime_refuses_unmetered_provider(monkeypatch, tmp_path):
    from gigaforge.runtime import _check_energy_provider
    from gigaforge.providers.gigachat import GigaChatProvider
    budget = configure(monkeypatch, tmp_path)
    with pytest.raises(BudgetExceeded, match="custom providers"):
        _check_energy_provider(object())
    async def run():
        client = raw_client(lambda req: response())
        try:
            _check_energy_provider(GigaChatProvider(client))
        finally:
            await client._http.aclose()
    asyncio.run(run())
    assert budget.summary()["charged"] == 0
