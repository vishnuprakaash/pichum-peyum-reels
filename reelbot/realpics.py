"""Cartoon-picture top half (sample only, not used in daily reels). Gemini writes one frame per spoken beat; Cloudflare
Workers AI (free daily allowance) draws them with FLUX.2 klein, which takes reference pictures: each recurring person is
drawn once as a portrait and each recurring place once as an empty view; those pictures are handed to every frame that
uses them, so people and places stay the same. The setting is Kerala unless the story happens elsewhere."""
import base64, io, json, os
from typing import List
import requests
from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field
from .gemini import generate
from .split import beats_of

W, PH = 1080, 960
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
STYLE = ("Modern 2D cartoon illustration, clean bold outlines, flat cel shading, bright natural colours. ")
NOW = ("Present day, 2026: current architecture, smartphones, modern vehicles and everyday clothes of {setting}. "
       "Nothing old-fashioned. No text, no speech bubbles, no logos, no watermark.")

# The reel's own cast, described to match the characters drawn in the bottom half, in clothes people wear today.
CAST = {
    "Unni": "a 29-year-old Malayali man, medium-brown skin, messy black hair, rectangular black glasses, light stubble, blue checked casual shirt, dark jeans",
    "Ammamma": "a 72-year-old Malayali grandmother, medium-brown skin, white hair in a bun, round glasses, cream kerala saree with a golden border",
    "Achan": "a 62-year-old Malayali man, medium-brown skin, bald on top with grey hair at the sides, thick grey moustache, plain white collared shirt, grey trousers",
    "Amma": "a 55-year-old Malayali woman, medium-brown skin, long black plaited hair, red churidar with a mustard yellow dupatta",
    "Appu": "a 23-year-old Malayali man, medium-brown skin, gelled black hair, clean shaven, dark grey hoodie with orange drawstrings, wireless earbuds, jeans",
    "Sasi": "a heavy-built 50-year-old Malayali tea shop owner, brown skin, short black hair, big black moustache, beige half-sleeve shirt, red towel on his shoulder",
    "Reshma": "a 28-year-old Malayali woman, medium-brown skin, black hair tied back, teal jacket over a white top, jeans",
}

class Person(BaseModel):
    name: str = Field(description="Short id, e.g. 'milk seller'.")
    look: str = Field(description="Age, build, skin, hair, face and present-day clothes with colours, 20 to 35 words.")

class Place(BaseModel):
    name: str = Field(description="Short id, e.g. 'tea shop'.")
    look: str = Field(description="What the place looks like: layout, wall and floor colours, main furniture and objects, time of day. 25 to 45 words. No people.")

class Shot(BaseModel):
    i: int = Field(description="Beat number as given.")
    who: List[str] = Field(description="Names of the people visible, at most 3, the main one first. Empty if nobody.")
    place: str = Field(description="Name of the place from `places` where this frame happens.")
    scene: str = Field(description="The action and objects, 20 to 45 words, referring to people by name; do not describe their looks or re-describe the place.")

class Shots(BaseModel):
    setting: str = Field(description="Where the story happens, e.g. 'Kerala, India' (the default) or the other city or country the story is really set in.")
    places: List[Place] = Field(description="The places used, 1 to 4. Reuse a place whenever the action is in the same spot.")
    others: List[Person] = Field(description="People who appear in the frames and are not in the cast list. At most 2.")
    shots: List[Shot]

