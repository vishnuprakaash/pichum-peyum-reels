"""Is a topic still current? Measured from real news dates (Google News, free, no key), not guessed by the AI."""
import datetime, email.utils, re, time, urllib.parse, xml.etree.ElementTree as ET
import requests

MIN = 5            # below this a topic is old news and is pushed far down
SEARCH = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"

def _date(text):
    try:
        d = email.utils.parsedate_to_datetime(text)
        return d.date()
    except Exception:
        return None

def search(words: str, days: int = 30) -> list:
    """[(date, headline)] about these words in the last `days` days, newest first. Raises if the news feed cannot be read."""
    r = requests.get(SEARCH.format(q=urllib.parse.quote(f"{words} when:{days}d")), timeout=20, headers={"User-Agent": "Mozilla/5.0 (reel-bot)"})
    r.raise_for_status()
    out = [(_date(i.findtext("pubDate") or ""), (i.findtext("title") or "").strip()) for i in ET.fromstring(r.content).iter("item")]
    keys = [w for w in re.findall(r"\w+", words.lower()) if len(w) > 3 and w not in ("kerala", "keralam", "india")]
    # the search is loose: a headline counts only if it has at least half of the topic's own words
    return sorted([x for x in out if x[0] and sum(k in x[1].lower() for k in keys) * 2 >= len(keys)], reverse=True)

def score(found: list, today: datetime.date) -> tuple[int, str]:
    """(1-10, plain reason). 10 = many reports this week, one in the last 2 days; 1 = nothing in a month."""
    ages = [max((today - d).days, 0) for d, _ in found]
    if not ages:
        return 1, "no news reports in the last 30 days"
    week = sum(a <= 7 for a in ages); new = ages[0]
    s = (10 if week >= 4 else 8) if new <= 2 else (8 if week >= 4 else 6) if new <= 7 else 4 if new <= 14 else 2
    return s, f"latest report {'today' if new == 0 else f'{new} day(s) ago'}, {week} in the last 7 days"

def check(words: str, today: str) -> dict:
    """{'recency': 1-10 or None if the news feed is down, 'recency_note': why, 'latest': newest headline}."""
    for k in range(2):
        try:
            found = search(words)
            s, note = score(found, datetime.date.fromisoformat(today))
            return {"recency": s, "recency_note": note, "latest": found[0][1] if found else ""}
        except Exception as e:
            err = e; time.sleep(3)
    print("recency check unavailable:", str(err)[:120])
    return {"recency": None, "recency_note": "news feed unavailable, not checked", "latest": ""}

def factor(recency) -> float:
    """What the viral score is multiplied by. An unchecked topic is not punished."""
    return 1.0 if recency is None or recency >= 7 else 0.9 if recency >= MIN else 0.4
