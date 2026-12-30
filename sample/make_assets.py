"""Voices and pictures for the acted-story sample. Skips anything already made. Uses only TTS models the daily reel does not use."""
import json, os, sys, time
from pathlib import Path
import soundfile as sf
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google.genai import types
from reelbot import tts, cartoon
import reelbot.gemini as G
from google import genai
G._client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(api_version="v1beta", timeout=60_000))   # a used-up voice model hangs, so give up fast
client = G.client

HERE = Path(__file__).parent
for d in ("art", "voice"): (HERE / d).mkdir(exist_ok=True)
JOB = sys.argv[1]   # "art" or "voice"; the two run side by side
req = json.load(open(HERE / "request.json", encoding="utf-8"))
def portrait(ref):
    p = HERE / "art" / f"{ref}.png"
    return Image.open(p if p.exists() else cartoon.ASSETS / "characters" / f"{ref}.jpg").convert("RGB")
def draw(job, seed=7, wrong=()):
    name, ref, size, text = job
    w, h = map(int, size.split("x"))
    tail = (" " + cartoon.NOW.format(setting="Kerala, India")) if name.startswith("bg_") else \
        " One person only, exactly two arms and two hands, correct anatomy, plain solid flat bright green background, no shadow. No text, no logos."
    fix = f" Avoid this mistake: {'; '.join(wrong)[:300]}." if wrong else ""
    im = cartoon._draw(cartoon.STYLE + text + fix + tail, [portrait(ref)] if ref else [], w, h, seed=seed)
    print("drew", name); return im
if JOB == "art":
    import anatomy
    jobs = {j[0]: j for j in req["art"]}; new = {}
    for name, job in jobs.items():
        if (HERE / "art" / f"{name}.png").exists(): continue
        im = cartoon._again(lambda: draw(job))
        # checked straight away, because later pictures of the same person copy this one
        good, _ = anatomy.settle({name: im}, lambda n, k, w: draw(jobs[n], 7 + 4 * k, w), client(),
                                 lambda n: portrait(jobs[n][1]) if jobs[n][1] else None, refs={name: portrait(job[1]) if job[1] else None}, asked={name: job[3]}) if any(j[1] == name for j in jobs.values()) else ({}, 0)
        if good: good[name].save(HERE / "art" / f"{name}.png")
        else: new[name] = im
    if new:                                     # the rest go in one request; the free tier counts requests
        good, _ = anatomy.settle(new, lambda n, k, w: draw(jobs[n], 7 + 4 * k, w), client(), lambda n: portrait(jobs[n][1]) if jobs[n][1] else None,
                                 refs={n: portrait(jobs[n][1]) if jobs[n][1] else None for n in new}, asked={n: jobs[n][3] for n in new})
        for n, im in good.items(): im.save(HERE / "art" / f"{n}.png")
MODELS = [os.environ["ONLY_MODEL"]] if os.environ.get("ONLY_MODEL") else ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"]
dead = set()
def line(job):
    i, who, text = job
    out = HERE / "voice" / f"{i}.wav"
    if out.exists(): return
    voice, style = req["styles"].get(f"{who}:{i}", req["styles"][who])
    for m in MODELS:
        for k in range(2):
            if m in dead: break
            try:
                a = tts.trim_silence(tts._via_interactions(client(), m, text, voice, style))
                if out.exists(): return
                sf.write(out, a, tts.SR); print("voice", i, who, m, round(len(a) / tts.SR, 1)); return
            except Exception as e:
                print("voice failed", i, m, str(e)[:250])
                if "PerDay" in str(e) or "404" in str(e): dead.add(m)
                else: time.sleep(20)
if JOB == "voice":
    from concurrent.futures import ThreadPoolExecutor
    client()
    with ThreadPoolExecutor(3) as ex: list(ex.map(line, req["lines"]))
heard = HERE / "heard.txt"
takes = sorted((HERE / "voice").glob("*.wav"))
if JOB == "listen" and takes and not heard.exists():
    parts = ["Transcribe each numbered Malayalam clip exactly as spoken, in Malayalam script (English words in English). Do not correct anything. One line per clip: number, words, then in brackets the speaker's emotion."]
    for t in takes: parts += [t.stem, types.Part.from_bytes(data=t.read_bytes(), mime_type="audio/wav")]
    for m in ("gemini-3-flash-preview", "gemini-flash-lite-latest"):
        try:
            heard.write_text(client().models.generate_content(model=m, contents=parts).text, encoding="utf-8"); break
        except Exception as e: print("listen failed", m, str(e)[:200])
