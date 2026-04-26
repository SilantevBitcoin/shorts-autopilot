"""
TikTok uploader powered by Playwright + stealth.

Why Playwright:
    Browser extensions that automate Chrome can't programmatically attach
    files to file inputs without breaking. Playwright drives a separate
    Chromium instance over CDP and has none of those restrictions —
    setInputFiles() looks identical to a user drag-and-drop to TikTok.

We use patchright (a stealth-patched Playwright fork) which masks
navigator.webdriver, CDP markers, and headless fingerprints. That's
enough for TikTok web upload as of late 2026.

FIRST RUN (one-time):
    1. pip install -r requirements.txt
    2. python -m patchright install chromium
    3. python scripts/upload_tiktok.py --login
       → Chromium opens. Log into TikTok as you normally would
         (email+password or via Google). Press Enter in the terminal
         after you finish. Cookies and the fingerprint persist in
         scripts/.tiktok_profile/.
    4. From now on run without --login — the saved session is reused.

UPLOAD:
    python scripts/upload_tiktok.py path/to/video.mp4
    python scripts/upload_tiktok.py path/to/video.mp4 --description "Caption text"
    python scripts/upload_tiktok.py path/to/video.mp4 --publish

Without --publish the script just uploads the file and leaves the
post-form open so you can inspect/edit before publishing manually.

NOT RECOMMENDED: running this while your normal Chrome already has
tiktok.com open in another tab — the cookie jars can collide. Close
TikTok tabs in your main browser before launching.

Env (.env at project root):
    BROWSER_TIMEZONE  IANA timezone string (default UTC)
    BROWSER_LOCALE    BCP-47 locale tag    (default en-US)
"""

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

# Windows pipes default to cp1251 and crash on emoji / "✓" — force utf-8
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        try:
            _s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

try:
    from patchright.sync_api import sync_playwright
    from patchright._impl._errors import TargetClosedError, Error as PWError
except ImportError:
    print("Error: patchright is not installed.")
    print("Install: pip install -r requirements.txt && python -m patchright install chromium")
    sys.exit(1)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

PROFILE_DIR = Path(__file__).resolve().parent / ".tiktok_profile"
COOKIES_FILE = Path(__file__).resolve().parent / "tiktok_cookies.json"
DEBUG_DIR = Path(__file__).resolve().parent / "_tt_debug"
DEFAULT_SHORTS_DIR = PROJECT_ROOT / "shorts-video" / "ready-shorts"
DEFAULT_TEXTS_DIR = PROJECT_ROOT / "shorts-video" / "text"

# Browser fingerprint config (tweak in .env so the headless instance matches your real timezone/locale)
BROWSER_TIMEZONE = os.getenv("BROWSER_TIMEZONE", "UTC")
BROWSER_LOCALE = os.getenv("BROWSER_LOCALE", "en-US")

UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload"
HOME_URL = "https://www.tiktok.com/tiktokstudio"

# Per-run dump folder (screenshot + html at every step) — set lazily on first dump
_CURRENT_DEBUG_DIR = None
_DUMP_COUNTER = 0

# Realistic User-Agent (recent Chrome on Windows)
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def _ensure_debug_dir():
    global _CURRENT_DEBUG_DIR
    if _CURRENT_DEBUG_DIR is None:
        _CURRENT_DEBUG_DIR = DEBUG_DIR / time.strftime("%Y%m%d-%H%M%S")
        _CURRENT_DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    return _CURRENT_DEBUG_DIR


def _dump(page, label):
    """Screenshot + page HTML to _tt_debug/<session>/NN-label.* — invaluable when something breaks."""
    global _DUMP_COUNTER
    try:
        d = _ensure_debug_dir()
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in label)[:60]
        base = d / f"{_DUMP_COUNTER:02d}-{safe}"
        _DUMP_COUNTER += 1
        try:
            page.screenshot(path=str(base.with_suffix(".png")), full_page=True)
        except Exception:
            pass
        try:
            html = page.content()
            base.with_suffix(".html").write_text(html, encoding="utf-8")
        except Exception:
            pass
        print(f"         dump: {base.relative_to(PROJECT_ROOT)}.png")
    except Exception as e:
        print(f"         [dump failed: {e}]")


