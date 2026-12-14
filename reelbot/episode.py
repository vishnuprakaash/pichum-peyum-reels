"""Long-form serial episode for YouTube (9:16, 4 to 6 minutes, ends on a cliffhanger).
Same free pipeline as the daily reel: Gemini script -> Gemini TTS voice first -> caption sync -> code-drawn animation,
plus a 16:9 YouTube thumbnail and the YouTube title, description and tags. Writes out/serial-epNN/.
Run: EPISODE=1 python -m reelbot.episode"""
import json, os, re, datetime, zoneinfo
from pathlib import Path
from typing import List
import soundfile as sf
from pydantic import BaseModel, Field
from google.genai import types
from .config import TEXT_MODEL, PROMPTS, DATA, ROOT, TZ, WATERMARK
from .gemini import client, retry
from .script_gen import Scene, Cover
from . import tts, video, align, thumb

SERIAL = os.getenv("SERIAL", "appu")
SERIAL_FILE = PROMPTS / f"serial_{SERIAL}.md"
LOG = DATA / f"serial_{SERIAL}.json"
SERIES_ML = "അപ്പുവിന്റെ പൈപ്പ് ഡ്രീം"
SERIES_EN = "Appu's Pipe Dream"
# Serial sign-off (Vishnu, 2026-12-14): YouTube only, episodes are not daily, so "next part" instead of "tomorrow".
SIGN_OFF_ML = "ഇതൊക്കെ ചുമ്മാ പൊട്ടും പൊടിയും ആണ് കേട്ടോ... <short pause> പക്ഷേ പെറുക്കി വെച്ചാൽ കാര്യമുണ്ട്. അടുത്ത ഭാഗവും പെറുക്കാൻ subscribe ചെയ്യാം."
SIGN_OFF_EN = "It's all just bits and crumbs, really... but gather them up and they add up. Subscribe to pick up the next part too."
MIN_WORDS, MAX_WORDS = 520, 800      # about 4.5 to 6 minutes of Unni's pace

class Episode(BaseModel):
    episode_title_ml: str = Field(description="Short Malayalam episode title.")
    episode_title_en: str = Field(description="English meaning of the episode title.")
    scenes: List[Scene] = Field(description="45 to 80 scenes that, read in order, form ONE continuous spoken story of 520 to 800 Malayalam words. Do NOT include the sign-off; it is added automatically.")
    cliffhanger_en: str = Field(description="One sentence: the cliffhanger the episode ends on.")
    summary_en: str = Field(description="5 to 8 sentences: what happened in this episode, for continuity in later episodes.")
    factual_claims: List[str] = Field(description="Every real-world fact the script relies on (fees, wages, rules), each with why it is safe to state. Keep facts general when unsure.")
    risk_notes: str = Field(description="Anything a human should double-check. 'none' if nothing.")
    youtube_hook: str = Field(description="Click-worthy Malayalam hook for the YouTube title, max 55 characters, curiosity not lies (e.g. 'IELTS 7.5 കിട്ടി, എന്നിട്ടും കാനഡയ്ക്ക് ഇല്ല!').")
    youtube_description_ml: str = Field(description="2 to 3 short Malayalam lines teasing this episode without spoiling the cliffhanger.")
    youtube_description_en: str = Field(description="English version of the teaser, 1 to 2 lines.")
    youtube_tags: List[str] = Field(description="12 to 18 YouTube search tags, Malayalam and English mixed (e.g. malayalam comedy, malayalam web series, kerala family, IELTS, plumber).")
    thumbnail: Cover = Field(description="Click-bait 16:9 YouTube thumbnail matching the episode's hook (never misleading). Usually Appu's face.")

def _log():
    return json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else []

def _words(scenes):
    return sum(len(re.sub(r"<[^>]+>", " ", s.line_ml).split()) for s in scenes)

