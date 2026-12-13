"""Desktop history uses a bounded projection without trimming saved sessions."""

import json
from unittest.mock import patch

import pytest

from gigaforge.ui.chat import ChatEvent, ChatSession, read_chat_events


def record(i):
    return {"kind": "say", "text": f"Счёт № {i:05} • 40,00 EUR",
            "data": {"line": i}, "ts": "2026-01-01T00:00:00Z"}


def test_only_project_retained_records_into_events(tmp_path):
    path = tmp_path / "large.jsonl"
    with path.open("w", encoding="utf-8", newline="") as out:
        for i in range(430):
            out.write(json.dumps(record(i), ensure_ascii=False))
            if i != 429:
                out.write("\r\n")
    with patch.object(ChatEvent, "from_dict", wraps=ChatEvent.from_dict) as convert:
        tail = read_chat_events(path, limit=250)
    assert convert.call_count == 250
    complete = ChatSession(session_id="large", directory=tmp_path)
    assert len(complete.events) == 430
    assert [row.to_dict() for row in tail] == list(map(record, range(180, 430)))
    assert complete.events[-250:] == tail


def test_bad_records_do_not_hide_valid_history_or_displace_tail(tmp_path):
    path = tmp_path / "mixed.jsonl"
    path.write_text("\n".join([
        "", "{", "null", '"broken"', "[]", json.dumps(record(1)),
        '{"kind":"say","data":["not a mapping"]}', json.dumps(record(2)),
        '{"kind":"command","data":null,"text":"no metadata"}',
        '{"kind":"say","data":17}', json.dumps(record(3)),
        '{"kind":',  # An interrupted final write is not an event.
    ]), encoding="utf-8")
    events = read_chat_events(path, limit=3)
    assert [e.text for e in events] == [record(2)["text"], "no metadata", record(3)["text"]]
    assert len(ChatSession(session_id="mixed", directory=tmp_path).events) == 4


def test_unreadable_encoding_is_not_silently_accepted(tmp_path):
    path = tmp_path / "broken.jsonl"
    path.write_bytes(b'{"kind":"say","text":"old"}\n\xff\n')
    with pytest.raises(UnicodeError):
        read_chat_events(path, limit=1)
    assert read_chat_events(tmp_path / "missing.jsonl", limit=1) == []
