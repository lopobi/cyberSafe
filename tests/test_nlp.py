"""Unit tests for the CyberSafe NLP engine and news helpers.  Run:  python -m unittest -v"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import news  # noqa: E402
from nlp import NLPEngine  # noqa: E402

engine = NLPEngine(Path(__file__).resolve().parent.parent / "knowledge.json")


class IntentTests(unittest.TestCase):
    CASES = {
        "hello": "greeting",
        "what is hacking": "hacking",
        "how do I make a strong password": "password",
        "protect my phone": "phone",
        "protect my laptop": "computer",
        "how do I spot phishing": "phishing",
        "what is ransomware": "ransomware",
        "tips to protect my information online": "tips",
        "simple ways to protect my device": "devices",
        "is public wifi safe": "wifi",
        "do I need a vpn": "vpn",
        "I think I was hacked": "breach",
        "what is 2fa": "mfa",
        "what is a virus": "malware",
        "thanks": "thanks",
        "what can you do": "help",
    }

    def test_intents(self):
        for text, expected in self.CASES.items():
            with self.subTest(text=text):
                self.assertEqual(engine.respond(text)["intent"], expected)

    def test_fallback(self):
        self.assertEqual(engine.respond("pizza recipe")["intent"], "fallback")

    def test_empty(self):
        self.assertEqual(engine.respond("   ")["intent"], "empty")


class NewsIntentTests(unittest.TestCase):
    def test_latest_news(self):
        self.assertEqual(engine.respond("latest cybersecurity news"), {"type": "news", "topic": ""})

    def test_topic_news(self):
        self.assertEqual(engine.respond("news about ransomware")["topic"], "ransomware")

    def test_search(self):
        r = engine.respond("search for phishing attacks")
        self.assertEqual(r["type"], "news")
        self.assertIn("phishing", r["topic"])


SAMPLE_RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>New ransomware hits hospitals</title><link>https://example.com/a</link>
<description>&lt;p&gt;Threat actors used a zero-day to deploy ransomware. Patches are out.&lt;/p&gt;</description>
<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Phishing kit targets banks</title><link>https://example.com/b</link>
<description>A phishing campaign steals credentials.</description>
<pubDate>Mon, 30 Nov 2026 08:00:00 GMT</pubDate></item>
<item><title>Bad link item</title><link>javascript:alert(1)</link><description>x</description></item>
</channel></rss>"""

SAMPLE_ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom story on botnet</title>
<link href="https://example.com/c"/><summary>A botnet was taken down.</summary>
<updated>2026-11-29T12:00:00Z</updated></entry></feed>"""


class NewsTests(unittest.TestCase):
    def test_parse_rss_and_drops_unsafe_links(self):
        items = news.parse_feed(SAMPLE_RSS, "Test")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["date"], datetime(2026, 12, 1, 10, tzinfo=timezone.utc))

    def test_parse_atom(self):
        items = news.parse_feed(SAMPLE_ATOM, "Atom")
        self.assertEqual(items[0]["link"], "https://example.com/c")

    def test_bad_xml(self):
        self.assertEqual(news.parse_feed(b"not xml", "x"), [])

    def test_search_and_simplify(self):
        items = news.parse_feed(SAMPLE_RSS, "Test") + news.parse_feed(SAMPLE_ATOM, "Atom")
        res = news.search_news("ransomware", items=items)
        self.assertEqual(len(res["items"]), 1)
        item = res["items"][0]
        self.assertIn("brand-new security hole", item["plain"])
        self.assertIn("backups", item["tip"])

    def test_latest_sorted_newest_first(self):
        items = news.parse_feed(SAMPLE_RSS, "Test") + news.parse_feed(SAMPLE_ATOM, "Atom")
        res = news.search_news("", items=items)
        self.assertEqual(res["items"][0]["title"], "New ransomware hits hospitals")


if __name__ == "__main__":
    unittest.main()
