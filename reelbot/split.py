"""Split screen: the top half shows a small animated scene of what is being said right now; the characters stay below.
Gemini (free tier) plans one scene per spoken beat from this story's own words; this file draws it. Objects are Google's
free Noto emoji artwork (thousands of drawings, Apache 2.0) plus our own rupee notes, bills, phones, boards and buses.
Anything that goes wrong here raises, and make.py then builds the reel in the full-screen layout instead."""
import base64, functools, hashlib, io, json, math, random, re, tarfile
from typing import List, Literal
import requests, resvg_py
from google.genai import types
from PIL import Image, ImageDraw, ImageFilter
from pydantic import BaseModel, Field
from . import puppets as P
from .config import TEXT_MODEL
from .cover import _text
from .gemini import client, retry

W, PH = 1080, 960            # one half of the 1080x1920 reel
GROUND = 800                 # where vehicles, buildings and furniture stand
TOP, BOTTOM = 190, 740       # item centres stay between the watermark and the number sticker
MIN_BEAT = 2.2               # seconds a scene stays up, at least
INK = P.OUT
SIZES = {"small": 150, "medium": 230, "large": 330, "huge": 450}
OWN = ("rupee_note", "rupee_coin", "bill", "phone", "board", "newspaper", "speech_bubble", "chaya", "kerala_bus")

# emoji that show dollars, yen or euros become rupees
RUPEES = {**{c: "rupee_note" for c in "💵💴💶💷💸"}, "💰": "rupee_coin", "💲": "rupee_coin", "🏦": "🏛️"}

Place = Literal["street", "highway", "village", "beach", "city", "sky", "home", "kitchen", "shop", "office", "bank",
                "court", "hospital", "school", "station", "hall", "plain"]

class Item(BaseModel):
    what: str = Field(description="ONE emoji character for any object, animal, vehicle, building, person or symbol; or one of our own drawings: "
                      + ", ".join(OWN) + "; or person:<Unni|Ammamma|Achan|Amma|Appu|Sasi|Reshma>.")
    label: str = Field(description="Text written on a rupee_note, bill, phone, board, newspaper, speech_bubble or kerala_bus: max 14 characters. Empty for everything else.")
    expression: Literal["neutral", "deadpan", "smile", "shocked", "annoyed", "sad", "excited"] = Field(description="Only used for person:<name>.")
    x: int = Field(description="Centre, 0 = left edge, 100 = right edge.")
    y: int = Field(description="Centre, 0 = top, 100 = bottom. Ignored if on_ground.")
    on_ground: bool = Field(description="True for things that stand on the ground: vehicles, buildings, furniture, animals.")
    size: Literal["small", "medium", "large", "huge"]
    count: int = Field(description="1 normally; 2 to 6 draws a small cluster (a queue, a pile, many notes).")
    motion: Literal["still", "bounce", "shake", "spin", "float", "pulse", "drop"]
    to_x: int = Field(description="Where it travels to during the beat (0-100, or -30 / 130 to leave the frame). Same as x if it stays.")
    to_y: int = Field(description="Same for y.")

class Beat(BaseModel):
    i: int = Field(description="Beat number as given.")
    idea: str = Field(description="In a few English words: what this picture shows happening.")
    place: Place
    light: Literal["morning", "day", "evening", "night", "rain"]
    items: List[Item] = Field(description="1 to 5 items, the most important first.")

class Plan(BaseModel):
    beats: List[Beat]

# ---------- planning ----------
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

