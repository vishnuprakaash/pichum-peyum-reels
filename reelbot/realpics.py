"""Cartoon-picture top half (sample only, not used in daily reels): Gemini writes one photo description per spoken beat,
Cloudflare Workers AI (free daily allowance) turns each into a picture, and each picture moves gently while it is up."""
import base64, io, json, math, os
from typing import List
import requests
from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field
from .gemini import generate
from .split import beats_of

W, PH = 1080, 960
MODEL = "@cf/black-forest-labs/flux-1-schnell"
STYLE = (" Colourful 2D cartoon illustration, clean bold outlines, flat cel shading, expressive faces and gestures, "
         "warm Kerala setting and clothes, one consistent comic style, no text, no speech bubbles, no logos, no watermark.")

class Shot(BaseModel):
    i: int = Field(description="Beat number as given.")
    prompt: str = Field(description="English description of one cartoon frame showing exactly what is being said in this beat.")

class Shots(BaseModel):
    shots: List[Shot]

def plan(reel, captions):
    beats = beats_of(captions)
    listing = "\n".join(f"{i}: \"{b['text']}\"  (meaning of the whole line: {reel['scenes'][b['scene']]['line_en']})" for i, b in enumerate(beats))
    prompt = f"""A Malayalam reel tells a true everyday story. The top half of the screen shows a cartoon picture of what is being said.

STORY: {json.dumps(reel.get('story_plan'), ensure_ascii=False)}

BEATS:
{listing}

For EVERY beat write one cartoon frame description of 25 to 50 words. Describe only the content, not the art style.
- A viewer with the sound off must recognise what is happening: name the concrete people, the action, the objects and the real kind of place in Kerala.
- Show the literal thing being said, never a symbol or metaphor.
- Each description stands alone: repeat the look of a recurring person or place (age, clothes, colours) word for word so they stay the same.
- Never name or depict a real identifiable person, politician, party, brand, or deity. No children in danger, no blood, no weapons.
- Avoid anything that needs readable writing (signs, screens, documents seen up close): image tools draw letters badly."""
    r = generate(prompt, types.GenerateContentConfig(response_mime_type="application/json", response_schema=Shots, temperature=0.5),
                 what="picture planning")
    got = {s.i: s.prompt for s in (r.parsed if isinstance(r.parsed, Shots) else Shots.model_validate_json(r.text)).shots}
    for i, b in enumerate(beats):
        b["prompt"] = got[i]           # a missing beat fails loudly
    return beats

def picture(prompt):
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID'].strip()}/ai/run/{MODEL}"
    r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN'].strip()}"},
                      json={"prompt": (prompt + STYLE)[:2040], "steps": 8}, timeout=120)
    if not r.ok:
        raise RuntimeError(f"Cloudflare refused the picture: HTTP {r.status_code} {r.text[:300]}")
    return Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB")

class Top:
    """Same interface as split.Top: frame(t) gives the top half at time t."""
    def __init__(self, beats, pictures):
        self.beats = beats
        self.pics = [p.resize((W, W), Image.LANCZOS) for p in pictures]
        self.at = 0

    def _draw(self, k, t):
        b = self.beats[k]
        end = self.beats[k + 1]["start"] if k + 1 < len(self.beats) else b["end"]
        p = min(max((t - b["start"]) / max(end - b["start"], 0.5), 0.0), 1.0)
        z = 1.0 + 0.10 * (p if k % 2 == 0 else 1 - p)        # slow push in, then pull out
        cw, ch = W / z, PH / z
        x0 = (W - cw) * (0.5 + (0.3 if k % 4 < 2 else -0.3) * (p - 0.5))
        y0 = (W - ch) * 0.45
        return self.pics[k].resize((W, PH), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))

    def frame(self, t):
        while self.at + 1 < len(self.beats) and self.beats[self.at + 1]["start"] <= t:
            self.at += 1
        k = self.at
        img, dt = self._draw(k, t), t - self.beats[k]["start"]
        if k and dt < 0.3:
            img = Image.blend(self._draw(k - 1, t), img, max(dt, 0) / 0.3)
        return img
