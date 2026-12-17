"""Draw the app icon: "26.2" with a blue bar showing miles done out of the plan total.

Run:  python sync/icon.py OUT_DIR   (reads data/dashboard.json)
Writes icon-192.png, icon-512.png and apple-touch-icon.png into OUT_DIR.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "sync" / "fonts" / "Inter-ExtraBold.ttf"
INK, BLUE, TRACK, WHITE = (11, 11, 12), (31, 94, 255), (217, 220, 225), (255, 255, 255)


def progress() -> float:
    try:
        road = json.loads((ROOT / "data" / "dashboard.json").read_text())["road"]
        return max(0.0, min(1.0, road["miles"] / road["total"]))
    except Exception:
        return 0.0


def draw(pct: float, size: int = 1024) -> Image.Image:
    s = 1024
    im = Image.new("RGB", (s, s), WHITE)
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(str(FONT), 330)
    b = d.textbbox((0, 0), "26.2", font=f)
    w, h = b[2] - b[0], b[3] - b[1]
    top = (s - h) / 2 - 40
    d.text(((s - w) / 2 - b[0], top - b[1]), "26.2", font=f, fill=INK)
    y = top + h + 70
    x0, x1, bh = 232, 792, 44
    d.rounded_rectangle((x0, y, x1, y + bh), bh // 2, fill=TRACK)
    if pct > 0:
        d.rounded_rectangle((x0, y, max(x0 + bh, x0 + (x1 - x0) * pct), y + bh), bh // 2, fill=BLUE)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "site" / "icons")
    out.mkdir(parents=True, exist_ok=True)
    p = progress()
    big = draw(p)
    for name, px in [("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180)]:
        big.resize((px, px), Image.LANCZOS).save(out / name)
    print(f"icons drawn at {p:.0%} progress")
