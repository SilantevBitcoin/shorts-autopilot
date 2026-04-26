"""
YouTube Shorts Uploader.

Uploads a vertical video to YouTube as a Short (immediately public).

Pulls title and description from shorts-video/text/NNN.md
(section "## YouTube Shorts"). If that file is absent, you can pass
--title and --description on the command line.

Shorts requirements:
  - Vertical 9:16 (1080x1920)
  - "#Shorts" anywhere in the description (added automatically if missing)
  - categoryId=28 (Science & Technology) by default — override via .env
  - privacyStatus=public

API setup:
  Required env vars (in .env at project root):
    YOUTUBE_CLIENT_ID
    YOUTUBE_CLIENT_SECRET
    YOUTUBE_REFRESH_TOKEN
    YOUTUBE_TOKEN_URI            (optional; defaults to Google's standard endpoint)
  Optional tweaks:
    YOUTUBE_CATEGORY_ID          (default: 28)
    YOUTUBE_DEFAULT_LANGUAGE     (default: en)
  See docs/setup-youtube-oauth.md for the full credential flow.

Examples:
    python scripts/upload_youtube_shorts.py                        # first .mp4 in ready-shorts/
    python scripts/upload_youtube_shorts.py shorts-video/ready-shorts/002.mp4
    python scripts/upload_youtube_shorts.py 001.mp4 --title "My short" --description "Caption"
"""

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

# ============ PATHS ============
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SHORTS_DIR = PROJECT_ROOT / "shorts-video" / "ready-shorts"
TEXTS_DIR = PROJECT_ROOT / "shorts-video" / "text"

# ============ .env ============
load_dotenv(PROJECT_ROOT / ".env")

CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID")
CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET")
REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN")
TOKEN_URI = os.getenv("YOUTUBE_TOKEN_URI", "https://oauth2.googleapis.com/token")
CATEGORY_ID = os.getenv("YOUTUBE_CATEGORY_ID", "28")
DEFAULT_LANGUAGE = os.getenv("YOUTUBE_DEFAULT_LANGUAGE", "en")

MAX_RETRIES = 10


def _check_credentials():
    if not all([CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN]):
        print("Error: missing YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN in .env")
        print(f"  .env: {PROJECT_ROOT / '.env'}")
        print("  See docs/setup-youtube-oauth.md for instructions.")
        sys.exit(1)


def get_youtube_service():
    credentials = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri=TOKEN_URI,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=["https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube"]
    )
    return build("youtube", "v3", credentials=credentials)


def load_texts_for(video_path):
    """
    Given video filename (001.mp4 or 001-s.mp4), look up shorts-video/text/001.md
    and return (title, description) from the "## YouTube Shorts" section.
    Returns (None, None) if not found.

    The "-s" stem suffix marks the burned-subtitle final version produced by
    burn_short.py; the matching text file is still NNN.md (no suffix), so
    we strip "-s" if present.
    """
    stem = Path(video_path).stem
    candidates = [stem]
    if stem.endswith("-s"):
        candidates.append(stem[:-2])
    md_path = None
    for cand in candidates:
        p = TEXTS_DIR / f"{cand}.md"
        if p.exists():
            md_path = p
            break
    if md_path is None:
        return None, None

    content = md_path.read_text(encoding="utf-8")

    # Section: ## YouTube Shorts
    m = re.search(r'##\s+YouTube\s+Shorts[^\n]*\n(.*?)(?=\n##\s|\Z)', content, re.DOTALL)
    if not m:
        return None, None
    section = m.group(1)

    # ### Title (English) or ### Название (Russian)
    title = None
    m_title = re.search(r'###\s+(?:Title|Название)\s*\n(.*?)(?=\n###\s|\Z)', section, re.DOTALL)
    if m_title:
        title = m_title.group(1).strip()

    # ### Description (English) or ### Описание (Russian)
    description = None
    m_desc = re.search(r'###\s+(?:Description|Описание)\s*\n(.*?)(?=\n###\s|\Z)', section, re.DOTALL)
    if m_desc:
        description = m_desc.group(1).strip()

    return title, description


def extract_tags(description):
    """Extract hashtags from the description and return them as a list of tags (without #)."""
    if not description:
        return []
    return [tag.lstrip("#") for tag in re.findall(r'#\w+', description) if tag.lower() != "#shorts"]


def ensure_shorts_hashtag(description):
    """Ensure #Shorts is present in the description."""
    if not description:
        return "#Shorts"
    if "#Shorts" not in description and "#shorts" not in description.lower():
        return description.rstrip() + "\n\n#Shorts"
    return description


def format_size(bytes_size):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_size < 1024:
            return f"{bytes_size:.1f} {unit}"
        bytes_size /= 1024
    return f"{bytes_size:.1f} TB"


