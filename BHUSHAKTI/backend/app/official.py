"""Official alert and bulletin readers. They consume public feeds; they never create an official warning."""
import asyncio
import hashlib
import html
import re
from collections import Counter
from datetime import timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET
from .providers import SourceError, iso, utcnow

IMD_CAP_URL = "https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml"
NDMA_RSS_BASE = "https://sachet.ndma.gov.in/cap_public_website/rss"
GSI_PORTAL_URL = "https://bhusanket.gsi.gov.in/"
STATE_FEEDS = {
    "Andhra Pradesh": "andhra",
    "Arunachal Pradesh": "arunachal",
    "Assam": "assam",
    "Himachal Pradesh": "himachal",
    "Jammu & Kashmir": "jammu",
    "Karnataka": "karnataka",
    "Kerala": "kerala",
    "Ladakh": "ladakh",
    "Maharashtra": "maharashtra",
    "Manipur": "manipur",
    "Meghalaya": "meghalaya",
    "Mizoram": "mizoram",
    "Nagaland": "nagaland",
    "Sikkim": "sikkim",
    "Tamil Nadu": "tamil",
    "Uttarakhand": "uttarakhand",
    "West Bengal": "west",
}

LANGUAGE_CODES: dict[str, str] = {
    "English": "en",
    "Hindi": "hi",
    "Marathi": "mr",
    "Malayalam": "ml",
    "Tamil": "ta",
    "Telugu": "te",
    "Kannada": "kn",
    "Bengali": "bn",
    "Assamese": "as",
    "Gujarati": "gu",
    "Odia": "or",
    "Punjabi": "pa",
}

_SCRIPT_BUCKETS: list[tuple[str, int, int]] = [
    ("Devanagari", 0x0900, 0x097F),
    ("BengaliAssamese", 0x0980, 0x09FF),
    ("Punjabi", 0x0A00, 0x0A7F),
    ("Gujarati", 0x0A80, 0x0AFF),
    ("Odia", 0x0B00, 0x0B7F),
    ("Tamil", 0x0B80, 0x0BFF),
    ("Telugu", 0x0C00, 0x0C7F),
    ("Kannada", 0x0C80, 0x0CFF),
    ("Malayalam", 0x0D00, 0x0D7F),
]

_MARATHI_MARKERS = (
    "पुढील",
    "तासांत",
    "तासात",
    "जिल्ह्यात",
    "जिल्ह्यां",
    "पावसाच्या",
    "पाऊस",
    "पडण्याची",
    "शक्यता",
    "आणि",
    "आहे",
    "नाही",
    "ठिकाणी",
    "काही",
    "आपल्या",
    "विजांच्या",
    "मेघगर्जना",
    "सरींसह",
)

_HINDI_MARKERS = (
    "अगले",
    "घंटों",
    "घंटो",
    "जनपद",
    "ज़िलों",
    "जिलों",
    "बारिश",
    "कहीं",
    "में",
    "और",
    "है",
    "नहीं",
    "आकाशीय",
    "बिजली",
    "ओलावृष्टि",
)


def detect_language(text: str | None) -> str:
    """Detect Indian alert language from Unicode script blocks and regional lexical markers."""
    if not text or not text.strip():
        return "English"

    counts: Counter[str] = Counter()
    for ch in text:
        code = ord(ch)
        if code in (0x0964, 0x0965):  # Shared danda punctuation
            continue
        for bucket, lo, hi in _SCRIPT_BUCKETS:
            if lo <= code <= hi:
                counts[bucket] += 1
                break

    if not counts:
        return "English"

    dominant_script, _ = counts.most_common(1)[0]
    if dominant_script == "Devanagari":
        marathi_hits = sum(1 for token in _MARATHI_MARKERS if token in text)
        hindi_hits = sum(1 for token in _HINDI_MARKERS if token in text)
        if marathi_hits > 0 and marathi_hits >= hindi_hits:
            return "Marathi"
        if "\u0933" in text and hindi_hits == 0:
            return "Marathi"
        return "Hindi"

    if dominant_script == "BengaliAssamese":
        if "\u09f0" in text or "\u09f1" in text:  # Assamese-specific ৰ / ৱ
            return "Assamese"
        return "Bengali"

    return dominant_script


def tag_item_language(item: dict) -> dict:
    """Attach 'language' and 'language_code' to an official alert item if missing."""
    if item.get("language") and item.get("language_code"):
        return item
    sample = f"{item.get('title') or ''} {item.get('summary') or ''}".strip()
    lang = item.get("language") or detect_language(sample)
    code = item.get("language_code") or LANGUAGE_CODES.get(lang, "en")
    item["language"] = lang
    item["language_code"] = code
    return item


