"""Generate a PNG with a red SUBSCRIBE button + white bell icon (no @handle).

Saves to shorts-video/assets/subscribe_btn.png (RGBA).

Configurable via .env:
    SUBSCRIBE_BUTTON_TEXT   text to render on the button (default: SUBSCRIBE)
    SUBSCRIBE_BUTTON_FONT   absolute path to a heavy/black-weight TTF font
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")

ASSETS = PROJECT / "shorts-video" / "assets"
ASSETS.mkdir(exist_ok=True)

CANVAS_W = 1300
CANVAS_H = 280

SUBSCRIBE_TEXT = os.getenv("SUBSCRIBE_BUTTON_TEXT", "SUBSCRIBE")
FONT_BLACK = os.getenv("SUBSCRIBE_BUTTON_FONT", r"C:\Windows\Fonts\impact.ttf")


def draw_bell(draw, cx, cy, size, color):
    """Draw a stylized bell (notification icon) centered on (cx, cy)."""
    s = size
    handle_w = int(s * 0.18)
    draw.rounded_rectangle(
        [cx - handle_w // 2, cy - int(s * 0.68), cx + handle_w // 2, cy - int(s * 0.5)],
        radius=int(s * 0.06),
        fill=color,
    )
    bell_w = int(s * 0.82)
    draw.pieslice(
        [cx - bell_w // 2, cy - int(s * 0.52), cx + bell_w // 2, cy + int(s * 0.42)],
        start=180, end=360, fill=color,
    )
    draw.rectangle(
        [cx - bell_w // 2, cy - int(s * 0.05), cx + bell_w // 2, cy + int(s * 0.18)],
        fill=color,
    )
    rim_w = int(s * 1.0)
    rim_h = int(s * 0.16)
    draw.rounded_rectangle(
        [cx - rim_w // 2, cy + int(s * 0.15), cx + rim_w // 2, cy + int(s * 0.15) + rim_h],
        radius=int(s * 0.06),
        fill=color,
    )
    clap_r = int(s * 0.11)
    draw.ellipse(
        [cx - clap_r, cy + int(s * 0.34), cx + clap_r, cy + int(s * 0.34) + clap_r * 2],
        fill=color,
    )


def main():
    img = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype(FONT_BLACK, 108)
    except OSError as e:
        raise SystemExit(
            f"Could not load font from SUBSCRIBE_BUTTON_FONT={FONT_BLACK!r}: {e}\n"
            f"Set SUBSCRIBE_BUTTON_FONT in .env to an absolute path of a TTF font on your machine.\n"
            f"  Windows example: C:\\Windows\\Fonts\\impact.ttf\n"
            f"  macOS example:   /System/Library/Fonts/Supplemental/Impact.ttf\n"
            f"  Linux example:   /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        )
    tb = draw.textbbox((0, 0), SUBSCRIBE_TEXT, font=font)
    tw = tb[2] - tb[0]
    th = tb[3] - tb[1]

    bell_size = 130
    gap = 30
    pad_x = 60
    btn_h = 220
    btn_w = bell_size + gap + tw + pad_x * 2
    btn_x = (CANVAS_W - btn_w) // 2
    btn_y = (CANVAS_H - btn_h) // 2

    draw.rounded_rectangle(
        [btn_x, btn_y, btn_x + btn_w, btn_y + btn_h],
        radius=btn_h // 2, fill=(255, 0, 0, 255),
    )
    draw.rounded_rectangle(
        [btn_x, btn_y, btn_x + btn_w, btn_y + btn_h],
        radius=btn_h // 2, outline=(160, 0, 0, 255), width=4,
    )

    bell_cx = btn_x + pad_x + bell_size // 2
    bell_cy = btn_y + btn_h // 2
    draw_bell(draw, bell_cx, bell_cy, bell_size, (255, 255, 255, 255))

    tx = btn_x + pad_x + bell_size + gap - tb[0]
    ty = btn_y + (btn_h - th) // 2 - tb[1]
    draw.text((tx, ty), SUBSCRIBE_TEXT, font=font, fill=(255, 255, 255, 255))

    out = ASSETS / "subscribe_btn.png"
    img.save(out)
    print(f"done: {out}  ({CANVAS_W}x{CANVAS_H})")


if __name__ == "__main__":
    main()
