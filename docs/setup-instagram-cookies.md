# Instagram login setup

Instagram is stricter about automation than TikTok. The most reliable
path is to import cookies from your normal Chrome, where you've been
logged in for a while — IG trusts that session more than a brand-new
one.

## Step-by-step (cookie import — recommended)

1. Install dependencies:
   ```
   pip install -r requirements.txt
   python -m patchright install chromium
   ```
2. In your normal Chrome, open `https://www.instagram.com` and verify
   you're logged in.
3. Install the **Cookie-Editor** browser extension (Chrome / Edge /
   Firefox — official version).
4. Click the Cookie-Editor icon → **Export → Export as JSON** (button
   at the bottom).
5. Paste the result into `scripts/instagram_cookies.json` (create the
   file if it doesn't exist). The file is gitignored — never commit it.
6. Verify:
   ```
   python scripts/upload_instagram.py --check
   ```
   Expected: `✓ Logged into this profile. Ready to upload Reels.`

## Alternative — sign in directly inside the script's Chromium

```
python scripts/upload_instagram.py --login
```

A Chromium window opens at the IG login page. Sign in normally,
press Enter in the terminal when done.

This works, but IG is more likely to challenge a fresh fingerprint
with a captcha or "unusual activity" notification. Cookie import
from a warm Chrome session is more reliable.

## Cookies expired / login lost

Symptoms: `--check` reports "Not logged in" or you see a login redirect.

Fix:
1. In your normal Chrome, log into IG fresh (or just refresh the page).
2. Re-export cookies via Cookie-Editor.
3. Replace `scripts/instagram_cookies.json`.
4. Run `--check` again.

## Important

- **Close instagram.com tabs in your normal Chrome before running the
  uploader.** Overlapping sessions can cause IG to log one of them
  out, and recovering takes a 2FA dance.
- IG flags rapid-fire automation. **Wait at least 30 seconds between
  consecutive runs** — the uploader doesn't enforce this for you.
- If you see a captcha or "We've noticed unusual activity" — STOP.
  Don't loop through it. Wait an hour, refresh cookies, try again.
  Forcing it locks the account temporarily.
- The profile directory `scripts/.instagram_profile/` and
  `instagram_cookies.json` are gitignored. Never commit them.
- The script intentionally uses **bundled Chromium**, not your
  installed Chrome. Don't change this — Chrome 147+ crashes patchright
  on Meta domains. The bundled Chromium is stable.

## Account type

The uploader works with **personal**, **Creator**, and **Business**
Instagram accounts via the web flow. It does NOT use the official
Instagram Graph API (which would require a connected Facebook Page,
Business Portfolio, etc. — Meta currently gates that path heavily,
and it's not worth the setup pain for personal use).

If your use case requires the Graph API (e.g. enterprise multi-user
posting), this isn't the right tool — look at Meta's official Marketing
API instead.
