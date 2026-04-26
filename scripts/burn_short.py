"""Build the final shorts file with subtitles + animated CTA overlay.

Pipeline:
  1. shorts-video/ready-shorts/NNN.mp4 — source vertical video without subtitles
     (you put it there).
  2. If trans/NNN.words.json is missing — transcription runs (faster-whisper
     large-v3, word-level timestamps).
  3. A combined ASS subtitle track is generated:
       - top: a pulsing red SUBSCRIBE button (PNG/MOV overlay) plus a black
         pill with the @handle below it (typewriter animation).
       - bottom: word-by-word subtitles (white + yellow active word + pop-scale).
  4. ffmpeg burns in the ASS track and overlays subscribe_pulse.mov on the
     CTA windows computed from video duration.
  5. Output: shorts-video/ready-shorts/NNN-s.mp4.

CTA windows by duration:
  <20s : 2 windows (start + 6s before end)
  20-30s: 3 windows (start + middle + 5s before end)
  31-44s: 4 windows (evenly spaced)
  45-60s: 5 windows (evenly spaced)

Usage (Python 3.12 required because faster-whisper is installed there):
  py -3.12 scripts/burn_short.py 005

Configuration (read from .env at project root):
  HANDLE_TEXT      — the "@yourhandle" string drawn in the top capsule
  FFMPEG_PATH      — "ffmpeg" if on PATH, otherwise an absolute path to ffmpeg
"""
import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")

# ============ CONFIG (from .env) ============
FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")
HANDLE_TEXT = os.getenv("HANDLE_TEXT", "@your_handle")

# ============ PATHS ============
SHORTS = PROJECT / "shorts-video"
READY = SHORTS / "ready-shorts"
TRANS = SHORTS / "trans"
ASSETS = SHORTS / "assets"

# ============ RENDER CONSTANTS ============
PLAY_W = 1080
PLAY_H = 1920

TYPEWRITER_S = 1.2
WINDOW_S = 4.0
SUBSCRIBE_CANVAS_H = 384
SUBSCRIBE_TOP_MARGIN_VIDEO = 90        # vertical position of the subscribe button (px from video top)
HANDLE_GAP_BELOW_CANVAS = 40           # gap between subscribe button bottom and @handle pill top


ASS_HEADER_TEMPLATE = """[Script Info]
ScriptType: v4.00+
PlayResX: {play_w}
PlayResY: {play_h}
ScaledBorderAndShadow: yes
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
{events}
"""


def fmt_ass_ts(s: float) -> str:
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = s - h * 3600 - m * 60
    return f"{h}:{m:02d}:{sec:05.2f}"


def build_style_line(name, font, size, primary, outline, back, bold, border_style,
                     outline_w, shadow, alignment, marginv):
    return (
        f"Style: {name},{font},{size},{primary},&H000000FF,{outline},{back},"
        f"{-1 if bold else 0},0,0,0,100,100,0,0,{border_style},{outline_w},{shadow},"
        f"{alignment},60,60,{marginv},204"
    )


def clean_word(w: str) -> str:
    return w.strip()


def group_words(words, max_words, max_gap=0.45, break_on_punct=True):
    phrases = []
    cur = []
    punct_ends = (".", "!", "?")
    for i, w in enumerate(words):
        cur.append(w)
        end_here = False
        if len(cur) >= max_words:
            end_here = True
        if break_on_punct and any(w["word"].rstrip().endswith(p) for p in punct_ends):
            end_here = True
        if i + 1 < len(words):
            gap = words[i + 1]["start"] - w["end"]
            if gap > max_gap:
                end_here = True
        else:
            end_here = True
        if end_here and cur:
            phrases.append(cur)
            cur = []
    return phrases


def extend_last_phrase(phrases, duration):
    if not phrases:
        return
    last = phrases[-1]
    if last:
        last[-1] = {**last[-1], "end": max(last[-1]["end"], duration - 0.1)}


def phrase_timespan(phrase, next_phrase=None, pad_end=0.15):
    start = phrase[0]["start"]
    end = phrase[-1]["end"]
    if next_phrase:
        end = min(next_phrase[0]["start"] - 0.02, end + pad_end)
    else:
        end = end + pad_end
    if end <= start:
        end = start + 0.2
    return start, end


def compute_windows(duration, win=WINDOW_S):
    start = 1.0
    if duration < 20:
        end_start = duration - 6.0
        return [(start, start + win), (end_start, end_start + win)]
    if duration <= 30:
        end_start = duration - 5.0
        mid_start = duration / 2.0 - win / 2.0
        return [(start, start + win), (mid_start, mid_start + win), (end_start, end_start + win)]
    if duration <= 44:
        end_start = duration - 5.0
        step = (end_start - start) / 3.0
        return [(start + i * step, start + i * step + win) for i in range(4)]
    if duration <= 60:
        end_start = duration - 5.0
        step = (end_start - start) / 4.0
        return [(start + i * step, start + i * step + win) for i in range(5)]
    return [(start, start + win)]


