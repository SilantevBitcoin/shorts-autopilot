"""
Instagram Reels uploader powered by Playwright + stealth.

Same approach as upload_tiktok.py. Why web automation rather than the
Graph API: Meta repeatedly blocked the IG↔Page connection during
attempts to set up the official path (Business Portfolio gates,
unexplained "for your safety" lockouts). Web upload via patchright
remains the reliable path.

patchright hides navigator.webdriver and CDP markers; the persistent
profile lives in scripts/.instagram_profile/; cookies are imported
from scripts/instagram_cookies.json (export from your normal Chrome
via the Cookie-Editor extension).

FIRST RUN:
    1. pip install -r requirements.txt
    2. python -m patchright install chromium
    3. In your normal Chrome, open https://www.instagram.com and log in.
    4. Open the Cookie-Editor extension → Export → Export as JSON.
    5. Paste the result into scripts/instagram_cookies.json.
    6. python scripts/upload_instagram.py --check
       → expected: "✓ Logged into this profile."

UPLOAD:
    python scripts/upload_instagram.py
    python scripts/upload_instagram.py path/to/video.mp4
    python scripts/upload_instagram.py path/to/video.mp4 --publish

Without --publish the script stops on the post form so you can review
caption/cover before sharing manually.

IMPORTANT:
- Close your instagram.com tabs in your normal Chrome before launching
  this script — overlapping sessions can cause IG to log one of them out.
- IG is stricter about automation than TikTok. If you see a captcha or
  "Unusual activity" warning — STOP. Refresh cookies or wait. Forcing it
  triggers temporary account locks.

Env (.env at project root):
    BROWSER_TIMEZONE  IANA timezone string (default UTC)
    BROWSER_LOCALE    BCP-47 locale tag    (default en-US)
"""

import argparse
import io
import json
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Windows cp1251 console can't render emoji and other unicode — force utf-8
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

try:
    from patchright.sync_api import sync_playwright
    from patchright._impl._errors import TargetClosedError, Error as PWError
except ImportError:
    print("Error: patchright is not installed.")
    print("Install: pip install -r requirements.txt && python -m patchright install chromium")
    sys.exit(1)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

PROFILE_DIR = Path(__file__).resolve().parent / ".instagram_profile"
COOKIES_FILE = Path(__file__).resolve().parent / "instagram_cookies.json"
DEFAULT_SHORTS_DIR = PROJECT_ROOT / "shorts-video" / "ready-shorts"
DEBUG_DIR = Path(__file__).resolve().parent / "_ig_debug"

# Per-run debug folder (set lazily)
_RUN_ID = None

TEXTS_DIR = PROJECT_ROOT / "shorts-video" / "text"

# Browser fingerprint (.env)
BROWSER_TIMEZONE = os.getenv("BROWSER_TIMEZONE", "UTC")
BROWSER_LOCALE = os.getenv("BROWSER_LOCALE", "en-US")