def upload_short(file_path, title=None, description=None):
    """Upload a video to YouTube as a Short (public). Returns video_id."""
    _check_credentials()

    file_path = Path(file_path).resolve()
    if not file_path.exists():
        print(f"Error: file not found: {file_path}")
        sys.exit(1)

    # Auto-load texts from text/NNN.md
    auto_title, auto_desc = load_texts_for(file_path)
    if title is None and auto_title:
        title = auto_title
        print(f"Title loaded from text/{file_path.stem}.md")
    if description is None and auto_desc:
        description = auto_desc
        print(f"Description loaded from text/{file_path.stem}.md")

    if title is None:
        title = file_path.stem
    if description is None:
        description = ""

    description = ensure_shorts_hashtag(description)
    tags = extract_tags(description)

    file_size = file_path.stat().st_size

    print("=" * 60)
    print("YouTube Shorts Uploader")
    print("=" * 60)
    print(f"File:     {file_path.name}")
    print(f"Size:     {format_size(file_size)}")
    print(f"Title:    {title}")
    print(f"Tags:     {', '.join(tags) if tags else '—'}")
    print(f"Privacy:  public")
    print(f"Category: {CATEGORY_ID}")
    print("=" * 60)

    print("\nConnecting to YouTube API...")
    youtube = get_youtube_service()
    print("Connected.\n")

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": CATEGORY_ID,
            "defaultLanguage": DEFAULT_LANGUAGE,
            "defaultAudioLanguage": DEFAULT_LANGUAGE
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(
        str(file_path),
        mimetype="video/mp4",
        resumable=True,
        chunksize=50 * 1024 * 1024
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    chunk_count = file_size // (50 * 1024 * 1024) + 1
    print(f"Uploading... (50 MB chunks, ~{chunk_count} total)\n")

    response = None
    retry_count = 0
    start_time = time.time()

    while response is None:
        try:
            status, response = request.next_chunk()

            if status:
                progress = status.progress() * 100
                uploaded = int(status.resumable_progress)
                elapsed = time.time() - start_time
                speed = uploaded / elapsed if elapsed > 0 else 0
                remaining = (file_size - uploaded) / speed if speed > 0 else 0

                print(f"  {progress:.0f}% "
                      f"({format_size(uploaded)} / {format_size(file_size)}) "
                      f"| {format_size(speed)}/s "
                      f"| ~{int(remaining // 60)}m {int(remaining % 60)}s")

            retry_count = 0

        except HttpError as e:
            if e.resp.status in [500, 502, 503, 504]:
                retry_count += 1
                if retry_count > MAX_RETRIES:
                    raise
                wait_time = min(2 ** retry_count, 60)
                print(f"  Server error ({e.resp.status}), retrying in {wait_time}s "
                      f"({retry_count}/{MAX_RETRIES})")
                time.sleep(wait_time)
            else:
                raise

        except Exception as e:
            retry_count += 1
            if retry_count > MAX_RETRIES:
                raise
            wait_time = min(2 ** retry_count, 60)
            print(f"  Connection error: {e}, retrying in {wait_time}s "
                  f"({retry_count}/{MAX_RETRIES})")
            time.sleep(wait_time)

    elapsed = time.time() - start_time
    video_id = response["id"]

    print(f"\n{'=' * 60}")
    print(f"Short published.")
    print(f"ID:     {video_id}")
    print(f"URL:    https://youtube.com/shorts/{video_id}")
    print(f"Studio: https://studio.youtube.com/video/{video_id}/edit")
    print(f"Time:   {int(elapsed // 60)}m {int(elapsed % 60)}s")
    print(f"{'=' * 60}")

    # Result is written to shorts-video/ (ready-shorts/ holds only mp4 files)
    result_file = file_path.parent.parent / "last_short_upload.json"
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump({
            "video_id": video_id,
            "title": title,
            "url": f"https://youtube.com/shorts/{video_id}",
            "studio_url": f"https://studio.youtube.com/video/{video_id}/edit",
            "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "file": str(file_path),
        }, f, ensure_ascii=False, indent=2)
    print(f"Result saved: {result_file}")

    return video_id


def main():
    parser = argparse.ArgumentParser(
        description="Upload a vertical video to YouTube as a Short (public)"
    )
    parser.add_argument(
        "video", nargs="?",
        help="Path to mp4. If omitted — first file in shorts-video/ready-shorts/"
    )
    parser.add_argument(
        "--title", "-t", default=None,
        help="Title (default: read from text/NNN.md)"
    )
    parser.add_argument(
        "--description", "-d", default=None,
        help="Description (default: read from text/NNN.md)"
    )
    args = parser.parse_args()

    if not args.video:
        if SHORTS_DIR.exists():
            videos = sorted(SHORTS_DIR.glob("*.mp4"))
            if videos:
                args.video = str(videos[0])
                print(f"Picking first video from ready-shorts: {videos[0].name}")
            else:
                print(f"No .mp4 files in {SHORTS_DIR}")
                sys.exit(1)
        else:
            print(f"Folder {SHORTS_DIR} not found. Pass a path: python {__file__} path/to/video.mp4")
            sys.exit(1)

    upload_short(
        file_path=args.video,
        title=args.title,
        description=args.description,
    )


if __name__ == "__main__":
    main()
