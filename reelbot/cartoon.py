"""Split screen: a cartoon picture of what is being said in the top half, the characters below (look approved by Vishnu,
2026-12-23). Gemini writes one frame per spoken beat; Cloudflare Workers AI (free daily allowance) draws them with
FLUX.2 klein, which takes reference pictures: each person is drawn once as a portrait and each place once as an empty
view, and those are handed to every frame that uses them, so people and places stay the same. The reel's own cast
portraits are kept in assets/characters and reused every day. The setting is Kerala unless the story is elsewhere."""
import base64, io, json, os, time
from typing import List
import requests
from google.genai import types
from PIL import Image
from pydantic import BaseModel, Field
from .config import ASSETS
from .gemini import generate

W, PH = 1080, 960
MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
MIN_BEAT = 3.0                       # seconds a picture stays up; fewer pictures, so there is free allowance left for redraws
TIME_LIMIT = 16 * 60                 # drawing longer than this gives up, so the daily reel still goes out on time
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

def beats_of(captions):
    """Group the timed caption chunks into beats of about 2 to 4 seconds that never cross a scene."""
    out = []
    for si, s, e, c in captions:
        if out and out[-1]["scene"] == si and out[-1]["end"] - out[-1]["start"] < MIN_BEAT:
            out[-1]["end"] = e; out[-1]["text"] += " " + c
        else:
            out.append({"scene": si, "start": s, "end": e, "text": c})
    merged = []
    for b in out:                      # a short leftover joins the beat before it
        if merged and merged[-1]["scene"] == b["scene"] and b["end"] - b["start"] < 1.2:
            merged[-1]["end"] = b["end"]; merged[-1]["text"] += " " + b["text"]
        else:
            merged.append(b)
    return merged

class Person(BaseModel):
    name: str = Field(description="Short id, e.g. 'milk seller'.")
    look: str = Field(description="Age, build, skin, hair, face and present-day clothes with colours, 20 to 35 words.")

class Place(BaseModel):
    name: str = Field(description="Short id, e.g. 'tea shop'.")
    look: str = Field(description="What the place looks like: layout, wall and floor colours, main furniture and objects, time of day. 25 to 45 words. No people.")

class Shot(BaseModel):
    i: int = Field(description="Beat number as given.")
    who: List[str] = Field(description="Names of the people visible, at most 2, the main one first. Empty if nobody.")
    place: str = Field(description="Name of the place from `places` where this frame happens.")
    scene: str = Field(description="The action and objects, 20 to 45 words, referring to people by name; do not describe their looks or re-describe the place.")
    vehicle: str = Field(default="", description="Empty, or the one kind of vehicle that must be in this frame, e.g. 'autorickshaw'.")

class Shots(BaseModel):
    setting: str = Field(description="Where the story happens, e.g. 'Kerala, India' (the default) or the other city or country the story is really set in.")
    places: List[Place] = Field(description="The places used, 1 to 4. Reuse a place whenever the action is in the same spot.")
    others: List[Person] = Field(description="People who appear in the frames and are not in the cast list. At most 2.")
    shots: List[Shot]

