# CyberSafe AI - cybersecurity chatbot website

A black-and-green futuristic chatbot site with a **Python NLP backend** (no third-party packages needed).

## Run it

Requires Python 3.9+ (nothing to `pip install`).

```
python server.py --open
```

Then open http://localhost:8000 (the `--open` flag does it for you). Use `--port 9000` to change the port.
Windows: `py server.py --open`. Stop with Ctrl+C.

## What it does

| Requirement | Where |
|---|---|
| NLP chatbot model | `nlp.py` - tokeniser, synonym map, light stemmer, TF-IDF + cosine similarity over `knowledge.json` |
| Collects current cyber news | `news.py` - reads RSS feeds (Hacker News, BleepingComputer, Krebs, Dark Reading, CISA), cached 5 min |
| Simplifies information | `news.py` `simplify()` rewrites jargon; every story gets "In plain words" and "What you can do" |
| Online & device protection tips | 23 topics in `knowledge.json` (passwords, 2FA, phishing, phone, computer, Wi-Fi, backups, scams...) |
| News search | Say "news about ransomware" or "search for phishing attacks" |
| Video strip + description | `static/app.js` (`buildVideoStrip`) - the "What is hacking?" video |
| Frontend | `static/index.html`, `static/style.css`, `static/app.js` |
| History, New chat, speech | Sidebar history (saved in your browser), NEW CHAT, mic input, VOICE on/off and a Listen button |

## Files

```
server.py          web server + API (POST /api/chat, GET /api/news?q=, GET /api/health)
nlp.py             the NLP engine
news.py            news collector / search / simplifier
knowledge.json     the chatbot's topics - add your own here
static/            the website (HTML, CSS, JS)
tests/             unit tests
```

## Add or change what the bot knows

Open `knowledge.json` and add an entry:

```json
{ "id": "usb", "title": "USB safety",
  "examples": "usb flash drive unknown usb found usb autorun",
  "answer": "<h4>USB SAFETY</h4>Never plug in a USB drive you found..." }
```

`examples` are the words the NLP engine matches against; `answer` is HTML shown to the user. Restart the server.

## Tests

```
python -m unittest discover -s tests -v
```

## Notes

- News needs an internet connection on the computer running the server. If the feeds can't be reached, the bot says so.
- Voice input works in Chrome and Edge. Voice output works in most modern browsers.
- The video thumbnail and player load from YouTube, so they also need internet.
- Chat history stays in your own browser (localStorage); the server stores nothing.
- On macOS, if news fails with an SSL certificate error, run "Install Certificates.command" from your Python folder.
