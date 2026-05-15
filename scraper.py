import json
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

from playwright.sync_api import sync_playwright
import requests

BASE_URL = "https://ekantipur.com"
ENTERTAINMENT_URL = f"{BASE_URL}/entertainment"
CARTOON_URL = f"{BASE_URL}/cartoon"


# Get image from article page using requests (faster)
def _get_article_image(permalink):
    """Fetch article page and extract featured image using og:image meta tag"""
    try:
        response = requests.get(permalink, timeout=5)
        response.encoding = "utf-8"
        if 'property="og:image"' in response.text:
            start = response.text.find('property="og:image"')
            if start > -1:
                start = response.text.find('content="', start)
                if start > -1:
                    start += 9
                    end = response.text.find('"', start)
                    if end > -1:
                        return response.text[start:end]
        # Also try og:og:image (sometimes double-prefixed)
        if 'property="og:og:image"' in response.text:
            start = response.text.find('property="og:og:image"')
            if start > -1:
                start = response.text.find('content="', start)
                if start > -1:
                    start += 9
                    end = response.text.find('"', start)
                    if end > -1:
                        return response.text[start:end]
    except Exception:
        pass
    return None


# Get image using Playwright (as fallback)
def _get_article_image_playwright(page, permalink):
    """Navigate to article and extract featured image"""
    try:
        page.goto(permalink, wait_until="domcontentloaded", timeout=10000)
        # Look for featured image in common selectors
        img_selectors = [
            "img.featured-image",
            "img.article-image",
            ".featured-image img",
            ".article-image img",
            ".article-content img:first-of-type",
            "img[src*='uploads']",
        ]
        for selector in img_selectors:
            try:
                img = page.locator(selector).first
                src = img.get_attribute("src", timeout=1000)
                if src:
                    return src
            except Exception:
                continue
    except Exception:
        pass
    return None


# -----------------------------
# HELPERS
# -----------------------------
def _scroll_until_stable(page, item_selector, max_scrolls=50):
    previous_count = -1
    stable_rounds = 0

    for scroll_num in range(max_scrolls):
        current_count = page.locator(item_selector).count()
        if current_count == previous_count:
            stable_rounds += 1
        else:
            stable_rounds = 0
            previous_count = current_count

        if stable_rounds >= 3:  # Need 3 consecutive stable rounds
            break

        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)


def _normalize_url(url):
    if not url:
        return None
    if url.startswith("//"):
        return f"https:{url}"
    if url.startswith("/"):
        return f"{BASE_URL}{url}"
    return url


def _first_nonempty(values):
    for value in values:
        if value:
            text = value.strip()
            if text:
                return text
    return None


# -----------------------------
# ENTERTAINMENT SCRAPER
# -----------------------------
def extract_entertainment(page):
    """Fetch entertainment news directly from the entertainment page."""
    results = []

    page.goto(ENTERTAINMENT_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1000)
    # Scroll more aggressively to load more items
    _scroll_until_stable(page, 'a[href*="/entertainment/"]', max_scrolls=20)

    seen = set()
    links = page.locator('a[href*="/entertainment/"]')
    count = links.count()
    
    for index in range(count):
        link = links.nth(index)
        permalink = link.get_attribute("href")
        if not permalink or permalink in seen:
            continue
        seen.add(permalink)

        text_lines = [line.strip() for line in link.inner_text().splitlines() if line.strip()]
        title = _first_nonempty(text_lines) or ""
        summary = ""
        for line in text_lines[1:]:
            if line != title and not line.lower().endswith("read") and not line.startswith(("वैशाख", "चैत्र", "कार्तिक", "माघ", "फागुन", "असार", "श्रावण", "भदौ", "आश्विन", "मंसिर", "पुष")):
                summary = line
                break

        # Extract image from article page (using requests for speed)
        image_url = _get_article_image(permalink)
        
        results.append(
            {
                "title": title,
                "image_url": _normalize_url(image_url),
                "category": "मनोरञ्जन",
                "author": None,
                "summary": summary,
                "permalink": _normalize_url(permalink),
            }
        )

    return results


# -----------------------------
# CARTOON SCRAPER
# -----------------------------
def extract_cartoons(page):
    """Fetch all cartoon images directly from the cartoon page."""
    results = []

    page.goto(CARTOON_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1000)
    _scroll_until_stable(page, 'a[href*="thumb.php?src="]')

    seen = set()
    links = page.locator('a[href*="thumb.php?src="]')
    for index in range(links.count()):
        link = links.nth(index)
        permalink = link.get_attribute("href")
        if not permalink or permalink in seen:
            continue
        seen.add(permalink)

        text_lines = [line.strip() for line in link.inner_text().splitlines() if line.strip()]
        title = _first_nonempty(text_lines) or "Cartoon"
        summary = _first_nonempty(text_lines[1:])

        image_url = permalink
        if image_url and image_url.startswith("https://assets-cdn-api.ekantipur.com/thumb.php?src="):
            parsed = urlparse(image_url)
            src = parse_qs(parsed.query).get("src", [None])[0]
            image_url = unquote(src) if src else image_url

        results.append(
            {
                "title": title,
                "image_url": _normalize_url(image_url),
                "category": "कार्टुन",
                "author": None,
                "summary": summary,
                "permalink": permalink,
            }
        )

    return results


# -----------------------------
# MAIN
# -----------------------------
def main():
    print("🚀 Starting Ekantipur Scraper (page-based)...\n")

    with sync_playwright() as playwright:
        recordings_dir = Path("recordings")
        recordings_dir.mkdir(parents=True, exist_ok=True)

        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 2200},
            record_video_dir=str(recordings_dir),
            record_video_size={"width": 1440, "height": 2200},
        )
        
        page = context.new_page()

        print("Scraping entertainment news...")
        entertainment = extract_entertainment(page)

        print("Scraping all cartoons...")
        cartoons = extract_cartoons(page)

        page.close()
        context.close()
        browser.close()

    video_path = None
    if page.video:
        try:
            video_path = page.video.path()
        except Exception:
            video_path = None

    output = {
        "entertainment_news": entertainment,
        "cartoons": cartoons,
    }

    with open("output.json", "w", encoding="utf-8") as file_handle:
        json.dump(output, file_handle, ensure_ascii=False, indent=2)

    print(f"\n✅ DONE → output.json created")
    print(f"   - Entertainment news: {len(entertainment)} items")
    print(f"   - Entertainment image URLs: {sum(1 for item in entertainment if item.get('image_url'))}")
    print(f"   - Cartoons: {len(cartoons)} items")
    print(f"   - Cartoon image URLs: {sum(1 for item in cartoons if item.get('image_url'))}")
    if video_path:
        print(f"   - Recording saved: {video_path}")


if __name__ == "__main__":
    main()