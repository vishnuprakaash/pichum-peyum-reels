"""A short sample of the cartoon top half, on a new story, sent only to Vishnu's Telegram. Nothing is posted or saved."""
import os
from pathlib import Path
from . import script_gen, tts, video, realpics, telegram, topics
from .make import sync_captions

def main():
    date = os.getenv("REEL_DATE", "2026-12-24")
    out = Path("out") / "sample"; out.mkdir(parents=True, exist_ok=True)
    realpics.portrait(realpics.CAST["Unni"])   # fail early if the token or model is refused
    print("Cloudflare token works")
    # the topic of the earlier samples counts as used, so this one is a different story (nothing is committed)
    topics.save(topics.load() + [{"date": date, "topic": t, "pillar": "Other live issue", "viral_score": None,
                                  "posted": False, "instagram": ""} for t in (
        "New liquor policy mandates bars to ensure drunk customers do not drive",
        "Achan breaks tech stereotype by adopting digital payments to track micro-expenses instead of keeping cash hidden")])
    reel = script_gen.make_script(date)
    scenes = reel["scenes"] = reel["scenes"][:4]                                # about 20 to 25 seconds
    print("Topic:", reel["topic"])
    narration, timings = tts.narrate(scenes, str(out))
    captions = sync_captions(reel, narration, timings)
    beats, looks, places, setting = realpics.plan(reel, captions)
    print("  setting:", setting)
    views = {}
    for n, look in places.items():
        print(f"  place {n}: {look}")
        views[n] = realpics.view(look, setting)
        views[n].save(out / f"place_{len(views)}.jpg")
    portraits = {}
    for n, look in looks.items():
        print(f"  person {n}: {look}")
        portraits[n] = realpics.portrait(look)
        portraits[n].save(out / f"person_{len(portraits)}.jpg")
    pictures = []
    for k, b in enumerate(beats):
        print(f"  {b['start']:5.1f}s {b['text']}\n         {b['place']} {b['who']} {b['scene_text']}")
        pictures.append(realpics.picture(b, portraits, looks, views, setting))
        pictures[-1].save(out / f"pic_{k:02d}.jpg")
    mp4 = video.build(scenes, timings, narration, str(out / "sample.mp4"), str(out / "build"), date=date,
                      captions=captions, top=realpics.Top(beats, pictures))
    msg = telegram.send_reel(mp4, f"SAMPLE ONLY, not posted. Cartoon pictures in the top half, same characters and places throughout. New story: {reel['topic']}")
    print("Sent to Telegram, message", msg)

if __name__ == "__main__":
    main()
