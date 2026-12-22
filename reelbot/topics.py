"""The used-topics log: data/history.json is the record, TOPICS.md is the readable copy."""
import json, re
from .config import DATA, ROOT

HIST = DATA / "history.json"

def load():
    return json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []

def save(hist):
    HIST.write_text(json.dumps(hist, ensure_ascii=False, indent=1), encoding="utf-8")
    write_md(hist)

def write_md(hist):
    rows = []
    for e in sorted(hist, key=lambda e: e["date"], reverse=True):
        posted = f"[yes]({e['instagram']})" if e.get("posted") and e.get("instagram") else ("yes" if e.get("posted") else "no")
        score = "" if e.get("viral_score") is None else e["viral_score"]
        rows.append(f"| {e['date']} | {e['topic'].replace('|', '/')} | {e.get('pillar','')} | {score} | {posted} | {e.get('note','')} |")
    (ROOT / "TOPICS.md").write_text(
        "# Used topics\n\nEvery reel the pipeline has made, newest first. Updated automatically by each run. "
        "New topics are compared against this list so nothing repeats (see RULES.md).\n\n"
        "| Date | Topic | Pillar | Viral score | Posted | Note |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n",
        encoding="utf-8")

def _words(t):
    return {w for w in re.findall(r"[a-z0-9ഀ-ൿ]+", t.lower()) if len(w) > 3}

def similarity(a, b):
    wa, wb = _words(a), _words(b)
    return len(wa & wb) / max(1, min(len(wa), len(wb)))

def closest_past(topic, hist):
    best = max(((similarity(topic, e["topic"]), e) for e in hist), default=(0, None), key=lambda x: x[0])
    return best

def mark_posted(date, link):
    hist = load()
    for e in hist:
        if e["date"] == date and not e.get("posted"):   # a replacement reel never overwrites the earlier posted one
            e["posted"] = True; e["instagram"] = link; e.pop("note", None)
    save(hist)