def compute_handle_margin_v():
    """MarginV for the top @handle pill (alignment=8, ASS PlayResY=1920).
    Layout (top-down): subscribe_pulse.mov → gap → @handle pill.
    Returns the top-edge offset of the handle in ASS coordinates."""
    handle_top_video = SUBSCRIBE_TOP_MARGIN_VIDEO + SUBSCRIBE_CANVAS_H + HANDLE_GAP_BELOW_CANVAS
    return int(handle_top_video / 2)


def build_top_style():
    """Style for word-by-word subtitles at the bottom (white + yellow active word + pop)."""
    return build_style_line(
        name="Subs",
        font="Montserrat",
        size=84,
        primary="&H00FFFFFF",
        outline="&H00000000",
        back="&H80000000",
        bold=True,
        border_style=1,
        outline_w=7,
        shadow=0,
        alignment=2,                       # bottom center
        marginv=140,
    )


def build_handle_styles(margin_v):
    """Styles for the @handle at the top: black pill (HandleBg) + white text with thin outline (Handle).
    alignment=8 (top center), positioned right under the subscribe_pulse button."""
    size = 68
    handle_bg = build_style_line(
        name="HandleBg",
        font="Arial",
        size=size,
        primary="&HFF000000",               # fully transparent text
        outline="&H19000000",               # pill background (90% black)
        back="&H19000000",
        bold=True,
        border_style=3,
        outline_w=20,
        shadow=0,
        alignment=8,
        marginv=margin_v,
    )
    handle = build_style_line(
        name="Handle",
        font="Arial",
        size=size,
        primary="&H00FFFFFF",
        outline="&H00000000",
        back="&H00000000",
        bold=True,
        border_style=1,
        outline_w=3,
        shadow=0,
        alignment=8,
        marginv=margin_v,
    )
    return handle_bg + "\n" + handle


def wrap_two_lines_with_spacer(part_strings, displayed, base_size, spacer_size):
    """If the combined text is long enough — wrap to 2 lines with a smaller
    spacer line between them (effectively +50% line gap)."""
    plain = " ".join(t for t, _ in displayed)
    if len(plain) <= 12 or len(displayed) < 2:
        return " ".join(part_strings)

    total = sum(len(t) for t, _ in displayed) + len(displayed) - 1
    target = total // 2
    acc = 0
    break_at = None
    for k, (t, _) in enumerate(displayed):
        acc += len(t) + (1 if k > 0 else 0)
        if acc >= target and k + 1 < len(displayed):
            break_at = k + 1
            break
    if break_at is None:
        return " ".join(part_strings)

    line1 = " ".join(part_strings[:break_at])
    line2 = " ".join(part_strings[break_at:])
    return f"{line1}\\N{{\\fs{spacer_size}}}\\h{{\\fs{base_size}}}\\N{line2}"


def gen_top_events(words, duration):
    """Word-by-word subtitles with active-word highlight (pop-scale + yellow)."""
    phrases = group_words(words, max_words=3, max_gap=0.5)
    extend_last_phrase(phrases, duration)

    base_size = 84
    spacer_size = int(base_size * 0.5)
    events = []
    for pi, ph in enumerate(phrases):
        nxt = phrases[pi + 1] if pi + 1 < len(phrases) else None
        ph_end = phrase_timespan(ph, nxt, pad_end=0.1)[1]

        suffix_idx = {i for i, w in enumerate(ph)
                      if i > 0 and clean_word(w["word"]).startswith("-")}

        for wi, w in enumerate(ph):
            seg_start = w["start"]
            seg_end = w["end"] if wi + 1 < len(ph) else ph_end
            if seg_end <= seg_start:
                seg_end = seg_start + 0.2

            displayed = []
            for j, wj in enumerate(ph):
                tok = clean_word(wj["word"])
                if j in suffix_idx and displayed:
                    prev_tok, prev_active = displayed[-1]
                    displayed[-1] = (prev_tok + tok, prev_active or j == wi)
                else:
                    displayed.append((tok, j == wi))

            pop_ms = min(160, int((seg_end - seg_start) * 1000 * 0.6))
            part_strings = []
            for tok, active in displayed:
                if active:
                    part_strings.append(
                        f"{{\\c&H0000FFFF&\\fscx85\\fscy85\\t(0,{pop_ms},\\fscx108\\fscy108)}}"
                        f"{tok}{{\\r}}"
                    )
                else:
                    part_strings.append(tok)

            text = wrap_two_lines_with_spacer(part_strings, displayed, base_size, spacer_size)
            events.append(
                f"Dialogue: 0,{fmt_ass_ts(seg_start)},{fmt_ass_ts(seg_end)},Subs,,0,0,0,,{text}"
            )
    return events