def write(n: int) -> Episode:
    bible = (PROMPTS / "channel_bible.md").read_text(encoding="utf-8")
    rules = (ROOT / "RULES.md").read_text(encoding="utf-8")
    serial = SERIAL_FILE.read_text(encoding="utf-8")
    prev = [e for e in _log() if e["episode"] < n]
    story_so_far = "\n".join(f"Episode {e['episode']} ({e['title_en']}): {e['summary']} Cliffhanger: {e['cliffhanger']}"
                             for e in prev) or "This is the first episode."
    prompt = f"""{bible}

{rules}

---
{serial}

---
STORY SO FAR:
{story_so_far}

TASK: Write EPISODE {n} of the serial above, following its episode plan for episode {n}. This is a long-form vertical video for
YouTube, not a reel, so it runs 4.5 to 6 minutes: 520 to 800 Malayalam words of spoken story before the sign-off.

HOW TO WRITE IT (most important): it is ONE continuous story that Unni tells a friend, with a clear flow of meaning from start to end.
Every sentence follows from the one before, with natural spoken connectors (പിന്നെ, അപ്പൊ, അതിന്റെ ഇടയ്ക്ക്, എന്നിട്ടോ, ഏതായാലും...).
No standalone one-liners, no list of jokes stitched together. Think of it as a short TV episode told by one narrator:
1. HOOK (scene 1, under 12 words): open mid-thought with a surprising, specific line: a number, a contradiction or Unni confessing
   something. Never a greeting, never the channel or serial name. Scene 2 continues straight from it.{" Then weave a 2 to 3 sentence 'what happened last time' into the story itself (never 'in the last episode')." if prev else ""}
2. Three or four story beats that escalate, each with its own laugh, moving between places (verandah, kitchen, tea_shop, living_room,
   phone_chat for WhatsApp forwards, video_call for Reshma, road, wedding_hall) so the visuals keep changing.
3. One quiet, honest moment near the end (Ammamma or Reshma is good for this), understated, never a lecture.
4. The useful takeaway from the episode plan, said in Unni's voice inside the story (general facts only unless certain).
5. Just before the end, a natural rhetorical line that makes people want to reply ("whose side are you on?" / "would you have done it?"),
   never an explicit "comment", "like", "subscribe" or "follow".
6. The LAST scene is the cliffhanger from the episode plan: a reveal that makes people want the next episode, stated plainly by Unni.
CAST LINES: the cast speak in short quoted lines (one or two short sentences) right after Unni sets them up ("അപ്പൊ അമ്മ പറയുവാ..."),
and Unni picks up straight after. Use 10 to 16 cast lines across the episode, spread over the cast, so it feels like a family story.
Everything else is Unni.
SCENES: cut the story into 45 to 80 scenes at natural pauses, each 3 to 10 seconds of speech. Put prices and numbers in on_screen_text.
Vary the camera moves. Each cast member who speaks must be in that scene's characters.
Write the way people in Kerala actually talk, not newspaper Malayalam. Satire stays the base: funny first, sharp underneath.
Before answering, read all the lines in order as one piece; if any line does not follow from the previous one, rewrite it.
The sign-off ("{SIGN_OFF_ML}") is added automatically after your scenes."""
    ep = None
    for attempt in range(3):
        r = retry(lambda: client().models.generate_content(
            model=TEXT_MODEL, contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Episode, temperature=0.9)),
            what="episode script")
        cand = r.parsed if isinstance(r.parsed, Episode) else Episode.model_validate_json(r.text)
        w = _words(cand.scenes)
        print(f"   draft {attempt + 1}: {len(cand.scenes)} scenes, {w} words")
        if ep is None or abs(w - 650) < abs(_words(ep.scenes) - 650):
            ep = cand
        if MIN_WORDS <= w <= MAX_WORDS:
            break
        prompt += f"\n\nYOUR LAST DRAFT HAD {w} WORDS. It must be {MIN_WORDS} to {MAX_WORDS} words. Write it again at the right length."
    return ep

