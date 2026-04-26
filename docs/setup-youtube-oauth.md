# YouTube Data API setup

Unlike TikTok and Instagram, YouTube uploads go through the official
**YouTube Data API v3**. You need a Google Cloud project, an OAuth
2.0 Desktop client, and a refresh token.

This is a one-time setup. After it's done, the uploader runs without
human intervention — the refresh token is long-lived (until you
revoke it or change your Google password).

## Step 1 — Create a Google Cloud project

1. Go to the [Google Cloud Console](https://console.cloud.google.com).
2. Top-bar dropdown → **New Project** → give it any name (e.g.
   `shorts-uploader`).
3. Wait ~10 seconds for the project to be created and switch into it.

## Step 2 — Enable the YouTube Data API v3

1. In the project, navigate to **APIs & Services → Library**.
2. Search for **"YouTube Data API v3"**, open it, click **Enable**.

## Step 3 — Configure the OAuth consent screen

1. **APIs & Services → OAuth consent screen**.
2. Pick **External** (unless you're on Google Workspace), click Create.
3. Fill in the required fields:
   - App name: anything (e.g. `My YouTube Uploader`).
   - User support email: your email.
   - Developer contact: your email.
4. Save & continue. On the **Scopes** screen click **Add or Remove
   Scopes** and select:
   - `.../auth/youtube.upload`
   - `.../auth/youtube`
   Save & continue.
5. On the **Test users** screen, click **Add Users** and add your
   own Google account (the one that owns the YouTube channel you'll
   be uploading to). Save.

   While the app is in "Testing" mode, refresh tokens **expire after
   7 days**. To get a permanent refresh token, after you've verified
   the flow works, go back to the OAuth consent screen and click
   **Publish App** to move it to "Production". You don't need to go
   through Google's full verification process for personal use.

## Step 4 — Create OAuth 2.0 credentials

1. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
2. Application type: **Desktop app**.
3. Name: anything.
4. Click Create. A modal shows your **Client ID** and **Client secret**.
5. Click **Download JSON** to save them, or just copy the two values.

## Step 5 — Generate a refresh token

The Desktop OAuth flow is the easiest — Google's own helper script
runs a one-time browser dance and prints the refresh token.

Save this snippet to `get_refresh_token.py` in the project root:

```python
"""One-off helper to obtain a YouTube refresh token. Run once, copy
the printed token into .env, then delete this file."""
from google_auth_oauthlib.flow import InstalledAppFlow

CLIENT_ID = "PASTE_YOUR_CLIENT_ID.apps.googleusercontent.com"
CLIENT_SECRET = "PASTE_YOUR_CLIENT_SECRET"

flow = InstalledAppFlow.from_client_config(
    {
        "installed": {
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    },
    scopes=[
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube",
    ],
)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
print()
print("ACCESS TOKEN: ", creds.token)
print("REFRESH TOKEN:", creds.refresh_token)
print()
print("Paste the REFRESH TOKEN into .env as YOUTUBE_REFRESH_TOKEN")
```

Then:

```bash
python get_refresh_token.py
```

A browser opens, asks you to choose the Google account, and shows
the standard "App isn't verified" warning — click **Advanced → Go to
\<app name\> (unsafe)**. This warning is normal for personal apps in
Testing mode; you're authorizing your own app to access your own
channel.

After granting access, the script prints both an access token and a
**refresh token**. Copy the refresh token.

## Step 6 — Populate .env

Open `.env` (copy from `.env.example` if you haven't yet) and fill in:

```ini
YOUTUBE_CLIENT_ID=...apps.googleusercontent.com
YOUTUBE_CLIENT_SECRET=...
YOUTUBE_REFRESH_TOKEN=...
YOUTUBE_TOKEN_URI=https://oauth2.googleapis.com/token
```

Optional tweaks:

```ini
YOUTUBE_CATEGORY_ID=28           # 22 = People & Blogs, 27 = Education, etc.
YOUTUBE_DEFAULT_LANGUAGE=en      # ISO 639-1 two-letter code
```

Delete `get_refresh_token.py` once you have the token — you don't
need it again, and it contains your client_secret.

## Step 7 — Verify

```bash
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
```

This should print the title of your YouTube channel. If yes — the API
setup is correct.

## Troubleshooting

- **`invalid_grant: Token has been expired or revoked`** — your
  refresh token is no longer valid. This happens if:
  - The OAuth consent screen is still in "Testing" mode (7-day
    expiry). Move it to Production.
  - You changed your Google account password.
  - You manually revoked access from
    [Google Account Permissions](https://myaccount.google.com/permissions).

  In all cases — rerun `get_refresh_token.py` to mint a new token.

- **`quotaExceeded`** — the Data API has a default quota of 10,000
  units/day per project. A single video upload costs ~1,600 units, so
  you can do ~6 uploads per day. If you need more, request a quota
  increase via the Google Cloud Console (free, takes 1–3 days).

- **`forbidden: The user is not enabled for video uploads`** — the
  channel hasn't verified its phone number yet. Open YouTube Studio
  in a browser and complete phone verification once.
