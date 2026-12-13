"""Parsing helpers for model replies wrapped in tool or diff envelopes."""

from __future__ import annotations

from typing import Any, Mapping


def _unwrap_text_envelope(text: str) -> str:
    """The prose inside a diff envelope, or ``text`` unchanged.

    **The failure.**  Measured live on the document goal: the reply was

        ```diff
        diff --git a/gigaforge_run_explanation.md b/...
        new file mode 100644
        --- /dev/null
        +++ b/gigaforge_run_explanation.md
        @@ -0,0 +1,1023 @@
        +## GigaForge Run Explanation
        ...
        ```

    The model wrote the document correctly and then wrapped it in a patch,
    because every other phase of this harness speaks diff.  Rejecting that would
    throw away a correct document and pay for a second call to get the same
    text without the wrapper.

    **The rule.**  A fenced ``diff`` block that is most of the reply is an
    envelope, and the added lines are the product.  Unwrapping is a computation
    — the harness can do it exactly — so it does, instead of asking the model to
    try again.  A reply that is not a diff envelope is returned unchanged.
    """
    import re as _re

    stripped = text.strip()
    # A JSON tool-call envelope: measured live on the analysis goal, the reply
    # was [{"tool": "chat-answer", "args": {"response": "The issue with mul
    # is..."}}] — a correct diagnosis inside a call record.  The content is
    # there and extraction is exact, so the harness extracts it.
    if stripped[:1] in "[{":
        unwrapped = _unwrap_json_envelope(stripped)
        if unwrapped:
            return unwrapped
    fence = _re.match(r"^```(?:diff|patch)\s*\n(.*?)\n```\s*$", stripped, _re.DOTALL)
    if not fence:
        return text
    body = fence.group(1)
    if len(body) < 0.6 * len(stripped):
        return text
    if not _re.search(r"^(diff --git|--- |\+\+\+ |@@ )", body, _re.MULTILINE):
        # A fenced block that is not a patch may still be a call envelope:
        # measured live, the document goal answered with
        # ```diff\nwrite_file("x.md", """# Doc...""")\n``` — the fence says diff,
        # the body is a call.  The content is in there and extraction is exact.
        return _unwrap_call_envelope(body) or text
    added: list[str] = []
    for line in body.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added.append(line[1:])
        elif line.startswith("@@"):
            added.append("")
    prose = "\n".join(added).strip()
    if prose:
        return prose
    return _unwrap_call_envelope(body) or text


def _unwrap_call_envelope(body: str) -> str:
    """The content argument of a ``write_file(...)``-shaped call, or ``""``.

    **The failure.**  Measured live, twice in a row: the document goal answered
    with

        write_file(
          "gigaforge_run_explanation.md",
          \"\"\"# GigaForge Run Explanation

        ## Intake
        ...
        \"\"\"
        )

    The document is *in there*, complete and correct.  Rejecting it costs a
    second call and gets the same text with a different wrapper — the model is
    not confused about the content, it is confused about the channel, because
    every other phase of this harness speaks tool calls.

    **The rule.**  If the body is a call whose last argument is a triple-quoted
    string, that string is the product.  Extraction is exact, so the harness
    does it.  A body that is not that shape returns ``""`` and the caller keeps
    its rejection.
    """
    import re as _re

    match = _re.search(
        r'"""(.+?)"""|\'\'\'(.+?)\'\'\'', body, _re.DOTALL
    )
    if not match:
        return ""
    content = match.group(1) if match.group(1) is not None else match.group(2)
    content = (content or "").strip()
    # A one-line string is a path, not a document.
    if len(content) < 80:
        return ""
    return content


def _unwrap_json_envelope(text: str) -> str:
    """The prose inside a JSON tool-call record, or ``""``.

    **The failure.**  Measured live on the analysis goal: the reply was

        [{"tool": "chat-answer", "args": {"response": "The issue with the 'mul'
        function in calc.py is that it incorrectly implements addition..."}}]

    A correct diagnosis, inside a call record.  The model is answering through
    the only channel it has been shown — a tool call — and the harness was
    delivering the record instead of the answer.

    **The rule.**  Walk the JSON for the first string that is long enough to be
    prose and is not a tool name or a key.  Extraction is exact; a reply that is
    not a call record returns ``""`` and the caller keeps it unchanged.
    """
    import json as _json

    try:
        data = _json.loads(text)
    except (TypeError, ValueError):
        return ""
    candidates: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            candidates.append(node)
        elif isinstance(node, Mapping):
            for key, value in node.items():
                if str(key).lower() in {"tool", "name", "action", "type", "path"}:
                    continue
                walk(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(data)
    for candidate in candidates:
        body = candidate.strip()
        if len(body) >= 40 and "\n" in body or len(body) >= 120:
            return body
    return ""


def _tool_envelope_issue(text: str) -> str:
    """The reason a reply is a tool call rather than an answer, or ``""``.

    **The failure.**  A text product's reply is the deliverable, so a reply that
    *describes* how to produce the deliverable is a miss.  Measured live on the
    document goal: the answer was a fenced ``diff`` block containing
    ``write_file("how_gigaforge_run_works.md", \"\"\"# How ...\"\"\")``.  Every
    section title was in it, so the section check passed and the run was
    accepted — the person asked for a document and got a code block.

    **The rule.**  A reply is an envelope when its *body* is a fenced block and
    that block contains a call-shaped line: an identifier followed by ``(`` at
    the start of a line, or a ``write_file``/``create_file``/``apply_patch``
    name anywhere.  Prose that happens to contain a code sample is not an
    envelope — the check requires the fenced block to be most of the reply.
    """
    import re as _re

    stripped = text.strip()
    if not stripped:
        return ""
    fence = _re.match(r"^```[a-zA-Z0-9_-]*\s*\n(.*?)\n```\s*$", stripped, _re.DOTALL)
    if not fence:
        return ""
    body = fence.group(1)
    # The fenced block must be most of the reply: a short code sample inside a
    # long answer is a sample, not an envelope.
    if len(body) < 0.6 * len(stripped):
        return ""
    call_shaped = _re.search(
        r"^\s*(?:write_file|create_file|apply_patch|edit_file|str_replace|"
        r"[a-z_][a-z0-9_]*)\s*\(",
        body,
        _re.MULTILINE,
    )
    if not call_shaped:
        return ""
    return (
        "the reply is a tool call, not an answer: it is a fenced block "
        "containing a call-shaped line. Write the product itself."
    )
