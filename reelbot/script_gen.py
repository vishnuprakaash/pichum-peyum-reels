"""Pick today's live issue and write Unni's script in the channel bible's voice."""
import time
import json, datetime
from typing import List, Literal
from pydantic import BaseModel, Field
from google.genai import types
from .config import PROMPTS, DATA, SIGN_OFF_ML, SIGN_OFF_EN
from .gemini import generate
from . import topics as T, recency
from .config import ROOT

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

class Cover(BaseModel):
    line1: str = Field(description="Click-bait cover headline, part 1: max 3 words, Malayalam (a short brand/English word like GPay allowed). A curiosity question or shock, tied to the reel.")
    line2: str = Field(description="Cover headline, part 2: max 3 words Malayalam, often ending in ? or !.")
    sticker: str = Field(description="The single biggest hook on the cover: a number/price (e.g. '₹75,000') or 1-2 shock words. Max 10 characters.")
    tag: str = Field(description="Short yellow punch line under the sticker, max 3 words Malayalam.")
    character: Speaker = Field(description="Cast member whose face sells the cover: whoever is at the centre of this story (the one affected, or the one causing the trouble). Not always Unni.")
    expression: Expression = Field(description="The strong expression that fits this story best: shocked, annoyed, sad, excited or smile. Do not default to shocked.")
    location: Location = Field(description="Where the story's key moment happens. Do not default to verandah.")
    prop: Literal["none", "phone_buffering", "phone_message", "money"] = Field(description="Optional prop drawn beside the character.")

class StoryPlan(BaseModel):
    who: str = Field(description="Who this happened to, in plain words a stranger understands (e.g. 'a woman in Thrissur', 'KSRTC passengers').")
    what_happened: str = Field(description="What actually happened, in 1-2 plain sentences told to someone who has NOT seen the news: the problem, what they did, the outcome. Only facts from the headline.")
    who_decided_or_paid: str = Field(description="Who did, decided, ordered or paid each key thing, and every key number with what it is (e.g. 'the consumer court ordered the bank to pay Rs 4 lakh compensation; her FD was Rs 1 lakh'), never 'the bank gave 4 lakh'. Write 'none' only if there is no actor or number.")
    why_it_matters: str = Field(description="Why an ordinary Malayali should care: how the same thing can happen to them.")
    takeaway: str = Field(description="The one concrete thing the viewer can do if it happens to them (a right, where to complain, what to ask for, a money-saving step).")
    crux_fact: str = Field(description="In plain English: the one fact the viewer most needs to know, with any number exactly as the headline gives it, including its limits ('up to 50% off', never '50% off' or 'half price'), and 'may' where it is only possible.")
    glimpse: str = Field(description="The opening line, in Malayalam, under 12 words: the ONE thing in this story the viewer most needs to know (the danger to them, the money they can lose or save, the hidden truth), said straight to them as a catchy glimpse before the story starts. Take it from why_it_matters, not from the announcement or the news event around it. For a SIM crackdown the glimpse is 'a fraudster may be running a SIM on YOUR Aadhaar right now', not 'the police know how many SIMs you have' or '3 lakh SIMs are being cut'. It says exactly what crux_fact says, no more: 'up to 50%' must be spoken with its limit ('50 ശതമാനം വരെ'), never as പകുതി വില or a flat 50%; say 'may' when it is only possible. Spoken word for word as scene 1.")
    closing_question: str = Field(description="The rhetorical question the story ends on, tied to this topic.")
    viewer_question: str = Field(description="The one question in the story that Unni asks the viewer directly about their OWN experience or opinion on this topic, easy to answer from their own life (e.g. 'നിങ്ങൾക്കും ഇങ്ങനെ ഒരു അനുഭവം ഉണ്ടായിട്ടുണ്ടോ?' reworded for this topic). It is spoken word for word in one Unni scene, wherever it fits most naturally; it may be the same line as closing_question.")
    send_on_line: str = Field(description="Only if the takeaway can really help someone: the one Unni line that brings to mind the exact kind of person who needs it and nudges the viewer to let them know (e.g. 'ഇതൊന്നും അറിയാത്ത ഒരു അമ്മാവൻ നിങ്ങളുടെ വീട്ടിലും കാണും. പുള്ളി ഇതൊന്ന് അറിഞ്ഞിരുന്നാൽ നല്ലതാ.' reworded for this topic). Spoken word for word in one Unni scene. Never the words share, forward, send or tag. Empty string if the reel has nothing helpful to pass on.")

