"""Exercise the GigaChat SSE entry points with fragmented, local byte streams."""

import asyncio
import json
from contextlib import asynccontextmanager

import httpx
import pytest

from gigaforge.client import (
    ClientConfig,
    RateLimiter,
    Response,
    SSEEvent,
    SSEParser,
    StreamProtocolError,
)
from gigaforge.client import GigaClient as SyncClient
from gigaforge.client.giga_client import GigaClient
from gigaforge.client.sse import parse_sse_stream
from gigaforge.energetics import ID_ENV, PATH_ENV, EnergyBudget
from gigaforge.providers.gigachat import GigaChatProvider

LIMIT = 1 << 20
TEXT = "Фактура № 00001: 40,00 € 📄"
MESSAGES = [{"role": "user", "content": "Invoice total?"}]
FRAME = ('data: {"choices":[\r\ndata: {"delta":{"content":"' + TEXT + '"}}]}\r\n\r\n').encode()
TRAILER = b'data: {"choices":[],"usage":{"total_tokens":6000}}\r\rdata: [DONE]\n\n'


async def _parse(chunks):
    async def source():
        for chunk in chunks:
            yield chunk

    return [event async for event in parse_sse_stream(source())]


def test_all_two_way_splits_and_every_byte_preserve_events():
    wire = (
        "event: change\r\n: ok\r\nid: 42\r\nretry: 25\r\n"
        f"data:{TEXT}\r\ndata: Next\u2028line\r\n\r\ndata: [DONE]"
    ).encode()
    expected = SSEEvent(f"{TEXT}\nNext\u2028line", "change", "42", 25, ["ok"])

    async def check(chunks):
        parser = SSEParser()
        events = [event for chunk in chunks for event in parser.feed_chunk(chunk)]
        assert events + parser.flush() == [expected, SSEEvent("[DONE]")]
        assert parser.saw_done and parser.events_emitted == 2
        assert not parser.has_buffered_data and parser.flush() == []
        assert await _parse(chunks) == [
            {"event": "change", "data": expected.data},
            {"data": "[DONE]"},
        ]

    async def run():
        for i in range(len(wire) + 1):
            await check([wire[:i], b"", wire[i:]])
        await check([wire[i : i + 1] for i in range(len(wire))])

    asyncio.run(run())


def test_initial_bom_only_empty_fields_comments_and_mixed_input():
    chunks = [
        b"\xef",
        b"\xbb\xbfdata: ",
        "one\r",
        "\n\r",
        b"\n: ping\r\r",
        b"event:\ndata:\n\ndata: ",
        "\ufefftwo",
    ]
    assert asyncio.run(_parse(chunks)) == [
        {"data": "one"},
        {"event": "", "data": ""},
        {"data": "\ufefftwo"},
    ]


def test_limit_is_per_event_not_per_line_chunk_or_response():
    line = b"data:" + b"x" * (LIMIT - 5)
    packet = (line + b"\r\n\r\n") * 2
    assert [len(row["data"]) for row in asyncio.run(_parse([packet]))] == [LIMIT - 5] * 2
    parser = SSEParser()
    assert [len(event.data) for event in parser.feed_chunk(packet)] == [LIMIT - 5] * 2
    for extra in [b": keep-alive", b"ignored", b"data:"]:
        with pytest.raises(StreamProtocolError):
            asyncio.run(_parse([line, b"\r", b"\n" + extra]))
        with pytest.raises(StreamProtocolError):
            list(SSEParser().feed_lines([extra, line]))


