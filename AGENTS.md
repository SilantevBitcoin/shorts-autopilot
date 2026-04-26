# AGENTS.md — instructions for AI coding agents

> This file is the entry point for any AI coding agent (OpenAI Codex CLI,
> Cursor, Aider, Continue, etc.) working in this repository. It is the
> equivalent of [.claude/skills/shorts-publish/SKILL.md](.claude/skills/shorts-publish/SKILL.md)
> for non-Claude-Code tools.
>
> If you are Claude Code: ignore this file — load
> `.claude/skills/shorts-publish/SKILL.md` via the skill mechanism instead.

## What this repo is

`shorts-autopilot` automates publishing one vertical short video to
**TikTok**, **Instagram Reels**, and **YouTube Shorts** in a single run.
It bundles:

- A **standalone Python pipeline** in `scripts/` (works without any AI
  agent) — burns subtitles + CTA overlay onto a vertical mp4, then
  uploads to all three platforms.
- A **Claude Code skill** in `.claude/skills/shorts-publish/` — drives
  the entire flow end-to-end on a single trigger phrase ("publish short").

For full project documentation see [README.md](README.md) (English) or
[README.ru.md](README.ru.md) (Russian).

## Your role as an AI agent

When the user asks you to publish a short (phrases like "publish short",
"ship 001", "upload short to all platforms"), follow the same 6-stage
pipeline that the Claude Code skill follows. The authoritative
specification of that pipeline lives in
[.claude/skills/shorts-publish/SKILL.md](.claude/skills/shorts-publish/SKILL.md).

**Read it before starting.** It contains:

- The 6 stages (Stage 0: rm previous mp4 → Stage 1: build NNN-s.mp4 →
  Stage 2: generate text/NNN.md → Stage 3: TikTok → Stage 4: Instagram
  → Stage 5: YouTube).
- The exact algorithm for generating `text/NNN.md` from the transcript
  + user's `!channel.md`.
- A list of platform-specific traps and what NOT to do.

Per-platform deep-dives:

- [.claude/skills/shorts-publish/TIKTOK.md](.claude/skills/shorts-publish/TIKTOK.md)
- [.claude/skills/shorts-publish/INSTAGRAM.md](.claude/skills/shorts-publish/INSTAGRAM.md)
- [.claude/skills/shorts-publish/YOUTUBE.md](.claude/skills/shorts-publish/YOUTUBE.md)
- [.claude/skills/shorts-publish/RECOVERY.md](.claude/skills/shorts-publish/RECOVERY.md) — recipes for the 6 most common failure modes.

## Hard rules — do NOT violate these

These are not preferences, they are invariants. Breaking them causes
real damage (lost videos, banned accounts, leaked secrets).

1. **NEVER delete posts on social platforms.** Not on TikTok, not on
   Instagram, not on YouTube. Even if a script with that name exists
   in the project, never invoke it as part of a publish flow. Previous
   shorts must remain in their feeds. Delete-by-script is reserved for
   explicit, separate "remove video XYZ" requests from the user.

2. **Do not delete the current short's mp4 files after publishing.**
   Keep `ready-shorts/NNN.mp4` and `ready-shorts/NNN-s.mp4` on disk.
   They will be removed automatically at Stage 0 of the **next**
   publish run.

3. **Never invent or guess a YouTube URL** for the CTA. The URL lives
   in `shorts-video/text/!channel.md`. If that file does not exist,
   STOP at Stage 2 and ask the user to copy `!channel.example.md` to
   `!channel.md` and fill in their URL.

4. **Never commit secrets.** `.env`, `tiktok_cookies.json`,
   `instagram_cookies.json`, `.tiktok_profile/`, `.instagram_profile/`
   are all gitignored. Never write them into source files, examples,
   or commits.

5. **For TikTok hashtags: click the popup item, never press Enter.**
   Enter inserts a newline in the underlying draft.js editor and
   breaks the hashtag's link to the algorithm. The script already
   does this correctly — don't "simplify" it.

6. **For Instagram: do not pass `channel="chrome"` to patchright.**
   Chrome 147+ crashes patchright on Meta sites. Use bundled Chromium
   (the current default).

