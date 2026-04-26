# YouTube Shorts — publishing details

Details for stage 5 of [SKILL.md](SKILL.md).

## Run command

```bash
python scripts/upload_youtube_shorts.py shorts-video/ready-shorts/NNN-s.mp4
```

Uploads via the YouTube Data API directly as **public**. No browser is opened, no Studio UI flow. Within 2–10 minutes the short becomes visible at `https://youtube.com/shorts/<video_id>`.

## Publish parameters (configurable via .env)

- `privacyStatus: "public"` — visible in the shorts-shelf immediately.
- `categoryId: 28` (Science & Technology) by default — override via `YOUTUBE_CATEGORY_ID`. Common alternatives: 22 (People & Blogs), 24 (Entertainment), 27 (Education).
- `selfDeclaredMadeForKids: false`.
- `defaultLanguage` and `defaultAudioLanguage` — read from `YOUTUBE_DEFAULT_LANGUAGE` (default: `en`).
- Title, description and tags — extracted from `text/NNN.md` (section `## YouTube Shorts`).
- Tags = hashtags from the description, with `#` stripped, passed as the `tags` array.
- `#Shorts` is enforced in the description (added at the end automatically if missing) — without it YouTube does not include the video in the Shorts shelf.

## What is loaded from `text/NNN.md`

`## YouTube Shorts → ### Title` → `snippet.title`.

`## YouTube Shorts → ### Description` → `snippet.description`. The first three hashtags in the description become the clickable badge above the title in the YouTube UI — put your most relevant tags there.

## Success output

The script prints:
```
Title loaded from text/NNN.md
Description loaded from text/NNN.md
Upload progress: 100%
Short published.
ID:     <video_id>
URL:    https://youtube.com/shorts/<video_id>
```

Save the `video_id` into `state.json` for tracking.

## Why public, not private/draft

Default is publish-on-upload. If you need to upload as `unlisted` / `private` (e.g. to schedule manually later) — extend the script with a `--privacy` flag. It is not present today.

## Antipatterns

- **Do not merge with a long-form upload script.** Defaults differ (long-form: category 22, privacy `private`). Keeping shorts in a dedicated script avoids cross-contamination.
- **Do not omit `#Shorts` from the description.** Without it YouTube treats the video as a regular upload and won't add it to the shorts feed.
- **Do not use category 22 for AI / tech content.** 28 (Science & Technology) routes you into the right discovery surfaces.

## What does NOT work

- Custom thumbnail for Shorts via API. YouTube uses the first or middle frame. If you need a specific thumbnail — upload it post-publish via a custom-thumbnail script or the Studio UI.
- Timecodes in description are ignored by Shorts (YouTube limitation).
