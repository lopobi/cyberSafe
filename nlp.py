"""CyberSafe AI - NLP engine (pure Python, no third-party packages).

Pipeline:  text -> normalise -> tokenise -> synonym map -> light stem -> unigrams + bigrams
           -> TF-IDF vector -> cosine similarity against every knowledge-base intent.

Public API:
    engine = NLPEngine("knowledge.json")
    engine.respond("how do I make a strong password")  -> dict
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

STOP_WORDS = set(
    "a an the is are was were be been am do does did to of in on at for from with and or but if so "
    "i me my mine we you your it its this that these those can could should would will just please "
    "tell about some any get got how what when where why which who whom there here then than also "
    "very really".split()
)

SYNONYMS = {
    "pwd": "password", "pass": "password", "passcode": "password", "pin": "password",
    "hackers": "hack", "hacked": "hack", "hacking": "hack", "hacker": "hack",
    "mobile": "phone", "smartphone": "phone", "android": "phone", "iphone": "phone",
    "ios": "phone", "cell": "phone",
    "laptop": "computer", "pc": "computer", "desktop": "computer", "mac": "computer",
    "windows": "computer",
    "wi-fi": "wifi", "wlan": "wifi", "wireless": "wifi",
    "scammer": "scam", "scams": "scam", "fraud": "scam", "fraudster": "scam", "swindle": "scam",
    "safe": "secure", "safety": "secure", "protect": "secure", "protection": "secure",
    "defend": "secure", "security": "secure",
    "2fa": "mfa", "otp": "mfa", "authenticator": "mfa", "two-factor": "mfa", "multi-factor": "mfa",
    "virus": "malware", "trojan": "malware", "spyware": "malware", "worm": "malware",
    "adware": "malware",
    "leak": "breach", "leaked": "breach", "breached": "breach", "compromised": "breach",
}

NEWS_RE = re.compile(
    r"\b(news|latest|recent|today|current|headlines?|breaking|update on|happening|trending|"
    r"new (attack|threat|vulnerabilit))",
    re.I,
)
SEARCH_RE = re.compile(r"\b(search|find|look up|lookup|google)\b", re.I)
SEARCH_TOPIC_RE = re.compile(r"\b(news|article|story|stories|attack|breach|vulnerabilit|hack|threat|cyber)", re.I)
HELP_RE = re.compile(r"\b(what can you do|who are you|help|commands|features)\b", re.I)
NEWS_FILLER_RE = re.compile(
    r"\b(please|can you|could you|show me|give me|tell me|what('| i)?s|what is|are the|the|latest|"
    r"recent|current|breaking|today|new|news|headlines?|search( for| the web for)?|find|look up|"
    r"lookup|about|on|for|in|cyber ?security|cyber|stories|story|articles?|updates?|happening|"
    r"trending)\b"
)

CONFIDENT = 0.20   # answer directly
UNSURE = 0.10      # ask "did you mean ...?"


def stem(word: str) -> str:
    """Very small suffix stripper - good enough for matching, not linguistics."""
    if len(word) <= 3:
        return word
    word = re.sub(r"(ing|ed|ly)$", "", word)
    word = re.sub(r"ies$", "y", word)
    word = re.sub(r"(es|s)$", "", word)
    word = re.sub(r"(.)\1$", r"\1", word)
    return word


def tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^a-z0-9\-\s']", " ", text.lower())
    tokens = []
    for w in cleaned.split():
        if w in STOP_WORDS:
            continue
        tokens.append(stem(SYNONYMS.get(w, w)))
    return tokens


def features(text: str) -> list[str]:
    tokens = tokenize(text)
    bigrams = [f"{a}_{b}" for a, b in zip(tokens, tokens[1:])]
    return tokens + bigrams


class NLPEngine:
    def __init__(self, knowledge_path: str | Path):
        with open(knowledge_path, encoding="utf-8") as fh:
            self.intents: list[dict] = json.load(fh)
        self.by_id = {i["id"]: i for i in self.intents}

        docs = [features(f'{i["id"]} {i["title"]} {i["examples"]}') for i in self.intents]
        n = len(docs)
        df: Counter = Counter()
        for d in docs:
            df.update(set(d))
        self._idf = {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}
        self._default_idf = math.log(n + 1) + 1
        self._vectors = [self._vectorise(d) for d in docs]

    # ----- TF-IDF -----
    def _vectorise(self, tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        vec = {t: (1 + math.log(c)) * self._idf.get(t, self._default_idf) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    def rank(self, text: str) -> list[tuple[dict, float]]:
        q = self._vectorise(features(text))
        scored = []
        for intent, vec in zip(self.intents, self._vectors):
            score = sum(w * vec[t] for t, w in q.items() if t in vec)
            scored.append((intent, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    # ----- news intent -----
    @staticmethod
    def detect_news(text: str) -> tuple[bool, str]:
        """Return (is_news_request, topic). Topic is '' for 'latest news'."""
        if NEWS_RE.search(text) or (SEARCH_RE.search(text) and SEARCH_TOPIC_RE.search(text)):
            topic = NEWS_FILLER_RE.sub(" ", text.lower())
            topic = re.sub(r"[^a-z0-9\s\-]", " ", topic)
            return True, re.sub(r"\s+", " ", topic).strip()
        return False, ""

    # ----- main entry -----
    def respond(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return {"type": "answer", "intent": "empty", "confidence": 0.0,
                    "html": "Type a question about staying safe online and I'll help."}

        is_news, topic = self.detect_news(text)
        if is_news:
            return {"type": "news", "topic": topic}

        ranked = self.rank(text)
        intent, score = ranked[0]
        if HELP_RE.search(text):
            intent, score = self.by_id["help"], 1.0

        if score >= CONFIDENT:
            return {"type": "answer", "intent": intent["id"], "confidence": round(score, 3),
                    "html": intent["answer"]}

        if score >= UNSURE:
            options = [i["title"] for i, s in ranked[:3] if s > 0.08]
            items = "".join(f"<li><strong>{t}</strong></li>" for t in options)
            return {"type": "answer", "intent": "unsure", "confidence": round(score, 3),
                    "html": "I'm not 100% sure what you mean. Did you want help with:"
                            f"<ul>{items}</ul>Try rephrasing, or tap one of the quick topics below."}

        return {"type": "answer", "intent": "fallback", "confidence": round(score, 3),
                "html": "I focus on cybersecurity, so I didn't catch that one. You can ask me things like:"
                        "<ul><li>\"What is phishing?\"</li><li>\"How do I protect my phone?\"</li>"
                        "<li>\"Latest cybersecurity news\"</li></ul>"}