def test_utf8_bytes_not_python_characters_and_split_at_internal_window():
    # The CR lands at the very end of a 64 KiB scan window.
    wire = b":" + b"x" * 65534 + b"\r\ndata: split\r\n\r\n"
    assert asyncio.run(_parse([wire])) == [{"data": "split"}]
    parser = SSEParser()
    with pytest.raises(StreamProtocolError):
        parser.feed_line("data: " + "€" * (LIMIT // 3))


class _Tokens:
    def get_token(self):
        return "mock"

    async def aget_token(self):
        return self.get_token()


class _Stream(httpx.AsyncByteStream):
    def __init__(self, chunks, waiting=None):
        self.chunks = chunks
        self.waiting = waiting
        self.closed = 0

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
        if self.waiting:
            self.waiting.set()
            await asyncio.Event().wait()
        pytest.fail("read past the terminal event or oversized input")

    async def aclose(self):
        self.closed += 1


@pytest.fixture
def budget(monkeypatch, tmp_path):
    budget = EnergyBudget.initialize(tmp_path / "ledger.sqlite3", 100_000)
    monkeypatch.setenv(PATH_ENV, str(budget.path))
    monkeypatch.setenv(ID_ENV, budget.identity)
    return budget


@asynccontextmanager
async def _chat(body, *, success):
    calls, metrics = [], []

    def respond(request):
        assert request.method == "POST" and json.loads(request.content)["stream"]
        calls.append(request)
        return httpx.Response(200, stream=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
        client = GigaClient(_Tokens(), RateLimiter(), http_client=http, metrics_sink=metrics.append)
        provider = GigaChatProvider(client)
        yield provider.stream_chat(MESSAGES, model="mock", max_tokens=50)
        assert len(calls) == body.closed == 1
        assert [row["ok"] for row in metrics] == [success]


def test_provider_preserves_fragmented_text_usage_and_done(budget):
    async def run():
        wire = FRAME + TRAILER
        async with _chat(_Stream([bytes([b]) for b in wire]), success=True) as stream:
            assert "".join([part.content_delta async for part in stream]) == TEXT
            assert stream.result().content == TEXT
            assert stream.result().usage == {"total_tokens": 6000}

    asyncio.run(run())
    assert budget.summary()["charged"] == 6000


@pytest.mark.parametrize("after_output", [False, True])
def test_provider_stops_on_oversize_without_replay_or_payload_in_error(budget, after_output):
    async def run():
        prefix = b"data: private"
        chunks = ([FRAME] if after_output else []) + [prefix, b"x" * (LIMIT - len(prefix)), b"!"]
        async with _chat(_Stream(chunks), success=False) as stream:
            parts = []
            with pytest.raises(StreamProtocolError) as caught:
                async for part in stream:
                    parts.append(part.content_delta)
            assert parts == ([TEXT] if after_output else [])
            assert caught.value.retryable is False
            assert "private" not in str(caught.value)

    asyncio.run(run())
    assert budget.summary()["pending_attempts"] == 0
    assert budget.summary()["unknown_attempts"] == 1
    assert budget.summary()["charged"] > 0


def test_cancel_incomplete_event_closes_response_and_settles_once(budget):
    async def run():
        waiting = asyncio.Event()
        async with _chat(_Stream([b"data: \xd0"], waiting), success=False) as stream:
            task = asyncio.create_task(anext(aiter(stream)))
            await asyncio.wait_for(waiting.wait(), timeout=2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())
    assert budget.summary()["pending_attempts"] == 0
    assert budget.summary()["unknown_attempts"] == 1


@pytest.mark.parametrize("oversize", [False, True])
def test_sync_client_reads_raw_chunks_and_stops_before_transport_eof(oversize, budget):
    class Transport:
        posts = 0
        closed = 0

        def request(self, method, url, **kwargs):
            if method == "GET":
                return Response(200, _body=b'{"data":[{"id":"mock"}]}')
            self.posts += 1
            return Response(200, _raw=self)

        def iter_content(self, chunk_size, decode_unicode):
            assert not decode_unicode
            if oversize:
                yield b":" + b"x" * LIMIT
            else:
                for byte in FRAME + TRAILER:
                    yield bytes([byte])
            pytest.fail("sync transport overread")

        def close(self):
            self.closed += 1

    transport = Transport()
    client = SyncClient(
        ClientConfig(default_model="mock"),
        transport=transport,
        token_provider=_Tokens(),
        validate=False,
    )
    if oversize:
        with pytest.raises(StreamProtocolError):
            client.stream(MESSAGES)
        assert budget.summary()["unknown_attempts"] == 1
    else:
        result = client.stream(MESSAGES)
        assert result.content == TEXT and result.metrics["saw_done"]
        assert budget.summary()["charged"] == 6000
    assert budget.summary()["pending_attempts"] == 0
    assert transport.posts == transport.closed == 1


@pytest.mark.parametrize("wrapped", [False, True])
def test_custom_line_only_transport_preserves_eof_flush(wrapped, budget):
    class Lines:
        status = 200

        def iter_lines(self, **kwargs):
            yield "data: " + json.dumps({"choices": [{"delta": {"content": TEXT}}]})

        def close(self):
            pass

    class Transport:
        def request(self, method, url, **kwargs):
            if method == "GET":
                return Response(200, _body=b'{"data":[{"id":"mock"}]}')
            return Response(200, _raw=Lines()) if wrapped else Lines()

    client = SyncClient(
        ClientConfig(default_model="mock"),
        transport=Transport(),
        token_provider=_Tokens(),
        validate=False,
    )
    result = client.stream(MESSAGES)
    assert result.content == TEXT
    assert result.finish_reason == "eof"
    assert budget.summary()["unknown_attempts"] == 1
