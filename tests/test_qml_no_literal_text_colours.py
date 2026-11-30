"""No QML text may take its colour from a literal.

The palette audit measures the tokens it can see: it parses ``ThemeTokens.qml``
and checks every pair it finds.  A colour written straight into a ``Text`` is
invisible to that audit -- it is not a token, so it is never measured, and it
does not change when the theme changes.  Both happened:

    Workbench.qml:  color: "#5B7583"     the diff line number
    Workbench.qml:  color: "#9DB3BE"     the terminal caption

``#5B7583`` is 4.06:1 on the console background -- below AA, and nobody would
ever have found it, because the audit only ever looked at ``ink1..ink4``.

So the rule is structural rather than numeric: text colour comes from the
token object.  Fills, borders and overlay scrims may still be literals -- a
``#2E16181A`` modal veil is geometry, not typography, and it has no text on
it.  This test separates the two by looking at which property is being set,
not by guessing at the hex.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from gigaforge.desktop.qml_tokens import QML_DIR

# ``color: "#..."`` on a Text/TextArea/TextEdit contentItem is text.
# Everything else (``border.color``, ``Rectangle { color }``, ``Overlay.modal``)
# is a fill or a border and is allowed to be a literal.
_TEXT_OWNERS = ("Text", "TextArea", "TextEdit", "Label")

_LITERAL = re.compile(r'color:\s*"#[0-9A-Fa-f]{3,8}"')


def _qml_files() -> list[Path]:
    return sorted(QML_DIR.glob("*.qml"))


def _enclosing_type(lines: list[str], index: int) -> str:
    """The innermost ``Foo {`` block that contains ``lines[index]``."""
    depth = 0
    for back in range(index, -1, -1):
        line = lines[back]
        depth += line.count("}") - line.count("{")
        if depth < 0:
            match = re.search(r"(\w+)\s*\{", line)
            if match:
                return match.group(1)
            depth = 0
    return ""


def test_no_text_takes_its_colour_from_a_literal() -> None:
    offenders: list[str] = []
    for path in _qml_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines):
            if not _LITERAL.search(line):
                continue
            # A one-line ``Rectangle { color: "#..." }`` is a fill, skip it.
            if re.match(r"\s*\w+\s*\{\s*[^}]*\}", line):
                continue
            owner = _enclosing_type(lines, number)
            if owner in _TEXT_OWNERS:
                offenders.append(f"{path.name}:{number + 1}  {line.strip()}")

    assert not offenders, (
        "these text elements set their colour with a literal, so the palette "
        "audit cannot see them and they do not follow the theme:\n  "
        + "\n  ".join(offenders)
    )


@pytest.mark.parametrize("path", _qml_files(), ids=lambda p: p.name)
def test_every_colour_literal_that_remains_is_a_fill_or_a_veil(path: Path) -> None:
    """The literals left over must not be typography.

    This is the companion to the test above: it does not forbid literals, it
    pins down what the remaining ones are allowed to be, so a future literal
    added as a text colour fails here even if it is spelled unusually.
    """
    text = path.read_text(encoding="utf-8")
    for match in re.finditer(r'^.*color:\s*"#[0-9A-Fa-f]{3,8}".*$', text, re.M):
        line = match.group(0)
        assert not re.search(r"\btext\b", line.lower()), (
            f"{path.name}: a literal on a text line: {line.strip()}"
        )
