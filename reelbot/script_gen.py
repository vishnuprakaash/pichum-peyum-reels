"""Pick today's live issue and write Unni's script in the channel bible's voice."""
import json, datetime
from typing import List, Literal
from pydantic import BaseModel, Field
from google.genai import types
from .config import TEXT_MODEL, PROMPTS, DATA, SIGN_OFF_ML, SIGN_OFF_EN
from .gemini import client, retry

Speaker = Literal["Unni", "Ammamma", "Achan", "Amma", "Appu", "Sasi", "Reshma"]
Motion = Literal["push_in", "pull_out", "pan_left", "pan_right", "still"]
Location = Literal["verandah", "kitchen", "tea_shop", "road", "living_room", "phone_chat", "video_call", "wedding_hall"]
Expression = Literal["neutral", "deadpan", "smile", "shocked", "annoyed", "sad", "excited"]

class OnScreen(BaseModel):
    name: Speaker
    expression: Expression

class Scene(BaseModel):
    speaker: Speaker = Field(description="Who speaks this line. Mostly Unni; cast only for short quoted one-liners.")
    line_ml: str = Field(description="The spoken line in everyday Malayalam script, natural English words allowed. May contain <short pause> before a punchline. No stage directions.")
    line_en: str = Field(description="Plain English meaning of the line.")
    location: Location = Field(description="Where the shot happens. phone_chat = a family WhatsApp-style chat on a phone (use for forwards, scam messages); video_call = a call with someone abroad.")
    characters: List[OnScreen] = Field(description="0 to 3 cast members visible in the shot, each with an expression. Unni is usually deadpan. Use 0 for phone_chat.")
    on_screen_text: str = Field(description="Optional big sticker text for a price, number or short absurd phrase (max 4 words, Malayalam or English, e.g. '₹350'). Empty string if none.")
    motion: Motion = Field(description="Camera move: push_in for punchlines and the turn, pan for reveals, pull_out for absurd wide reveals.")

class Reel(BaseModel):
    topic: str
    pillar: Literal["Roads and commute", "Kitchen economy", "Phone and scams", "Leaving Kerala", "Status and show", "Other live issue"]
    why_today: str = Field(description="One sentence on the news hook and why it is live today.")
    factual_claims: List[str] = Field(description="Every factual claim the script relies on, each with the source it came from.")
    risk_notes: str = Field(description="Anything a human reviewer should double-check (named public figures, court cases, sensitive groups). Write 'none' if nothing.")
    scenes: List[Scene] = Field(description="6 to 10 scenes that, read in order, form ONE continuous spoken story. Do NOT include the sign-off; it is added automatically.")
    caption_ml: str = Field(description="One-line Malayalam hook for the Instagram caption.")
    caption_en: str = Field(description="English gloss of the hook.")
    hashtags: List[str] = Field(description="3 to 5 hashtags without spaces.")

def _history():
    p = DATA / "history.json"
    return json.loads(p.read_text()) if p.exists() else []

FEEDS = [
    "https://news.google.com/rss/search?q=Kerala+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=Kochi+OR+Thiruvananthapuram+OR+Kozhikode+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=India+(price+OR+scam+OR+fraud+OR+traffic+OR+jobs+OR+visa)+when:2d&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=%E0%B4%95%E0%B5%87%E0%B4%B0%E0%B4%B3%E0%B4%82+when:2d&hl=ml&gl=IN&ceid=IN:ml",
]

def research(today: str) -> tuple[str, list]:
    """Free: headlines from Google News RSS (no key, no cost)."""
    import requests, xml.etree.ElementTree as ET
    items, seen = [], set()
    for url in FEEDS:
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (reel-bot)"})
            for it in ET.fromstring(r.content).iter("item"):
                title = (it.findtext("title") or "").strip()
                if not title or title in seen:
                    continue
                seen.add(title)
                src = it.find("source")
                items.append({"title": title, "url": it.findtext("link") or "",
                              "source": src.text if src is not None else "", "date": it.findtext("pubDate") or ""})
        except Exception as e:
            print("feed failed:", url[:60], e)
    items = items[:80]
    notes = "\n".join(f"- {i['title']} ({i['source']}, {i['date'][:16]})" for i in items)
    if not notes:
        notes = "(No headlines could be fetched today. Write an evergreen reel from one of the pillars, with no claims about specific recent events.)"
    return notes, [{"title": i["title"], "url": i["url"]} for i in items]

def write_script(today: str, research_notes: str) -> Reel:
    bible = (PROMPTS / "channel_bible.md").read_text(encoding="utf-8")
    recent = [f"{h['date']}: {h['topic']} ({h['pillar']})" for h in _history()[-21:]]
    prompt = f"""{bible}

---
TODAY: {today}

TODAY'S HEADLINES (from Google News; headlines only, so do not invent details beyond them):
{research_notes}

RECENT REELS (do not repeat a topic; avoid the same pillar two days running; keep political balance over the month):
{chr(10).join(recent) or 'none yet'}

TASK: Pick the ONE issue from the headlines that gives the sharpest, safest reel for today and write it.
HOW TO WRITE IT (most important): first write the whole thing in your head as ONE continuous story that Unni tells a friend,
with a clear flow of meaning from start to end: hook, what happened, how it got more absurd, then the quiet harsh turn.
Every sentence must follow from the one before it, using natural spoken connectors (പിന്നെ, അപ്പൊ, അതിന്റെ ഇടയ്ക്ക്, എന്നിട്ടോ, ഏതായാലും...).
No standalone one-liners, no jumping between unrelated jokes, no list of observations stitched together.
Then cut that story into scenes at natural pauses. Consecutive Unni lines are recorded as ONE continuous take, so together they must read as
one flowing paragraph. Cast members speak only when Unni has just set them up (for example "അപ്പൊ അച്ഛൻ പറയുവാ..." followed by Achan's line),
and Unni's next line picks up right after their quote. Keep cast lines to one short sentence, and use at most two cast members.
Total spoken length 45 to 65 seconds (about 90 to 140 Malayalam words), before the sign-off.
Write the way people in Kerala actually talk, not newspaper Malayalam.
Before answering, read all the lines in order as one piece; if any line does not follow from the previous one, rewrite it.
Only use facts stated in the headlines; keep claims general where details are unknown. In factual_claims, name the headline each claim comes from. Follow every guardrail. The sign-off ("{SIGN_OFF_ML}") is added automatically after your scenes."""
    r = retry(lambda: client().models.generate_content(
        model=TEXT_MODEL, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Reel, temperature=0.9)),
        what="script")
    reel = r.parsed if isinstance(r.parsed, Reel) else Reel.model_validate_json(r.text)
    return reel

def make_script(today: str) -> dict:
    notes, _ = research(today)
    reel = write_script(today, notes).model_dump()
    reel["scenes"].append({
        "speaker": "Unni", "line_ml": SIGN_OFF_ML, "line_en": SIGN_OFF_EN,
        "location": "verandah", "characters": [{"name": "Unni", "expression": "smile"}],
        "on_screen_text": "", "motion": "push_in"})
    reel["research_notes"] = notes
    reel["date"] = today
    return reel