def plan(reel, captions):
    """(beats, looks, places, setting): beats carry 'who', 'place' and 'scene_text'; looks and places map names to descriptions."""
    beats = beats_of(captions)
    listing = "\n".join(f"{i}: \"{b['text']}\"  (meaning of the whole line: {reel['scenes'][b['scene']]['line_en']})" for i, b in enumerate(beats))
    prompt = f"""A Malayalam reel tells a true everyday story. The top half of the screen shows a cartoon picture of what is being said.

STORY: {json.dumps(reel.get('story_plan'), ensure_ascii=False)}

CAST (their looks are already fixed): {", ".join(CAST)}. Unni is the narrator.

BEATS:
{listing}

For EVERY beat describe one cartoon frame.
- A viewer with the sound off must recognise what is happening: concrete people, action, objects and a real kind of place.
- Set it in present-day Kerala unless the story clearly happens elsewhere; then the people, clothes and places match that setting.
- Show the literal thing being said, never a symbol or metaphor. Use as few places as the story needs and reuse them.
- Use cast members where the story is about them; add at most 2 other people in `others`.
- Never a real identifiable person, politician, party, brand or deity. No children in danger, no blood, no weapons.
- Avoid anything that needs readable writing."""
    r = generate(prompt, types.GenerateContentConfig(response_mime_type="application/json", response_schema=Shots, temperature=0.4),
                 what="picture planning")
    got = r.parsed if isinstance(r.parsed, Shots) else Shots.model_validate_json(r.text)
    looks = {**{p.name: p.look for p in got.others}, **CAST}
    shots = {s.i: s for s in got.shots}
    for i, b in enumerate(beats):          # a missing beat fails loudly
        b["who"] = [n for n in shots[i].who if n in looks][:3]
        b["scene_text"] = shots[i].scene
        b["place"] = shots[i].place
    places = {p.name: p.look for p in got.places}
    used = {n for b in beats for n in b["who"]}
    return beats, {n: looks[n] for n in used}, {b["place"]: places[b["place"]] for b in beats}, got.setting

def _draw(prompt, refs=(), width=1024, height=912):
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID'].strip()}/ai/run/{MODEL}"
    form = [("prompt", (None, prompt[:2040])), ("width", (None, str(width))), ("height", (None, str(height))), ("seed", (None, "7"))]
    for k, im in enumerate(refs):
        small = im.copy(); small.thumbnail((500, 500), Image.LANCZOS)      # references must be under 512 px
        buf = io.BytesIO(); small.save(buf, "PNG")
        form.append((f"input_image_{k}", (f"ref{k}.png", buf.getvalue(), "image/png")))
    r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN'].strip()}"}, files=form, timeout=180)
    if not r.ok:
        raise RuntimeError(f"Cloudflare refused the picture: HTTP {r.status_code} {r.text[:300]}")
    data = r.content if r.headers.get("content-type", "").startswith("image/") else base64.b64decode(r.json()["result"]["image"])
    return Image.open(io.BytesIO(data)).convert("RGB")

def portrait(look):
    return _draw(f"{STYLE}Character reference: {look}. One person only, facing the viewer, head to knees, plain light background, "
                 "friendly neutral expression. No text.", width=768, height=1024)

def view(look, setting):
    return _draw(f"{STYLE}Background reference: {look} In {setting}. Empty, no people, eye-level wide view. " + NOW.format(setting=setting))

def picture(shot, portraits, looks, views, setting):
    who = shot["who"]
    cast = " ".join(f"{n} is the person in image {k}: {looks[n]}." for k, n in enumerate(who, 1))
    keep = (" Draw each of them with exactly the same face, hairstyle, body and clothes as in their reference image, "
            "in a new pose inside this scene. Do not add other main people.") if who else ""
    place = (" The place is the one in image 0: keep its walls, floor, furniture, objects and colours the same, "
             "only the camera may move closer.")
    return _draw(f"{STYLE}{shot['scene_text']}{place} {cast}{keep} {NOW.format(setting=setting)}",
                 [views[shot["place"]]] + [portraits[n] for n in who])

class Top:
    """Same interface as split.Top: frame(t) gives the top half at time t."""
    def __init__(self, beats, pictures):
        self.beats = beats
        self.pics = [p.resize((W, PH), Image.LANCZOS) for p in pictures]
        self.at = 0

    def _draw(self, k, t):
        b = self.beats[k]
        end = self.beats[k + 1]["start"] if k + 1 < len(self.beats) else b["end"]
        p = min(max((t - b["start"]) / max(end - b["start"], 0.5), 0.0), 1.0)
        z = 1.0 + 0.08 * (p if k % 2 == 0 else 1 - p)        # slow push in, then pull out
        cw, ch = W / z, PH / z
        x0, y0 = (W - cw) * (0.5 + (0.3 if k % 4 < 2 else -0.3) * (p - 0.5)), (PH - ch) * 0.45
        return self.pics[k].resize((W, PH), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))

    def frame(self, t):
        while self.at + 1 < len(self.beats) and self.beats[self.at + 1]["start"] <= t:
            self.at += 1
        k = self.at
        img, dt = self._draw(k, t), t - self.beats[k]["start"]
        if k and dt < 0.3:
            img = Image.blend(self._draw(k - 1, t), img, max(dt, 0) / 0.3)
        return img