class Reel(BaseModel):
    topic: str
    pillar: Literal["Roads and commute", "Kitchen economy", "Phone and scams", "Leaving Kerala", "Status and show", "Breaking stereotypes", "Other live issue"]
    why_today: str = Field(description="One sentence on the news hook and why it is live today.")
    factual_claims: List[str] = Field(description="Every factual claim the script relies on, each with the source it came from.")
    risk_notes: str = Field(description="Anything a human reviewer should double-check (named public figures, court cases, sensitive groups). Write 'none' if nothing.")
    story_plan: StoryPlan = Field(description="Plan this BEFORE writing scenes. The scenes must tell every part of it out loud (except send_on_line when it is empty).")
    scenes: List[Scene] = Field(description="6 to 10 scenes that, read in order, form ONE continuous spoken story. Do NOT include the sign-off; it is added automatically.")
    caption_ml: str = Field(description="Instagram caption in simple Malayalam, three short parts separated by a blank line: (1) what happened, told so someone who never saw the news understands it (who, the problem, what they did, the outcome, who decided/ordered/paid it, and what each number is, e.g. 'court ordered the bank to pay', never 'bank gave'); (2) the takeaway: what the viewer can do if it happens to them; (3) the closing question from the story. No hashtags, no like/follow/share asks.")
    caption_en: str = Field(description="One or two plain English sentences: what happened and the takeaway.")
    hashtags: List[str] = Field(description="3 to 5 hashtags without spaces.")
    cover: Cover = Field(description="A click-bait Instagram cover image that matches this reel's hook (never misleading about the topic).")

def _history():
    return T.load()

def _rules():
    p = ROOT / "RULES.md"
    return p.read_text(encoding="utf-8") if p.exists() else ""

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

class TopicScore(BaseModel):
    topic: str = Field(description="The issue in one line, tied to a specific headline.")
    headline: str = Field(description="The headline it comes from, copied exactly, or 'evergreen' for a stereotype-breaking story idea.")
    pillar: str
    search_words: str = Field(description="2 to 4 plain English words that news reports on exactly this issue would have in their headlines, e.g. 'auto taxi fare Kerala' or 'digital arrest scam'. No dates, no quotes. Empty for an evergreen stereotype story.")
    relatability: int = Field(description="1-10: does an ordinary Malayali aged 18-40 living in Kerala feel this in their OWN day? "
        "9-10 = hits their own wallet, kitchen, phone, bills, commute, job/office, family or neighbours this week; "
        "6-8 = most viewers have lived it or someone at home has; 4-5 = they only know it from the news; "
        "1-3 = it mainly affects tourists, the rich, celebrities, companies, a niche group or people outside Kerala.")
    shareability: int = Field(description="1-10: would people tag friends, send it to the family group, or argue in comments?")
    comedy_potential: int = Field(description="1-10: how much absurdity Unni's deadpan can find in it.")
    emotional_punch: int = Field(description="1-10: emotion it can carry besides the laugh: surprise, nostalgia (old times vs now), quiet happiness, inspiration, or the harsh truth it ends on.")
    usefulness: int = Field(description="1-10: does the viewer walk away with something useful (a money-saving tip, important info, a right they didn't know, how to avoid a scam)?")
    conversation: int = Field(description="1-10: will it start a conversation in comments: 'have you done this too?', 'whose side are you on?', old times vs now?")
    curiosity: int = Field(description="1-10: is there a 'most people don't know this' fact or 'the real reason behind it' to reveal?")
    freshness: int = Field(description="1-10: talked about today, not already done to death, and not a repeat of a recent reel.")
    safety: int = Field(description="1-10: 10 = no guardrail risk; low if it involves victims, deaths, communal angles, identifying people in a sensitive case, court-pending cases or party fights.")
    hook_idea: str = Field(description="A possible opening line in Malayalam that would stop the scroll: the one thing the viewer most needs to know from this story, said straight to them.")
    reason: str = Field(description="One sentence on why it would or wouldn't travel.")