def _ask(reel, beats, note=""):
    listing = "\n".join(f"{i}: \"{b['text']}\"  (from the line: {reel['scenes'][b['scene']]['line_en']})" for i, b in enumerate(beats))
    prompt = f"""You are the storyboard artist of a Malayalam satire reel. The screen is split: the characters talk in the bottom half, and the TOP
half (a wide 1080x960 picture) shows a simple animated scene of exactly what is being said at that moment. Plan the top half.

STORY: {json.dumps(reel['story_plan'], ensure_ascii=False)}

BEATS (each is on screen for 2 to 4 seconds while these words are spoken):
{listing}

Return one entry for EVERY beat, in order.
- Someone watching with the sound off should follow the story from the top half. Show the action, not a symbol for the topic: if the words say the
  ticket price tripled, notes fly from a wallet into a bus; if he goes home, the bus drives to a house. Show who does what to whom.
- Draw what THESE words say, not the whole story again. Every beat needs a visibly different picture: change the objects, the place, the size and the arrangement.
  Do not use the same main object in more than 2 beats, and do not keep the same place for more than 2 beats in a row. Use concrete, specific objects, not generic ones like a light bulb or a question mark.
- Consecutive beats of the same moment may carry one object over, so that it moves on from where it was.
- Composition: one big main item, and smaller ones around it that do not cover it. Leave space between items. Use travel (to_x, to_y) for anything that
  drives, falls, flies, is paid or handed over; at least half of the beats need something travelling. Emoji vehicles face LEFT, so they travel to the left; kerala_bus faces right and travels right.
- Put a person:<name> in only when the words are about that cast member, and in at most a third of the beats.
- Labels: only names and numbers that are in the story, spelled exactly the same. Never invent a price, a brand or a name. Prefer a number or one short word.
- Stay kind and neutral: no religious symbols, no party symbols or flags, no blood, weapons or dead people.
{note}"""
    r = retry(lambda: client().models.generate_content(
        model=TEXT_MODEL, contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=Plan, temperature=0.8)),
        what="scene planning")
    return (r.parsed if isinstance(r.parsed, Plan) else Plan.model_validate_json(r.text)).model_dump()["beats"]

def _usable(planned, beats, facts):
    """Keep only what can be drawn. A number that is not in the story is never written on screen."""
    known = {re.sub(r"\D", "", n) for n in re.findall(r"\d[\d,]*", facts)}
    by_i, out = {b["i"]: b for b in planned}, []
    for i, _ in enumerate(beats):
        b = by_i.get(i)
        if not b:
            return None
        items = []
        for it in b["items"][:5]:
            it = dict(it, what=RUPEES.get(it["what"].strip(), it["what"].strip()), label=it["label"].strip()[:16])
            if any(re.sub(r"\D", "", n) not in known for n in re.findall(r"\d[\d,]*", it["label"])):
                it["label"] = ""
            if not it["label"] and it["what"] in ("board", "speech_bubble"):
                continue               # an empty board says nothing
            if drawable(it["what"]):
                items.append(it)
        if not items:
            return None
        out.append(dict(b, items=items))
    return out

def _repeats(planned):
    """How many beats show the same picture as an earlier one: same main object in the same place, or the object a third time."""
    seen, uses, n = set(), {}, 0
    for b in planned:
        main = b["items"][0]["what"]
        uses[main] = uses.get(main, 0) + 1
        n += (main, b["place"]) in seen or uses[main] > 2
        seen.add((main, b["place"]))
    return n

def _signoff(planned, beats, rnd):
    """The closing line is the same every day, so its picture is made of this story's own objects, gathered up as crumbs."""
    whats = list(dict.fromkeys(it["what"] for b in planned for it in b["items"] if not it["what"].startswith("person:")))
    rnd.shuffle(whats)
    whats = (whats * 5)[:5]
    base = dict(label="", expression="smile", on_ground=False, count=1)
    out = []
    for k, _ in enumerate(beats):
        items = [dict(base, what="🧺", x=50, y=100, to_x=50, to_y=100, on_ground=True, size="large", motion="bounce" if k else "still")]
        for j, w in enumerate(whats):
            scattered, gathered = (10 + 20 * j, 25 + 30 * (j % 2)), (34 + 8 * j, 62 - 6 * (j % 2))
            a, z = (scattered, scattered) if k == 0 else (scattered, gathered) if k == 1 else (gathered, gathered)
            items.append(dict(base, what=w, x=a[0], y=a[1], to_x=z[0], to_y=z[1], size="small", motion="float" if k == 0 else "still"))
        out.append({"idea": "gathering the crumbs", "place": "plain", "light": "evening", "items": items})
    return out

