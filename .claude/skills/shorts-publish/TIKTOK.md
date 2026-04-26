# TikTok — publishing details

Details for stage 3 of [SKILL.md](SKILL.md).

## Run command

```bash
python scripts/upload_tiktok.py shorts-video/ready-shorts/NNN-s.mp4 --publish
```

With `--publish` the script clicks Post itself and waits for confirmation. Drop the flag if you want to manually review the post form before publishing.

`--manual-caption` — if the auto-caption flow breaks, this only uploads the file and prints the caption text to the terminal so you can paste it by hand.

## What `fill_caption` does

1. `_wait_upload_finished` — waits for the progress bar `div.info-progress.info` to disappear (up to 5 minutes). While the upload is in flight, the caption DOM is unstable and any manipulation will be lost.
2. Dismisses the onboarding popup ("New editing features added") via `button:has-text("Got it")`. If it isn't dismissed, every keyboard event lands on its button and the caption stays as TikTok's auto-filled file name.
3. Locates the caption via `[data-e2e="caption_container"] [contenteditable="true"]` (the only stable selector).
4. Drains TikTok's auto-fill: up to 5 passes of `Ctrl+A` + `Backspace`. Backspace beats Delete inside draft.js.
5. Types main_text via `keyboard.type` character by character (`\n` becomes `Shift+Enter`). `execCommand` does not work — TikTok's auto-fill replay overrides it.
6. Inserts `Shift+Enter` between main_text and the hashtag block.
7. For each hashtag:
   - Space separator (except for the first).
   - `keyboard.type("#")` + character-by-character word (delay 60–130 ms).
   - **2 second pause with no actions** — the popup needs time to render and load suggestions.
   - Click the first popup item. Selectors tried in order:
     - `[data-e2e="mention-hashtag-list"] [role="option"]`
     - `[role="listbox"] [role="option"]`
     - `div[class*="hashtag-list"] [role="option"]`
     - `div[class*="mention-list"] [role="option"]`
     - `div[class*="hashtag-list"] > div`, `div[class*="mention-list"] > div`
   - 0.5 second pause after the click.

**Success indicator:** in the caption every hashtag is **bold**. Plain `#xxx` text means the popup never accepted it and the hashtag does not link to the algorithm.

## Successful run log

```
Description loaded from text/NNN-s.md (TikTok section)
✓ File accepted by TikTok, upload in progress
✓ Video processed, post form ready
✓ Upload complete, form stabilized
✓ Dismissed onboarding popup via button:has-text("Got it")
✓ Hashtags typed: 6, accepted via popup: 6/6
✓ Caption inserted (length 317)
```

Everything ✓ and popup 6/6 — safe to click Post.

## Antipatterns

- **Do not press Enter** to accept a hashtag suggestion. That inserts a newline in draft.js — hashtags end up on separate lines, lose bold formatting, and the TikTok algorithm doesn't link them to the topic.
- **Do not insert main_text via `execCommand("insertText")`.** TikTok's auto-fill replay will overwrite it, leaving you with `005-s #hashtag1 #hashtag2` and no actual description.
- **Do not rely on `wait_for_upload_progress` as the "file uploaded" signal.** That function returns True as soon as the Publish button is visible — bytes may still be flowing. Use `_wait_upload_finished` instead.
- **Do not skip dismissing the onboarding popup.** Even if you dismissed it once, TikTok sometimes shows it again (A/B test or LocalStorage clear).

## Known issues

- After a `Stop-Process -Force` on chrome.exe the script may fail with `Connection closed while reading from the driver` or `TargetClosedError`. The profile is corrupt — recipe in [RECOVERY.md](RECOVERY.md).
- TikTok occasionally shows "Something went wrong — Try again". Not deterministically curable; restart the script.