class TopicRanking(BaseModel):
    candidates: List[TopicScore] = Field(description="The 6 most promising issues from the headlines, scored honestly.")

# Relatability carries the most weight: a reel only travels if viewers see their own life in it.
WEIGHTS = {"relatability": 0.3, "shareability": 0.1, "comedy_potential": 0.15, "emotional_punch": 0.1,
           "usefulness": 0.1, "conversation": 0.1, "curiosity": 0.05, "freshness": 0.1}
RELATABLE_MIN = 6   # below this a topic is "someone else's problem" and is pushed down

def viral_score(c: dict) -> float:
    base = sum(c[k] * w for k, w in WEIGHTS.items())
    if c["relatability"] < RELATABLE_MIN:
        base *= 0.75                     # niche/outsider topics (e.g. tourist pricing) can't beat everyday ones
    base *= recency.factor(c.get("recency"))   # old news is pushed down (measured from real news dates)
    return round(base if c["safety"] >= 6 else base * 0.3, 2)   # unsafe topics sink to the bottom

STEREO_GAP = 5   # at most one stereotype-breaking reel in any 5 days: occasional, never every reel

def _stereo_ok(hist) -> bool:
    return not any(h.get("pillar") == "Breaking stereotypes" for h in [h for h in hist if len(h["date"]) == 10][-(STEREO_GAP - 1):])   # the daily reel only, not the acted add-on

def rank_topics(today: str, research_notes: str) -> list:
    bible = (PROMPTS / "channel_bible.md").read_text(encoding="utf-8")
    hist = _history()
    used = [f"{h['date']}: {h['topic']}" for h in hist[-120:]]
    prompt = f"""{bible}

{_rules()}

---
TODAY: {today}
TODAY'S HEADLINES:
{research_notes}

USED TOPICS (every reel made so far). Any candidate that repeats or closely resembles one of these, including the same story
from a new angle, gets freshness 1 or 2:
{chr(10).join(used) or 'none yet'}

STEREOTYPE-BREAKING SLOT: {"Allowed today." if _stereo_ok(hist) else "Not today (one ran recently); do not include one."}
If allowed, ONE of the 6 candidates may be an original, warm story that gently breaks a stereotype of any kind
(about age, career, gender, appearance, tradition, habits, who does what at home, and the like; social pressure is just one possible angle), told with our own cast and an original plot,
satire base intact, never preachy, never copied from any existing reel. Use pillar "Breaking stereotypes" and headline "evergreen".
It can be inspired by a headline, but does not need one.

TASK: You are the channel's editor deciding what goes viral on Malayalam Instagram today.
Pick the 6 most promising issues from the headlines for a Pottum Podiyum reel and score each one honestly (do not inflate scores).
Viral reels here are ones people forward to the family WhatsApp group, tag a friend on, or argue about in comments.
People share what makes them feel something (laugh, surprise, nostalgia, happiness, inspiration), what is useful (saves money,
important info, teaches something), what starts a conversation, what reveals something most people don't know, and what is simple
to get in one watch. Satire stays the base: a useful but humourless topic is not a Pottum Podiyum reel.
Relatability comes first: prefer issues an ordinary Malayali feels in their own day (prices, bills, salary, rent, phone and
apps, buses and roads, office, family, neighbours, weddings, school, health costs). A clever angle on something that mostly
affects tourists, the rich, companies or a small group (example: what a tourist pays for toddy at a homestay) scores low on
relatability, however witty it is. Score relatability strictly by the scale in its description."""
    r = generate(prompt,
        types.GenerateContentConfig(response_mime_type="application/json", response_schema=TopicRanking, temperature=0.4),
        what="topic ranking")
    rk = r.parsed if isinstance(r.parsed, TopicRanking) else TopicRanking.model_validate_json(r.text)
    cands = [c.model_dump() for c in rk.candidates]
    for c in cands:
        sim, past = T.closest_past(c["topic"] + " " + c["headline"], hist)
        if past and sim >= 0.5:          # backstop in code: near-repeats can never win
            c["freshness"] = min(c["freshness"], 2)
            c["reason"] = f"Too close to {past['date']}: {past['topic']}. " + c["reason"]
        if c.get("pillar") == "Breaking stereotypes" and not _stereo_ok(hist):
            c["freshness"] = min(c["freshness"], 2)
        if c["headline"].strip().lower() == "evergreen" or not c["search_words"].strip():
            c.update(recency=None, recency_note="evergreen story, no news date needed", latest="")
        else:
            c.update(recency.check(c["search_words"], today))
        c["viral_score"] = viral_score(c)
    cands.sort(key=lambda c: c["viral_score"], reverse=True)
    for c in cands:
        print(f"   {c['viral_score']:>5}  {c['topic']}  [recency {c['recency'] or '-'}: {c['recency_note']}]")
    return cands

