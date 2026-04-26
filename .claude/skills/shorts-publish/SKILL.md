---
name: shorts-publish
description: Publish a vertical short to TikTok + Instagram Reels + YouTube Shorts in a single run, with auto-filled captions and hashtags. Trigger phrases — "publish short", "ship NNN", "upload short to all platforms". Nothing is deleted on the social platforms — previously published shorts stay in their feeds. Before publishing NNN, the LOCAL .mp4 files of the previous (NNN-1) short are removed from disk. The skill walks 6 stages (rm previous mp4 → build final NNN-s.mp4 via burn_short → generate text/NNN.md → TikTok → Instagram → YouTube) and knows the platform-specific traps. Per-platform details live in TIKTOK.md / INSTAGRAM.md / YOUTUBE.md, recovery recipes in RECOVERY.md.
---

# Shorts Publish Skill

End-to-end publishing skill for vertical shorts (TikTok / Instagram Reels / YouTube Shorts) in a single run. Captures every workaround for the platforms' current quirks.

## When to invoke

- The user says "publish short", "ship NNN", "upload short to all platforms".
- A new `NNN.mp4` exists in [shorts-video/ready-shorts/](../../../shorts-video/ready-shorts/) without a corresponding "published" entry in [state.json](../../../shorts-video/state.json).
- The user asks to test the publishing chain after script fixes.

## Required preconditions

1. `NNN.mp4` exists in `shorts-video/ready-shorts/` (source video, no subtitles burned in).
2. `shorts-video/text/!channel.md` exists with at least the YouTube URL filled in. The skill cannot generate CTA links without it. If only `!channel.example.md` is present — STOP and tell the user to copy it to `!channel.md` and fill in their YouTube URL.
3. If the short was cut from a longer video and you want CTAs to point to that video at a timecode — record `parent` info (video_id, timecode_s, privacy) in `state.json.NNN.parent`. Optional.
4. The CTA in any generated `text/NNN.md` must point to a destination the user controls (their channel from `!channel.md` or a parent long-form video). Never advertise unrelated channels.

## 6-stage pipeline

**NEVER delete posts on the social platforms.** Not on TikTok, not on Instagram, not on YouTube. Previously published shorts stay in their feeds — that's the intended behavior. Never run a delete script as part of the publish pipeline. Delete scripts (if you have any) are only for explicit, separate "remove video XYZ" requests from the user.

### Stage 0 — Remove the LOCAL mp4 files of the previous short

Before publishing the current `NNN`, delete the **local** files of the **previous** published short (`NNN_prev`) — the most recent entry with `status: "published"` in `shorts-video/state.json`.

Commands (each is run unconditionally — `rm` silently no-ops on missing files):

```bash
rm -f "shorts-video/ready-shorts/(NNN_prev).mp4"
rm -f "shorts-video/ready-shorts/(NNN_prev)-s.mp4"
```

Files of the **current** `NNN` are NOT touched. They are kept on disk and will be removed by Stage 0 of the **next** run, when the user says "publish NNN+1".

If `state.json` is empty (this is the very first short) — skip this stage.

### Stage 1 — Build the final `NNN-s.mp4`

```bash
py -3.12 scripts/burn_short.py NNN
```

Internally: transcription (if `trans/NNN.words.json` is missing) → ASS subtitle file (subtitles bottom + @handle pill top) → ffmpeg overlay of `subscribe_pulse.mov` over computed CTA windows. Output: `ready-shorts/NNN-s.mp4`.

If the file already exists — skip this stage.

### Stage 2 — Generate `text/NNN.md` (caption + hashtags)

If `shorts-video/text/NNN.md` already exists — skip this stage. Otherwise generate it from scratch following the algorithm below. The three uploader scripts read this file to fill in per-platform captions, so it must exist before Stage 3.

**Step-by-step algorithm:**

1. **Read the transcript** at `shorts-video/trans/NNN.txt` (created by Stage 1). This is the raw text of what's said in the short.

2. **Read `shorts-video/text/!channel.md`** for the user's channel info.
   - If the file does not exist, only `!channel.example.md` is present → STOP. Tell the user to copy `!channel.example.md` to `!channel.md` and fill in their YouTube URL. Do not invent a URL.
   - Extract: YouTube URL (required), niche description (optional).

3. **Determine the CTA destination:**
   - Check `shorts-video/state.json` for `NNN.parent` with `privacy: "public"`.
     - If present → CTA points to the parent video. Build URL: `https://youtu.be/<video_id>?t=<timecode_s>`. This is the `{PARENT_YT}` placeholder.
     - If `parent.privacy` is `"private"` or `"unlisted"` → DO NOT use parent. Fall back to channel URL.
   - Otherwise → CTA points to the channel home (the YouTube URL from `!channel.md`). This is the `{YT}` placeholder.

4. **Pick a CTA line** from `shorts-video/text/!cta.example.md`:
   - If using `{PARENT_YT}` → pick from the "Parent long-form" section (lines 17–20).
   - If using `{YT}` → pick from the "Channel CTAs" section (lines 1–5).
   - Rotate: read the last 3–5 `text/[0-9]*.md` files and avoid using a CTA line that appears in any of them. This prevents back-to-back duplicates.
   - Substitute the placeholder with the actual URL.