def plan(reel, captions):
    """(beats, looks, places, setting): beats carry 'who', 'place' and 'scene_text'; looks and places map names to descriptions."""
    beats = beats_of(captions)
    last = len(reel["scenes"]) - 1
    closing = [b for b in beats if b["scene"] == last] if last > 0 else []
    beats = beats[:len(beats) - len(closing)]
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
- Use cast members where the story is about them; add at most 2 other people in `others`, each with a very distinctive fixed look (age, hair, moustache or not, exact shirt colour) so they can be told apart.
- KEEP EVERY FRAME SIMPLE, the artist cannot draw complicated ones: at most 2 people; one plain action (standing, sitting on a normal seat, walking, holding one object). Close-ups of one face, or of hands with one object, are good.
- Vehicles: fill `vehicle` only when the line needs one, else leave it empty. At most one. People always stand on the ground BESIDE it, a step away: never sitting on it, inside it, driving, leaning into or touching it. A driver is shown standing next to their vehicle.
- `scene` describes only what is visible. No quoted words, nobody "saying" or "explaining", no signs, screens with writing, meter readings or documents to read.
- Never a real identifiable person, politician, party, brand or deity. No children in danger, no blood, no weapons.
- Avoid anything that needs readable writing."""
    r = generate(prompt, types.GenerateContentConfig(response_mime_type="application/json", response_schema=Shots, temperature=0.4),
                 what="picture planning")
    got = r.parsed if isinstance(r.parsed, Shots) else Shots.model_validate_json(r.text)
    looks = {**{p.name: p.look for p in got.others}, **CAST}
    places = {p.name: p.look for p in got.places}
    shots = {s.i: s for s in got.shots}
    if not places or sum(i in shots for i in range(len(beats))) < 0.8 * len(beats):
        raise RuntimeError("picture plan is incomplete")
    prev = next(shots[i] for i in range(len(beats)) if i in shots)
    for i, b in enumerate(beats):          # an odd missed beat repeats its neighbour
        prev = shot = shots.get(i, prev)
        b["who"] = [n for n in shot.who if n in looks][:2]
        b["vehicle"] = shot.vehicle.strip().lower()
        b["scene_text"] = shot.scene
        b["place"] = shot.place if shot.place in places else next(iter(places))
    used = {n for b in beats for n in b["who"]}
    for k, b in enumerate(closing):        # the sign-off replays the story, spread from start to end
        src = beats[k * (len(beats) - 1) // max(len(closing) - 1, 1)]
        b.update(who=src["who"], vehicle=src["vehicle"], place=src["place"], scene_text=src["scene_text"], replay=beats.index(src))
    return beats + closing, {n: looks[n] for n in used}, {b["place"]: places[b["place"]] for b in beats}, got.setting

def _draw(prompt, refs=(), width=1024, height=912, seed=7):
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID'].strip()}/ai/run/{MODEL}"
    form = [("prompt", (None, prompt[:2040])), ("width", (None, str(width))), ("height", (None, str(height))), ("seed", (None, str(seed)))]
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
    return _draw(f"{STYLE}Background reference: {look} In {setting}. Empty: no people and no vehicles of any kind, open ground or floor in the middle, eye-level wide view. " + NOW.format(setting=setting))

def vehicle_view(kind, setting):
    return _draw(f"{STYLE}Vehicle reference: one ordinary {kind} as seen in {setting}, whole and complete, side three-quarter view, "
                 "parked and empty, no people, plain light background. No text, no logos.")

def picture(shot, portraits, looks, views, vehicles, setting, seed=7, avoid=""):
    who, kind = shot["who"], shot["vehicle"]
    cast = " ".join(f"{n} is the person in image {k}: {looks[n]}." for k, n in enumerate(who, 1))
    keep = (" Draw each of them with exactly the same face, hairstyle, body and clothes as in their reference image, "
            "in a new pose inside this scene. Exactly " + ("one person" if len(who) == 1 else "two people") + " in the picture.") if who else ""
    place = (" The place is the one in image 0: keep its walls, floor, furniture, objects and colours the same, "
             "only the camera may move closer.")
    ride = (f" Exactly one {kind}, the one in image {len(who) + 1}, whole, on the ground, at true life size: an adult is about as tall as "
            "a car or autorickshaw roof. Anyone here stands on the ground beside it, clearly apart, not touching it, not on it, not inside it."
            if kind else " No vehicles.")
    fix = f" Avoid this mistake: {avoid}." if avoid else ""
    return _draw(f"{STYLE}{shot['scene_text']}{ride}{place} {cast}{keep}{fix} Correct anatomy, natural proportions. {NOW.format(setting=setting)}",
                 [views[shot["place"]]] + [portraits[n] for n in who] + ([vehicles[kind]] if kind else []), seed=seed)

class Verdict(BaseModel):
    i: int
    ok: bool
    problem: str

class Verdicts(BaseModel):
    pictures: List[Verdict]

def inspect(beats, pictures, portraits, looks):
    """Gemini looks at the pictures, all in one request (the free tier counts requests). Returns {beat: what is wrong}."""
    def small(im):
        im = im.copy(); im.thumbnail((512, 512), Image.LANCZOS); return im
    contents = ["""You are the strict quality checker for the cartoon frames of a short reel. First come reference drawings of the characters, then numbered frames.
