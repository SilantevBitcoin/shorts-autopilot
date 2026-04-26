"""Build a looping MOV with a ±30% pulse animation for the SUBSCRIBE button.

Pipeline:
  1. Read shorts-video/assets/subscribe_btn.png.
  2. Generate 96 frames with sinusoidal scaling.
  3. Encode to MOV with PNG codec (rgba, lossless, alpha guaranteed).
     1.6s @ 60fps loop.

Output: shorts-video/assets/subscribe_pulse.mov

You only need to regenerate this if subscribe_btn.png changes or you
want to tweak the pulse parameters below.
"""
import math
import os
import subprocess
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")

FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")

ASSETS = PROJECT / "shorts-video" / "assets"

SRC_PNG = ASSETS / "subscribe_btn.png"
OUT_FILE = ASSETS / "subscribe_pulse.mov"

FPS = 60
DURATION_S = 1.6
PULSE_AMP = 0.30          # ±30% scale
CANVAS_PAD = 10


def main():
    if not SRC_PNG.exists():
        raise SystemExit(
            f"Missing {SRC_PNG}. Run scripts/_make_subscribe_png.py first to generate the source button."
        )

    src = Image.open(SRC_PNG).convert("RGBA")
    w, h = src.size
    peak = 1.0 + PULSE_AMP
    cw = int(math.ceil(w * peak)) + CANVAS_PAD * 2
    ch = int(math.ceil(h * peak)) + CANVAS_PAD * 2
    # libvpx-vp9 needs even dimensions for yuva420p
    if cw % 2:
        cw += 1
    if ch % 2:
        ch += 1

    n_frames = int(round(FPS * DURATION_S))
    print(f"canvas: {cw}x{ch}, frames: {n_frames}")

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i in range(n_frames):
            phase = 2 * math.pi * i / n_frames
            scale = 1.0 + PULSE_AMP * math.sin(phase)
            sw = max(2, int(round(w * scale)))
            sh = max(2, int(round(h * scale)))
            scaled = src.resize((sw, sh), Image.LANCZOS)
            canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            x = (cw - sw) // 2
            y = (ch - sh) // 2
            canvas.paste(scaled, (x, y), scaled)
            canvas.save(tmp / f"{i:04d}.png")

        cmd = [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(FPS),
            "-i", str(tmp / "%04d.png"),
            "-c:v", "png",                           # PNG codec inside MOV — alpha guaranteed
            "-pix_fmt", "rgba",
            str(OUT_FILE),
        ]
        r = subprocess.run(cmd, check=False)
        if r.returncode != 0:
            print(f"ffmpeg exit {r.returncode}")
            raise SystemExit(r.returncode)

    print(f"done: {OUT_FILE} ({cw}x{ch}, {n_frames} frames, loop {DURATION_S}s)")


if __name__ == "__main__":
    main()