def plan(reel, captions, date):
    """[{start, end, place, light, items}] covering the whole narration, one entry per spoken beat."""
    beats = beats_of(captions)
    last = len(reel["scenes"]) - 1
    story, closing = [b for b in beats if b["scene"] != last], [b for b in beats if b["scene"] == last]
    facts = json.dumps([reel["scenes"], reel["story_plan"], reel.get("factual_claims"), reel.get("caption_ml"), reel.get("caption_en")], ensure_ascii=False)
    best, note = None, ""
    for _ in range(2):
        got = _usable(_ask(reel, story, note), story, facts)
        if got and (best is None or _repeats(got) < _repeats(best)):
            best = got
        if best and _repeats(best) <= len(story) // 6:
            break
        note = "\nYour previous plan missed beats or repeated the same picture too often. Make every beat a clearly different picture, using a single emoji per item."
    if not best:
        raise RuntimeError("no usable scene plan")
    best += _signoff(best, closing, random.Random(date))
    beats = story + closing
    for k, (b, p) in enumerate(zip(beats, best)):
        p["start"] = 0.0 if k == 0 else b["start"]
        p["end"] = beats[k + 1]["start"] if k + 1 < len(beats) else 1e9
        p["text"] = b["text"]
    return best

# ---------- objects ----------
ART = "https://registry.npmjs.org/@iconify-json/noto/-/noto-1.2.10.tgz"
ART_SHA512 = "iULvHkFZpJvHjT7+MWhOfqc2/aDc1eU4+pwFukitJ7VmBF2XHnnj/k6XQRTqF1ByK+5C0A9I/J26Zwo8KkA9Ww=="

@functools.lru_cache(maxsize=1)
def _art():
    r = requests.get(ART, timeout=60); r.raise_for_status()
    if base64.b64encode(hashlib.sha512(r.content).digest()).decode() != ART_SHA512:
        raise RuntimeError("emoji artwork download is not the expected file")
    with tarfile.open(fileobj=io.BytesIO(r.content)) as t:
        icons, chars = (json.load(t.extractfile(f"package/{n}.json")) for n in ("icons", "chars"))
    return icons["icons"], chars

def _icon(ch):
    icons, chars = _art()
    code = [f"{ord(c):x}" for c in ch]
    bare = [c for c in code if c != "fe0f"]
    brown = "-".join([bare[0], "1f3fd", *bare[1:]]) if bare else ""      # people get a skin tone like our cast's
    for key in (brown, "-".join(code), "-".join(bare)):
        if key in chars and chars[key] in icons:
            return icons[chars[key]]
    return None

def drawable(what):
    if what.startswith("person:"):
        return what[7:] in P.CHAR
    return what in OWN or _icon(what) is not None

def _outlined(im, w=5):
    """The dark outline our characters have, so borrowed objects look like they belong to the same drawing."""
    im = im.crop(im.getbbox())
    big = Image.new("RGBA", (im.width + 4 * w, im.height + 4 * w), (0, 0, 0, 0)); big.paste(im, (2 * w, 2 * w))
    edge = Image.new("RGBA", big.size, INK + (0,))
    edge.putalpha(big.getchannel("A").filter(ImageFilter.MaxFilter(2 * w + 1)).filter(ImageFilter.GaussianBlur(0.8)))
    return Image.alpha_composite(edge, big)

