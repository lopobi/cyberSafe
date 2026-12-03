"""CyberSafe AI - cybersecurity news collector, searcher and plain-language simplifier.

Fetches public RSS/Atom feeds (stdlib only), caches them for a few minutes, searches by topic
and rewrites each summary in simpler words with a short "what you can do" tip.
"""
from __future__ import annotations

import html
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from nlp import stem

FEEDS = [
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),
    ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
    ("Dark Reading", "https://www.darkreading.com/rss.xml"),
    ("CISA Alerts", "https://www.cisa.gov/cybersecurity-advisories/all.xml"),
]

CACHE_SECONDS = 300
TIMEOUT = 8
UA = "Mozilla/5.0 (compatible; CyberSafeAI/1.0)"

_cache: dict = {"time": 0.0, "items": []}
_lock = threading.Lock()

JARGON = [
    (r"\bzero-?day\b", "a brand-new security hole that nobody has fixed yet"),
    (r"\bransomware\b", "ransomware (software that locks files until money is paid)"),
    (r"\bphishing\b", "phishing (fake messages that trick you)"),
    (r"\bRCE\b|\bremote code execution\b", "a flaw that lets attackers run their own commands"),
    (r"\bCVE-\d{4}-\d{4,7}\b", "a tracked security flaw"),
    (r"\bvulnerabilit(y|ies)\b", r"security weakness\1"),
    (r"\bexploit(ed|s|ing)?\b", r"abuse\1"),
    (r"\bthreat actors?\b", "hackers"),
    (r"\bAPT\b", "a state-backed hacking group"),
    (r"\bbotnet\b", "a network of hijacked devices"),
    (r"\bDDoS\b", "a flood of traffic meant to knock a site offline"),
    (r"\bmalware\b", "malicious software"),
    (r"\bexfiltrat(e|ed|ion)\b", "steal"),
    (r"\bcredentials?\b", "login details"),
    (r"\bpatch(ed|es)?\b", r"fix\1"),
    (r"\bbackdoor\b", "a hidden way in"),
    (r"\binfostealer\b", "password-stealing software"),
]


# ---------- text helpers ----------
def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def first_sentences(text: str, n: int = 2, limit: int = 260) -> str:
    parts = re.findall(r"[^.!?]+[.!?]+", text) or [text]
    out = " ".join(parts[:n]).strip()
    if len(out) > limit:
        out = re.sub(r"\s+\S*$", "", out[:limit]) + "..."
    return out


def simplify(text: str) -> str:
    out = first_sentences(strip_html(text))
    for pattern, replacement in JARGON:
        out = re.sub(pattern, replacement, out, flags=re.I)
    return out


def advice(text: str) -> str:
    t = text.lower()
    if re.search(r"ransom", t):
        return "Keep offline backups and don't open unexpected attachments."
    if re.search(r"phish|scam|fraud", t):
        return "Don't click unexpected links; open the official app or site yourself."
    if re.search(r"zero-?day|vulnerab|patch|flaw|cve|rce", t):
        return "Install the latest updates on affected software as soon as they appear."
    if re.search(r"breach|leak|stolen|exposed", t):
        return "Change your password, turn on 2FA and watch for suspicious messages."
    if re.search(r"android|ios|iphone|\bapp\b", t):
        return "Update your phone and only install apps from official stores."
    if re.search(r"malware|trojan|spyware|botnet|stealer", t):
        return "Keep your system updated and avoid cracked software or unknown downloads."
    return "Keep devices updated, use unique passwords and turn on 2FA."


# ---------- feed parsing ----------
def _parse_date(value: str) -> datetime:
    if value:
        value = value.strip()
        try:
            dt = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            try:
                dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                dt = None
        if dt is not None:
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return datetime.fromtimestamp(0, tz=timezone.utc)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_feed(xml_bytes: bytes, source: str) -> list[dict]:
    """Parse RSS 2.0 or Atom into a list of article dicts."""
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    items = []
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        data = {"title": "", "link": "", "summary": "", "date": ""}
        for child in node:
            name = _local(child.tag)
            if name == "title":
                data["title"] = strip_html(child.text or "")
            elif name == "link":
                data["link"] = (child.text or "").strip() or child.attrib.get("href", "")
            elif name in ("description", "summary") and not data["summary"]:
                data["summary"] = strip_html(child.text or "")
            elif name == "encoded" and not data["summary"]:
                data["summary"] = strip_html(child.text or "")
            elif name in ("pubDate", "published", "updated", "date") and not data["date"]:
                data["date"] = child.text or ""
        if data["title"] and data["link"].startswith(("http://", "https://")):
            items.append({"source": source, "title": data["title"], "link": data["link"],
                          "summary": data["summary"], "date": _parse_date(data["date"])})
    return items


def _fetch(feed: tuple[str, str]) -> list[dict]:
    name, url = feed
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return parse_feed(resp.read(2_000_000), name)
    except Exception:
        return []


def _all_items() -> list[dict]:
    with _lock:
        if time.time() - _cache["time"] < CACHE_SECONDS and _cache["items"]:
            return _cache["items"]
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        lists = list(pool.map(_fetch, FEEDS))
    items = [i for sub in lists for i in sub]
    if items:
        with _lock:
            _cache["time"], _cache["items"] = time.time(), items
    return items


# ---------- public API ----------
def rank_articles(items: list[dict], topic: str, limit: int = 5) -> list[dict]:
    """Filter by topic words (stemmed), newest/best-matching first, de-duplicated."""
    if topic:
        words = [stem(w) for w in topic.split() if len(w) > 2]
        scored = []
        for it in items:
            hay = f'{it["title"]} {it["summary"]}'.lower()
            hits = sum(1 for w in words if w in hay)
            if hits:
                scored.append((hits, it))
        scored.sort(key=lambda x: (x[0], x[1]["date"]), reverse=True)
        ordered = [it for _, it in scored]
    else:
        ordered = sorted(items, key=lambda i: i["date"], reverse=True)

    seen, out = set(), []
    for it in ordered:
        key = it["title"].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
        if len(out) == limit:
            break
    return out


def search_news(topic: str = "", limit: int = 5, items: list[dict] | None = None) -> dict:
    items = _all_items() if items is None else items
    picked = rank_articles(items, topic, limit)
    result = []
    for it in picked:
        year = it["date"].year
        result.append({
            "title": it["title"],
            "link": it["link"],
            "source": it["source"],
            "date": it["date"].strftime("%d %b %Y") if year > 1970 else "",
            "plain": simplify(it["summary"] or it["title"]),
            "tip": advice(f'{it["title"]} {it["summary"]}'),
        })
    return {"topic": topic, "total": len(items), "items": result}
