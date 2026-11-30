"""The living field must not eat the contrast it sits under.

``LivingField`` paints a drifting lattice behind the whole window in the
symbiotic theme.  The palette audit measures ``ink4`` against the flat
``field`` token -- 6.59:1 -- but the field is not flat any more: the lattice
adds accent at low alpha, and a bright fibre under a 9px label is exactly the
kind of thing that turns a passing palette into an unreadable screen.

So this test measures the *rendered* field, not the token.  It grabs a frame,
takes only the flat tiles (a tile with low variance is background; text and
borders are not), and checks the brightest one against the darkest text token.

The bound is derived, not guessed: ``ink4`` is 6.59:1 on ``#030B14``, and the
field's own luminance is allowed to rise until that ratio reaches 4.5.  That
happens at luminance 0.062.  The measured p99 is 0.047, so the field has room
-- but if someone raises the lattice's alpha or its accent, this fails before
a user has to squint at it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SHOT = ROOT / "scripts" / "qml_shot.py"

pytest.importorskip("PySide6", reason="the QML surface needs PySide6 to render")
pytest.importorskip("PIL", reason="reading the frame needs Pillow")


def _luminance(path: Path):
    from PIL import Image
    import numpy as np

    image = Image.open(path).convert("RGB")
    pixels = np.asarray(image).astype(np.float32) / 255.0

    def linear(channel):
        return np.where(
            channel <= 0.03928, channel / 12.92, ((channel + 0.055) / 1.055) ** 2.4
        )

    return (
        0.2126 * linear(pixels[:, :, 0])
        + 0.7152 * linear(pixels[:, :, 1])
        + 0.0722 * linear(pixels[:, :, 2])
    )


def _flat_tile_luminances(lum, tile: int = 20, flat_std: float = 0.004):
    """Flat tiles that are *background*, not a panel.

    A flat tile is not automatically the field: a tinted card is flat too, and
    an earlier version of this test measured a mint-tinted panel at luminance
    0.05 and called it the field.  The field is the darkest thing on screen --
    every panel sits on top of it and is lighter -- so the sample is the flat
    tiles in the bottom decile of luminance.  That is a property of the
    design, not a magic number: if the field ever became lighter than the
    panels, the surface would be unreadable for reasons this test is not
    about.
    """
    import numpy as np

    height, width = lum.shape
    values = []
    for y in range(0, height - tile, tile):
        for x in range(0, width - tile, tile):
            block = lum[y : y + tile, x : x + tile]
            if block.std() < flat_std:
                values.append(float(block.mean()))
    values = np.array(sorted(values))
    if values.size == 0:
        return values
    cutoff = np.percentile(values, 10)
    return values[values <= cutoff]


@pytest.fixture(scope="module")
def symbiotic_frame(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("frame") / "symbiotic.png"
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    result = subprocess.run(
        [sys.executable, str(SHOT), "--theme", "symbiotic", "--out", str(out)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if not out.exists():
        pytest.skip(f"could not render a frame: {result.stderr[-400:]}")
    return out


def test_the_field_alpha_budget_keeps_ink4_readable() -> None:
    """The field's own alphas, composited, must leave ink4 at AA.

    Measuring the rendered frame turned out to be the wrong instrument: the
    field is a *gradient*, so the brightest flat tile moves with the phase of
    the drift, and a 3x-brighter lattice still passed because the sample
    happened to land in a dark corner.  A metric that depends on where the
    animation is when you grab it is not a gate.

    So this reads the alphas out of ``LivingField.qml`` and composites them
    the way the canvas does: three radial wells over the base, then the
    fibres, then the vignette.  The worst case is the well centre, where the
    gradient is at full strength.  That number is deterministic.
    """
    import re

    from gigaforge.desktop.qml_tokens import contrast, tokens

    source = (ROOT / "gigaforge" / "desktop" / "qml" / "LivingField.qml").read_text(
        encoding="utf-8"
    )
    colours = tokens("symbiotic").colours

    # ``well(..., root.accent, 0.10)`` -- the last argument is the alpha.
    wells = re.findall(r"well\([^,]+,[^,]+,[^,]+,\s*root\.(\w+),\s*([0-9.]+)\)", source)
    assert wells, "could not read the well alphas out of LivingField.qml"

    # Fibres: ``ctx.globalAlpha = 0.055 + 0.03 * Math.sin(...)`` -- worst case
    # is the peak of that expression.
    fibre = re.search(r"ctx\.globalAlpha = ([0-9.]+) \+ ([0-9.]+) \* Math\.sin", source)
    assert fibre, "could not read the fibre alpha out of LivingField.qml"
    fibre_peak = float(fibre.group(1)) + float(fibre.group(2))

    # Composite: base, then each well at its alpha, then one fibre at peak.
    # The vignette only darkens, so it is not part of the worst case.
    def blend(bg: str, fg: str, alpha: float) -> str:
        bg_rgb = [int(bg[i : i + 2], 16) for i in (1, 3, 5)]
        fg_rgb = [int(fg[i : i + 2], 16) for i in (1, 3, 5)]
        out = [round(b * (1 - alpha) + f * alpha) for b, f in zip(bg_rgb, fg_rgb)]
        return "#%02X%02X%02X" % tuple(out)

    # ``root.accent`` is bound to ``themeTokens.primary`` in Main.qml; the
    # token object has no ``accent`` key of its own.
    alias = {"accent": "primary", "secondary": "aqua", "tertiary": "lilac"}

    surface = colours["field"]
    for token_name, alpha in wells:
        surface = blend(surface, colours[alias.get(token_name, token_name)], float(alpha))
    surface = blend(surface, colours[alias["accent"]], fibre_peak)

    ratio = contrast(colours["ink4"], surface)
    assert ratio >= 4.5, (
        f"the field composites to {surface} at its brightest point; ink4 "
        f"{colours['ink4']} is only {ratio:.2f}:1 on it. Lower a well alpha or "
        f"the fibre alpha in LivingField.qml."
    )


def test_the_field_is_actually_painted(symbiotic_frame: Path) -> None:
    """A flat fill would pass the contrast test trivially and look dead."""
    import numpy as np

    lum = _luminance(symbiotic_frame)
    strip = lum[300:700, 300:420]
    assert float(strip.std()) > 0.002, (
        "the field strip is flat -- LivingField is not painting, so the "
        "contrast test above is measuring a plain rectangle"
    )
