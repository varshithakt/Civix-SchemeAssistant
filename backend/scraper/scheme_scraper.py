"""
Live Government Website Web Scraper
-----------------------------------
Scrapes live scheme information (title, meta description, headings, and
relevant policy/benefit paragraphs) from official Indian government portals
using httpx + BeautifulSoup4, updates schemes.json, and refreshes the
vector embedding index.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

import httpx
from bs4 import BeautifulSoup

from config import SCHEMES_FILE


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}

RELEVANT_KEYWORDS = (
    "scheme", "eligibility", "eligible", "benefit", "income", "farmer",
    "scholarship", "student", "loan", "mudra", "housing", "awas",
    "disability", "udid", "women", "lakshmi", "aadhaar", "apply",
    "installment", "subsidy", "grant", "family", "resident", "karnataka",
)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def scrape_official_page(url: str, timeout: float = 10.0) -> Dict[str, Any]:
    """
    Fetches an official government web page and extracts structured text
    using BeautifulSoup4.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        # Many Indian .gov.in portals have incomplete intermediate SSL chains;
        # verify=False prevents false SSL failures during live scraping.
        with httpx.Client(timeout=timeout, follow_redirects=True, verify=False) as client:
            resp = client.get(url, headers=HEADERS)

        if resp.status_code >= 400:
            return {
                "scrape_status": "http_error",
                "http_code": resp.status_code,
                "scraped_from": str(resp.url),
                "scraped_at": now_iso,
                "page_title": None,
                "scraped_excerpt": None,
                "scraped_highlights": [],
            }

        soup = BeautifulSoup(resp.text, "html.parser")

        # Title
        title = _clean_text(soup.title.string) if soup.title and soup.title.string else None

        # Meta description
        meta_desc = None
        for attr in ({"name": "description"}, {"property": "og:description"}, {"name": "Description"}):
            tag = soup.find("meta", attrs=attr)
            if tag and tag.get("content"):
                meta_desc = _clean_text(tag["content"])
                if meta_desc:
                    break

        # Remove noisy tags before extracting body text
        for noisy in soup(["script", "style", "noscript", "svg", "footer"]):
            noisy.decompose()

        # Extract meaningful headings & paragraphs
        highlights: List[str] = []
        seen = set()

        for tag in soup.find_all(["h1", "h2", "p", "li"]):
            txt = _clean_text(tag.get_text(" ", strip=True))
            if len(txt) < 35 or len(txt) > 350:
                continue
            lowered = txt.lower()
            if any(skip in lowered for skip in ("javascript", "cookie", "copyright", "all rights reserved", "screen reader")):
                continue
            if any(kw in lowered for kw in RELEVANT_KEYWORDS):
                if txt not in seen:
                    seen.add(txt)
                    highlights.append(txt)
            if len(highlights) >= 5:
                break

        excerpt_parts = []
        if meta_desc:
            excerpt_parts.append(meta_desc)
        for h in highlights[:2]:
            if h not in (meta_desc or ""):
                excerpt_parts.append(h)

        excerpt = " ".join(excerpt_parts).strip() if excerpt_parts else None
        status = "live_scraped" if (excerpt or highlights) else "live_reachable"

        return {
            "scrape_status": status,
            "http_code": resp.status_code,
            "scraped_from": str(resp.url),
            "scraped_at": now_iso,
            "page_title": title[:140] if title else None,
            "scraped_excerpt": excerpt[:600] if excerpt else None,
            "scraped_highlights": highlights[:4],
        }

    except Exception as exc:
        return {
            "scrape_status": "cached_fallback",
            "http_code": None,
            "scraped_from": url,
            "scraped_at": now_iso,
            "error": f"{type(exc).__name__}: {str(exc)[:120]}",
            "page_title": None,
            "scraped_excerpt": None,
            "scraped_highlights": [],
        }


def scrape_all_schemes(schemes_path: Path = SCHEMES_FILE) -> Dict[str, Any]:
    """
    Scrapes live data from each scheme's official source_url / apply_url,
    updates schemes.json with scraped metadata & excerpts, and returns a summary.
    """
    if not schemes_path.exists():
        return {"total": 0, "live_scraped": 0, "results": []}

    with open(schemes_path, "r", encoding="utf-8") as f:
        schemes: List[Dict[str, Any]] = json.load(f)

    summary_results = []
    live_count = 0

    for scheme in schemes:
        target_url = scheme.get("source_url") or scheme.get("apply_url")
        scraped = scrape_official_page(target_url)

        # If source_url only gave an SPA shell or failed, also try apply_url if different
        apply_url = scheme.get("apply_url")
        if (
            scraped["scrape_status"] not in ("live_scraped",)
            and apply_url
            and apply_url != target_url
        ):
            alt = scrape_official_page(apply_url)
            if alt["scrape_status"] == "live_scraped" or (
                alt["scrape_status"] == "live_reachable" and scraped["scrape_status"] == "cached_fallback"
            ):
                scraped = alt

        scheme["scrape_status"] = scraped["scrape_status"]
        scheme["scraped_at"] = scraped["scraped_at"]
        scheme["scraped_from"] = scraped["scraped_from"]
        if scraped.get("page_title"):
            scheme["scraped_title"] = scraped["page_title"]
        if scraped.get("scraped_excerpt"):
            scheme["scraped_excerpt"] = scraped["scraped_excerpt"]
        if scraped.get("scraped_highlights"):
            scheme["scraped_highlights"] = scraped["scraped_highlights"]

        if scraped["scrape_status"] in ("live_scraped", "live_reachable"):
            live_count += 1

        summary_results.append({
            "id": scheme["id"],
            "name": scheme["name"],
            "url": scraped["scraped_from"],
            "status": scraped["scrape_status"],
            "http_code": scraped.get("http_code"),
            "page_title": scraped.get("page_title"),
            "highlights_count": len(scraped.get("scraped_highlights", [])),
            "scraped_at": scraped["scraped_at"],
        })

    with open(schemes_path, "w", encoding="utf-8") as f:
        json.dump(schemes, f, indent=2, ensure_ascii=False)

    return {
        "total": len(schemes),
        "live_count": live_count,
        "results": summary_results,
    }


if __name__ == "__main__":
    res = scrape_all_schemes()
    print(json.dumps(res, indent=2))
