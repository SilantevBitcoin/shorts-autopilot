"""Transcribe a vertical short with word-level timestamps.

Argument: path to mp4.
Output (in shorts-video/trans/):
  NNN.srt          — segment-level subtitles (SubRip)
  NNN.txt          — plain transcript
  NNN.words.json   — {duration, words: [{start, end, word, prob}, ...]}

Language is read from .env → TRANSCRIBE_LANGUAGE (default "en").
Use "auto" to let faster-whisper detect automatically.
"""
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from faster_whisper import WhisperModel

PROJECT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT / ".env")

TRANSCRIBE_LANGUAGE = os.getenv("TRANSCRIBE_LANGUAGE", "en")


def fmt_ts(s):
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = int(s % 60)
    ms = int((s - int(s)) * 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def main():
    if len(sys.argv) < 2:
        print("usage: _transcribe_words.py path/to/video.mp4")
        sys.exit(1)
    src = Path(sys.argv[1]).resolve()
    if not src.exists():
        print(f"not found: {src}")
        sys.exit(1)

    trans_dir = PROJECT / "shorts-video" / "trans"
    trans_dir.mkdir(exist_ok=True)
    stem = src.stem
    srt_path = trans_dir / f"{stem}.srt"
    txt_path = trans_dir / f"{stem}.txt"
    words_path = trans_dir / f"{stem}.words.json"

    print("loading large-v3 (CPU, int8)...")
    model = WhisperModel("large-v3", device="cpu", compute_type="int8")
    lang_arg = None if TRANSCRIBE_LANGUAGE.lower() == "auto" else TRANSCRIBE_LANGUAGE
    print(f"transcribing {src.name} (language={lang_arg or 'auto'}, word_timestamps=True)...")
    start = time.time()

    segments, info = model.transcribe(
        str(src),
        language=lang_arg,
        beam_size=5,
        best_of=5,
        vad_filter=True,
        word_timestamps=True,
    )

    srt_lines = []
    txt_lines = []
    words_out = []
    for i, seg in enumerate(segments, start=1):
        txt = seg.text.strip()
        srt_lines.append(f"{i}\n{fmt_ts(seg.start)} --> {fmt_ts(seg.end)}\n{txt}\n")
        txt_lines.append(txt)
        print(f"[{fmt_ts(seg.start)} --> {fmt_ts(seg.end)}] {txt}")
        if seg.words:
            for w in seg.words:
                words_out.append({
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "word": w.word.strip(),
                    "prob": round(w.probability, 3) if w.probability is not None else None,
                })

    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    txt_path.write_text(" ".join(txt_lines), encoding="utf-8")
    words_path.write_text(
        json.dumps({"duration": info.duration, "words": words_out}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    elapsed = time.time() - start
    print(f"done in {int(elapsed)}s")
    print(f"  {srt_path}")
    print(f"  {txt_path}")
    print(f"  {words_path} ({len(words_out)} words)")


if __name__ == "__main__":
    main()