HOME_URL = "https://www.instagram.com/"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def load_description_for(video_path):
    """
    Given a video filename (001.mp4 or 001-s.mp4), look up
    shorts-video/text/001.md and pull the section
    "## Instagram Reels → ### Description".
    Returns None if the file or section is missing.

    The "-s" suffix marks the burned-subtitle final version produced by
    burn_short.py; the matching text file is still NNN.md, so we strip
    "-s" if present.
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
        return None

    content = md_path.read_text(encoding="utf-8")
    import re
    # Match "## Instagram Reels" or "## Instagram"
    m = re.search(
        r'##\s+Instagram[^\n]*\n(.*?)(?=\n##\s|\Z)',
        content, re.DOTALL
    )
    if not m:
        return None

    section = m.group(1)
    # Look for the "### Description" sub-section (English or Russian)
    m2 = re.search(
        r'###\s+(?:Description|Описание)\s*\n(.*?)(?=\n###\s|\Z)',
        section, re.DOTALL
    )
    if m2:
        return m2.group(1).strip()

    # No "Description" sub-section — fall back to the full section
    return section.strip()


def human_pause(min_s=0.6, max_s=1.8):
    time.sleep(random.uniform(min_s, max_s))


def _run_dir():
    """Per-run debug folder. Created lazily."""
    global _RUN_ID
    if _RUN_ID is None:
        _RUN_ID = datetime.now().strftime("%Y%m%d-%H%M%S")
    d = DEBUG_DIR / _RUN_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


def snapshot(page, tag, also_html=True):
    """
    Save screenshot (and HTML if also_html=True) into the run folder as
    NN-<tag>.png / NN-<tag>.html, where NN is a step counter.
    Prints paths so you can immediately inspect failures.
    """
    try:
        d = _run_dir()
        existing = [p for p in d.iterdir() if p.suffix == ".png"]
        n = f"{len(existing):02d}"
        png = d / f"{n}-{tag}.png"
        page.screenshot(path=str(png), full_page=False)
        print(f"         📸 {png.relative_to(PROJECT_ROOT)}")
        if also_html:
            html = d / f"{n}-{tag}.html"
            try:
                html.write_text(page.content(), encoding="utf-8")
                print(f"         📄 {html.relative_to(PROJECT_ROOT)}")
            except Exception as e:
                print(f"         (html dump failed: {e})")
    except Exception as e:
        print(f"         (snapshot failed: {e})")


def human_mouse_wobble(page):
    for _ in range(random.randint(2, 4)):
        x = random.randint(200, 1200)
        y = random.randint(200, 600)
        page.mouse.move(x, y, steps=random.randint(10, 25))
        time.sleep(random.uniform(0.15, 0.45))


def launch_browser(playwright, headless=False):
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    launch_kwargs = dict(
        user_data_dir=str(PROFILE_DIR),
        headless=headless,
        user_agent=UA,
        viewport=None,
        locale=BROWSER_LOCALE,
        timezone_id=BROWSER_TIMEZONE,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--start-maximized",
            "--window-size=1920,1080",
        ],
        ignore_default_args=["--enable-automation"],
    )

    # NOTE: We intentionally do NOT pass channel="chrome". Recent Chrome
    # builds (147+) crash patchright on Meta sites with TargetClosedError
    # on mouse.move. The bundled Chromium that patchright installs is
    # rock-stable, IG accepts the same cookies.
    return playwright.chromium.launch_persistent_context(**launch_kwargs)


def _normalize_same_site(value):
    if not value:
        return "Lax"
    v = str(value).lower()
    if v in ("no_restriction", "none", "unspecified"):
        return "None"
    if v == "strict":
        return "Strict"
    return "Lax"


def load_cookies_json(path):
    """Cookie-Editor / EditThisCookie format → Playwright context.add_cookies."""
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        return []

    out = []
    for c in raw:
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

        exp = c.get("expirationDate") or c.get("expires")
        if exp and not c.get("session"):
            try:
                cookie["expires"] = int(float(exp))
            except (TypeError, ValueError):
                pass

        out.append(cookie)
    return out


def inject_cookies_if_present(context):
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
    """URL check. IG redirects logged-out users to /accounts/login/."""
    try:
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass

        url = page.url.lower()
        if "/accounts/login" in url or "/accounts/signup" in url or "/login" in url:
            return False
        if "instagram.com" not in url:
            return False
        return True
    except Exception:
        return False


def dismiss_common_popups(page):
    """
    Close typical IG popups:
    - "Save your login info?" — Not now
    - "Turn on notifications?" — Not now
    - "Allow cookies" — Decline optional / Allow essential
    """
    selectors = [
        # "Not now" in various locales
        'button:has-text("Not now")',
        'button:has-text("Not Now")',
        'button:has-text("Позже")',
        'button:has-text("Не сейчас")',
        'div[role="button"]:has-text("Not now")',
        'div[role="button"]:has-text("Не сейчас")',
        # Cookies
        'button:has-text("Decline optional cookies")',
        'button:has-text("Отклонить дополнительные файлы cookie")',
    ]
    for sel in selectors:
        try:
            el = page.locator(sel).first
            if el.count() > 0 and el.is_visible():
                el.click()
                human_pause(0.5, 1.0)
        except Exception:
            pass


def find_file_input(page, timeout=10000):
    """Locate input[type=file] — may be hidden or inside the create modal.
    For IG Reels it often doesn't exist until the user clicks "Select" —
    in that case returns (None, None) and the caller falls back to
    file chooser handling."""
    deadline = time.time() + timeout / 1000

    while time.time() < deadline:
        inp = page.locator('input[type="file"]').first
        if inp.count() > 0:
            return inp, page

        for frame in page.frames:
            inp = frame.locator('input[type="file"]').first
            if inp.count() > 0:
                return inp, frame

        time.sleep(0.5)

    return None, None


def find_select_from_computer_button(page, timeout=10000):
    """
    Locate the "Select from computer" button in the create-post modal.
    Returns the locator or None.
    """
    deadline = time.time() + timeout / 1000
    selectors = [
        'button:has-text("Select from computer")',
        'button:has-text("Select From Computer")',
        'button:has-text("Выбрать с компьютера")',
        'button:has-text("Выбрать на компьютере")',
        'button:has-text("Выбрать из компьютера")',
        'div[role="button"]:has-text("Select from computer")',
        'div[role="button"]:has-text("Выбрать с компьютера")',
    ]
    while time.time() < deadline:
        for sel in selectors:
            try:
                el = page.locator(sel).first
                if el.count() > 0 and el.is_visible():
                    return el
            except Exception:
                continue
        time.sleep(0.5)
    return None


def open_create_dialog(page):
    """
    Open the "Create" menu in the IG sidebar.

    Heuristic:
      - The actual aria-label on the plus icon is "New post" (English)
        or "Новая публикация" (Russian) — NOT "Create". The word "Create"
        only appears as a text header inside the popover after it opens.
      - In a collapsed sidebar the popover may open on hover, while a
        click on the icon may go straight into the post flow. So we
        hover first, let the popover render, then click.
    """
    candidates = [
        ("link", "New post"),
        ("button", "New post"),
        ("link", "Новая публикация"),
        ("button", "Новая публикация"),
        # Fallback if Meta updates the UI heavily
        ("link", "Create"),
        ("button", "Create"),
        ("link", "Создать"),
        ("button", "Создать"),
    ]
    for role, name in candidates:
        try:
            el = page.get_by_role(role, name=name).first
            el.wait_for(state="visible", timeout=5000)
            el.hover()
            human_pause(0.6, 1.2)
            el.click()
            return True
        except Exception:
            continue
    return False


def _upload_modal_opened(page, timeout=4000):
    """
    Verify the upload modal (Create new post) actually opened after the
    "Post" click. Indicators: input[type=file], or "Select from computer"
    button, or a role=dialog with "Create" text.
    """
    deadline = time.time() + timeout / 1000
    while time.time() < deadline:
        try:
            if page.locator('input[type="file"]').count() > 0:
                return True
        except Exception:
            pass
        for txt in ("Select from computer", "Выбрать с компьютера",
                    "Выбрать на компьютере"):
            try:
                btn = page.locator(f'button:has-text("{txt}")').first
                if btn.count() > 0 and btn.is_visible():
                    return True
            except Exception:
                pass
        # Modal title — h1/h2/div with "Create"/"Создать" inside role=dialog
        try:
            for txt in ("Create", "Создать"):
                dlg = page.locator(f'div[role="dialog"]:has-text("{txt}")').first
                if dlg.count() > 0 and dlg.is_visible():
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def choose_post_in_create_menu(page):
    """
    After clicking "Create", a popover opens with menu items: Post, Live,
    Story, etc. IG attaches the React click handler to an inner SVG/div,
    not to the <a role=link> itself, so a naïve get_by_role().click()
    sometimes closes the popover instead of opening the modal.

    We try several strategies in order of "most natural" to "most forceful"
    and stop as soon as the upload modal actually opens.
    """
    strategies = []

    # 1. Realistic mouse flow — move with steps → down → up.
    #    IG often checks isTrusted and the presence of mouseenter/mousemove
    #    before click to filter out bots. This usually defeats it.
    def strat_realistic_mouse():
        el = page.get_by_role("link", name="Post").first
        try:
            el.wait_for(state="visible", timeout=5000)
        except Exception:
            el = page.get_by_role("link", name="Публикация").first
            el.wait_for(state="visible", timeout=5000)
        box = el.bounding_box()
        if not box:
            raise RuntimeError("no bounding_box")
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        page.mouse.move(cx - 120, cy - 40, steps=20)
        time.sleep(0.12)
        page.mouse.move(cx, cy, steps=18)
        time.sleep(0.15)
        page.mouse.down()
        time.sleep(0.08)
        page.mouse.up()
    strategies.append(("realistic mouse flow", strat_realistic_mouse))

    # 2. focus + Enter (works on real anchors)
    def strat_keyboard():
        el = page.get_by_role("link", name="Post").first
        try:
            el.wait_for(state="visible", timeout=3000)
        except Exception:
            el = page.get_by_role("link", name="Публикация").first
            el.wait_for(state="visible", timeout=3000)
        el.focus()
        time.sleep(0.3)
        page.keyboard.press("Enter")
    strategies.append(("focus + Enter", strat_keyboard))

    # 3. dispatch pointerdown / pointerup / click via DOM API
    def strat_pointer_events():
        el = page.get_by_role("link", name="Post").first
        try:
            el.wait_for(state="visible", timeout=3000)
        except Exception:
            el = page.get_by_role("link", name="Публикация").first
            el.wait_for(state="visible", timeout=3000)
        el.dispatch_event("pointerdown")
        time.sleep(0.05)
        el.dispatch_event("pointerup")
        time.sleep(0.05)
        el.dispatch_event("click")
    strategies.append(("dispatch pointer events", strat_pointer_events))

    # 4. Standard get_by_role + .click()
    def strat_role():
        el = page.get_by_role("link", name="Post").first
        try:
            el.wait_for(state="visible", timeout=5000)
        except Exception:
            el = page.get_by_role("link", name="Публикация").first
            el.wait_for(state="visible", timeout=5000)
        el.click()
    strategies.append(("role=link name=Post", strat_role))

    # 5. SVG with aria-label
    def strat_svg():
        for lbl in ("Post", "Публикация"):
            try:
                svg = page.locator(f'svg[aria-label="{lbl}"]').first
                svg.wait_for(state="visible", timeout=3000)
                svg.click()
                return
            except Exception:
                continue
        raise RuntimeError("no svg[aria-label]")
    strategies.append(("svg[aria-label]", strat_svg))

    # 6. By text
    def strat_text():
        for txt in ("Post", "Публикация"):
            try:
                el = page.get_by_text(txt, exact=True).first
                el.wait_for(state="visible", timeout=3000)
                el.click()
                return
            except Exception:
                continue
        raise RuntimeError("no text match")
    strategies.append(("text=Post/Публикация", strat_text))

    # 7. page.mouse.click on bounding-box center
    def strat_coords():
        el = page.get_by_role("link", name="Post").first
        try:
            el.wait_for(state="visible", timeout=3000)
        except Exception:
            el = page.get_by_role("link", name="Публикация").first
            el.wait_for(state="visible", timeout=3000)
        box = el.bounding_box()
        if box:
            page.mouse.click(box["x"] + box["width"] / 2,
                             box["y"] + box["height"] / 2)
    strategies.append(("mouse.click on bbox", strat_coords))

    for label, action in strategies:
        try:
            action()
            human_pause(0.8, 1.5)
            if _upload_modal_opened(page, timeout=4000):
                print(f"      (click worked via: {label})")
                return True
            else:
                print(f"      (strategy '{label}' didn't open the modal, trying next)")
        except Exception as e:
            print(f"      (strategy '{label}' failed: {type(e).__name__})")
            continue
    return False


def _wait_for_video_processing(page, timeout=600):
    """
    After file upload IG shows a spinner/progress bar while it processes.
    We wait for the "Next" button to appear — that's the signal that
    processing is done and we can move forward.
    Timeout is in seconds (default 10 min for long-ish videos).
    """
    deadline = time.time() + timeout
    next_names = ("Next", "Далее", "Вперёд", "Вперед")
    check_interval = 2

    while time.time() < deadline:
        for name in next_names:
            try:
                btn = page.get_by_role("button", name=name).first
                if btn.is_visible(timeout=500):
                    print("       ✓ Video processed, Next button available")
                    return True
            except Exception:
                continue
        # Also check for Share/Publish — IG sometimes skips Next steps
        for name in ("Share", "Publish", "Поделиться", "Опубликовать"):
            try:
                btn = page.get_by_role("button", name=name).first
                if btn.is_visible(timeout=500):
                    print("       ✓ Video processed (IG jumped straight to Share button)")
                    return True
            except Exception:
                continue
        time.sleep(check_interval)

    print(f"       ! Timeout {timeout}s — Next button never appeared")
    return False


def _select_reel_aspect_ratio(page):
    """
    On the Crop step, click the "Select crop" icon, then pick 9:16.
    IG defaults to a square crop — Reels need vertical.
    """
    crop_btn_clicked = False
    for label in ("Select crop", "Crop", "Выбрать размер и обрезать"):
        try:
            btn = page.locator(f'svg[aria-label="{label}"]').first
            if btn.is_visible(timeout=3000):
                btn.click()
                human_pause(0.5, 1.0)
                crop_btn_clicked = True
                break
        except Exception:
            continue

    if not crop_btn_clicked:
        # Fallback — click the button containing the SVG
        for label in ("Select crop", "Выбрать размер и обрезать"):
            try:
                btn = page.locator(f'button:has(svg[aria-label="{label}"])').first
                if btn.is_visible(timeout=2000):
                    btn.click()
                    human_pause(0.5, 1.0)
                    crop_btn_clicked = True
                    break
            except Exception:
                continue

    if not crop_btn_clicked:
        print("       ! Crop icon not found")
        return False

    # Pick 9:16 from the popup
    ratio_selected = False
    for ratio_text in ("9:16", "9 : 16"):
        try:
            ratio_btn = page.locator(f'text="{ratio_text}"').first
            if ratio_btn.is_visible(timeout=3000):
                ratio_btn.click()
                human_pause(0.5, 1.0)
                ratio_selected = True
                print("       ✓ 9:16 selected")
                break
        except Exception:
            continue

    if not ratio_selected:
        # Fallback: SVG/button with aria-label containing 9:16 or portrait
        for label in ("9:16", "Portrait", "Портрет"):
            try:
                el = page.locator(f'[aria-label*="{label}"]').first
                if el.is_visible(timeout=2000):
                    el.click()
                    human_pause(0.5, 1.0)
                    ratio_selected = True
                    print(f"       ✓ Aspect selected via aria-label '{label}'")
                    break
            except Exception:
                continue

    if not ratio_selected:
        print("       ! 9:16 not found — IG may have kept vertical by default")

    return ratio_selected


def _insert_caption(page, text):
    """
    Type the caption into the IG post-form caption field.
    IG uses a contenteditable div, not a textarea.
    Returns True on success.
    """
    selectors = [
        'div[role="textbox"][contenteditable="true"]',
        'div[aria-label="Write a caption..."][contenteditable="true"]',
        'div[aria-label="Напишите подпись..."][contenteditable="true"]',
        'div[data-lexical-editor="true"]',
        'textarea[aria-label="Write a caption..."]',
        'textarea[aria-label="Напишите подпись..."]',
    ]
    for sel in selectors:
        try:
            el = page.locator(sel).first
            el.wait_for(state="visible", timeout=5000)
            el.click()
            human_pause(0.3, 0.6)
            lines = text.split("\n")
            for i, line in enumerate(lines):
                if i > 0:
                    page.keyboard.press("Enter")
                    human_pause(0.05, 0.15)
                if line:
                    page.keyboard.type(line, delay=random.randint(15, 50))
                    human_pause(0.1, 0.3)
            return True
        except Exception:
            continue

    # Strategy 2: paragraph inside contenteditable
    try:
        el = page.locator('[contenteditable="true"] p').first
        el.wait_for(state="visible", timeout=3000)
        el.click()
        human_pause(0.3, 0.6)
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if i > 0:
                page.keyboard.press("Enter")
                human_pause(0.05, 0.15)
            if line:
                page.keyboard.type(line, delay=random.randint(15, 50))
                human_pause(0.1, 0.3)
        return True
    except Exception:
        pass

    return False


def do_check_flow(context):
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
        print("✓ Logged into this profile. Ready to upload Reels.")
    else:
        print("✗ Not logged in. Export fresh cookies via Cookie-Editor")
        print(f"  and put them in {COOKIES_FILE}")


def do_login_flow(context):
    n = inject_cookies_if_present(context)
    if n:
        print(f"Imported {n} cookies from {COOKIES_FILE.name} — login may already be valid.")
    page = context.pages[0] if context.pages else context.new_page()
    try:
        page.goto("https://www.instagram.com/accounts/login/",
                  wait_until="domcontentloaded")
    except (TargetClosedError, PWError) as e:
        print(f"Could not open the login page: {e}")
        return
    print("\n" + "=" * 60)
    print("LOGIN MODE")
    print("=" * 60)
    print("Sign into Instagram in the open Chromium window as you normally would.")
    print("Press Enter here when done.")
    print("=" * 60)
    input("\n[Enter after logging in]: ")

    try:
        page.goto(HOME_URL, wait_until="domcontentloaded")
        time.sleep(3)
        logged = is_logged_in(page)
    except (TargetClosedError, PWError):
        print("Window was closed — cookies may not have been saved.")
        return

    if logged:
        print("OK, you're logged in. Profile saved at", PROFILE_DIR)
    else:
        print("Doesn't look logged in. Re-run --login.")


def upload_video(video_path, description=None, headless=False, stay_open=True,
                 wait_timeout=600, publish=False):
    video_path = Path(video_path).resolve()
    if not video_path.exists():
        print(f"Error: file not found: {video_path}")
        sys.exit(1)

    # Auto-load description from text/NNN.md if not passed in
    if description is None:
        auto_desc = load_description_for(video_path)
        if auto_desc:
            description = auto_desc
            print(f"Description loaded from text/{Path(video_path).stem}.md (Instagram Reels section)")

    size_mb = video_path.stat().st_size / (1024 * 1024)
    print("=" * 60)
    print("Instagram Reels Uploader (Playwright + stealth)")
    print("=" * 60)
    print(f"File:     {video_path.name}")
    print(f"Size:     {size_mb:.1f} MB")
    print(f"Profile:  {PROFILE_DIR}")
    print(f"Locale:   {BROWSER_LOCALE}")
    print(f"Timezone: {BROWSER_TIMEZONE}")
    if description:
        preview = description[:80] + ("..." if len(description) > 80 else "")
        print(f"Caption:  {preview}")
    print("=" * 60)

    with sync_playwright() as p:
        print("\n[1/5] Launching Chromium with persistent profile...")
        context = launch_browser(p, headless=headless)
        n = inject_cookies_if_present(context)
        if n:
            print(f"       Loaded {n} cookies from {COOKIES_FILE.name}")
        page = context.pages[0] if context.pages else context.new_page()

        print("[2/5] Opening instagram.com...")
        page.goto(HOME_URL, wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        human_pause(2, 4)
        human_mouse_wobble(page)

        current_url = page.url
        print(f"      Current URL: {current_url}")
        snapshot(page, "02-home-loaded")

        if not is_logged_in(page):
            print("\n[!] Not logged in. Refresh cookies via Cookie-Editor:")
            print(f"    1) In your normal Chrome on instagram.com → Cookie-Editor → Export as JSON")
            print(f"    2) Replace the contents of {COOKIES_FILE}")
            print(f"    3) python scripts/upload_instagram.py --check")
            snapshot(page, "02-not-logged-in")
            context.close()
            sys.exit(2)

        print("[3/5] Dismissing common popups (Save login / Notifications)...")
        dismiss_common_popups(page)
        human_pause(0.5, 1.5)
        dismiss_common_popups(page)  # second pass — popups sometimes chain
        snapshot(page, "03-after-popups")

        print("[4/5] Opening create dialog (plus → New post)...")
        if not open_create_dialog(page):
            print("      ! Could not find the plus / Create button in the sidebar.")
            print("        IG may have updated the UI. Open Create manually in the window.")
            snapshot(page, "04-create-not-found")
        else:
            snapshot(page, "04-after-create-click")
            # Pick "Post" in the popover (the Reel format will be set later inside upload).
            if choose_post_in_create_menu(page):
                print("      ✓ Picked Post")
                snapshot(page, "04-after-publication-click")
            else:
                print("      — 'Post' menu item not found; IG may have opened upload directly")
                snapshot(page, "04-publication-not-found")
            human_pause(1.0, 2.0)

        print("[5/5] Looking for the file input...")
        file_input, _ = find_file_input(page, timeout=10000)

        if file_input is not None:
            human_pause(1, 2)
            print(f"       Found input[type=file], sending file...")
            file_input.set_input_files(str(video_path))
        else:
            # No input[type=file] — IG creates it on demand when you click
            # "Select from computer". Intercept the chooser via expect_file_chooser.
            print("       Input not found. Looking for 'Select from computer' button...")
            snapshot(page, "05-no-input-searching-button")
            btn = find_select_from_computer_button(page, timeout=20000)
            if btn is None:
                print("       ! Found neither input nor file-select button.")
                snapshot(page, "05-no-button-either")
                print("         Leaving the window open — IG may have changed the UI.")
                print(f"         File for manual upload: {video_path}")
                if stay_open:
                    try:
                        input("\n[Enter to close the browser]: ")
                    except (EOFError, KeyboardInterrupt):
                        pass
                try:
                    context.close()
                except Exception:
                    pass
                return

            human_pause(0.8, 1.5)
            print("       Clicking the button with file_chooser interception...")
            with page.expect_file_chooser() as fc_info:
                btn.click()
            file_chooser = fc_info.value
            file_chooser.set_files(str(video_path))

        print("       ✓ File accepted by Instagram, processing")
        human_pause(2, 4)
        snapshot(page, "05-file-accepted")

        human_mouse_wobble(page)

        # --- Post-upload steps ---

        # 0. Dismiss the "Video posts can be shared as Reels" info popup
        print("\n[6/10] Dismissing the Reels-info popup (if shown)...")
        try:
            for ok_text in ("OK", "Ok", "ОК", "Ок"):
                try:
                    ok_btn = page.get_by_role("button", name=ok_text).first
                    ok_btn.wait_for(state="visible", timeout=5000)
                    ok_btn.click()
                    print("       ✓ Popup dismissed")
                    human_pause(1, 2)
                    snapshot(page, "06-closed-reels-popup")
                    break
                except Exception:
                    continue
            else:
                print("       — Popup did not appear (it's one-time)")
                snapshot(page, "06-no-reels-popup")
        except Exception:
            pass

        # 1. Wait for IG to process the video (progress bar / spinner)
        print("[7/10] Waiting for Instagram to process the video...")
        _wait_for_video_processing(page, timeout=wait_timeout)
        snapshot(page, "07-video-processed")

        # 2. On the Crop step, pick 9:16 (IG defaults to square)
        print("[8/10] Selecting 9:16 (vertical Reel)...")
        _select_reel_aspect_ratio(page)
        snapshot(page, "07b-aspect-ratio-selected")

        # 3. Walk the Next steps: Crop → Filter/Edit → Caption form
        print("[9/10] Walking through Next steps (Crop → Edit)...")
        next_names_en = ("Next",)
        next_names_ru = ("Далее", "Вперёд", "Вперед")
        all_next = next_names_en + next_names_ru

        steps_done = 0
        max_next_steps = 3
        for step_i in range(max_next_steps):
            found_next = False
            for btn_name in all_next:
                try:
                    next_btn = page.get_by_role("button", name=btn_name).first
                    next_btn.wait_for(state="visible", timeout=8000)
                    next_btn.click()
                    found_next = True
                    steps_done += 1
                    print(f"       ✓ Clicked '{btn_name}' (step {steps_done})")
                    human_pause(1.5, 3.0)
                    snapshot(page, f"08-after-next-{step_i + 1}")
                    break
                except Exception:
                    continue

            if not found_next:
                # Try div[role="button"] — IG sometimes renders buttons that way
                for btn_name in all_next:
                    try:
                        div_btn = page.locator(f'div[role="button"]:has-text("{btn_name}")').first
                        if div_btn.count() > 0 and div_btn.is_visible():
                            div_btn.click()
                            found_next = True
                            steps_done += 1
                            print(f"       ✓ Clicked '{btn_name}' via div (step {steps_done})")
                            human_pause(1.5, 3.0)
                            snapshot(page, f"08-after-next-{step_i + 1}")
                            break
                    except Exception:
                        continue

            if not found_next:
                print(f"       — Next button not found at step {step_i + 1}, probably already on caption form")
                snapshot(page, f"08-no-next-step-{step_i + 1}")
                break

        # 4. Insert caption
        print("[10/10] Inserting caption...")
        if description:
            caption_inserted = _insert_caption(page, description)
            if caption_inserted:
                print("       ✓ Caption inserted")
                snapshot(page, "09-caption-done")
            else:
                print("       ! Could not insert caption automatically")
                snapshot(page, "09-caption-failed")
                print(f"         Insert manually. Text:\n{description[:200]}...")
        else:
            print("       — No caption provided, skipping")
            snapshot(page, "09-no-caption")

        # Publish or stop short
        if publish:
            print("[Publish] Clicking Share...")
            shared = False
            for share_name in ("Share", "Publish", "Поделиться", "Опубликовать"):
                try:
                    btn = page.get_by_role("button", name=share_name).first
                    if btn.is_visible(timeout=3000):
                        btn.click()
                        human_pause(2, 4)
                        shared = True
                        print(f"       ✓ Clicked '{share_name}'")
                        break
                except Exception:
                    continue
            if not shared:
                # Fallback — div[role=button] with text
                for share_name in ("Share", "Publish", "Поделиться"):
                    try:
                        btn = page.locator(f'div[role="button"]:has-text("{share_name}")').first
                        if btn.is_visible(timeout=2000):
                            btn.click()
                            human_pause(2, 4)
                            shared = True
                            print(f"       ✓ Clicked '{share_name}' (div fallback)")
                            break
                    except Exception:
                        continue
            if shared:
                # Wait for IG to actually finish publishing (spinner gone,
                # modal closed, or success message shown)
                publish_timeout = max(wait_timeout, 300)
                print(f"       Waiting for publish to complete (up to {publish_timeout}s)...")
                deadline = time.time() + publish_timeout
                confirmed = False
                while time.time() < deadline:
                    # Is the "Sharing" modal still open?
                    modal_open = False
                    for hdr in ("Sharing", "Публикация"):
                        try:
                            header = page.locator(f'text="{hdr}"').first
                            if header.is_visible(timeout=500):
                                modal_open = True
                                break
                        except Exception:
                            pass
                    if not modal_open:
                        confirmed = True
                        break
                    # Check for success message
                    for success_text in (
                        "Your reel has been shared",
                        "Reel shared",
                        "Ваша публикация опубликована",
                        "Публикация опубликована",
                    ):
                        try:
                            if page.locator(f'text="{success_text}"').first.is_visible(timeout=300):
                                confirmed = True
                                break
                        except Exception:
                            continue
                    if confirmed:
                        break
                    time.sleep(3)

                snapshot(page, "10-published")
                if confirmed:
                    print("\n" + "=" * 60)
                    print("✓ Reel published.")
                    print("=" * 60)
                else:
                    print("\n" + "=" * 60)
                    print("? Wait timeout. Reel is most likely publishing — verify in IG.")
                    print("=" * 60)
            else:
                snapshot(page, "10-share-not-found")
                print("\n" + "=" * 60)
                print("! Share button not found. Click it manually.")
                print("=" * 60)
        else:
            print("\n" + "=" * 60)
            print("Done! Post is prepared, just click Share.")
            if not description:
                print(" • Insert caption manually")
            print(" • Verify everything and click Share")
            print("=" * 60)

        # With --publish we don't wait for Enter — close automatically
        if stay_open and not publish:
            try:
                input("\n[Enter to close the browser]: ")
            except KeyboardInterrupt:
                pass
            except EOFError:
                print("\n[stdin closed: keeping browser open, kill the process when done]")
                try:
                    while True:
                        time.sleep(60)
                except (KeyboardInterrupt, SystemExit):
                    pass

        try:
            context.close()
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(
        description="Upload video to Instagram Reels via Playwright + stealth"
    )
    parser.add_argument(
        "video", nargs="?",
        help="Path to video file. If omitted — first .mp4 from shorts-video/ready-shorts/"
    )
    parser.add_argument(
        "--description", "-d", default=None,
        help="Caption text"
    )
    parser.add_argument(
        "--login", action="store_true",
        help="Login flow only"
    )
    parser.add_argument(
        "--check", action="store_true",
        help="Verify the saved login"
    )
    parser.add_argument(
        "--headless", action="store_true",
        help="Headless mode (NOT recommended — easy to detect)"
    )
    parser.add_argument(
        "--publish", action="store_true",
        help="Auto-click Share (default: stop on the form so you can review)"
    )
    parser.add_argument(
        "--no-wait", action="store_true",
        help="Close the browser immediately after upload"
    )
    parser.add_argument(
        "--timeout", type=int, default=600,
        help="Video processing timeout in seconds (default 600)"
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
            print("Pass a path: python scripts/upload_instagram.py path/to/video.mp4")
            sys.exit(1)

    upload_video(
        video_path=args.video,
        description=args.description,
        headless=args.headless,
        stay_open=not args.no_wait,
        wait_timeout=args.timeout,
        publish=args.publish,
    )


if __name__ == "__main__":
    main()
