"""Turn the Figma export of the Compago mark into compago/ui/brand_shapes.py.

The mark (Figma "Grünes Signet mit Punktraster", developer, 03.12.2026) has two parts:
- "Light link": one filled path.
- "Dark link": a dark path with a sage dot raster clipped to it by an SVG <mask>.
Qt's SVG renderer ignores masks, so the dots would spill out. Instead this script reads every
dot (centre and radius) from the raster path, and ui/brand.py paints mark, mask and dots
with QPainter – exact and sharp at every size.

Run:  .venv/Scripts/python tools/extract_brand.py
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "compago" / "assets" / "brand"
OUT = ROOT / "compago" / "ui" / "brand_shapes.py"

# positions of the two parts inside the 288 × 270 Figma frame
LIGHT_AT = (41.939998626708984, 76.22099304199219)
DARK_AT = (106.20000457763672, 43.64030456542969)


def attr(svg, path_id, name):
    """Attribute `name` of the <path id="path_id" …> element."""
    tag = re.search(r'<path id="%s"[^>]*>' % re.escape(path_id), svg).group(0)
    return re.search(r'\s%s="([^"]*)"' % name, tag).group(1)      # \s: "d" must not match "id"


def dots(d):
    """Every circle of the raster path: (cx, cy, r). Each sub-path is one circle that starts at
    its leftmost point; its rightmost x gives the diameter."""
    out = []
    for sub in re.split(r"(?=M)", d):
        numbers = [float(n) for n in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", sub)]
        if len(numbers) < 4:
            continue
        xs = numbers[0::2]
        left, right, cy = min(xs), max(xs), numbers[1]
        r = (right - left) / 2
        out.append((round(left + r, 3), round(cy, 3), round(r, 3)))
    return out


def main():
    light = (BRAND / "compago_light_link.svg").read_text(encoding="utf-8")
    dark = (BRAND / "compago_dark_link.svg").read_text(encoding="utf-8")
    raster_id = re.search(r'<path id="(Salbeigr[^"]*Punktraster)"', dark).group(1)
    data = {
        "LIGHT_PATH": attr(light, "Vector", "d"),
        "LIGHT_COLOR": attr(light, "Vector", "fill"),
        "DARK_PATH": attr(dark, "Vector", "d"),
        "DARK_COLOR": attr(dark, "Vector", "fill"),
        "DOT_COLOR": attr(dark, raster_id, "fill"),
        "DOT_STROKE": float(attr(dark, raster_id, "stroke-width")),
    }
    found = dots(attr(dark, raster_id, "d"))
    lines = ['"""The Compago mark as numbers – made by tools/extract_brand.py from the Figma export',
             '(compago/assets/brand). Do not edit by hand: change the Figma file and run the script."""',
             "", "FRAME = (288.0, 270.0)", f"LIGHT_AT = {LIGHT_AT}", f"DARK_AT = {DARK_AT}"]
    lines += [f"{k} = {v!r}" for k, v in data.items()]
    lines.append("DOTS = (   # (cx, cy, r) in the dark part's own coordinates")
    for i in range(0, len(found), 6):
        lines.append("    " + " ".join(f"{d!r}," for d in found[i:i + 6]))
    lines.append(")")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(found)} dots -> {OUT}")


if __name__ == "__main__":
    main()
