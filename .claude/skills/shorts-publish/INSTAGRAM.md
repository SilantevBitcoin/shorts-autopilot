# Instagram Reels — publishing details

Details for stage 4 of [SKILL.md](SKILL.md).

## Run command

```bash
python scripts/upload_instagram.py shorts-video/ready-shorts/NNN-s.mp4 --publish
```

With `--publish` the script goes all the way: upload → pick 9:16 aspect → walk through Crop / Edit → fill caption → click Share → wait for IG to confirm (up to 600 seconds).

Without the flag — stops on the caption form, you click Share manually.

## Critical: bundled Chromium, not system Chrome

In `scripts/upload_instagram.py` there is NO `channel="chrome"` argument. The script uses the bundled `ms-playwright/chromium-1208`. If you re-enable `channel="chrome"` you'll get `TargetClosedError: Mouse.move` immediately after instagram.com loads on Chrome 147+.

Inline comment in the code: "We intentionally do NOT pass channel='chrome'. Recent Chrome builds (147+) crash patchright on Meta sites with TargetClosedError on mouse.move. The bundled Chromium that patchright installs is rock-stable."

## Successful run log

```
[1/5] Launching Chromium with persistent profile...
       Loaded N cookies from instagram_cookies.json
[2/5] Opening instagram.com...
[3/5] Dismissing common popups (Save login / Notifications)...
[4/5] Opening create dialog (plus → New post)...
      (click worked via: svg[aria-label=Post])
      ✓ Picked Post
[5/5] Looking for the file input...
       ✓ File accepted by Instagram, processing
[6/10] Dismissing the Reels-info popup (if shown)...
[7/10] Waiting for Instagram to process the video...
       ✓ Video processed, Next button available
[8/10] Selecting 9:16 (vertical Reel)...
       ✓ 9:16 selected
[9/10] Walking through Next steps (Crop → Edit)...
       ✓ Clicked 'Next' (step 1)
       ✓ Clicked 'Next' (step 2)
       — Next button not found at step 3, probably already on caption form
[10/10] Inserting caption...
       ✓ Caption inserted
[Publish] Clicking Share...
       ✓ Clicked 'Share'
       Waiting for publish to complete (up to 600s)...
✓ Reel published.
```

## `upload_instagram.py` mechanics

- **"Post" click in the create-menu** uses an 8-strategy chain (realistic mouse flow → focus+Enter → dispatch pointer events → role=link → svg[aria-label] → get_by_text → mouse.click on bbox → English fallback). Most often the 5th strategy wins (`svg[aria-label="Post"]`). Each strategy is verified via `_upload_modal_opened`.
- **File input** is created on demand only after clicking "Select from computer". When the input is missing, the script falls back to `expect_file_chooser() + btn.click()`.
- **Window must be 1920×1080** (`--window-size=1920,1080`). In a narrower window IG collapses the sidebar and the "+" button isn't clickable.
- **Caption field** — `div[role="textbox"][contenteditable="true"]` with `aria-label` containing "caption" / "подпись".
- **Share button** — `div[role="button"]:has-text("Share")` (or the localized variant).
- **Publish confirmation** — looks for "Your reel has been shared" / "Reel shared" / similar in the page, or the create modal disappearing.

## Antipatterns

- **Do not re-add `channel="chrome"` to launch_kwargs.** Chrome 147 crashes patchright on Meta. Bundled Chromium is stable.
- **Do not publish as a regular Post.** In the Create menu always pick Reel. If IG ever drops the Reel option from the UI — stop the script, do not force a Post.
- **Do not kill chrome.exe without a CommandLine filter** — it would also kill the user's normal Chrome.
- **Do not run the script twice in a row without a 30-second pause.** IG flags the account as suspicious.

## Known issues

- If launch fails with `Connection closed while reading from the driver` → profile is corrupt. See [RECOVERY.md](RECOVERY.md).
- If `Page.enable: Internal server error` → revert to bundled Chromium (verify `channel="chrome"` is NOT set).
- The official Graph API path for direct publish is currently impractical for personal IG accounts — Meta gates the IG↔Page connection and Business Portfolio creation. We use web automation as a result.