def align_windows(wav, plan, timings, window_s=70.0):
    """Caption sync in windows of about a minute (one Gemini listen per window), so long episodes stay accurate."""
    a, sr = sf.read(wav, dtype="float32")
    groups, cur, t0 = [], [], 0.0
    for si, (s, e) in enumerate(timings):
        if cur and e - t0 > window_s:
            groups.append(cur); cur, t0 = [], s
        cur.append(si)
    if cur: groups.append(cur)
    out, reports = [], []
    for k, g in enumerate(groups):
        s0, s1 = timings[g[0]][0], timings[g[-1]][1]
        seg = f"{wav[:-4]}_win{k}.wav"
        sf.write(seg, a[int(s0 * sr):int(s1 * sr)], sr)
        sub = [(si, cs - s0, ce - s0, c) for si, cs, ce, c in plan if si in g]
        timed, rep = align.sync(seg, sub)
        out += [(si, cs + s0, ce + s0, c) for si, cs, ce, c in timed]
        for m in rep.get("mismatches", []):
            m["at"] = round(m["at"] + s0, 1)
        reports.append(rep)
        print(f"   window {k + 1}/{len(groups)}: {align.summary(rep).splitlines()[0]}")
    heard = sum(r["method"] == "listened" for r in reports)
    report = {"method": "listened" if heard == len(reports) else "estimate", "chunks": len(plan),
              "mismatches": [m for r in reports for m in r.get("mismatches", [])],
              "note": f"{len(reports) - heard} of {len(reports)} parts could not be checked by listening, used silence snapping"}
    return out, report

def youtube_text(n, ep):
    title = f"{ep['youtube_hook']} | {SERIES_ML} EP {n}"
    if len(title) > 100:
        title = title[:100]
    desc = (f"{ep['youtube_description_ml']}\n{ep['youtube_description_en']}\n\n"
            f"{SERIES_ML} ({SERIES_EN}), Episode {n}: {ep['episode_title_ml']} ({ep['episode_title_en']}).\n"
            f"Appu got the IELTS score the whole family prayed for, and chose to become a plumber instead. "
            f"Unni tells the story, one episode at a time.\n\n"
            f"Satire and fiction. All characters are original.\n"
            f"Instagram: {WATERMARK}\n\n#PottumPodiyum #MalayalamComedy #MalayalamWebSeries")
    tags, seen = [], set()
    for t in [*ep["youtube_tags"], "Pottum Podiyum", SERIES_EN, "malayalam web series", "malayalam comedy"]:
        t = t.strip().lstrip("#")
        if t and t.lower() not in seen:
            seen.add(t.lower()); tags.append(t)
    while len(", ".join(tags)) > 480:      # YouTube's tag box allows 500 characters
        tags.pop()
    return title, desc, ", ".join(tags)