7. **Do not run `Stop-Process -Force` on chrome.exe without a
   CommandLine filter.** It would kill the user's normal Chrome too.
   Only target processes whose command line contains
   `instagram_profile`, `tiktok_profile`, or `ms-playwright`.

## Project layout (where to find things)

```text
shorts-autopilot/
├── README.md / README.ru.md        # human-facing docs (read for context)
├── AGENTS.md                       # this file
├── LICENSE                         # Modified MIT (personal use free, commercial paid)
├── .env.example                    # template for credentials & config
├── requirements.txt                # Python deps
├── .claude/skills/shorts-publish/  # the authoritative skill spec (5 .md files)
├── scripts/                        # all executable Python scripts
│   ├── burn_short.py               # Stage 1 (subtitles + CTA overlay)
│   ├── upload_tiktok.py            # Stage 3
│   ├── upload_instagram.py         # Stage 4
│   ├── upload_youtube_shorts.py    # Stage 5
│   ├── _transcribe_words.py        # called by burn_short.py
│   ├── _make_subscribe_pulse.py    # one-off: regenerate subscribe overlay
│   └── _make_subscribe_png.py      # one-off: regenerate subscribe button
├── shorts-video/
│   ├── ready-shorts/               # NNN.mp4 (source) and NNN-s.mp4 (with subtitles)
│   ├── trans/                      # transcripts (auto-generated)
│   ├── text/                       # per-short captions + templates
│   │   ├── !channel.example.md     # → user copies to !channel.md and fills in
│   │   ├── !cta.example.md         # CTA pool with {YT} / {PARENT_YT} placeholders
│   │   ├── !hashtags.example.md    # base hashtag pool
│   │   └── !post-template.md       # structure of NNN.md
│   └── assets/                     # subscribe button + pulse animation
└── docs/
    ├── setup-tiktok-cookies.md     # how to export TikTok cookies via Cookie-Editor
    ├── setup-instagram-cookies.md  # same for Instagram
    └── setup-youtube-oauth.md      # Google Cloud + OAuth refresh token
```

## Common user requests and how to handle them

- **"publish short" / "ship NNN" / "upload to all platforms"** →
  Execute the 6-stage pipeline from `.claude/skills/shorts-publish/SKILL.md`.

- **"set up TikTok / Instagram / YouTube"** → Walk the user through
  the corresponding `docs/setup-*.md`.

- **"generate text for NNN" / "write a caption"** → Just Stage 2 of
  the pipeline (read transcript + `!channel.md`, write `text/NNN.md`).
  See SKILL.md for the exact algorithm.

- **"the upload failed with X"** → First check
  [.claude/skills/shorts-publish/RECOVERY.md](.claude/skills/shorts-publish/RECOVERY.md) — it
  catalogs the 6 most common failure modes and their fixes.

- **"add a feature" / "fix a bug"** → Standard development. The
  scripts are independent CLI tools, modify the relevant one. Run
  the stack health check at the bottom of RECOVERY.md before claiming
  the fix works.

## Tech stack

- **Python 3.12** (faster-whisper requires it).
- **patchright** — stealth-patched Playwright fork; drives Chromium
  for TikTok and Instagram.
- **faster-whisper** — speech-to-text for word-level subtitle timestamps.
- **google-api-python-client** + **google-auth** — YouTube Data API.
- **Pillow** — generates the SUBSCRIBE button overlay.
- **python-dotenv** — loads `.env`.
- **ffmpeg** — must be on PATH or via `FFMPEG_PATH` in `.env`.

## Code conventions

- All user-facing strings in scripts are English.
- Comments in scripts are English.
- Configuration goes through `.env` (read via `python-dotenv`),
  never hardcoded paths or values.
- New scripts follow the same pattern as existing ones: argparse
  CLI, `load_dotenv(PROJECT_ROOT / ".env")` at module load, paths
  computed relative to `PROJECT_ROOT`.

## When in doubt

Read [.claude/skills/shorts-publish/SKILL.md](.claude/skills/shorts-publish/SKILL.md)
again. It is the source of truth for how the publish flow works. This
file (AGENTS.md) is just a pointer — SKILL.md has the actual algorithm.