def gen_handle_events(windows):
    text = HANDLE_TEXT
    per_char = TYPEWRITER_S / len(text)
    events = []
    for (w_start, w_end) in windows:
        events.append(
            f"Dialogue: 0,{fmt_ass_ts(w_start)},{fmt_ass_ts(w_end)},HandleBg,,0,0,0,,{text}"
        )
        for i in range(1, len(text) + 1):
            ev_s = w_start + (i - 1) * per_char
            ev_e = w_start + i * per_char
            events.append(
                f"Dialogue: 1,{fmt_ass_ts(ev_s)},{fmt_ass_ts(ev_e)},Handle,,0,0,0,,{text[:i]}"
            )
        hold_s = w_start + TYPEWRITER_S
        if hold_s < w_end:
            events.append(
                f"Dialogue: 1,{fmt_ass_ts(hold_s)},{fmt_ass_ts(w_end)},Handle,,0,0,0,,{text}"
            )
    return events


def build_combined_ass(words, duration, windows):
    styles = build_top_style() + "\n" + build_handle_styles(compute_handle_margin_v())
    events = "\n".join(gen_top_events(words, duration) + gen_handle_events(windows))
    return ASS_HEADER_TEMPLATE.format(
        play_w=PLAY_W, play_h=PLAY_H, styles=styles, events=events
    )


def escape_filter_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def build_enable_expr(windows) -> str:
    return "+".join(f"between(t,{s:.3f},{e:.3f})" for (s, e) in windows)


def ensure_transcription(stem: str):
    words_path = TRANS / f"{stem}.words.json"
    if words_path.exists():
        return words_path
    src = READY / f"{stem}.mp4"
    print(f"transcribing {stem}.mp4 ...")
    r = subprocess.run([sys.executable, str(Path(__file__).parent / "_transcribe_words.py"), str(src)])
    if r.returncode != 0:
        sys.exit(f"transcribe failed (exit {r.returncode})")
    if not words_path.exists():
        sys.exit(f"after transcription, file not found: {words_path}")
    return words_path


def render(src: Path, ass_path: Path, out: Path, duration: float, windows):
    subscribe_mov = ASSETS / "subscribe_pulse.mov"
    if not subscribe_mov.exists():
        sys.exit(f"missing {subscribe_mov} — run scripts/_make_subscribe_pulse.py first")

    webm_frames = 96
    enable_expr = build_enable_expr(windows)
    filter_complex = (
        f"[0:v]subtitles='{escape_filter_path(ass_path)}'[vid];"
        f"[1:v]loop=loop=-1:size={webm_frames}:start=0,setpts=N/FRAME_RATE/TB[sub];"
        f"[vid][sub]overlay="
        f"x='(W-w)/2':"
        f"y='{SUBSCRIBE_TOP_MARGIN_VIDEO}':"
        f"enable='{enable_expr}'"
    )

    cmd = [
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-stats",
        "-i", str(src),
        "-i", str(subscribe_mov),
        "-filter_complex", filter_complex,
        "-map", "0:a",
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-t", f"{duration + 0.1:.2f}",
        "-movflags", "+faststart",
        str(out),
    ]
    print(f"rendering -> {out.name}")
    r = subprocess.run(cmd, check=False)
    if r.returncode != 0:
        sys.exit(f"ffmpeg exit {r.returncode}")


def main():
    parser = argparse.ArgumentParser(
        description="Build the final shorts file with subtitles + CTA overlay"
    )
    parser.add_argument("stem", help="Video stem without extension (e.g. 005)")
    args = parser.parse_args()
    stem = args.stem

    src = READY / f"{stem}.mp4"
    if not src.exists():
        sys.exit(f"source not found: {src}")

    out = READY / f"{stem}-s.mp4"
    if out.exists():
        print(f"warning: {out.name} already exists — will be overwritten")

    words_path = ensure_transcription(stem)
    data = json.loads(words_path.read_text(encoding="utf-8"))
    words = data["words"]
    duration = data["duration"]

    windows = compute_windows(duration)
    print(f"duration: {duration:.2f}s, CTA windows: {len(windows)}")
    for s, e in windows:
        print(f"  [{s:.2f} .. {e:.2f}]")

    ass_path = TRANS / f"{stem}-s.ass"
    ass_path.write_text(build_combined_ass(words, duration, windows), encoding="utf-8-sig")
    print(f"ASS: {ass_path.name}")

    render(src, ass_path, out, duration, windows)
    print(f"done: {out}")


if __name__ == "__main__":
    main()
