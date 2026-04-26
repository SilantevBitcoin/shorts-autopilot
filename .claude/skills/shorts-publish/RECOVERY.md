# Recovery — fixing common failures

Standard breakages of the publishing pipeline and recipes to recover.

## Symptom 1 — `Connection closed while reading from the driver`

The script crashes on launch:
```
Exception: BrowserType.launch_persistent_context: Connection closed while reading from the driver
```
or in logs:
```
[pid=NNNNN][out] The file is open in another process.
```

**Cause:** the profile (`.instagram_profile` or `.tiktok_profile`) is corrupted after a force-kill of Chromium, or zombie processes are still holding profile files.

**Fix (in order):**

1. Kill leftover Chrome processes that are holding OUR profile:
   ```bash
   powershell -Command "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { \$_.CommandLine -like '*instagram_profile*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
   ```
   Same for `*tiktok_profile*`.

2. Kill leftover patchright node.exe drivers:
   ```bash
   powershell -Command "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | Where-Object { \$_.CommandLine -like '*ms-playwright*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }"
   ```

3. Remove Singleton lock files from the profile:
   ```bash
   rm -f scripts/.instagram_profile/SingletonLock scripts/.instagram_profile/SingletonSocket scripts/.instagram_profile/SingletonCookie
   ```

4. Run `--check`:
   ```bash
   python scripts/upload_instagram.py --check
   ```
   If it logs in — the profile is recovered. Continue normally.

5. If `--check` fails with the same error — the profile is corrupted too deeply. **Recreate it:**
   ```bash
   cd scripts
   mv .instagram_profile .instagram_profile_bak
   mkdir .instagram_profile
   ```
   Then run `--check` — cookies from `scripts/instagram_cookies.json` get injected into the empty profile. You should see `✓ Logged into this profile.` If not — refresh cookies from your normal Chrome via Cookie-Editor.

**IMPORTANT:** the CommandLine filter when killing processes is mandatory. Killing ALL chrome.exe processes will close the user's normal Chrome along with our automation.

## Symptom 2 — TikTok caption shows `005-s` (auto-fill not cleared)

Caption didn't insert; only the file name is visible. Typical root causes:

**a) Onboarding popup ("New editing features added").**
Overlays the form, intercepting all keyboard events. Visible in the dump `02-caption-...png` or `02-popup-00-...png` as a center-screen modal.
**Fix:** `fill_caption` already dismisses this popup (`button:has-text("Got it")`). If it still doesn't close — add another selector or bump the timeout to 3s.

**b) execCommand didn't take effect.**
TikTok's auto-fill replay overwrites text inserted via `execCommand("insertText")`. The current `fill_caption` uses character-by-character `keyboard.type`, which works.

**c) Focus wasn't on the caption.**
The caption-click landed on a sibling. Fix: stick to the strict selector `[data-e2e="caption_container"] [contenteditable="true"]`; do not use looser variants.

## Symptom 3 — TikTok hashtags didn't go bold (popup wasn't accepted)

Caption shows `#tag` in plain text, not bold. Or the script logs `accepted via popup: 0/6`.

**Causes:**
- The popup didn't open in time (insufficient pause). Current version waits 2s — should be enough. If TikTok is loading slowly — increase to 3s.
- The popup selector didn't match. The dump `02-popup-00-...png` shows what's actually on screen — diff with the HTML and add a new selector to `_accept_hashtag_popup`.
- **Enter pressed instead of click.** Enter in draft.js = newline, not accept. Use only `loc.click()`.

## Symptom 4 — IG: browser closed mid-flow (`TargetClosedError`)

Typical with Chrome 147+ and patchright. Fix: bundled Chromium (remove `channel="chrome"` from `launch_browser`). Current versions of `upload_instagram.py` and `upload_tiktok.py` already do this.

If it still fails — check which Chromium is actually launched: the log shows a path like `ms-playwright\chromium-1208\chrome-win64\chrome.exe`. If you see `Program Files\Google\Chrome` instead — `channel="chrome"` is enabled somewhere else.

## Symptom 5 — "Something went wrong — Try again" in TikTok Studio

TikTok itself reset the post form to an error page. Encountered after several failing rapid-fire runs.

**Fix:**
- Click "Retry" in the window — the form returns (if the script still holds the browser). Fill it manually.
- Or stop the script, wait 5 minutes, run again.
- If it keeps happening — recreate `.tiktok_profile` (see Symptom 1, step 5).

## Symptom 6 — `patchright` won't install at all

```bash
python -m patchright install chromium
```

If the download stalls — verify access to `ms-playwright.github.io` is not blocked.

## Stack health check

Sanity-check before publishing:

```bash
# 1. IG login check
python scripts/upload_instagram.py --check
#    Expected: "✓ Logged into this profile."

# 2. TikTok login check
python scripts/upload_tiktok.py --check
#    Expected: "✓ Logged in. Ready to upload."

# 3. YouTube Data API check (indirect — through API)
python -c "
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import os
from dotenv import load_dotenv
load_dotenv()
c = Credentials(None, refresh_token=os.getenv('YOUTUBE_REFRESH_TOKEN'),
                token_uri=os.getenv('YOUTUBE_TOKEN_URI'),
                client_id=os.getenv('YOUTUBE_CLIENT_ID'),
                client_secret=os.getenv('YOUTUBE_CLIENT_SECRET'),
                scopes=['https://www.googleapis.com/auth/youtube'])
yt = build('youtube', 'v3', credentials=c)
print(yt.channels().list(part='snippet', mine=True).execute()['items'][0]['snippet']['title'])
"
#    Expected: your YouTube channel title.
```

If all three pass — the publishing pipeline is healthy.