def _own(what, label, s):
    """Our own drawings, on a canvas scaled so that `s` is roughly the object's height."""
    dims = {"rupee_note": (1.9, 0.9), "rupee_coin": (0.8, 0.8), "bill": (0.85, 1.2), "phone": (0.72, 1.3), "board": (1.6, 1.1),
            "newspaper": (1.35, 1.1), "speech_bubble": (1.6, 1.0), "chaya": (0.6, 0.85), "kerala_bus": (1.9, 1.0)}[what]
    w, h = int(s * dims[0]), int(s * dims[1])
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    lw = max(4, s // 50)
    def box(x0, y0, x1, y1, r=0.0, **kw):
        d.rounded_rectangle([x0 * w, y0 * h, x1 * w - 1, y1 * h - 1], r * s, outline=kw.pop("outline", INK), width=lw, **kw)
    def text(x0, y0, x1, y1, t, col=INK, size=0.3):
        _text(im, (x0 * w, y0 * h, x1 * w, y1 * h), [(t, col)], int(s * size), stroke=0)
    if what == "rupee_note":
        box(0, 0, 1, 1, 0.05, fill=(150, 190, 150)); box(0.05, 0.1, 0.95, 0.9, 0.03, fill=(196, 220, 186), outline=(90, 140, 100))
        text(0.08, 0.15, 0.92, 0.85, label or "₹", (30, 90, 60), 0.5)
    elif what == "rupee_coin":
        d.ellipse([0, 0, w - 1, h - 1], fill=(226, 170, 50), outline=INK, width=lw)
        d.ellipse([0.12 * w, 0.12 * h, 0.88 * w, 0.88 * h], fill=(250, 206, 90), outline=(180, 126, 30), width=lw)
        text(0.15, 0.15, 0.85, 0.85, "₹", (140, 90, 20), 0.5)
    elif what == "bill":
        d.polygon([(0, 0), (w - 1, 0), (w - 1, h * 0.94)] + [(w * (1 - k / 8), h * (0.99 if k % 2 else 0.93)) for k in range(1, 8)] + [(0, h * 0.94)],
                  fill=(252, 250, 242), outline=INK, width=lw)
        for k in range(5):
            y = h * (0.14 + 0.09 * k)
            d.line([(w * 0.12, y), (w * (0.5 + 0.06 * (k % 3)), y)], fill=(150, 150, 150), width=lw); d.line([(w * 0.74, y), (w * 0.88, y)], fill=(150, 150, 150), width=lw)
        d.line([(w * 0.1, h * 0.6), (w * 0.9, h * 0.6)], fill=INK, width=lw)
        text(0.05, 0.62, 0.95, 0.9, label or "₹₹₹", (200, 30, 30), 0.26)
    elif what == "phone":
        box(0, 0, 1, 1, 0.1, fill=(24, 24, 30)); box(0.07, 0.08, 0.93, 0.92, 0.05, fill=(236, 242, 248), outline=(24, 24, 30))
        d.rectangle([0.1 * w, 0.1 * h, 0.9 * w, 0.2 * h], fill=(40, 120, 100))
        if label:
            box(0.12, 0.3, 0.88, 0.62, 0.05, fill=(255, 255, 255), outline=(120, 130, 140)); text(0.14, 0.31, 0.86, 0.61, label, INK, 0.2)
        else:
            for k in range(3): box(0.14 + 0.2 * (k % 2), 0.28 + 0.2 * k, 0.66 + 0.2 * (k % 2), 0.42 + 0.2 * k, 0.04, fill=(255, 255, 255) if k % 2 else (206, 240, 200), outline=(150, 160, 165))
    elif what == "board":
        for x in (0.2, 0.74): box(x, 0.55, x + 0.06, 1, fill=(120, 84, 54))
        box(0, 0, 1, 0.66, 0.05, fill=(255, 214, 70)); text(0.05, 0.05, 0.95, 0.61, label, INK, 0.34)
    elif what == "newspaper":
        box(0, 0, 1, 1, 0.02, fill=(244, 240, 226)); text(0.05, 0.04, 0.95, 0.34, label or "വാർത്ത", INK, 0.24)
        d.line([(w * 0.06, h * 0.38), (w * 0.94, h * 0.38)], fill=INK, width=lw); d.rectangle([w * 0.07, h * 0.46, w * 0.45, h * 0.88], fill=(170, 180, 186), outline=INK, width=lw)
        for k in range(5): d.line([(w * 0.52, h * (0.5 + 0.09 * k)), (w * 0.92, h * (0.5 + 0.09 * k))], fill=(150, 146, 136), width=lw)
    elif what == "speech_bubble":
        d.polygon([(w * 0.2, h * 0.7), (w * 0.16, h - 1), (w * 0.42, h * 0.74)], fill=(255, 255, 255), outline=INK, width=lw)
        box(0, 0, 1, 0.8, 0.2, fill=(255, 255, 255)); d.line([(w * 0.225, h * 0.79 - lw), (w * 0.385, h * 0.79 - lw)], fill=(255, 255, 255), width=lw * 3)
        text(0.07, 0.06, 0.93, 0.74, label, INK, 0.32)
    elif what == "chaya":
        d.polygon([(0, 0), (w - 1, 0), (w * 0.84, h - 1), (w * 0.16, h - 1)], fill=(226, 238, 240), outline=INK, width=lw)
        d.polygon([(w * 0.09, h * 0.26), (w * 0.91, h * 0.26), (w * 0.8, h * 0.93), (w * 0.2, h * 0.93)], fill=(196, 128, 66))
        d.ellipse([w * 0.07, h * 0.18, w * 0.93, h * 0.34], fill=(240, 214, 170), outline=(150, 96, 50), width=lw)
    else:  # kerala_bus, side view facing right
        box(0, 0.05, 1, 0.84, 0.08, fill=(206, 48, 40)); d.rectangle([lw, h * 0.52, w - lw - 1, h * 0.62], fill=(250, 206, 70))
        for k in range(5): box(0.05 + 0.155 * k, 0.15, 0.18 + 0.155 * k, 0.45, 0.02, fill=(190, 224, 236))
        box(0.86, 0.13, 0.985, 0.5, 0.02, fill=(190, 224, 236))
        if label: box(0.26, 0.6, 0.76, 0.8, 0.02, fill=(255, 255, 255)); text(0.27, 0.6, 0.75, 0.8, label, INK, 0.16)
        for x in (0.2, 0.8):
            r = 0.15 * h; d.ellipse([x * w - r, h - 2 * r - 1, x * w + r, h - 1], fill=(40, 40, 44), outline=INK, width=lw); d.ellipse([x * w - r / 2, h - 1.5 * r, x * w + r / 2, h - r / 2], fill=(180, 180, 184))
    return im

@functools.lru_cache(maxsize=256)
def art(what, label, expression, size, count, mirrored):
    s = SIZES[size]
    if what.startswith("person:"):
        im = P.sprite(what[7:], 0, "open", expression, round(0.48 + s / 1400, 3))
        im = im.crop(im.getbbox())
        return im
    if what in OWN:
        im = _own(what, label, s)
    else:
        ic = _icon(what)
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ic.get("width", 128)} {ic.get("height", 128)}" width="{s}" height="{s}">{ic["body"]}</svg>'
        im = _outlined(Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGBA"))
        if mirrored: im = im.transpose(Image.FLIP_LEFT_RIGHT)
    n = max(1, min(count, 6))
    if n > 1:                          # a cluster: overlapping copies in one or two rows
        im = im.resize((int(im.width * 0.62), int(im.height * 0.62)), Image.LANCZOS)
        cols = n if n < 4 else (n + 1) // 2
        dx, dy = int(im.width * 0.8), int(im.height * 0.6)
        out = Image.new("RGBA", (im.width + dx * (cols - 1) + (dx // 2 if n > 3 else 0), im.height + (dy if n > 3 else 0)), (0, 0, 0, 0))
        for k in range(n):
            row, col = divmod(k, cols)
            out.alpha_composite(im, (col * dx + (dx // 2 if row else 0), row * dy))
        im = out
    return im

# ---------- places ----------
SKIES = {"morning": ((255, 214, 170), (255, 240, 214)), "day": ((128, 200, 236), (214, 240, 248)), "evening": ((246, 138, 96), (255, 214, 140)),
         "night": ((24, 30, 66), (70, 74, 126)), "rain": ((112, 128, 146), (178, 192, 202))}
WALLS = [(244, 220, 178), (196, 222, 210), (238, 200, 188), (206, 212, 236), (232, 226, 196), (222, 204, 228)]
INDOOR = ("home", "kitchen", "shop", "office", "bank", "court", "hospital", "school", "hall")

@functools.lru_cache(maxsize=64)
def backdrop(place, light, seed):
    rnd = random.Random(seed)
    im = Image.new("RGB", (W, PH)); d = ImageDraw.Draw(im)
    dark = light == "night"
    def R(x0, y0, x1, y1, col, r=0): d.rounded_rectangle([x0, y0, x1, y1], r, fill=col, outline=INK, width=4)
    if place == "plain":
        a = WALLS[rnd.randrange(len(WALLS))]; b = tuple(int(v * 0.86) for v in a)
        d.rectangle([0, 0, W, PH], fill=a)
        turn = rnd.random() * 20
        for k in range(0, 360, 20):
            r0, r1 = math.radians(k + turn), math.radians(k + turn + 10)
            d.polygon([(W / 2, 470), (W / 2 + 1200 * math.cos(r0), 470 + 1200 * math.sin(r0)), (W / 2 + 1200 * math.cos(r1), 470 + 1200 * math.sin(r1))], fill=b)
    elif place in INDOOR:
        wall = {"hospital": (206, 232, 232), "court": (214, 186, 146), "bank": (204, 216, 234)}.get(place, WALLS[rnd.randrange(len(WALLS))])
        floor = tuple(int(v * 0.62) for v in wall)
        d.rectangle([0, 0, W, 700], fill=wall); d.rectangle([0, 700, W, PH], fill=floor); d.rectangle([0, 684, W, 704], fill=tuple(int(v * 0.8) for v in wall))
        wx = rnd.choice([90, 640])                                       # window with the time of day in it
        if place not in ("court", "shop", "bank", "hall"):
            P._grad(d, (wx, 200, wx + 330, 470), *SKIES[light]); d.rectangle([wx, 200, wx + 330, 470], outline=INK, width=8)
            d.line([(wx + 165, 200), (wx + 165, 470)], fill=INK, width=6); d.line([(wx, 335), (wx + 330, 335)], fill=INK, width=6)
        ox = 640 if wx == 90 else 90
        if place == "home":
            R(ox, 210, ox + 150, 330, (250, 246, 236)); R(ox + 190, 240, ox + 310, 400, (250, 246, 236)); d.rectangle([ox + 204, 256, ox + 296, 384], fill=(150, 180, 150))
            d.ellipse([230, 760, 850, 900], fill=(180, 84, 70), outline=INK, width=4)
        elif place == "kitchen":
            for k in range(3): R(ox + k * 110, 250, ox + 90 + k * 110, 350, rnd.choice([(214, 120, 60), (90, 140, 90), (226, 190, 80)]), 12)
            d.rectangle([ox - 20, 350, ox + 330, 372], fill=(124, 82, 50), outline=INK, width=4)
            d.rectangle([0, 620, W, 704], fill=(96, 88, 86), outline=INK, width=5)
        elif place == "shop":
            for row in range(3):
                y = 290 + row * 140
                for k in range(11): R(24 + k * 96, y - rnd.randint(60, 92), 100 + k * 96, y, rnd.choice([(222, 96, 76), (240, 190, 80), (96, 160, 130), (100, 140, 200), (240, 236, 220)]), 8)
                d.rectangle([0, y, W, y + 18], fill=(140, 94, 60), outline=INK, width=4)
        elif place == "office":
            for k in range(2): R(ox + k * 165, 240, ox + 145 + k * 165, 440, (232, 236, 240)); 
            for k in range(6): d.line([(ox + 20 + 165 * (k % 2), 280 + 50 * (k // 2)), (ox + 120 + 165 * (k % 2), 280 + 50 * (k // 2))], fill=(120, 150, 180), width=10)
        elif place in ("bank", "court"):
            for x in (30, 280, 710, 960): R(x, 150, x + 90, 700, (240, 230, 208)); R(x - 14, 150, x + 104, 184, (224, 208, 176))
            if place == "bank": d.rectangle([0, 590, W, 704], fill=(70, 100, 150), outline=INK, width=5)
            else: d.rectangle([200, 560, 880, 704], fill=(128, 78, 44), outline=INK, width=5)
        elif place == "hospital":
            R(ox + 70, 230, ox + 230, 390, (255, 255, 255), 20); d.rectangle([ox + 134, 256, ox + 166, 364], fill=(210, 50, 50)); d.rectangle([ox + 96, 294, ox + 204, 326], fill=(210, 50, 50))
        elif place == "school":
            R(ox - 40, 200, ox + 340, 440, (44, 92, 74), 6)
            for k in range(3): d.line([(ox, 260 + 50 * k), (ox + 250 - 40 * k, 260 + 50 * k)], fill=(214, 226, 216), width=7)
        elif place == "hall":
            for x in range(0, W, 72):
                for k in range(4 + (x // 72) % 3): d.ellipse([x + 14, 150 + k * 44, x + 54, 190 + k * 44], fill=(250, 186, 50) if k % 2 else (255, 250, 240), outline=INK, width=2)
        if dark: im = Image.blend(im, Image.new("RGB", im.size, (30, 30, 70)), 0.25)
    else:
        sky = SKIES[light]; P._grad(d, (0, 0, W, PH if place == "sky" else 700), *sky)
        sx = rnd.randint(140, 760)
        if light != "rain": d.ellipse([sx, 170, sx + 120, 290], fill=(244, 240, 214) if dark else (255, 226, 110))
        if dark:
            for _ in range(40): x, y = rnd.randint(0, W), rnd.randint(0, 420); d.ellipse([x, y, x + 5, y + 5], fill=(255, 255, 230))
        shade = (lambda c: tuple(int(v * (0.45 if dark else 0.85 if light == "rain" else 1)) for v in c))
        if place == "sky":
            for _ in range(5):
                x, y = rnd.randint(-60, W - 200), rnd.randint(520, 860)
                for k in range(4): d.ellipse([x + k * 80, y - (k % 2) * 40, x + k * 80 + 170, y + 120], fill=shade((255, 255, 255)))
        elif place in ("city", "street", "station"):
            x = -20
            while x < W:
                bw, bh = rnd.randint(110, 200), rnd.randint(180, 420 if place == "city" else 260); col = shade(rnd.choice(WALLS))
                R(x, 700 - bh, x + bw, 704, col)
                for wy in range(700 - bh + 28, 670, 58):
                    for xx in range(x + 22, x + bw - 34, 46): d.rectangle([xx, wy, xx + 24, wy + 30], fill=(255, 226, 130) if dark else (120, 150, 172))
                x += bw + rnd.randint(-4, 26)
            d.rectangle([0, 700, W, PH], fill=shade((112, 112, 118)))
            if place == "station":
                d.rectangle([0, 700, W, 770], fill=shade((206, 196, 176)), outline=INK, width=4)
                for y in (850, 900): d.line([(0, y), (W, y)], fill=(70, 66, 64), width=10)
                for xx in range(0, W, 70): d.line([(xx, 840), (xx + 14, 912)], fill=(110, 80, 58), width=12)
            else:
                d.rectangle([0, 700, W, 726], fill=shade((196, 190, 180)))
                for xx in range(-20, W, 170): d.rectangle([xx, 850, xx + 90, 864], fill=shade((244, 240, 226)))
        else:
            for k in range(3):
                x = -200 + k * 420 + rnd.randint(-60, 60); d.ellipse([x, 500, x + 640, 940], fill=shade((96 + 14 * k, 160 + 8 * k, 110)))
            if place == "beach":
                d.rectangle([0, 560, W, 720], fill=shade((50, 150, 180))); d.rectangle([0, 716, W, PH], fill=shade((240, 214, 160)))
                for k in range(9): xx = rnd.randint(0, W - 120); y = rnd.randint(580, 690); d.line([(xx, y), (xx + 100, y)], fill=shade((190, 228, 236)), width=6)
            elif place == "highway":
                d.rectangle([0, 690, W, PH], fill=shade((98, 98, 104))); d.rectangle([0, 684, W, 700], fill=shade((230, 226, 214)))
                for xx in range(-40, W, 200): d.rectangle([xx, 846, xx + 120, 862], fill=shade((250, 220, 90)))
            else:
                d.rectangle([0, 700, W, PH], fill=shade((130, 180, 90)))
                for k in range(5): d.line([(0, 740 + 44 * k), (W, 730 + 48 * k)], fill=shade((104, 154, 70)), width=8)
            for x in ([60, 930] if place != "highway" else [rnd.choice([60, 930])]): P._palm(d, x, 712, rnd.uniform(0.62, 0.85), shade((56, 124, 76)))
    return im

# ---------- drawing the top half ----------
def _ease(p):
    p = min(max(p, 0.0), 1.0); return p * p * (3 - 2 * p)

def _pop(p):
    """0 to 1 with a small overshoot."""
    p = min(max(p, 0.0), 1.0) - 1; return 1 + 2.7 * p ** 3 + 1.7 * p ** 2

class Top:
    def __init__(self, beats, total, date):
        self.beats = beats
        day = int(re.sub(r"\D", "", date) or 0)
        for k, b in enumerate(beats):
            b["end"] = min(b["end"], total)
            prev = beats[k - 1] if k else None
            # the same moment going on in the same place keeps its backdrop; otherwise it changes
            b["seed"] = prev["seed"] if prev and (prev["place"], prev["light"]) == (b["place"], b["light"]) else day * 100 + k
            b["draw"] = [self._item(it, prev, n) for n, it in enumerate(b["items"])]
            b["draw"].sort(key=lambda o: -o["im"].width * o["im"].height)   # small things in front
        self.at = 0

    @staticmethod
    def _item(it, prev, n):
        # emoji vehicles are drawn facing left, except these flying ones; turn them to face the way they travel
        dx = it["to_x"] - it["x"]
        turned = dx < -8 if it["what"][:1] in ("✈", "🛩", "🚀") else dx > 8 and it["on_ground"]
        im = art(it["what"], it["label"], it["expression"], it["size"], it["count"], turned)
        if im.width > 900 or im.height > 640 and not it["what"].startswith("person:"):
            im = im.copy(); im.thumbnail((900, 640), Image.LANCZOS)
        def spot(x, y, stays):
            px = x / 100 * W
            if stays: px = min(max(px, im.width / 2 + 20), W - im.width / 2 - 20)
            if it["what"].startswith("person:"): return px, PH - 560 + im.height / 2     # stands behind the split line
            if it["on_ground"]: return px, GROUND - im.height / 2
            py = TOP + min(max(y, 0), 100) / 100 * (BOTTOM - TOP)
            return px, min(max(py, 160 + im.height / 2), 830 - im.height / 2)
        a = spot(it["x"], it["y"], 0 <= it["x"] <= 100)
        z = spot(it["to_x"], it["to_y"], 0 <= it["to_x"] <= 100)
        came = next((o for o in prev["draw"] if o["what"] == it["what"]), None) if prev else None
        return {"what": it["what"], "im": im, "a": a, "z": z, "motion": it["motion"], "n": n, "from": came["z"] if came else None}

    def _draw(self, k, t):
        b = self.beats[k]
        img = backdrop(b["place"], b["light"], b["seed"]).copy()
        dt, dur = t - b["start"], max(b["end"] - b["start"], 0.5)
        if b["light"] == "rain" and b["place"] not in INDOOR + ("plain",):
            d = ImageDraw.Draw(img)
            for j in range(60):
                x, y = (j * 197) % W, (j * 331 + int(t * 1400)) % PH; d.line([(x, y), (x - 8, y + 46)], fill=(214, 226, 236), width=3)
        for o in b["draw"]:
            q = dt - 0.12 * o["n"]
            if q <= 0 and not o["from"]: continue
            im, (x, y), (zx, zy) = o["im"], o["a"], o["z"]
            p = _ease((dt - 0.3) / max(dur - 0.7, 0.4))
            x += (zx - x) * p; y += (zy - y) * p
            if o["from"] and dt < 0.4:                 # carried over from the previous picture: glide, don't pop
                g = _ease(dt / 0.4); x = o["from"][0] + (x - o["from"][0]) * g; y = o["from"][1] + (y - o["from"][1]) * g
            m, ang, sc = o["motion"], 0.0, 1.0
            if o["from"] is None and q < 0.3 and m != "drop" and 0 <= x <= W: sc = max(0.05, _pop(q / 0.3))
            if m == "bounce": y -= abs(math.sin(q * 5)) * 26
            elif m == "shake": ang = math.sin(q * 26) * 5
            elif m == "spin": ang = -q * 200
            elif m == "float": y += math.sin(q * 2.4 + o["n"]) * 16; ang = math.sin(q * 1.7 + o["n"]) * 4
            elif m == "pulse": sc *= 1 + 0.07 * math.sin(q * 7)
            elif m == "drop" and o["from"] is None: y -= (1 - min(q / 0.45, 1) ** 2) * 900
            if sc != 1: im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BILINEAR)
            if ang: im = im.rotate(ang, Image.BICUBIC, expand=True)
            img.paste(im, (int(x - im.width / 2), int(y - im.height / 2)), im)
        return img

    def frame(self, t):
        while self.at + 1 < len(self.beats) and self.beats[self.at + 1]["start"] <= t: self.at += 1
        k, img = self.at, self._draw(self.at, t)
        dt = t - self.beats[k]["start"]
        if k and dt < 0.2 and self.beats[k]["seed"] != self.beats[k - 1]["seed"]:
            old = self._draw(k - 1, t); cut = int(W * _ease(dt / 0.2))            # the new picture wipes in
            old.paste(img.crop((0, 0, cut, PH)), (0, 0)) if cut else None
            img = old
        ImageDraw.Draw(img).rectangle([0, PH - 8, W, PH], fill=(255, 214, 70))
        return img