def ensure_official_languages(items: list[dict]) -> list[dict]:
    """Ensure every item in an official alert list carries language metadata."""
    for item in items:
        tag_item_language(item)
    return items


def summarize_languages(items: list[dict]) -> list[dict]:
    """Summarize distinct languages present in tagged official alerts with counts."""
    counts: Counter[tuple[str, str]] = Counter()
    for item in items:
        tag_item_language(item)
        counts[(item["language"], item["language_code"])] += 1
    rows = [
        {"language": lang, "code": code, "count": count}
        for (lang, code), count in counts.items()
    ]
    rows.sort(key=lambda r: (-r["count"], r["language"] != "English", r["language"]))
    return rows


def clean(value):
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def date_value(value):
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).isoformat()
    except Exception:
        return value or None


def parse_rss(xml_text, source, source_url, area=None):
    try:
        root = ET.fromstring(xml_text)
    except Exception as e:
        raise SourceError(f"Malformed {source} RSS/XML: {type(e).__name__}: {e}") from e
    rows = []
    for item in root.findall(".//item"):
        val = lambda tag: clean(item.findtext(tag))
        title = val("title")
        if not title:
            continue
        summary = val("description")
        guid = val("guid") or val("link") or f"{source}:{title}"
        rows.append(tag_item_language({
            "id": guid,
            "source": source,
            "title": title,
            "summary": summary,
            "category": val("category"),
            "published_at": date_value(val("pubDate")),
            "link": val("link") or source_url,
            "area": area,
            "official": True,
        }))
    return rows


async def read_rss(client, url, source, area=None):
    try:
        response = await client.get(url, headers={"Accept": "application/rss+xml, application/xml, text/xml"})
        response.raise_for_status()
        return parse_rss(response.text, source, url, area)
    except SourceError:
        raise
    except Exception as e:
        raise SourceError(f"{type(e).__name__}: {e}") from e


def gsi_status_items(page):
    text = clean(re.sub(r"<[^>]+>", " ", page))
    matches = re.findall(
        r".{0,140}(?:Daily Landslide Forecast Bulletin|Landslide Forecast Bulletin|landslide forecast).{0,360}",
        text,
        re.I,
    )
    if not matches:
        return []
    stable_id = hashlib.sha256(matches[0].encode("utf-8")).hexdigest()[:24]
    return [tag_item_language({
        "id": "gsi-portal-status:" + stable_id,
        "source": "GSI public portal",
        "title": "GSI landslide forecast bulletin status",
        "summary": matches[0],
        "category": "Landslide",
        "published_at": None,
        "link": GSI_PORTAL_URL,
        "area": "India",
        "official": True,
    })]


async def gsi_bulletins(client):
    try:
        response = await client.get(GSI_PORTAL_URL, headers={"Accept": "text/html"})
        response.raise_for_status()
        return gsi_status_items(response.text)
    except Exception as e:
        raise SourceError(f"{type(e).__name__}: {e}") from e


async def fetch_official(client, states):
    requests = [("IMD CAP", IMD_CAP_URL, "India"), ("NDMA Sachet CAP", f"{NDMA_RSS_BASE}/rss_india.xml", "India")]
    for state in sorted(set(states)):
        slug = STATE_FEEDS.get(state)
        if slug:
            requests.append(("NDMA/SDMA Sachet CAP", f"{NDMA_RSS_BASE}/rss_{slug}.xml", state))
    tasks = [read_rss(client, url, name, area) for name, url, area in requests]
    tasks.append(gsi_bulletins(client))
    output = await asyncio.gather(*tasks, return_exceptions=True)
    items = []
    errors = []
    for request, result in zip(requests + [("GSI public portal", GSI_PORTAL_URL, "India")], output):
        if isinstance(result, Exception):
            errors.append({"source": request[0], "error": str(result)})
        else:
            items.extend(result)
    dedup = {}
    for item in items:
        dedup[(item["source"], item["id"])] = tag_item_language(item)
    ordered = sorted(dedup.values(), key=lambda x: x.get("published_at") or "", reverse=True)[:300]
    return {
        "updated_at": iso(utcnow()),
        "items": ordered,
        "errors": errors,
        "sources": [{"name": n, "url": u, "area": a} for n, u, a in requests]
        + [{"name": "GSI public portal", "url": GSI_PORTAL_URL, "area": "India"}],
    }