def write_script(today: str, research_notes: str, chosen: dict | None = None) -> Reel:
    bible = (PROMPTS / "channel_bible.md").read_text(encoding="utf-8")
    recent = [f"{h['date']}: {h['topic']} ({h['pillar']})" for h in _history()[-120:]]
    if chosen:
        chosen_block = (f"TASK: Today's topic has been chosen by viral-potential scoring: {chosen['topic']} "
                        f"(headline: \"{chosen['headline']}\"). Write the reel on this topic. "
                        f"A possible opening glimpse to improve on: {chosen['hook_idea']}")
        if chosen.get("angle"):
            chosen_block += f"\nANGLE AND GUARDRAILS FOR THIS TOPIC (follow closely): {chosen['angle']}"
    else:
        chosen_block = "TASK: Pick the ONE issue from the headlines that gives the sharpest, safest reel for today and write it."
    prompt = f"""{bible}

{_rules()}

---
TODAY: {today}

TODAY'S HEADLINES (from Google News; headlines only, so do not invent details beyond them):
{research_notes}

USED TOPICS (do not repeat or closely resemble any of these; avoid the same pillar two days running; keep political balance over the month):
{chr(10).join(recent) or 'none yet'}

{chosen_block}
HOW TO WRITE IT (most important): first write the whole thing in your head as ONE continuous story that Unni tells a friend,
with a clear flow of meaning from start to end: a glimpse of the crux, what happened, how it got more absurd, then the quiet harsh turn.
Every sentence must follow from the one before it, using natural spoken connectors (പിന്നെ, അപ്പൊ, അതിന്റെ ഇടയ്ക്ക്, എന്നിട്ടോ, ഏതായാലും...).
No standalone one-liners, no jumping between unrelated jokes, no list of observations stitched together.
Then cut that story into scenes at natural pauses. Consecutive Unni lines are recorded as ONE continuous take, so together they must read as
one flowing paragraph. Cast members speak only when Unni has just set them up (for example "അപ്പൊ അച്ഛൻ പറയുവാ..." followed by Achan's line),
and Unni's next line picks up right after their quote. Keep cast lines to one short sentence, and use at most two cast members.
THE OPENING (a glimpse of the crux, then the story): scene 1 is story_plan.glimpse word for word, the first 3 seconds that decide whether people keep watching.
Find the crux first: if the viewer remembered only one thing from this reel, what must it be? That is the opening, in its catchiest true form, aimed at the viewer
("your Aadhaar", "your money"). Never keep the crux for the middle or the end, and never open on a side detail, a joke that hides it, or the official announcement when the real point is what it means for the viewer.
It can be a warning, a surprising number, a contradiction or a question, whichever says the crux most sharply; for a story with no danger or tip in it, it is the most striking truth of the story.
Do not scare or tempt people beyond the facts: every number or size in the opening must be in the headline, with its limits kept ("up to 50%" stays "up to 50%", never "half price";
if the headline only says costs rose, never say they doubled). With no number in the headline, use none. Never a greeting, never "today let's talk about", never the channel name. Keep it under 12 words.
Scene 2 then enters the story from its beginning, and its first words tie it to the glimpse (how this came out, why it is being said now, or how it starts at home), so the two are one flow and not a trailer stuck on a story.
When the story reaches the crux again, it must add the how or the why (how the fraudster got the Aadhaar copy), not repeat the opening line.
WHAT MAKES IT SHAREABLE (weave these into the same continuous story; never bolt them on, never lose the satire):
- Emotion: the laugh comes first; let surprise, nostalgia (how it was in our time vs now), warmth or a small inspiring note show up only where it fits.
- Usefulness: leave the viewer with one concrete takeaway they can use (a right, a money-saving point, what to do when it happens to them), said in Unni's voice as part of the story.
- Curiosity: include one "most people don't know this" fact or "the real reason behind it", taken only from the headlines.
- Conversation: end the story (just before the sign-off) on a line that makes people want to reply, like Unni wondering aloud "have you been through this too?" or "whose side are you on?". It must stay a natural rhetorical line, never an explicit "comment below", "like", "share" or "follow" (the fixed sign-off already has the only follow line).
- Viewer question (every reel has exactly one): somewhere along the story, at the point where it fits most naturally (right after a moment everyone recognises, or as the closing line itself),
  Unni turns to the viewer and asks about their own experience or opinion on this very topic, the way a friend would mid-conversation: "has this happened to you too?", "what would you have done?", "whose side are you on?".
  Word it freshly for the topic. It must be a real question a viewer can answer from their own life, not a joke question with an obvious answer. It grows out of the line before it and the next line carries on from it, so the story never pauses for it.
  Never pushy, and never mention commenting, replying, liking, sharing or following. If it comes mid-story, the closing question stays a wry rhetorical line, not a second appeal to the viewer.
- Send-it-on nudge (only when the takeaway can really help someone): right after the takeaway, Unni brings to mind the exact kind of person who needs to know this
  (the uncle who reads out every OTP, the friend about to sign a rent agreement, the mother who never asks for a bill) and lets the viewer feel they should let that person know.
  One short line in story voice, worded freshly for the topic, growing out of the line before it and leading into the next. It is a statement, not a second question to the viewer.
  Never say share, forward, send, tag or "send this video". If the reel has nothing helpful to pass on, leave send_on_line empty and skip this completely; never force it.
- Simplicity: everyday words, one clear message, short sentences.
CLARITY (as important as the hook): a viewer who has never seen the news must understand the whole thing in one watch, with no outside context.
Fill story_plan first, then make sure the narration says every part of it out loud, in this order:
  1. the glimpse, which states the crux itself (a striking but accurate fact), never a teaser that hides what happened or sounds like something else
     (for example "she went to collect her FD and got 4 lakh" sounds like a windfall; say it was a court award after the bank refused to pay);
  2. who it happened to and what actually happened, specifically: the problem, what they did about it, the outcome, with the key numbers;
     say plainly WHO did, decided, ordered or paid each thing (a court ordered the compensation; the bank did not "give" it), and say what every number is
     (her deposit, the compensation, a fine) so no number or claim can be misread;
     quoting the real news instance is fine and helps clarity: name the place, the bank or institution, the court and the amounts as the headline reports them,
     unless it is a sensitive case where identity should stay secret (victims, minors, sexual offences, health or private matters, or anyone the news keeps anonymous);
  3. why it matters to the viewer;
  4. the takeaway, said plainly enough to act on (what to do, where to go, what to ask for), then the send-it-on nudge if there is one;
  5. the closing question.
Keep the real event and Unni's general commentary clearly apart. A general gripe ("banks always say 'system down'") must sound like Unni's opinion
("നമുക്കൊക്കെ അറിയാം..."), never like a detail of this case, and must never replace a missing fact. The satire sits on top of the facts; it never stands in for them.
For the takeaway you may use well-known, stable general facts (a consumer right, where to file a complaint), stated generally; everything about the event itself comes only from the headlines.
Total spoken length 45 to 65 seconds (about 90 to 140 Malayalam words), before the sign-off.
Write the way people in Kerala actually talk, not newspaper Malayalam.
Before answering, read all the lines in order as one piece; if any line does not follow from the previous one, rewrite it.
CLARITY CHECK: then read it once more, and the caption too, as a stranger who has not seen the news. If they could not say who it happened to, what happened,
who did/decided/paid it, what each number means, why it matters and what to do about it, or if any line could be read as something else, rewrite it.
LOGIC CHECK: the satire may contrast two facts only if they really connect (the same money, the same people, a real cause). Never make one fact "explain" an unrelated one (for example a big statewide total and a shortage of coins at a tea shop), and never state a claim that the headlines do not support, such as where "most" of some money goes. If a punchline needs such a stretch, write a different one.
If the topic is a "Breaking stereotypes" story: tell it as an original, warm slice of life with our cast (a stereotype everyone
assumes, and how the story quietly turns it upside down), funny first, the stereotype broken gently by the story itself, no lecture, no news claims needed.
Only use facts stated in the headlines; keep claims general where details are unknown. In factual_claims, name the headline each claim comes from. Follow every guardrail. The sign-off ("{SIGN_OFF_ML}") is added automatically after your scenes."""
    r = generate(prompt,
        types.GenerateContentConfig(response_mime_type="application/json", response_schema=Reel, temperature=0.9),
        what="script")
    reel = r.parsed if isinstance(r.parsed, Reel) else Reel.model_validate_json(r.text)
    return reel