def main():
    n = int(os.getenv("EPISODE", "1"))
    today = datetime.datetime.now(zoneinfo.ZoneInfo(TZ)).date().isoformat()
    out = Path(os.getenv("OUT_DIR", "out")) / f"serial-ep{n:02d}"
    out.mkdir(parents=True, exist_ok=True)
    sj = out / "script.json"
    print(f"1/4 Script: {SERIES_EN}, episode {n}")
    if sj.exists():                      # resumed run: keep the script the cached voice takes were made from
        ep = json.loads(sj.read_text(encoding="utf-8")); print("   reusing the script from the earlier run")
        ep["scenes"][-1].update(line_ml=SIGN_OFF_ML, line_en=SIGN_OFF_EN)   # always the current sign-off
    else:
        ep = write(n).model_dump()
        ep["scenes"].append({"speaker": "Unni", "line_ml": SIGN_OFF_ML, "line_en": SIGN_OFF_EN, "location": "verandah",
                             "characters": [{"name": "Unni", "expression": "smile"}], "on_screen_text": "", "motion": "push_in"})
        ep.update(episode=n, serial=SERIES_EN, date=today, episode_label=f"EPISODE {n}", watermarked=bool(WATERMARK))
        sj.write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    print("   ", ep["episode_title_ml"], "/", ep["episode_title_en"])

    print("2/4 Voice (audio first)")
    narration, timings = tts.narrate(ep["scenes"], str(out), max_take_chars=700, cache_dir=os.getenv("TAKE_CACHE", "take_cache"),
                                        parallel=int(os.getenv("TTS_PARALLEL", "4")))
    print(f"   {timings[-1][1]:.0f} s of narration")

    print("3/4 Sync check and animation")
    plan = [(i, cs, ce, c) for i, (sc, (s, e)) in enumerate(zip(ep["scenes"], timings))
            for cs, ce, c in video._chunks(sc["line_ml"], s, e)]
    captions, report = align_windows(narration, plan, timings)
    ep["sync_check"] = report
    ep["timings"] = [[round(a, 3), round(b, 3)] for a, b in timings]
    print("  ", align.summary(report).splitlines()[0])
    sj.write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    video.build(ep["scenes"], timings, narration, str(out / "episode.mp4"), str(out / "build"), date=today, captions=captions)

    print("4/4 Thumbnail and YouTube text")
    thumb.build(ep["thumbnail"], str(out / "thumbnail.png"), ep["episode_label"])
    title, desc, tags = youtube_text(n, ep)
    (out / "youtube.json").write_text(json.dumps({"title": title, "description": desc, "tags": tags},
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    log = [e for e in _log() if e["episode"] != n]
    log.append({"episode": n, "made": today, "title_ml": ep["episode_title_ml"], "title_en": ep["episode_title_en"],
                "summary": ep["summary_en"], "cliffhanger": ep["cliffhanger_en"], "minutes": round(timings[-1][1] / 60, 1)})
    LOG.write_text(json.dumps(sorted(log, key=lambda e: e["episode"]), ensure_ascii=False, indent=1), encoding="utf-8")
    print("Done:", out / "episode.mp4", f"{timings[-1][1] / 60:.1f} min")

def send_telegram(n):
    """Thumbnail, video and the YouTube text (each piece in its own tap-to-copy box) to Vishnu's bot chat."""
    import html, subprocess
    from . import telegram as T
    out = Path(os.getenv("OUT_DIR", "out")) / f"serial-ep{n:02d}"
    yt = json.loads((out / "youtube.json").read_text(encoding="utf-8"))
    ep = json.loads((out / "script.json").read_text(encoding="utf-8"))
    vid = out / "episode.mp4"
    if vid.stat().st_size > 48e6:        # Telegram bots can send up to 50 MB; the full-quality file is in the release
        small = out / "episode_telegram.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid), "-vf", "scale=720:1280", "-c:v", "libx264",
                        "-preset", "medium", "-crf", "27", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(small)], check=True)
        vid = small
    cid = T.chat_id()
    with open(out / "thumbnail.png", "rb") as f:
        T._call("sendPhoto", data={"chat_id": cid, "caption": f"{SERIES_EN} EP {n}: YouTube thumbnail (16:9)"},
                files={"photo": ("thumbnail.png", f, "image/png")})
    with open(vid, "rb") as f:
        T._call("sendVideo", data={"chat_id": cid, "caption": f"{SERIES_EN} EP {n}: {ep['episode_title_en']}\n"
                                   f"{ep['timings'][-1][1] / 60:.1f} min, 9:16 for YouTube.\n\n{align.summary(ep['sync_check'])}"[:1024],
                                   "supports_streaming": "true", "width": 1080, "height": 1920},
                files={"video": ("episode.mp4", f, "video/mp4")})
    for label, key in (("Title", "title"), ("Description", "description"), ("Tags", "tags")):
        T._call("sendMessage", data={"chat_id": cid, "parse_mode": "HTML",
                                     "text": f"<b>{label}</b>\n<pre>{html.escape(yt[key])}</pre>"})
    print("Sent episode", n, "to Telegram")

if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["send"]:
        send_telegram(int(os.getenv("EPISODE", "1")))
    else:
        main()