def load_description_for(video_path):
    """
    Given a video filename (001.mp4 or 001-s.mp4), look up
    shorts-video/text/001.md and return the text under "## TikTok → ### Description".
    Returns the string or None.

    The "-s" stem suffix marks the burned-subtitle final version; the
    matching text file is still NNN.md (no suffix), so we strip "-s"
    if present.
    """
    import re
    stem = Path(video_path).stem
    candidates = [stem]
    if stem.endswith("-s"):
        candidates.append(stem[:-2])
    for cand in candidates:
        md_path = DEFAULT_TEXTS_DIR / f"{cand}.md"
        if md_path.exists():
            break
    else:
        return None
    content = md_path.read_text(encoding="utf-8")
    m = re.search(r'##\s+TikTok[^\n]*\n(.*?)(?=\n##\s|\Z)', content, re.DOTALL)
    if not m:
        return None
    section = m.group(1)
    m_desc = re.search(r'###\s+(?:Description|Описание)\s*\n(.*?)(?=\n###\s|\Z)', section, re.DOTALL)
    if not m_desc:
        return None
    return m_desc.group(1).strip()


def human_pause(min_s=0.6, max_s=1.8):
    """Random delay — mimics a user reading / pausing."""
    time.sleep(random.uniform(min_s, max_s))


def _split_main_and_hashtags(description):
    """Returns (main_text, [tag_without_hash, ...]).
    Hashtags = the last non-empty line if it consists only of #-tokens."""
    import re as _re
    lines = description.rstrip("\n").split("\n")
    last_idx = len(lines) - 1
    while last_idx >= 0 and not lines[last_idx].strip():
        last_idx -= 1
    if last_idx < 0:
        return description, []
    last_line = lines[last_idx].strip()
    tags = _re.findall(r"#(\S+)", last_line)
    residue = _re.sub(r"#\S+\s*", "", last_line).strip()
    if tags and not residue:
        main_lines = lines[:last_idx]
        while main_lines and not main_lines[-1].strip():
            main_lines.pop()
        return "\n".join(main_lines), tags
    return description, []


def human_mouse_wobble(page):
    """A few random mouse movements — keeps the page from looking dead to fingerprinting."""
    for _ in range(random.randint(2, 4)):
        x = random.randint(200, 1200)
        y = random.randint(200, 600)
        page.mouse.move(x, y, steps=random.randint(10, 25))
        time.sleep(random.uniform(0.15, 0.45))


def launch_browser(playwright, headless=False):
    """
    Launches Chromium with a persistent profile.

    NOTE: We intentionally do NOT pass channel="chrome". Recent Chrome
    builds (147+) crashed patchright with ProtocolError(Page.enable) /
    TargetClosedError immediately after the first navigation. The
    bundled Chromium that patchright installs is rock-stable.
    """
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    launch_kwargs = dict(
        user_data_dir=str(PROFILE_DIR),
        headless=headless,
        user_agent=UA,
        viewport=None,                     # use the actual window size
        locale=BROWSER_LOCALE,
        timezone_id=BROWSER_TIMEZONE,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--start-maximized",
        ],
        ignore_default_args=["--enable-automation"],
    )

    return playwright.chromium.launch_persistent_context(**launch_kwargs)


def _normalize_same_site(value):
    """Cookie-Editor stores sameSite as 'no_restriction'/'lax'/'strict';
    Playwright wants 'None'/'Lax'/'Strict'."""
    if not value:
        return "Lax"
    v = str(value).lower()
    if v in ("no_restriction", "none", "unspecified"):
        return "None"
    if v == "strict":
        return "Strict"
    return "Lax"


def load_cookies_json(path):
    """Read a Cookie-Editor / EditThisCookie style JSON file and convert
    to the format expected by Playwright's context.add_cookies()."""
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        return []

    out = []
    for c in raw:
        # Playwright requires name, value and either (url) or (domain+path)
        name = c.get("name")
        value = c.get("value")
        domain = c.get("domain")
        path_ = c.get("path", "/")
        if not name or value is None or not domain:
            continue

        cookie = {
            "name": name,
            "value": value,
            "domain": domain,
            "path": path_,
            "secure": bool(c.get("secure", False)),
            "httpOnly": bool(c.get("httpOnly", False)),
            "sameSite": _normalize_same_site(c.get("sameSite")),
        }

        # Expiration: Cookie-Editor → expirationDate (float unix); Playwright → expires
        exp = c.get("expirationDate") or c.get("expires")
        if exp and not c.get("session"):
            try:
                cookie["expires"] = int(float(exp))
            except (TypeError, ValueError):
                pass

        out.append(cookie)
    return out


