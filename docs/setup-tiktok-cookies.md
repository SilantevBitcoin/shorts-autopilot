# TikTok login setup

The uploader needs your TikTok session — either via a one-time
in-window login OR by importing cookies exported from your normal
Chrome. Pick whichever is easier.

## Option 1 — Login inside the script's Chromium (simplest)

1. Install dependencies if you haven't:
   ```
   pip install -r requirements.txt
   python -m patchright install chromium
   ```
2. Run the login flow:
   ```
   python scripts/upload_tiktok.py --login
   ```
3. A Chromium window opens at `tiktok.com/login`. Sign in as you
   normally would. Recommended: use **QR code** or **phone/SMS** —
   email+password authentication is often slow on a fresh browser
   fingerprint and can trigger extra verification.
4. Once logged in, **do not close the window** — switch back to the
   terminal and press Enter. The script confirms login and saves the
   profile to `scripts/.tiktok_profile/`.
5. Verify:
   ```
   python scripts/upload_tiktok.py --check
   ```
   Expected: `✓ Logged in. Ready to upload.`

That's it. From this point on you can run the uploader without
`--login`; the saved profile is reused automatically.

## Option 2 — Import cookies from your normal Chrome

Useful if you already have a long-lived TikTok session in your normal
browser and don't want to re-authenticate.

1. Install the **Cookie-Editor** browser extension (Chrome / Edge /
   Firefox — official version).
2. Open `https://www.tiktok.com` in your normal browser. Make sure
   you're logged in.
3. Click the Cookie-Editor extension icon → **Export → Export as JSON**
   (button at the bottom).
4. Paste the result into `scripts/tiktok_cookies.json` (create the
   file if it doesn't exist). The file is gitignored.
5. Verify:
   ```
   python scripts/upload_tiktok.py --check
   ```
   The script imports the cookies into a fresh patchright profile
   and reports `✓ Logged in.` if TikTok accepts the session.

## Cookies expired / login lost

TikTok sessions can expire silently. Symptoms: `--check` reports
"Not logged in", or the upload page redirects you to login.

Fix: rerun **Option 1 (--login)** OR re-export fresh cookies from
your normal Chrome (**Option 2**) and replace `tiktok_cookies.json`.

## Important

- Close TikTok tabs in your normal Chrome before running the uploader.
  Overlapping cookie jars can cause TikTok to log one of them out.
- The profile directory `scripts/.tiktok_profile/` and the
  `tiktok_cookies.json` file are listed in `.gitignore`. Never commit
  them — they contain your session.
- If you switch TikTok accounts, delete `scripts/.tiktok_profile/`
  before logging in again. Otherwise patchright reuses the previous
  profile's fingerprint and TikTok may flag the swap as suspicious.
