"""Daily job: script -> voice (first) -> frames -> animated reel. Writes out/<date>/."""
import copy, json, os, sys, datetime, zoneinfo
from pathlib import Path
from .config import DATA, TZ, WATERMARK
from . import script_gen, tts, video, topics, cover, align

def caption_for(reel):
    seen, tags = set(), []
    for h in [*reel["hashtags"], "PottumPodiyum", "Malayalam"]:
        h = h.lstrip("#")
        if h.lower() not in seen:
            seen.add(h.lower()); tags.append("#" + h)
    tags = " ".join(tags)
    return (f"{reel['caption_ml']}\n{reel['caption_en']}\n\n"
            f"Satire, not news.\n\n{tags}")

def sync_captions(reel, narration, timings):
    print("   Sync check: matching captions to the voice")
    plan = [(i, cs, ce, c) for i, (sc, (s, e)) in enumerate(zip(reel["scenes"], timings))
            for cs, ce, c in video._chunks(sc["line_ml"], s, e)]
    captions, reel["sync_check"] = align.sync(narration, plan)
    print("  ", align.summary(reel["sync_check"]))
    return captions

def animate(reel, timings, narration, captions, out, today):
    """Split screen (scenes of what is being said above, characters below); full screen if that fails for any reason."""
    args = (reel["scenes"], timings, narration, str(out / "reel.mp4"), str(out / "build"))
    if os.getenv("SPLIT_SCREEN") != "on":   # off until Vishnu approves a sample of a realistic top half (2026-12-23)
        reel["layout"] = "full"
        return video.build(*args, date=today, captions=captions)
    try:
        from . import split
        reel["split_scenes"] = split.plan(reel, captions, today)
        for b in reel["split_scenes"]:
            print(f"   {b['start']:5.1f}s {b['place']}: {b['idea']} {' '.join(i['what'] for i in b['items'])}")
        mp4 = video.build(*args, date=today, captions=captions, top=split.Top(copy.deepcopy(reel["split_scenes"]), timings[-1][1], today))
        reel["layout"] = "split"
    except Exception as e:
        print(f"::warning::Split screen failed, using the full-screen layout: {type(e).__name__}: {str(e)[:300]}")
        reel["layout"] = "full"
        mp4 = video.build(*args, date=today, captions=captions)
    return mp4

def main():
    today = os.getenv("REEL_DATE") or datetime.datetime.now(zoneinfo.ZoneInfo(TZ)).date().isoformat()
    out = Path(os.getenv("OUT_DIR", "out")) / today
    out.mkdir(parents=True, exist_ok=True)

    print("1/3 Script")
    reel = script_gen.make_script(today)
    reel["watermarked"] = bool(WATERMARK)
    (out / "script.json").write_text(json.dumps(reel, ensure_ascii=False, indent=2), encoding="utf-8")
    print("   Topic:", reel["topic"])

    print("2/3 Voice (audio first)")
    narration, timings = tts.narrate(reel["scenes"], str(out))

    print("3/3 Animate (code-drawn characters, lip sync from the voice)")
    captions = sync_captions(reel, narration, timings)
    reel["timings"] = [[round(a, 3), round(b, 3)] for a, b in timings]
    (out / "script.json").write_text(json.dumps(reel, ensure_ascii=False, indent=2), encoding="utf-8")
    mp4 = animate(reel, timings, narration, captions, out, today)
    (out / "script.json").write_text(json.dumps(reel, ensure_ascii=False, indent=2), encoding="utf-8")

    if reel.get("cover"):
        cover.build(reel["cover"], str(out / "cover.png"), today, reel["scenes"])
        print("   Cover drawn")
    caption = caption_for(reel)
    (out / "caption.txt").write_text(caption, encoding="utf-8")
    # a re-run replaces the day's unposted entry; a reel already posted that day stays in the log so its topic never repeats
    hist = [e for e in topics.load() if not (e["date"] == today and not e.get("posted"))]
    rk = reel.get("topic_ranking") or []
    hist.append({"date": today, "topic": reel["topic"], "pillar": reel["pillar"],
                 "viral_score": rk[0]["viral_score"] if rk else None, "posted": False, "instagram": ""})
    topics.save(hist[-365:])
    print("Done:", mp4, f"{timings[-1][1]:.1f}s")

if __name__ == "__main__":
    main()