def inject_cookies_if_present(context):
    """If scripts/tiktok_cookies.json exists and isn't empty — import the
    cookies into the browser context before the first navigation."""
    try:
        cookies = load_cookies_json(COOKIES_FILE)
    except Exception as e:
        print(f"[warn] Could not read {COOKIES_FILE.name}: {e}")
        return 0
    if not cookies:
        return 0
    try:
        context.add_cookies(cookies)
        return len(cookies)
    except Exception as e:
        print(f"[warn] Could not inject cookies: {e}")
        return 0


def is_logged_in(page):
    """
    Decide whether the user is logged in. URL is the most reliable signal:
    when the session is missing TikTok redirects internal pages to /login
    or /signup. We give the page a couple of seconds to settle so any
    redirect has time to complete.
    """
    try:
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass

        url = page.url.lower()
        if "/login" in url or "/signup" in url or "login?" in url:
            return False
        if "tiktok.com" not in url:
            # Redirected somewhere unexpected — treat as logged out
            return False
        return True
    except Exception:
        return False


def do_login_flow(context):
    """Open TikTok and wait for the user to log in by hand."""
    n = inject_cookies_if_present(context)
    if n:
        print(f"Imported {n} cookies from {COOKIES_FILE.name} — login may already be valid.")
    page = context.pages[0] if context.pages else context.new_page()
    try:
        page.goto("https://www.tiktok.com/login", wait_until="domcontentloaded")
    except (TargetClosedError, PWError) as e:
        print(f"Could not open the login page: {e}")
        return
    print("\n" + "=" * 60)
    print("LOGIN MODE")
    print("=" * 60)
    print("Log into your TikTok account in the open Chromium window.")
    print("RECOMMENDED: use QR-code or phone/SMS login — email+password")
    print("is often slow on a fresh browser fingerprint.")
    print("Do NOT close the Chromium window. Press Enter here when done.")
    print("=" * 60)
    input("\n[Enter after logging in]: ")

    try:
        page.goto(HOME_URL, wait_until="domcontentloaded")
        time.sleep(3)
        logged = is_logged_in(page)
    except (TargetClosedError, PWError) as e:
        print("\nLooks like the Chromium window was closed before the check.")
        print("Cookies may not have been saved. Re-run with --login and")
        print("don't close the window — just press Enter in the terminal.")
        print(f"(technical reason: {type(e).__name__})")
        return

    if logged:
        print("OK, you're logged in. Profile saved at", PROFILE_DIR)
    else:
        print("Doesn't look logged in. TikTok may still be on the login")
        print("or verification page. Re-run --login and try the QR-code path.")
    return


def do_check_flow(context):
    """Quick sanity check: open TikTok Studio and tell whether we're logged in."""
    n = inject_cookies_if_present(context)
    if n:
        print(f"Imported {n} cookies from {COOKIES_FILE.name}.")
    page = context.pages[0] if context.pages else context.new_page()
    try:
        page.goto(HOME_URL, wait_until="domcontentloaded")
        time.sleep(3)
        logged = is_logged_in(page)
    except (TargetClosedError, PWError) as e:
        print(f"Window closed before the check could run: {e}")
        return

    if logged:
        print("✓ Logged in. Ready to upload.")
    else:
        print("✗ Not logged in. Run --login.")
    return


def find_file_input(page, timeout=30000):
    """Locate the input[type=file] on the upload page (may be inside an iframe)."""
    deadline = time.time() + timeout / 1000

    while time.time() < deadline:
        # Top page first
        inp = page.locator('input[type="file"]').first
        if inp.count() > 0:
            return inp, page

        # Then frames
        for frame in page.frames:
            inp = frame.locator('input[type="file"]').first
            if inp.count() > 0:
                return inp, frame

        time.sleep(0.5)

    raise TimeoutError("No input[type=file] found on the TikTok upload page")


def wait_for_upload_progress(page, timeout=600):
    """
    Wait for TikTok to process the video.
    Returns True if we saw the post form ready, False on timeout.

    Readiness signal: the post-edit form contains a "Post" / "Publish"
    button (TikTok's localized copy varies — we accept several languages).
    """
    deadline = time.time() + timeout

    while time.time() < deadline:
        # The edit form usually has a Post / Publish button
        try:
            publish_btn = page.locator(
                'button:has-text("Post"), '
                'button:has-text("Publish"), '
                'button:has-text("Опубликовать")'
            ).first
            if publish_btn.count() > 0 and publish_btn.is_visible():
                return True
        except Exception:
            pass

        # Progress bar still present?
        try:
            progress = page.locator('[class*="progress" i]').first
            if progress.count() > 0:
                pass
        except Exception:
            pass

        time.sleep(2)

    return False