Set ok=false if ANY of these is visible: a person fused or overlapping impossibly with a vehicle, furniture or another person; missing, extra, floating or see-through limbs or bodies; arms or legs growing out of a vehicle; a person on top of or on the bonnet of a car or autorickshaw; a broken, half-built or mixed-up vehicle; people clearly too big or too small for the vehicles and things around them; a speech bubble, or any letters or garbled writing; a named character whose face, hair or clothes clearly differ from the reference; more people than described in the foreground; a picture that does not fit its description. In `problem` say in a few words what is wrong. Judge every frame."""]
    for n in sorted({n for k in pictures for n in beats[k]["who"]}):
        contents += [f"Reference of {n}: {looks[n]}", small(portraits[n])]
    for k, im in pictures.items():
        contents += [f"Frame {k}. Characters: {', '.join(beats[k]['who']) or 'none'}. Description: {beats[k]['scene_text']}", small(im)]
    r = generate(contents, types.GenerateContentConfig(response_mime_type="application/json", response_schema=Verdicts, temperature=0.0),
                 what="picture check")
    got = r.parsed if isinstance(r.parsed, Verdicts) else Verdicts.model_validate_json(r.text)
    if not set(pictures) <= {v.i for v in got.pictures}:
        raise RuntimeError("picture check skipped some frames")
    return {v.i: v.problem for v in got.pictures if v.i in pictures and not v.ok}

def _again(fn, tries=3):
    for k in range(tries):
        try:
            return fn()
        except Exception as e:
            print(f"   picture failed (try {k + 1}/{tries}): {str(e)[:200]}")
            if k == tries - 1:
                raise
            time.sleep(10 * (k + 1))

def build(reel, captions):
    """Plan and draw the whole top half. Raises if it cannot be done well, and the reel then goes out full screen."""
    began = time.time()
    def in_time():
        if time.time() - began > TIME_LIMIT:
            raise RuntimeError("drawing the pictures took too long")
    beats, looks, places, setting = plan(reel, captions)
    portraits, views = {}, {}
    for name, look in looks.items():
        in_time()
        saved = ASSETS / "characters" / f"{name}.jpg"
        if name in CAST and saved.exists():
            portraits[name] = Image.open(saved).convert("RGB")
            continue
        portraits[name] = _again(lambda: portrait(look))
        if name in CAST:
            saved.parent.mkdir(parents=True, exist_ok=True); portraits[name].save(saved, quality=92)
    for name, look in places.items():
        in_time(); views[name] = _again(lambda: view(look, setting))
    vehicles = {}
    for kind in sorted({b["vehicle"] for b in beats if b["vehicle"]}):
        in_time(); vehicles[kind] = _again(lambda: vehicle_view(kind, setting))
    def make_one(k, seed=7, avoid=""):
        in_time()
        return _again(lambda: picture(beats[k], portraits, looks, views, vehicles, setting, seed, avoid))
    drawn = {}
    for k, b in enumerate(beats):
        if "replay" not in b:
            print(f"   {b['start']:5.1f}s {b['place']} {b['who']} {b['vehicle']}: {b['scene_text']}")
            drawn[k] = make_one(k)
    bad = inspect(beats, drawn, portraits, looks)
    for seed in (11, 23):                  # draw the rejected ones again, then look again
        if not bad:
            break
        for k, why in bad.items():
            print(f"   frame {k} rejected: {why}")
            drawn[k] = make_one(k, seed, why)
        bad = inspect(beats, {k: drawn[k] for k in bad}, portraits, looks)
    if len(bad) > len(drawn) // 4:
        raise RuntimeError(f"{len(bad)} of {len(drawn)} pictures still failed the check")
    for k in bad:                          # never show a broken picture: hold a good one from the same place
        near = sorted((j for j in drawn if j not in bad and beats[j]["place"] == beats[k]["place"]), key=lambda j: abs(j - k))
        print(f"   frame {k} still wrong ({bad[k]}), replaced")
        drawn[k] = drawn[near[0]] if near else views[beats[k]["place"]]
    pictures = [drawn[b.get("replay", k)] for k, b in enumerate(beats)]
    reel["pictures"] = [{k: b[k] for k in ("start", "place", "who", "vehicle", "scene_text")} for b in beats]
    return Top(beats, pictures)

class Top:
    """frame(t) gives the top half at time t."""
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