def _override(today: str) -> dict | None:
    """One-off topic Vishnu picked for a given date (data/topic_overrides.json); skips the ranker for that day only."""
    p = DATA / "topic_overrides.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8")).get(today)

BANK = DATA / "topic_bank.json"
BANK_DAYS = 3     # a saved runner-up is only reused while its news is this fresh
BANK_KEEP = 12

def _bank() -> list:
    return json.loads(BANK.read_text(encoding="utf-8")) if BANK.exists() else []

def _save_bank(today: str, ranking: list, chosen: dict | None):
    """Keep today's unused, scored runner-ups for days when ranking is unavailable (free: the ranking already returned them)."""
    keep = [b for b in _bank() if b["saved"] >= (datetime.date.fromisoformat(today) - datetime.timedelta(days=BANK_DAYS)).isoformat()]
    for c in ranking:
        if chosen and c["topic"] == chosen["topic"]:
            continue
        if c.get("pillar") == "Breaking stereotypes" or c.get("freshness", 0) <= 2:
            continue
        keep.append({**c, "saved": today})
    keep.sort(key=lambda c: c["viral_score"], reverse=True)
    BANK.write_text(json.dumps(keep[:BANK_KEEP], ensure_ascii=False, indent=1), encoding="utf-8")

def _from_bank(today: str) -> dict | None:
    """Best saved runner-up that is recent and not close to anything already made."""
    hist = _history()
    cutoff = (datetime.date.fromisoformat(today) - datetime.timedelta(days=BANK_DAYS)).isoformat()
    for c in sorted(_bank(), key=lambda c: c["viral_score"], reverse=True):
        if c["saved"] < cutoff:
            continue
        sim, _ = T.closest_past(c["topic"] + " " + c["headline"], hist)
        if sim < 0.5:
            return c
    return None

