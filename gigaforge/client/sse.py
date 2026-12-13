"""Incremental, bounded Server-Sent Events framing for both GigaChat transports.

A network chunk need not end on a character, a line or an event boundary.
Frame the UTF-8 bytes first; decode only complete events. EOF still flushes
the last event, even when the provider omitted the trailing blank line.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterable, AsyncIterator, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from .errors import StreamProtocolError

DONE_SENTINEL = "[DONE]"
# Includes ignored fields, comments and one LF between lines, but not the
# terminating blank line. This bounds one pending event, not the whole reply.
MAX_EVENT_BYTES = 1 << 20
_WINDOW = 64 * 1024
_LINE_END = re.compile(rb"\r\n?|\n")


class _Framer:
    """One bounded buffer, independent of how the transport splits the wire."""

    def __init__(self) -> None:
        self.buffer = bytearray()
        self._in_line = False
        self._skip_lf = False
        self._first = True

    def _check_size(self, additional: int) -> None:
        if len(self.buffer) + additional > MAX_EVENT_BYTES:
            raise StreamProtocolError(f"SSE event exceeds {MAX_EVENT_BYTES} bytes")

    def _append(self, data: memoryview) -> None:
        if not data:
            return
        separator = not self._in_line and bool(self.buffer)
        self._check_size(len(data) + int(separator))
        if separator:
            self.buffer.append(10)
        self.buffer.extend(data)
        self._in_line = True

    def _end_line(self) -> str | None:
        if self._in_line:
            self._in_line = False
            return None
        return self.flush()

    def feed_line(self, line: str | bytes | bytearray) -> str | None:
        """For transports which already provide whole lines."""
        # Reject obviously oversized lines before any conversion/copy, allowing
        # for a possible CRLF. _append checks the exact encoded size.
        self._check_size(max(0, len(line) - 2))
        if isinstance(line, str):
            line = line.encode()
        self._append(memoryview(line.removesuffix(b"\n").removesuffix(b"\r")))
        return self._end_line()

    def feed(self, chunk: bytes | bytearray | str) -> Iterator[str]:
        # Bound both string conversion and the search for the next delimiter,
        # even when one transport chunk is larger than the entire event budget.
        if not chunk:
            return
        data = chunk if isinstance(chunk, str) else memoryview(chunk)
        for start in range(0, len(data), _WINDOW):
            piece = data[start : start + _WINDOW]
            yield from self._feed_bytes(
                memoryview(piece.encode()) if isinstance(piece, str) else piece
            )

    def _feed_bytes(self, data: memoryview) -> Iterator[str]:
        start = 1 if self._skip_lf and data[0] == 10 else 0
        self._skip_lf = False
        for match in _LINE_END.finditer(data, start):
            self._append(data[start : match.start()])
            start = match.end()
            # A bare CR terminates immediately. Suppress only *its* LF if the
            # next byte arrives separately, including after any empty chunks.
            self._skip_lf = start == len(data) and data[-1] == 13
            block = self._end_line()
            if block is not None:
                yield block
        self._append(data[start:])

    def flush(self) -> str | None:
        encoding = "utf-8-sig" if self._first else "utf-8"
        self._first = False
        self._in_line = False
        block = self.buffer.decode(encoding, "replace")
        self.buffer.clear()
        return block or None


@dataclass
class SSEEvent:
    """One dispatched SSE event (the block between two blank lines)."""

    data: str = ""
    event: str = ""
    id: str | None = None
    retry: int | None = None
    comments: list[str] = field(default_factory=list)

    @property
    def is_done(self) -> bool:
        return self.data.strip() == DONE_SENTINEL

    @property
    def is_empty(self) -> bool:
        return not self.data.strip()

    def json(self) -> Any:
        """Parsed payload, or ``None`` when the data is not JSON."""
        text = self.data.strip()
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        preview = self.data[:48]
        return f"SSEEvent(event={self.event!r}, data={preview!r})"


def _fields(block: str, metadata: SSEEvent | None = None) -> dict[str, str]:
    """Collect wire fields, preserving absent vs empty for the async API."""
    fields = {}
    data_lines = []
    for line in block.split("\n"):
        name, _, value = line.rstrip("\r").partition(":")
        value = value.removeprefix(" ")
        if name == "data":
            data_lines.append(value)
        elif name == "event":
            fields["event"] = value
        elif metadata is not None:
            if line.startswith(":"):
                metadata.comments.append(value.lstrip())
            elif name == "id":
                metadata.id = value
            elif name == "retry":
                try:
                    metadata.retry = int(value)
                except ValueError:
                    pass
    if data_lines:
        fields["data"] = "\n".join(data_lines)
    return fields


class SSEParser:
    """Incrementally feed whole lines or raw chunks, then flush once at EOF."""

    def __init__(self) -> None:
        self._framer = _Framer()
        self._emitted = 0
        self._saw_done = False

    def feed_line(self, raw_line: Any) -> SSEEvent | None:
        """Feed a single line. Returns a completed event, or None."""
        if raw_line is None:
            return None
        if not isinstance(raw_line, (bytes, bytearray, str)):
            raw_line = str(raw_line)
        block = self._framer.feed_line(raw_line)
        return self._dispatch(block) if block is not None else None

    def feed_lines(self, lines: Iterable[Any]) -> Iterator[SSEEvent]:
        """Feed an iterable of lines, yielding every completed event."""
        for line in lines or ():
            event = self.feed_line(line)
            if event is not None:
                yield event

    def feed_chunk(self, chunk: bytes | bytearray | str) -> Iterator[SSEEvent]:
        """Feed raw bytes/str, handling partial lines across chunk boundaries."""
        for block in self._framer.feed(chunk):
            yield self._dispatch(block)

    def flush(self) -> list[SSEEvent]:
        """Drain a final event even if the last line had no terminator."""
        block = self._framer.flush()
        return [self._dispatch(block)] if block is not None else []

    @property
    def saw_done(self) -> bool:
        return self._saw_done

    @property
    def events_emitted(self) -> int:
        return self._emitted

    @property
    def has_buffered_data(self) -> bool:
        return bool(self._framer.buffer)

    def _dispatch(self, block: str) -> SSEEvent:
        event = SSEEvent()
        fields = _fields(block, event)
        event.event = fields.get("event", "")
        event.data = fields.get("data", "")
        self._emitted += 1
        if event.is_done:
            self._saw_done = True
        return event


def parse_event_block(block: str) -> dict[str, str]:
    """Parse one complete event block (no trailing blank line) into a dict."""
    return _fields(block)


async def parse_sse_stream(
    byte_chunks: AsyncIterable[bytes | bytearray | str],
) -> AsyncIterator[dict[str, str]]:
    """Yield parsed SSE events from an async iterator of byte/string chunks."""
    framer = _Framer()
    async for chunk in byte_chunks:
        for block in framer.feed(chunk):
            if event := parse_event_block(block):
                yield event
    remaining = framer.flush()
    if remaining and (event := parse_event_block(remaining)):
        yield event


__all__ = ["DONE_SENTINEL", "SSEEvent", "SSEParser", "parse_sse_stream", "parse_event_block"]
