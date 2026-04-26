# shorts-autopilot

[Read in Russian / Читать на русском](README.ru.md)

Automate publishing one vertical short to **TikTok**, **Instagram Reels**, and **YouTube Shorts** in a single run — with auto-generated word-level subtitles, an animated SUBSCRIBE-button overlay, and platform-specific caption + hashtag handling. Battle-tested in production.

This repo bundles two things that work great together but can be used independently:

- **A working Python pipeline** (`scripts/`) — five executable scripts you can run from the terminal: subtitle baking, three uploaders, and small helpers. No editor or IDE required.
- **A Claude Code skill** (`.claude/skills/shorts-publish/`) — five markdown files that teach [Claude Code](https://claude.ai/code) how to drive the entire flow end-to-end when you say "publish short".

Use whichever fits your workflow — or both.

## What it does

You drop a vertical `001.mp4` into `shorts-video/ready-shorts/` and run one command (or say "publish short" inside Claude Code). The tool:

1. **Transcribes** the video (faster-whisper, word-level timestamps).
2. **Burns in** dynamic subtitles (white text + yellow active word + pop-scale highlight) plus an animated red SUBSCRIBE button + your `@handle` pill on the top half of the frame, appearing on computed CTA windows (2–5 windows depending on duration).
3. **Generates per-platform captions, hashtags, and a CTA** (Claude Code only — see the skill section below). The skill reads the transcript, picks a CTA line that links back to **your** YouTube channel, picks 5–7 hashtags relevant to your channel niche + this specific short, and writes a `text/NNN.md` file with three platform sections (TikTok / Instagram Reels / YouTube Shorts). If you don't use Claude Code, you fill this file manually using the included templates.
4. **Uploads to TikTok** via Playwright + stealth — handles the onboarding popup, the auto-fill drainage trick, and the hashtag-popup click flow that makes hashtags actually link in the algorithm.
5. **Uploads to Instagram Reels** via Playwright + stealth — picks 9:16 aspect, walks the Crop / Edit steps, fills the caption, clicks Share.
6. **Uploads to YouTube Shorts** via the official Data API — public, with `#Shorts` enforced and the right category.

All three platforms get the same source video but their **own** caption and hashtag set, parsed from a single per-short markdown file (`text/NNN.md`) generated at step 3.

## Why this exists

Each of the three platforms has annoying quirks that took weeks to figure out and that aren't documented anywhere:

- TikTok overrides any `execCommand`-inserted text with its own auto-fill replay, so naive scripts end up posting the file name as the caption.
- Pressing Enter to accept a TikTok hashtag suggestion inserts a newline in the underlying draft.js editor — hashtags must be **clicked** in the popup, not Enter-accepted, otherwise the algorithm doesn't link them.
- Instagram crashes patchright on Chrome 147+ if you let it use the system Chrome — bundled Chromium is mandatory.
- YouTube Shorts won't appear in the shorts-shelf without `#Shorts` in the description, even if the video is vertical and under 60 seconds.

This repo encodes those workarounds so you don't have to rediscover them.

## What you'll need

Before you start, make sure you have all of these. The Quick start below assumes everything in this list is already in place.

**On your machine:**

- **Python 3.12** — faster-whisper is most stable on 3.12. Other 3.x versions may work but aren't tested.
- **ffmpeg** on your PATH:
  - Windows: `winget install Gyan.FFmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `apt install ffmpeg` or `dnf install ffmpeg`
- **Google Chrome** (or Microsoft Edge) — your "normal" browser, used only to log into TikTok / Instagram and export cookies. The pipeline does NOT control this Chrome — it only borrows your sessions from it once.
- **Git** — to clone this repo.

**Browser extension (one-time install in your normal Chrome):**

- **[Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm)** — used once per platform to export your TikTok and Instagram session cookies as JSON. The pipeline reads those JSON files to log into your accounts. Without this extension you cannot upload to TikTok or Instagram.

**Active accounts:**

- **TikTok** — logged into your normal Chrome. Personal accounts work fine.
- **Instagram** — logged into your normal Chrome. Personal / Creator / Business accounts all work via the web flow.
- **YouTube channel** — where your shorts go. Phone-verified (a one-time YouTube requirement before any upload via API).

**Google Cloud (free tier is enough):**

- A Google Cloud project with the **YouTube Data API v3** enabled and an **OAuth 2.0 Desktop client**. Used to get a long-lived refresh token. Full step-by-step in [docs/setup-youtube-oauth.md](docs/setup-youtube-oauth.md).

## How publishing works (under the hood)

The three platforms need different approaches because two of them block automation, and one welcomes it.

**TikTok and Instagram — browser automation via Playwright.**

The uploaders drive a real Chromium browser using [Playwright](https://playwright.dev/) — specifically [patchright](https://github.com/Kaliiiiiiiiii-Vinyzu/patchright), a stealth-patched fork that hides automation fingerprints (`navigator.webdriver`, CDP markers, headless signals). To sign in, the scripts read cookies you previously exported from your normal Chrome via Cookie-Editor and inject them into a fresh patchright Chromium profile. From there the script clicks through the actual upload UI — same flow a human user would take.

This is the only reliable path because:

- Neither TikTok nor Instagram offers a public upload API for personal accounts.
- File injection from browser extensions and Selenium-style automation is detected and blocked. Patchright's stealth patches are the difference between "works" and "blocked".

The first time you set this up: **sign into Chrome → install Cookie-Editor → export cookies → save JSON files into the project**. That's a one-time setup per platform. After that the saved profile (`scripts/.tiktok_profile/`, `scripts/.instagram_profile/`) keeps you logged in across runs.

**YouTube — official Data API v3.**

No browser involved. The uploader makes an authenticated HTTPS request with your OAuth refresh token. You get the refresh token once via a Google-provided OAuth flow, paste it into `.env`, and from then on the script silently mints access tokens as needed.

That's why the setup has two distinct paths:

- **TikTok / Instagram** — install Cookie-Editor, log into Chrome, export cookies, drop JSON files into `scripts/`.
- **YouTube** — create a Google Cloud project, enable the API, mint a refresh token, paste credentials into `.env`.

Both paths are documented step by step in `docs/`.

## Quick start

### 1. Install dependencies

```bash
git clone https://github.com/SilantevBitcoin/shorts-autopilot.git
cd shorts-autopilot
pip install -r requirements.txt
python -m patchright install chromium    # one-time: downloads bundled Chromium for patchright
```

The `pip install` pulls in:

- **patchright** — stealth-patched Playwright fork; drives Chromium for the TikTok / Instagram uploaders.
- **faster-whisper** — speech-to-text, generates word-level subtitle timestamps.
- **google-api-python-client** + **google-auth** — talks to the YouTube Data API.
- **Pillow** — generates the SUBSCRIBE-button overlay PNG.
- **python-dotenv** — loads `.env` config.

The `patchright install chromium` line downloads the patched Chromium browser used by the uploaders. Run it once after install — without it the TikTok and Instagram scripts won't launch.

### 2. Set up TikTok session

Detailed walkthrough: [docs/setup-tiktok-cookies.md](docs/setup-tiktok-cookies.md). Short version:

1. Open your normal Chrome (or Edge), navigate to `https://www.tiktok.com`, and log in.
2. Install the [Cookie-Editor](https://chromewebstore.google.com/detail/cookie-editor/hlkenndednhfkekhgcdicdfddnkalmdm) extension if you haven't.
3. Click the Cookie-Editor icon → **Export → Export as JSON**.
4. Save the result as `scripts/tiktok_cookies.json` in this project. The path matters — that's where the uploader looks.
5. Verify: `python scripts/upload_tiktok.py --check` should print `✓ Logged in. Ready to upload.`

### 3. Set up Instagram session

Detailed walkthrough: [docs/setup-instagram-cookies.md](docs/setup-instagram-cookies.md). Short version:

1. In the same normal Chrome, open `https://www.instagram.com` and verify you're logged in.
2. Cookie-Editor → **Export as JSON** again, this time for Instagram.
3. Save as `scripts/instagram_cookies.json`.
4. Verify: `python scripts/upload_instagram.py --check` should print `✓ Logged into this profile. Ready to upload Reels.`

> ⚠ Close instagram.com tabs in your normal Chrome before running the uploader. Overlapping sessions can make IG log one of them out.

### 4. Set up YouTube API access

Detailed walkthrough (≈ 10 minutes the first time): [docs/setup-youtube-oauth.md](docs/setup-youtube-oauth.md). Short version:

1. Create a Google Cloud project in the [Google Cloud Console](https://console.cloud.google.com).
2. Enable **YouTube Data API v3**.
3. Configure the OAuth consent screen (External, add your Google account as a test user, then Publish to avoid 7-day token expiry).
4. Create an **OAuth 2.0 Client ID** of type **Desktop app**. Save the Client ID and Client Secret.
5. Run a small one-off helper script (provided in the doc) to mint a refresh token. It opens a browser once, you click through, and copy the printed token.

### 5. Fill in `.env`

```bash
cp .env.example .env
```

Open `.env` and paste the values you collected in steps 2–4:

- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` — from step 4.
- `YOUTUBE_DEFAULT_LANGUAGE`, `YOUTUBE_CATEGORY_ID` — keep defaults or tweak.
- `TRANSCRIBE_LANGUAGE` — `en`, `ru`, `es`, etc. (or `auto` for auto-detect).
- `BROWSER_TIMEZONE` and `BROWSER_LOCALE` — match your real timezone/locale so the headless Chromium fingerprint looks natural.
- `FFMPEG_PATH` — leave as `ffmpeg` if it's on PATH (recommended).

`HANDLE_TEXT` and `SUBSCRIBE_BUTTON_TEXT` are filled in step 6 below.

### 6. Set your handle and (optionally) localize the SUBSCRIBE button

Open `.env` again and set:

- `HANDLE_TEXT=@your_handle` — the social-handle pill drawn under the SUBSCRIBE button in the burned video.
- `SUBSCRIBE_BUTTON_TEXT` — defaults to `SUBSCRIBE`. Change to localize, e.g. `ПОДПИСАТЬСЯ`, `SUSCRÍBETE`, `S'ABONNER`.
- `SUBSCRIBE_BUTTON_FONT` — absolute path to a heavy/black-weight TTF on your machine (defaults shown in `.env.example` per OS).

If you changed `SUBSCRIBE_BUTTON_TEXT` or `SUBSCRIBE_BUTTON_FONT`, regenerate the overlay assets:

```bash
python scripts/_make_subscribe_png.py
python scripts/_make_subscribe_pulse.py
```

The repo ships with a default English `SUBSCRIBE` button — if that's what you want, you can skip the regeneration step.

### 7. Tell the tool about your channel (one-time)

Copy `shorts-video/text/!channel.example.md` to `shorts-video/text/!channel.md` and fill in:

- **YouTube channel URL** — REQUIRED. Without it the CTA link in every short's caption will be a broken `{YT}` placeholder.
- **Channel niche** (2–3 sentences) — optional but strongly recommended. The skill uses it to pick base hashtags that fit your channel theme. If you skip this, hashtags are picked **only** from the transcript of each short.

`!channel.md` is gitignored — your personal info won't leak into a fork of this repo.

### 8. Drop in a video and publish

**Option A — with Claude Code (fully automatic):**

Put your vertical mp4 (1080×1920, ≤ 60s) in `shorts-video/ready-shorts/` as `001.mp4`. In Claude Code, type:

```text
publish short
```

The `shorts-publish` skill takes over: transcribes → burns subtitles → generates `text/001.md` (caption + hashtags using your channel info) → shows it for confirmation → uploads to all three platforms → updates `state.json` with the resulting URLs.

**Option B — without Claude Code (manual):**

```bash
# Put your vertical mp4 in shorts-video/ready-shorts/ as 001.mp4

# Author shorts-video/text/001.md by copying !post-template.md and filling in
# captions + hashtags for each platform manually. Pull a CTA line from
# !cta.example.md and substitute {YT} with your channel URL from !channel.md.

# Build the subtitled / overlaid version
py -3.12 scripts/burn_short.py 001

# Publish to all three platforms (in any order, sequentially)
python scripts/upload_tiktok.py shorts-video/ready-shorts/001-s.mp4 --publish
python scripts/upload_instagram.py shorts-video/ready-shorts/001-s.mp4 --publish
python scripts/upload_youtube_shorts.py shorts-video/ready-shorts/001-s.mp4
```

That's the whole loop.

## Using the Claude Code skill (recommended)

If you use [Claude Code](https://claude.ai/code), this repo includes a skill that drives the entire flow end-to-end on a single command.

1. Copy `.claude/skills/shorts-publish/` into the `.claude/skills/` directory of any Claude Code project (or into your global `~/.claude/skills/`).
2. Make sure `shorts-video/text/!channel.md` is filled in (step 7 above).
3. Inside that project, type `publish short` (or `ship 001`). Claude will:
   - Remove the previous short's local mp4 files (Stage 0).
   - Run `burn_short.py` to build `001-s.mp4` with subtitles and CTA overlay (Stage 1).
   - **Generate `text/001.md`** — read the transcript, read `!channel.md`, pick a CTA line that points to your YouTube URL, pick 5–7 hashtags (channel niche + transcript topics), write the file with three platform sections, and show it to you for confirmation (Stage 2).
   - Upload to TikTok → Instagram → YouTube sequentially (Stages 3–5).
   - Update `state.json` with the resulting URLs.
   - Report back with three links.

The skill knows the platform-specific traps (see `.claude/skills/shorts-publish/TIKTOK.md`, `INSTAGRAM.md`, `YOUTUBE.md`, `RECOVERY.md`) and what NOT to do — most importantly, it never deletes posts on the social platforms, only the LOCAL .mp4 files of the previous short.

If `!channel.md` is missing, the skill stops at Stage 2 and asks you to create it. It will not invent a fake YouTube URL.

## Using with other AI agents (Codex, Cursor, Aider, ...)

The Claude Code skill mechanism is specific to Claude Code — other AI coding agents won't automatically activate `.claude/skills/shorts-publish/` when you say "publish short". For them, the repo includes [AGENTS.md](AGENTS.md) at the root, a convention recognized by [OpenAI Codex CLI](https://github.com/openai/codex), Cursor, Aider, Continue, and most agentic tools.

`AGENTS.md` is a short entry-point file that:

- Points the agent at the authoritative skill spec (`.claude/skills/shorts-publish/SKILL.md`).
- Lists hard rules (never delete posts, never invent a YouTube URL, never commit secrets, etc.).
- Maps out the project layout so the agent knows where to look.

**Recommended trigger phrases for non-Claude-Code agents:**

```text
Read AGENTS.md, then publish my short following the 6-stage pipeline.
```

```text
Read .claude/skills/shorts-publish/SKILL.md and ship 001.
```

After that one-time pointer, GPT-class agents (Codex, Cursor, ...) handle the flow at near-Claude-Code quality. The Python scripts are agent-agnostic — they work regardless of which agent (or no agent at all) drives them.

If your agent has its own preferred convention file (Cursor's `.cursor/rules/`, Aider's `CONVENTIONS.md`, etc.), point it at `AGENTS.md` from there:

```markdown
# .cursor/rules/shorts-autopilot.md (example)

For shorts publishing, follow the rules in [AGENTS.md](../../AGENTS.md).
```

## Repository layout

```text
shorts-autopilot/
├── README.md                       # this file
├── README.ru.md                    # Russian version
├── AGENTS.md                       # entry point for non-Claude-Code AI agents (Codex, Cursor, etc.)
├── LICENSE                         # Modified MIT (see "License" below)
├── .env.example                    # template — copy to .env and fill in
├── requirements.txt                # Python dependencies
├── .claude/skills/shorts-publish/  # Claude Code skill (5 markdown files)
├── scripts/
│   ├── burn_short.py               # transcribe + subtitles + CTA overlay
│   ├── upload_tiktok.py            # TikTok via Playwright
│   ├── upload_instagram.py         # IG Reels via Playwright
│   ├── upload_youtube_shorts.py    # YT via Data API
│   ├── _transcribe_words.py        # faster-whisper helper
│   ├── _make_subscribe_pulse.py    # generate the pulse MOV overlay
│   └── _make_subscribe_png.py      # generate the static SUBSCRIBE PNG
├── shorts-video/
│   ├── ready-shorts/               # drop your NNN.mp4 here
│   ├── trans/                      # auto-generated transcripts
│   ├── text/                       # per-short captions + templates
│   │   ├── !channel.example.md     # → copy to !channel.md and fill in
│   │   ├── !cta.example.md         # CTA pool with placeholders
│   │   ├── !hashtags.example.md    # base hashtag pool
│   │   └── !post-template.md       # structure of a per-short text file
│   └── assets/                     # subscribe button + pulse animation
└── docs/
    ├── setup-tiktok-cookies.md
    ├── setup-instagram-cookies.md
    └── setup-youtube-oauth.md
```

## Things that go wrong (and how to fix them)

If something breaks mid-run, [.claude/skills/shorts-publish/RECOVERY.md](.claude/skills/shorts-publish/RECOVERY.md) has recipes for the six most common failure modes, including:

- `Connection closed while reading from the driver` (corrupted profile)
- TikTok caption shows the file name instead of your text (auto-fill not cleared)
- TikTok hashtags are plain text instead of bold (popup wasn't accepted)
- Browser closes mid-upload with `TargetClosedError` (Chrome 147+ issue)
- "Something went wrong — Try again" in TikTok Studio
- patchright fails to install Chromium

There's also a built-in stack health check in that file you can run before publishing.

## What's NOT in this repo

- **Your videos.** `shorts-video/ready-shorts/*.mp4` is gitignored. You drop them in.
- **Your captions.** `shorts-video/text/NNN.md` is gitignored. The skill (or you, manually) authors them per short.
- **Your channel info.** `shorts-video/text/!channel.md` is gitignored — you fill it in once from `!channel.example.md`.
- **Your secrets.** `.env`, `tiktok_cookies.json`, `instagram_cookies.json`, `.tiktok_profile/`, `.instagram_profile/` are all gitignored. **Never commit them.**

## Limitations

- **Personal social accounts only.** The Instagram path uses web automation, not the Graph API — fine for personal/Creator accounts, not appropriate for enterprise multi-user posting.
- **Russian and English transcription.** faster-whisper supports many languages; the script defaults to whatever you set in `TRANSCRIBE_LANGUAGE`. For other languages just change the value.
- **One channel per install.** You can re-run the setup with different `.env` files for different channels, but the scripts read from `.env` at the project root, so swap by symlink or by copying directories.
- **Linux/macOS works for the Python parts**, but the cookie-setup flows assume you have a desktop browser. For headless servers you'd need to adapt.

## License

This project is released under a **Modified MIT License (Personal Use License)**. **Personal use is free.** Commercial use requires a separate license — see [LICENSE](LICENSE) for the exact wording.

For commercial licensing, reach out:

- Email: **<silantievegor@gmail.com>**
- Telegram: **[@Silantev_youtube](https://t.me/Silantev_youtube)**

If you're unsure whether your intended use qualifies as commercial, just ask before using.

## About the author

Built and maintained by **Egor Silantev** — AI/ML content creator.

- YouTube: [@silantevegor](https://youtube.com/@silantevegor)
- Telegram: [@AI_Silantev](https://t.me/AI_Silantev)

If this saved you a couple of weekends, a star on the repo or a subscribe on the channel is appreciated. Issues and pull requests welcome.

## Contributing

Issues and pull requests are welcome — especially:

- Selectors that break when TikTok / IG ship UI changes
- Localization of the subscribe-button asset for non-Latin scripts
- Additional language support in `_transcribe_words.py`

Please don't open issues that are really commercial-licensing requests — email is faster.