def make_script(today: str) -> dict:
    notes, _ = research(today)
    ranking = []
    fallback = False
    chosen = _override(today)
    if chosen:
        print("   Topic set by Vishnu for today:", chosen["topic"])
        notes = f"- {chosen['headline']} (picked by the channel owner)\n" + notes
        # no ranking table: review shows "ranking unavailable" and history leaves the score blank
    else:
        # never let the writer pick an unscored topic: if Gemini stays busy, wait and retry, then fail the build loudly
        for attempt in range(1, 5):
            try:
                ranking = rank_topics(today, notes)
                break
            except Exception as e:
                print(f"topic ranking failed (attempt {attempt}/4):", str(e)[:200])
                if attempt == 4:
                    chosen = _from_bank(today)
                    if not chosen:
                        raise RuntimeError("Topic ranking failed 4 times and no saved runner-up topic is fresh enough; not writing an unscored reel. Re-run the build later.") from e
                    print("   Ranking unavailable; using the saved runner-up topic:", chosen["topic"])
                    fallback = True
                    notes = f"- {chosen['headline']} (saved runner-up from {chosen['saved']})\n" + notes
                    break
                time.sleep(300)
        if not fallback:
            chosen = ranking[0] if ranking else None
            if ranking:
                _save_bank(today, ranking, chosen)
    reel = write_script(today, notes, chosen).model_dump()
    reel["topic_ranking"] = ranking
    reel["fallback_topic"] = fallback
    reel["scenes"].append({
        "speaker": "Unni", "line_ml": SIGN_OFF_ML, "line_en": SIGN_OFF_EN,
        "location": "verandah", "characters": [{"name": "Unni", "expression": "smile"}],
        "on_screen_text": "", "motion": "push_in"})
    reel["research_notes"] = notes
    reel["date"] = today
    return reel
