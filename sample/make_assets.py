"""Voices and pictures for the acted-story sample. Skips anything already made. Uses only TTS models the daily reel does not use."""
import json, os, sys, time
from pathlib import Path
import soundfile as sf
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google.genai import types
from reelbot import tts, cartoon
from reelbot.gemini import client

HERE = Path(__file__).parent
for d in ("art", "voice"): (HERE / d).mkdir(exist_ok=True)
JOB = sys.argv[1]   # "art" or "voice"; the two run side by side
req = json.load(open(HERE / "request.json", encoding="utf-8"))
for name, ref, size, text in (req["art"] if JOB == "art" else []):
    out = HERE / "art" / f"{name}.png"
    if out.exists(): continue
    w, h = map(int, size.split("x"))
    refs = []
    if ref:
        p = HERE / "art" / f"{ref}.png"
        refs = [Image.open(p if p.exists() else cartoon.ASSETS / "characters" / f"{ref}.jpg").convert("RGB")]
    tail = (" " + cartoon.NOW.format(setting="Kerala, India")) if name.startswith("bg_") else \
        " One person only, correct anatomy, plain solid flat bright green background, no shadow. No text, no logos."
    try:
        cartoon._draw(cartoon.STYLE + text + tail, refs, w, h, seed=req.get("seeds", {}).get(name, 7)).save(out)
        print("drew", name)
    except Exception as e:
        print("picture failed", name, str(e)[:300])
MODELS = ["gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"]
dead = set()
for i, who, text in (req["lines"] if JOB == "voice" else []):
    out = HERE / "voice" / f"{i}.wav"
    if out.exists(): continue
    voice, style = req["styles"].get(f"{who}:{i}", req["styles"][who])
    done = False
    for m in MODELS:
        for k in range(3):
            if done or m in dead: break
            try:
                a = tts.trim_silence(tts._via_interactions(client(), m, text, voice, style))
                sf.write(out, a, tts.SR); done = True; print("voice", i, who, m, round(len(a) / tts.SR, 1))
            except Exception as e:
                print("voice failed", i, m, str(e)[:250])
                if "PerDay" in str(e) or "404" in str(e): dead.add(m)
                else: time.sleep(25)
    time.sleep(8)
heard = HERE / "heard.txt"
takes = sorted((HERE / "voice").glob("*.wav"))
if JOB == "voice" and takes and not heard.exists():
    parts = ["Transcribe each numbered Malayalam clip exactly as spoken, in Malayalam script (English words in English). Do not correct anything. One line per clip: number, words, then in brackets the speaker's emotion."]
    for t in takes: parts += [t.stem, types.Part.from_bytes(data=t.read_bytes(), mime_type="audio/wav")]
    for m in ("gemini-3-flash-preview", "gemini-flash-lite-latest"):
        try:
            heard.write_text(client().models.generate_content(model=m, contents=parts).text, encoding="utf-8"); break
        except Exception as e: print("listen failed", m, str(e)[:200])
