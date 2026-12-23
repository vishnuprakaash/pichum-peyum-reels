"""A short sample of the cartoon top half, on a new story, sent only to Vishnu's Telegram. Nothing is posted or saved."""
import os
from pathlib import Path
from . import script_gen, tts, video, realpics, telegram, topics
from .make import sync_captions

def main():
    date = os.getenv("REEL_DATE", "2026-12-24")
    out = Path("out") / "sample"; out.mkdir(parents=True, exist_ok=True)
    realpics.picture("A glass of tea on a wooden table at a Kerala tea shop.")   # fail early if the token is wrong
    print("Cloudflare token works")
    # the topic of the earlier samples counts as used, so this one is a different story (nothing is committed)
    topics.save(topics.load() + [{"date": date, "topic": "New liquor policy mandates bars to ensure drunk customers do not drive",
                                  "pillar": "Other live issue", "viral_score": None, "posted": False, "instagram": ""}])
    reel = script_gen.make_script(date)
    scenes = reel["scenes"] = reel["scenes"][:4]                                # about 20 to 25 seconds
    print("Topic:", reel["topic"])
    narration, timings = tts.narrate(scenes, str(out))
    captions = sync_captions(reel, narration, timings)
    beats = realpics.plan(reel, captions)
    pictures = []
    for k, b in enumerate(beats):
        print(f"  {b['start']:5.1f}s {b['text']}\n         {b['prompt']}")
        pictures.append(realpics.picture(b["prompt"]))
        pictures[-1].save(out / f"pic_{k:02d}.jpg")
    mp4 = video.build(scenes, timings, narration, str(out / "sample.mp4"), str(out / "build"), date=date,
                      captions=captions, top=realpics.Top(beats, pictures))
    msg = telegram.send_reel(mp4, f"SAMPLE ONLY, not posted. Cartoon AI pictures in the top half. New story: {reel['topic']}")
    print("Sent to Telegram, message", msg)

if __name__ == "__main__":
    main()
