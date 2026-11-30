"""Crop the same region out of the reference and our frame, stack them, and
report the per-region pixel difference.

The point is not a single global score -- a global score hides the fact that
one panel is 40px off while the rest matches.  Each region is compared on its
own, and the numbers are printed so a fix can be aimed at the region that is
actually wrong.

    python qa2/region_cmp.py --ref ref.png --ours ours.png --out cmp.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

# Regions as fractions of the frame, taken from the reference's own grid:
#   .shell  grid-template-columns: var(--left) 1fr var(--right)
#           grid-template-rows: 52px 1fr, gap 10px, padding 0 12px 12px
#   .workspace  rows 166px 1fr 120px
REGIONS = {
    "header":   (0.00, 0.00, 1.00, 0.055),
    "rail":     (0.00, 0.055, 0.135, 1.00),
    "hero":     (0.135, 0.055, 0.845, 0.235),
    "chat":     (0.135, 0.235, 0.600, 0.870),
    "graph":    (0.600, 0.235, 0.845, 0.870),
    "composer": (0.135, 0.870, 0.845, 1.00),
    "context":  (0.845, 0.055, 1.00, 1.00),
}


def crop(im: Image.Image, box) -> Image.Image:
    w, h = im.size
    return im.crop((int(box[0] * w), int(box[1] * h),
                    int(box[2] * w), int(box[3] * h)))


def diff_score(a: Image.Image, b: Image.Image) -> float:
    """Mean absolute difference per channel, 0..255."""
    if a.size != b.size:
        b = b.resize(a.size)
    d = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    hist = d.histogram()
    total = 0
    for channel in range(3):
        band = hist[channel * 256:(channel + 1) * 256]
        total += sum(i * n for i, n in enumerate(band))
    return total / (a.size[0] * a.size[1] * 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--ours", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", default="")
    args = ap.parse_args()

    ref = Image.open(args.ref).convert("RGB")
    ours = Image.open(args.ours).convert("RGB")
    if ref.size != ours.size:
        ours = ours.resize(ref.size)

    names = [args.only] if args.only else list(REGIONS)
    rows = []
    for name in names:
        box = REGIONS[name]
        a, b = crop(ref, box), crop(ours, box)
        score = diff_score(a, b)
        rows.append((name, score, a, b))
        print(f"{name:10s} {score:7.2f}")

    # Stack: reference on top, ours below, with a label strip.
    pad = 8
    width = max(r[2].width for r in rows)
    height = sum(r[2].height + r[3].height + 26 + pad * 2 for r in rows)
    canvas = Image.new("RGB", (width, height), (10, 14, 20))
    draw = ImageDraw.Draw(canvas)
    y = 0
    for name, score, a, b in rows:
        draw.text((6, y + 4), f"{name}  diff={score:.1f}", fill=(120, 240, 220))
        y += 20
        canvas.paste(a, (0, y))
        y += a.height + 2
        canvas.paste(b, (0, y))
        y += b.height + pad
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    canvas.save(args.out)
    print(f"wrote {args.out} {canvas.width}x{canvas.height}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