CAPTION_SEL = '[data-e2e="caption_container"] [contenteditable="true"]'
UPLOAD_PROGRESS_SEL = 'div.info-progress.info'


def _wait_upload_finished(page, timeout=300):
    """Wait until TikTok has finished receiving the file.

    Readiness criterion: .info-progress.info disappears OR its inline
    style contains 'width: 100%'. The caption container appears MUCH
    earlier than upload completion — TikTok shows the form while bytes
    are still in flight, and the caption DOM is repainted during that
    period, so manipulating it before upload finishes loses your text."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            prog = page.locator(UPLOAD_PROGRESS_SEL).first
            if prog.count() == 0:
                return True
            style = prog.get_attribute("style") or ""
            if "100%" in style or "visibility: hidden" in style:
                return True
        except Exception:
            return True  # element missing — treat as finished
        time.sleep(2)
    return False


def _accept_hashtag_popup(page, timeout=4.0):
    """Click the first hashtag suggestion in the popup. Returns True on success.

    After typing #tag TikTok shows a dropdown of suggestions. Pressing
    Enter in the caption inserts a newline (it's a draft.js editor, not
    a normal form), so it does NOT accept the suggestion. The correct
    way to accept is a click — that bolds the hashtag and links it to
    the algorithm."""
    selectors = [
        '[data-e2e="mention-hashtag-list"] [role="option"]',
        '[role="listbox"] [role="option"]',
        'div[class*="hashtag-list"] [role="option"]',
        'div[class*="mention-list"] [role="option"]',
        'div[class*="hashtag-list"] > div',
        'div[class*="mention-list"] > div',
    ]
    deadline = time.time() + timeout
    while time.time() < deadline:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    loc.click(timeout=2000)
                    return True
            except Exception:
                continue
        time.sleep(0.25)
    return False


def fill_caption(page, description, timeout=60):
    """Insert the caption + hashtags into the TikTok Studio post form.

    Rules:
      1. Wait for upload to fully finish (_wait_upload_finished). The
         caption is unstable while bytes are still flowing.
      2. Clear any TikTok auto-fill (which inserts the file name).
      3. Type main_text via keyboard.type — execCommand doesn't survive
         the auto-fill overwrite.
      4. Soft-newline (Shift+Enter) between main text and hashtags.
      5. For each hashtag: optional space → "#" + word (typed char by
         char) → 2 second pause for the popup to materialize → CLICK
         the first popup item (NEVER press Enter).
    """
    print("       Waiting for upload to finish (up to 5 min)...")
    if not _wait_upload_finished(page, timeout=300):
        print("       ! Upload didn't finish within 5 min")
        _dump(page, "upload-not-finished")
        return False
    print("       ✓ Upload complete, form stabilized")
    time.sleep(1.0)

    # Close any onboarding popup ("Got it" / "OK" / "Понятно" / etc.).
    # If left open it intercepts every keyboard event and the caption
    # never receives focus.
    dismiss_selectors = [
        'button:has-text("Got it")',
        'button:has-text("OK")',
        'button:has-text("Понятно")',
        '[role="dialog"] button',
    ]
    for sel in dismiss_selectors:
        try:
            btn = page.locator(sel).first
            if btn.count() > 0 and btn.is_visible():
                btn.click(timeout=2000)
                print(f"       ✓ Dismissed onboarding popup via {sel}")
                time.sleep(0.7)
                break
        except Exception:
            continue

    # Find the caption editor
    caption = page.locator(CAPTION_SEL).first
    if caption.count() == 0 or not caption.is_visible():
        print(f"       ! Caption selector not found: {CAPTION_SEL}")
        _dump(page, "caption-not-found")
        return False

    try:
        caption.scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass

    # Focus + drain auto-fill (up to 5 Backspace passes)
    try:
        caption.click(timeout=5000)
    except Exception:
        pass
    time.sleep(0.5)
    for _ in range(5):
        page.keyboard.press("Control+A")
        time.sleep(0.15)
        page.keyboard.press("Backspace")
        time.sleep(0.25)
        try:
            cur = caption.inner_text().strip()
            if not cur:
                break
        except Exception:
            break
    # Second sweep: TikTok sometimes re-injects auto-fill after Backspace,
    # so wait 0.5s and clear again if anything came back.
    time.sleep(0.5)
    try:
        if caption.inner_text().strip():
            page.keyboard.press("Control+A")
            time.sleep(0.15)
            page.keyboard.press("Backspace")
            time.sleep(0.3)
    except Exception:
        pass

    main_text, hashtags = _split_main_and_hashtags(description)

    # Type main_text via keyboard.type (real keydown/input events).
    # execCommand is silently overridden by TikTok's auto-fill replay.
    if main_text:
        for ch in main_text:
            if ch == "\n":
                # Shift+Enter → soft break in draft.js, not submit
                page.keyboard.press("Shift+Enter")
            else:
                page.keyboard.type(ch, delay=random.randint(20, 55))
        time.sleep(0.8)

    # Hashtags
    if hashtags:
        if main_text:
            page.keyboard.press("Shift+Enter")
            time.sleep(0.4)

        accepted = 0
        for i, tag in enumerate(hashtags):
            if i > 0:
                page.keyboard.type(" ", delay=random.randint(40, 80))
                time.sleep(0.3)

            # Type "#tag" character by character — TikTok flags instant paste
            page.keyboard.type("#", delay=random.randint(40, 80))
            for ch in tag:
                page.keyboard.type(ch, delay=random.randint(60, 130))

            # 2 second pause — the popup needs time to render
            time.sleep(2.0)

            # Dump the popup HTML so we can see the real structure if it changes
            _dump(page, f"popup-{i:02d}-{tag[:10]}")

            # Click the first popup item (NEVER press Enter!)
            if _accept_hashtag_popup(page, timeout=3.0):
                accepted += 1
                time.sleep(0.5)

        print(f"       ✓ Hashtags typed: {len(hashtags)}, accepted via popup: {accepted}/{len(hashtags)}")

    # Verify
    time.sleep(0.5)
    try:
        inner = caption.inner_text().strip()
    except Exception:
        inner = ""
    if inner and len(inner) >= 20:
        print(f"       ✓ Caption inserted (length {len(inner)})")
        return True
    print(f"       ! Verification failed, inner[:80]={inner[:80]!r}")
    _dump(page, "caption-verify-failed")
    return False


def wait_copyright_check(page, min_wait=10, max_wait=300):
    """
    Wait for both TikTok pre-publish checks (music + content) to turn green.

    DOM structure (see scripts/_tt_debug/ dumps):
      div.copyright-check
        ├── Music copyright check  → status-wrapper → status-result.status-<state>
        └── Content quick check    → status-wrapper → status-result.status-<state>

    The active status-result is marked data-show="true" (or has no
    data-show attribute). <state> ∈ {ready, checking, success, error, warn}.

    Done when no check is "checking", at least one is "success",
    and remaining ones are "success" or "ready". "error"/"warn" — we
    publish anyway with a warning.

    Timeouts:
      min_wait  give TikTok at least this many seconds to start the check
      max_wait  total budget waiting for green

    Returns {done, result, statuses}.
      result ∈ {"passed", "ready", "warn", "error", "timeout", "not_found"}
    """
    time.sleep(min_wait)

    js_poll = """
    () => {
        const wrap = document.querySelector('.copyright-check');
        if (!wrap) return {found: false};
        const nodes = [...wrap.querySelectorAll('.status-result')].filter(el => {
            const ds = el.getAttribute('data-show');
            return ds === null || ds === 'true';
        });
        const ignore = new Set([
            'status-result', 'status-tip', 'status-icon',
            'status-bar', 'status-close', 'status-wrapper',
        ]);
        const states = nodes.map(el => {
            const s = [...el.classList].find(c => c.startsWith('status-') && !ignore.has(c));
            return s ? s.slice('status-'.length) : 'unknown';
        });
        return {found: true, states};
    }
    """

    deadline = time.time() + max(0, max_wait - min_wait)
    last_states = []
    last_print = 0

    while time.time() < deadline:
        try:
            info = page.evaluate(js_poll)
        except Exception:
            info = None

        if not info or not info.get("found"):
            time.sleep(3)
            continue

        states = info["states"]
        last_states = states

        # Log status changes at most once every 15 seconds
        if time.time() - last_print > 15:
            print(f"         copyright statuses: {states}")
            last_print = time.time()

        if any(s == "checking" for s in states):
            time.sleep(5)
            continue

        # No more checking — render verdict
        if any(s == "error" for s in states):
            return {"done": True, "result": "error", "statuses": states}
        if any(s == "warn" for s in states):
            return {"done": True, "result": "warn", "statuses": states}
        # Any green = the check actually passed
        if any(s == "success" for s in states):
            return {"done": True, "result": "passed", "statuses": states}
        # All "ready" = TikTok never started the check
        return {"done": True, "result": "ready", "statuses": states}

    return {"done": False, "result": "timeout", "statuses": last_states}


def click_publish(page, timeout=60):
    """Click the Post/Publish button. Returns True if a click landed."""
    strategies = [
        ('button[data-e2e="post_video_button"]', "data-e2e=post_video_button"),
        ('[data-e2e="post_video_button"]', "data-e2e attr"),
        ('button:has-text("Post")', "button Post"),
        ('button:has-text("Publish")', "button Publish"),
        ('button:has-text("Опубликовать")', "button Опубликовать"),
        ('[role="button"]:has-text("Post")', "role=button Post"),
    ]

    deadline = time.time() + timeout
    while time.time() < deadline:
        for sel, label in strategies:
            try:
                btn = page.locator(sel).first
                if btn.count() == 0:
                    continue
                if not btn.is_visible():
                    continue
                if btn.is_disabled():
                    continue
                try:
                    btn.scroll_into_view_if_needed(timeout=3000)
                except Exception:
                    pass
                human_pause(0.4, 0.9)
                btn.click()
                print(f"       ✓ Clicked Post (strategy: {label})")
                return True
            except Exception:
                continue
        time.sleep(1.5)

    print("       ! Post button never became clickable — dumping")
    _dump(page, "publish-not-clickable")
    return False


def confirm_publish_dialog(page, timeout=15):
    """
    If TikTok shows a "Continue posting?" dialog (copyright check didn't
    finish in time) — click the affirmative button. Returns True if the
    dialog was found and handled.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            dlg = page.locator(
                'div[role="dialog"]:has-text("Continue posting"), '
                'div[role="dialog"]:has-text("Продолжить публикацию"), '
                'div[role="dialog"]:has-text("copyright check has not been completed")'
            ).first
            if dlg.count() > 0 and dlg.is_visible():
                btn = dlg.locator(
                    'button:has-text("Post"), '
                    'button:has-text("Publish"), '
                    'button:has-text("Continue"), '
                    'button:has-text("Опубликовать"), '
                    'button:has-text("Продолжить")'
                ).first
                if btn.count() > 0 and btn.is_visible():
                    human_pause(0.3, 0.7)
                    btn.click()
                    print("       ✓ Confirmed 'Continue posting?' dialog")
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def wait_publish_confirm(page, timeout=600):
    """
    Wait for TikTok to confirm the publish. Either:
      - URL redirect to /tiktokstudio/content
      - toast notification "Your video was posted" / "successfully"
    Returns True/False.
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            url = page.url.lower()
            if "tiktokstudio/content" in url or url.endswith("tiktokstudio/") or "upload-success" in url:
                return True
        except Exception:
            pass

        # Toast notification
        try:
            toast = page.locator(
                'text=/posted|published|successfully|опубликовано|успешно/i'
            ).first
            if toast.count() > 0 and toast.is_visible():
                return True
        except Exception:
            pass

        time.sleep(2)
    return False


def upload_video(video_path, description=None, headless=False, stay_open=True,
                 wait_timeout=600, publish=False,
                 copyright_wait_min=10, copyright_wait_max=300,
                 manual_caption=False):
    """Main upload scenario."""
    video_path = Path(video_path).resolve()
    if not video_path.exists():
        print(f"Error: file not found: {video_path}")
        sys.exit(1)

    # Auto-load description from text/NNN.md if not passed in
    if not description:
        auto = load_description_for(video_path)
        if auto:
            description = auto
            print(f"Description loaded from text/{video_path.stem}.md (TikTok section)")

    size_mb = video_path.stat().st_size / (1024 * 1024)
    print("=" * 60)
    print("TikTok Uploader (Playwright + stealth)")
    print("=" * 60)
    print(f"File:     {video_path.name}")
    print(f"Size:     {size_mb:.1f} MB")
    print(f"Profile:  {PROFILE_DIR}")
    print(f"Locale:   {BROWSER_LOCALE}")
    print(f"Timezone: {BROWSER_TIMEZONE}")
    print("=" * 60)

    with sync_playwright() as p:
        print("\n[1/6] Launching Chromium with persistent profile...")
        context = launch_browser(p, headless=headless)
        n = inject_cookies_if_present(context)
        if n:
            print(f"       Loaded {n} cookies from {COOKIES_FILE.name}")
        page = context.pages[0] if context.pages else context.new_page()

        print("[2/6] Opening TikTok Studio upload page...")
        page.goto(UPLOAD_URL, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        human_pause(2, 4)
        human_mouse_wobble(page)

        current_url = page.url
        print(f"      Current URL: {current_url}")

        if not is_logged_in(page):
            print("\n[!] TikTok redirected the upload page to login.")
            print(f"    Final URL: {page.url}")
            print("    The cookies in this profile didn't get us through.")
            print("    Possible causes:")
            print("     1) Session silently expired between --login and now.")
            print("     2) TikTok wants extra verification on the Upload page.")
            print("    Quick fix — re-login in the same profile:")
            print("       python scripts/upload_tiktok.py --login")
            print("    Then immediately (without closing) run the upload again,")
            print("    or wait until the login window closes and re-run.")
            context.close()
            sys.exit(2)

        print("[3/6] Looking for the file input...")
        file_input, _ = find_file_input(page, timeout=30000)
        human_pause(1, 2)

        print(f"       Sending file to input...")
        file_input.set_input_files(str(video_path))
        print("       ✓ File accepted by TikTok, upload in progress")

        human_mouse_wobble(page)

        _dump(page, "after-file-input")

        print(f"[4/6] Waiting for TikTok to process the video (timeout {wait_timeout}s)...")
        ready = wait_for_upload_progress(page, timeout=wait_timeout)
        if ready:
            print("       ✓ Video processed, post form ready")
            _dump(page, "post-form-ready")
        else:
            print(f"       ! Post form didn't appear within {wait_timeout}s")
            _dump(page, "post-form-timeout")
            if publish:
                print("         Cannot publish without the post form — aborting")
                context.close()
                sys.exit(3)

        # Caption insertion. fill_caption() waits for upload to finish on its own.
        caption_ok = False
        if manual_caption:
            print("[5/6] --manual-caption mode: waiting for file upload to finish...")
            if _wait_upload_finished(page, timeout=300):
                print("       ✓ File uploaded. Insert the caption manually.")
                print()
                print("=" * 60)
                print("CAPTION TEXT (from text/NNN.md, TikTok section):")
                print("=" * 60)
                if description:
                    print(description)
                else:
                    print("(no description found — check shorts-video/text/)")
                print("=" * 60)
                caption_ok = True  # don't block downstream flow
            else:
                print("       ! File didn't finish uploading within 5 min")
        elif description and ready:
            print("[5/6] Inserting caption + hashtags...")
            caption_ok = fill_caption(page, description, timeout=60)
            if caption_ok:
                _dump(page, "caption-filled")
            else:
                print("       ! Caption didn't insert. Check the dump (caption-not-found).")
                if publish:
                    print("         Won't auto-publish without a caption — leaving the window open")
                    stay_open = True  # let the user fill it manually
        elif not description:
            print("[5/6] No description provided, skipping")

        # Publish step
        published = False
        if publish and ready and caption_ok:
            print(f"[6/6] Waiting for TikTok pre-publish checks to go green (limit {copyright_wait_max}s)...")
            cr = wait_copyright_check(page, min_wait=copyright_wait_min, max_wait=copyright_wait_max)
            states = cr.get("statuses", [])
            if cr["result"] == "passed":
                print(f"       ✓ Both checks green (states={states})")
            elif cr["result"] == "ready":
                print(f"       - Check never started, statuses {states} — publishing anyway")
            elif cr["result"] == "warn":
                print(f"       ⚠ TikTok flags possible restrictions ({states}) — publishing anyway")
            elif cr["result"] == "error":
                print(f"       ⚠ Check error ({states}) — publishing anyway")
            elif cr["result"] == "timeout":
                print(f"       ⚠ {copyright_wait_max}s budget exceeded, latest statuses {states} — publishing")
            else:
                print(f"       - Check block not found in DOM, moving on")
            _dump(page, "after-copyright-check")

            print("       Clicking Post...")
            clicked = click_publish(page, timeout=60)
            if clicked:
                # TikTok may show a "Continue posting?" dialog if the copyright check
                # didn't complete — we have to confirm there as well.
                time.sleep(3)
                if confirm_publish_dialog(page, timeout=15):
                    _dump(page, "after-confirm-dialog")
                print("       Waiting for publish confirmation (up to 600s)...")
                published = wait_publish_confirm(page, timeout=600)
                if published:
                    print("       ✓ TikTok confirmed publication")
                    _dump(page, "published-confirmed")
                else:
                    print("       ! No confirmation within 600s")
                    _dump(page, "published-timeout")
            else:
                _dump(page, "publish-button-not-found")

        print("\n" + "=" * 60)
        if published:
            print("Done. Video published to TikTok.")
        elif publish:
            print("Publish didn't complete. Check dumps in scripts/_tt_debug/")
        else:
            print("File uploaded. Post form is ready — publish in the window or re-run with --publish.")
        print("=" * 60)

        if stay_open and not published:
            try:
                input("\n[Enter to close the browser]: ")
            except KeyboardInterrupt:
                pass
            except EOFError:
                # stdin not readable (script launched in background).
                # Keep the browser open until the process is killed.
                print("\n[stdin closed: keeping browser open, kill the process when done]")
                try:
                    while True:
                        time.sleep(60)
                except (KeyboardInterrupt, SystemExit):
                    pass

        context.close()
        if publish and not published:
            sys.exit(4)


def main():
    parser = argparse.ArgumentParser(
        description="Upload video to TikTok via Playwright + stealth"
    )
    parser.add_argument(
        "video", nargs="?",
        help="Path to video file. If omitted — first .mp4 from "
             "shorts-video/ready-shorts/"
    )
    parser.add_argument(
        "--description", "-d", default=None,
        help="Caption text"
    )
    parser.add_argument(
        "--login", action="store_true",
        help="Login flow only: open the window, wait for sign-in, save the profile"
    )
    parser.add_argument(
        "--check", action="store_true",
        help="Verify the saved login: open TikTok Studio and report ok/not ok"
    )
    parser.add_argument(
        "--headless", action="store_true",
        help="Headless mode (NOT recommended — easy to detect)"
    )
    parser.add_argument(
        "--no-wait", action="store_true",
        help="Close the browser immediately after upload (default: wait for Enter)"
    )
    parser.add_argument(
        "--timeout", type=int, default=600,
        help="Video processing timeout in seconds (default 600)"
    )
    parser.add_argument(
        "--publish", action="store_true",
        help="Auto-click Post/Publish after upload + caption insertion"
    )
    parser.add_argument(
        "--copyright-wait-min", type=int, default=10,
        help="Minimum seconds to give TikTok before checking pre-publish status (default 10)"
    )
    parser.add_argument(
        "--copyright-wait-max", type=int, default=300,
        help="Max seconds to wait for both pre-publish checks to go green (default 300)"
    )
    parser.add_argument(
        "--manual-caption", action="store_true",
        help="Skip auto-filling the caption — just upload and print the caption text for manual paste"
    )
    args = parser.parse_args()

    if args.login:
        with sync_playwright() as p:
            context = launch_browser(p, headless=False)
            do_login_flow(context)
            try:
                input("\n[Enter to close the browser]: ")
            except (EOFError, KeyboardInterrupt):
                pass
            try:
                context.close()
            except Exception:
                pass
        return

    if args.check:
        with sync_playwright() as p:
            context = launch_browser(p, headless=False)
            do_check_flow(context)
            try:
                context.close()
            except Exception:
                pass
        return

    # No path provided — pick the first .mp4 from ready-shorts/
    if not args.video:
        if DEFAULT_SHORTS_DIR.exists():
            videos = sorted(DEFAULT_SHORTS_DIR.glob("*.mp4"))
            if videos:
                args.video = str(videos[0])
                print(f"Picking first video from ready-shorts: {videos[0].name}")
            else:
                print(f"No .mp4 files in {DEFAULT_SHORTS_DIR}")
                sys.exit(1)
        else:
            print("Pass a video path: python scripts/upload_tiktok.py path/to/video.mp4")
            sys.exit(1)

    upload_video(
        video_path=args.video,
        description=args.description,
        headless=args.headless,
        stay_open=not args.no_wait,
        wait_timeout=args.timeout,
        publish=args.publish,
        copyright_wait_min=args.copyright_wait_min,
        copyright_wait_max=args.copyright_wait_max,
        manual_caption=args.manual_caption,
    )


if __name__ == "__main__":
    main()