5. **Pick hashtags (5–7 total):**
   - Read `shorts-video/text/!hashtags.example.md` for the channel's base pool.
   - **If `!channel.md` has a niche description filled in:** pick 2–3 base hashtags from the pool (random, but avoid the same trio used in the previous short) plus 3–4 topical hashtags extracted from the transcript (mentioned tools, models, concepts, named entities).
   - **If `!channel.md` has NO niche description:** skip the base pool entirely. Pick all 5–7 hashtags from the transcript (extracted topics/tools/themes). The pool tags would be unreliable without channel context.
   - For YouTube Shorts always add `#Shorts` on top of the 5–7 (it doesn't count toward the budget).

6. **Compose three platform sections** following the template in `shorts-video/text/!post-template.md`:
   - **Hook → value → CTA** structure for each platform. 2–4 short sentences per description.
   - Adapt the wording per platform but keep the same factual claims:
     - **TikTok:** 80–200 chars typical, hashtags at end of description.
     - **Instagram Reels:** 100–250 chars typical, hashtags at end.
     - **YouTube Shorts:** title 45–60 chars (clickbaity but not screaming caps), description 200–500 chars, first 3 hashtags become the clickable badge above the title — put the most relevant ones first. `#Shorts` mandatory.
   - Write naturally — no AI clichés ("smash that subscribe", "in this video we will explore"), no em-dashes used as filler, no marketing-speak.

7. **Write the file** to `shorts-video/text/NNN.md`. Below the three platform sections include a `## CTA used` block recording which line you picked from `!cta.example.md` — used by future runs for rotation.

8. **Show the user** the generated `text/NNN.md` and ask for confirmation before proceeding to Stage 3. They may want to tweak the hook line or hashtags. After confirmation continue.

### Stage 3 — TikTok

See [TIKTOK.md](TIKTOK.md) for the full detail.

Short form:

```bash
python scripts/upload_tiktok.py shorts-video/ready-shorts/NNN-s.mp4 --publish
```

With `--publish` the script clicks Post itself. Without the flag, the post-form is left open for manual publish.

Key traps:

- Onboarding popup ("New editing features added") → script auto-dismisses via `button:has-text("Got it")`.
- main_text MUST go through `keyboard.type` — `execCommand` is overwritten by TikTok's auto-fill replay.
- Hashtags ONE AT A TIME: `#word` → 2-second pause → **click the first popup item** (NEVER press Enter — Enter inserts a newline). Success indicator: hashtags appear bold.
- If upload stalls mid-flow with `Connection closed while reading from the driver` → profile is corrupt, see [RECOVERY.md](RECOVERY.md).

### Stage 4 — Instagram Reels

See [INSTAGRAM.md](INSTAGRAM.md) for the full detail.

```bash
python scripts/upload_instagram.py shorts-video/ready-shorts/NNN-s.mp4 --publish
```

The `--publish` flag works reliably.

Key traps:

- Use bundled Chromium, **not** system Chrome (`channel="chrome"` crashes on `Page.enable` with Chrome 147+).
- If the launch fails — reset `.instagram_profile/` (see [RECOVERY.md](RECOVERY.md)).

### Stage 5 — YouTube Shorts

See [YOUTUBE.md](YOUTUBE.md) for the full detail.

```bash
python scripts/upload_youtube_shorts.py shorts-video/ready-shorts/NNN-s.mp4
```

Uploads via the YouTube Data API immediately as `public`. There is no browser flow — pure API call. The `#Shorts` hashtag is enforced automatically.

## Wrap-up

1. After all three platforms succeed, update [shorts-video/state.json](../../../shorts-video/state.json):
   ```json
   "NNN": {
     "tiktok":    {"status": "published", "at": "ISO-8601", "url": "..."},
     "instagram": {"status": "published", "at": "ISO-8601", "url": "..."},
     "youtube":   {"status": "published", "at": "ISO-8601", "video_id": "...", "url": "..."}
   }
   ```
2. **Files of the current `NNN` are NOT touched** — neither `ready-shorts/NNN.mp4` nor `ready-shorts/NNN-s.mp4`. They stay on disk until the next publish run (Stage 0 of NNN+1 will remove them).
3. Report to the user: three URLs (whichever succeeded) + confirmation that the previous short's local mp4 files were removed at Stage 0, and that the current short's files are kept until the next publish.

## DO NOT

- **NEVER delete posts on the social platforms.** Not via any delete script. Previously published shorts stay in feeds — that is the default behavior. Delete scripts (if any) are reserved for explicit "remove video XYZ" requests from the user, never as part of this publish pipeline.
- **Do not delete the current NNN's mp4 files after publishing.** The local file lives until the next publish run.
- **Do not skip Stage 2.** If `text/NNN.md` is missing, you must generate it before running any uploader — the scripts fall back to the bare file name as the caption otherwise.
- **Do not invent a YouTube URL** for the CTA. If `!channel.md` is missing, stop and ask the user to create it. Never guess or use a placeholder URL in production output.
- **Do not use `Stop-Process -Force` on chrome.exe without a CommandLine filter** — it would also kill the user's normal Chrome. Only target processes whose command line contains `instagram_profile`, `tiktok_profile`, or `ms-playwright`.
- **Do not skip the 2-second pause** between typing a hashtag and clicking the popup. Without it the popup hasn't opened yet, and the hashtag stays plain text (not linked to the algorithm).
- **Do not press Enter** to accept a hashtag suggestion in TikTok — that inserts a newline. Only click the popup item.
- **Do not publish a short whose `parent.privacy="private"`.** The CTA link will lead to an unreachable video.

## Related files

- [scripts/burn_short.py](../../../scripts/burn_short.py) — final NNN-s.mp4 builder
- [scripts/upload_tiktok.py](../../../scripts/upload_tiktok.py) — TikTok uploader
- [scripts/upload_instagram.py](../../../scripts/upload_instagram.py) — Instagram Reels uploader
- [scripts/upload_youtube_shorts.py](../../../scripts/upload_youtube_shorts.py) — YouTube Shorts uploader
