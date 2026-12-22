"""Click-bait Instagram cover (1080x1920), drawn in the reel's own puppet style. Free, no image AI.
Six different designs take turns by date, so neighbours on the profile grid never look alike; each time a
design comes round again it is mirrored and recoloured.
Key text and the face stay inside the profile-grid crop (roughly y 240-1680)."""
import datetime, math, re, sys, json
from collections import Counter
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps
from .puppets import CHAR, sprite, location
from .config import WATERMARK

W, H = 1080, 1920
ML_B = "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
YELLOW, WHITE, RED, INK = (255, 214, 0), (255, 255, 255), (200, 20, 20), (22, 18, 20)

def _f(path, size):
    return ImageFont.truetype(path, size)

def _runs(s):
    """Split text into Malayalam / non-Malayalam runs so each gets a font that has its glyphs."""
    return [(m.group(), bool(re.match(r"[ഀ-ൿ]", m.group())))
            for m in re.finditer(r"[ഀ-ൿ‌‍]+|[^ഀ-ൿ‌‍]+", s)]

def _measure(d, s, size):
    parts = [(t, _f(ML_B if ml else LAT_B, size if ml else int(size * 0.93))) for t, ml in _runs(s)]
    return parts, sum(d.textlength(t, font=f) for t, f in parts)

def _text(im, box, lines, size, stroke=10, stroke_fill=(0, 0, 0)):
    """Draw [(text, colour), ...] centred in box, at the largest size up to `size` that fits it."""
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = box
    lines = [(t.strip(), c) for t, c in lines if t.strip()]
    if not lines:
        return
    while size > 30 and (size * 1.25 * len(lines) > y1 - y0 or
                         max(_measure(d, t, size)[1] for t, _ in lines) + 2 * stroke > x1 - x0):
        size -= 4
    y = (y0 + y1) / 2 - size * 1.25 * (len(lines) - 1) / 2
    for t, c in lines:
        parts, total = _measure(d, t, size)
        x = (x0 + x1 - total) / 2
        for run, f in parts:
            d.text((x, y), run, font=f, fill=c, stroke_width=stroke, stroke_fill=stroke_fill, anchor="lm")
            x += d.textlength(run, font=f)
        y += size * 1.25

def _phone(kind):
    pw, ph = 300, 520
    im = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([20, 20, 20 + pw, 20 + ph], 40, fill=(20, 20, 24), outline=WHITE, width=6)
    d.rounded_rectangle([40, 70, pw, ph - 30], 20, fill=(245, 247, 250))
    c = (20 + pw // 2, 20 + ph // 2 - 20)
    if kind == "phone_buffering":
        for i in range(12):
            a, t = math.radians(i * 30), (i + 1) / 12
            x, y = c[0] + 80 * math.cos(a), c[1] + 80 * math.sin(a)
            d.ellipse([x - 16, y - 16, x + 16, y + 16], fill=tuple(int(220 + (b - 220) * t) for b in (66, 133, 244)))
        d.text((c[0], c[1] + 140), "Processing...", font=_f(LAT_B, 30), fill=(90, 90, 90), anchor="mm")
    else:  # phone_message
        for i, w in enumerate((200, 150, 220)):
            y = 110 + i * 110
            d.rounded_rectangle([55, y, 55 + w, y + 80], 22, fill=(220, 248, 198) if i % 2 else (255, 255, 255),
                                outline=(200, 200, 200), width=2)
        d.ellipse([pw - 60, 40, pw - 10, 90], fill=(230, 40, 40))
        d.text((pw - 35, 65), "99+", font=_f(LAT_B, 18), fill=WHITE, anchor="mm")
    return im.rotate(-12, expand=True, resample=Image.BICUBIC)

def _money():
    im = Image.new("RGBA", (360, 300), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for i in range(4):
        d.rounded_rectangle([20 + i * 18, 60 + i * 30, 300 + i * 18, 200 + i * 30], 14,
                            fill=(120, 190, 120), outline=(30, 90, 40), width=5)
        d.text((160 + i * 18, 130 + i * 30), "₹", font=_f(LAT_B, 80), fill=(30, 90, 40), anchor="mm")
    return im.rotate(10, expand=True, resample=Image.BICUBIC)

def _prop(cover):
    prop = cover.get("prop", "none")
    return _phone(prop) if prop in ("phone_buffering", "phone_message") else _money() if prop == "money" else None

def _centre(im, layer, cx, cy):
    im.paste(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)), layer)

def _person(im, name, expr, cx, cy, scale, tilt=0):
    """Paste a cast member with the middle of the head at (cx, cy). At scale 1 the head is about 300x400."""
    mouth = {"shocked": 3, "excited": 3, "smile": 2, "annoyed": 1, "sad": 1}.get(expr, 0)
    p = sprite(name, mouth=mouth, eyes="open", expr=expr, scale=scale / CHAR[name]["height"])
    hx, hy = p.width / 2, p.height * 330 / 1400
    if tilt:
        p = p.rotate(tilt, center=(hx, hy), resample=Image.BICUBIC)
    im.paste(p, (int(cx - hx), int(cy - hy)), p)

def _sticker(text, shape, fill, ink, width=800, tilt=5):
    """The big hook word or price: a tilted label, a spiky burst badge or a rubber stamp."""
    text = text.strip()
    if not text:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    if shape == "burst" and _measure(ImageDraw.Draw(Image.new("L", (1, 1))), text, 84)[1] > width * 0.74:
        shape = "label"                                             # a long word would be tiny inside the badge
    h = int(width * 0.8) if shape == "burst" else 230
    im = Image.new("RGBA", (width, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if shape == "burst":
        pts = [(width / 2 + math.cos(i * math.pi / 18) * width / 2 * r, h / 2 + math.sin(i * math.pi / 18) * h / 2 * r)
               for i in range(36) for r in [0.98 if i % 2 else 0.84]]
        d.polygon(pts, fill=fill, outline=(0, 0, 0), width=9)
        box, size = (width * 0.13, h * 0.2, width * 0.87, h * 0.8), 170
    else:
        size, room = 150, width - 110
        while size > 40 and _measure(d, text, size)[1] > room:
            size -= 4
        half = _measure(d, text, size)[1] / 2 + 48
        edge = [width / 2 - half, 6, width / 2 + half, h - 6]
        if shape == "stamp":
            d.rounded_rectangle(edge, 18, fill=fill, outline=ink, width=12)
            d.rounded_rectangle([edge[0] + 20, 26, edge[2] - 20, h - 26], 8, outline=ink, width=4)
        else:
            d.rounded_rectangle(edge, 30, fill=fill, outline=(0, 0, 0), width=10)
        box = (0, 0, width, h)
    _text(im, box, [(text, ink)], size, stroke=0)
    return im.rotate(tilt, expand=True, resample=Image.BICUBIC)

def _place(cover, blur=6, bright=0.55):
    loc = cover.get("location", "tea_shop")
    if loc in ("phone_chat", "video_call"):
        loc = "living_room"
    bg = location(loc, W, H, seed=3).convert("RGB").filter(ImageFilter.GaussianBlur(blur))
    return ImageEnhance.Brightness(bg).enhance(bright)

def _rays(im, cx, cy, colour, n=24):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    step = 360 / n
    for i in range(n):
        d.polygon([(cx, cy)] + [(cx + 2200 * math.cos(math.radians(a)), cy + 2200 * math.sin(math.radians(a)))
                                for a in (i * step, (i + 0.5) * step)], fill=colour)
    im.paste(layer, (0, 0), layer)

def _head(cover, c1, c2):
    return [(cover.get("line1", ""), c1), (cover.get("line2", ""), c2)]

# ---------- the designs: each takes (cover, turn, side, partner) ----------
# turn = how many times this design has come round (picks its colours); side = 1 or -1 (mirrors it)

def _burst(cover, turn, side, partner):
    """Rays behind the face, headline on top."""
    im = _place(cover)
    _rays(im, W // 2, 1250, [(230, 40, 40, 90), (30, 120, 230, 100), (250, 150, 0, 100)][turn % 3])
    prop = _prop(cover)
    _person(im, cover["character"], cover["expression"], W / 2 - (170 * side if prop else 0), 1370, 1.3)
    if prop:
        _centre(im, prop, W / 2 + 310 * side, 1430)
    _text(im, (40, 260, W - 40, 570), _head(cover, WHITE, WHITE), 120)
    _centre(im, _sticker(cover["sticker"], "label", YELLOW, RED, tilt=5 * side), W / 2, 710)
    _text(im, (60, 850, W - 60, 1000), [(cover["tag"], YELLOW)], 96)
    return im

def _closeup(cover, turn, side, partner):
    """A huge face on flat colour with comic dots, headline in a black band below."""
    bg, dots = [((255, 200, 0), (245, 165, 0)), ((255, 110, 90), (232, 80, 66)), ((60, 200, 190), (35, 172, 165))][turn % 3]
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    for j in range(40):
        for i in range(24):
            r = 4 + 16 * j / 40
            x, y = i * 48 + (j % 2) * 24, j * 48 + 24
            d.ellipse([x - r, y - r, x + r, y + r], fill=dots)
    _person(im, cover["character"], cover["expression"], W / 2 + 150 * side, 800, 2.15, tilt=-7 * side)
    d.polygon([(0, 1190 + 30 * side), (W, 1190 - 30 * side), (W, H), (0, H)], fill=INK)
    d.line([(0, 1190 + 30 * side), (W, 1190 - 30 * side)], fill=WHITE, width=14)
    _centre(im, _sticker(cover["sticker"], "burst", RED, WHITE, 500, tilt=8 * side), W / 2 - 280 * side, 450)
    _text(im, (40, 1240, W - 40, 1530), _head(cover, WHITE, YELLOW), 124, stroke=0)
    _text(im, (60, 1530, W - 60, 1665), [(cover["tag"], bg)], 84, stroke=0)
    return im

def _newspaper(cover, turn, side, partner):
    """Our own spoof front page: black headline, framed photo, rubber stamp."""
    paper, accent = [((244, 236, 216), RED), ((250, 226, 214), (20, 70, 140)), ((226, 236, 226), (150, 20, 60))][turn % 3]
    im = Image.new("RGB", (W, H), paper); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 215], fill=accent)
    _text(im, (60, 262, W - 60, 372), [("പൊട്ടും പൊടിയും", INK)], 74, stroke=0)
    for y, w in ((380, 8), (394, 3)):
        d.line([(60, y), (W - 60, y)], fill=INK, width=w)
    _text(im, (50, 410, W - 50, 710), _head(cover, INK, accent), 130, stroke=0)
    px0, py0, px1, py1 = (60, 740, 760, 1470) if side > 0 else (320, 740, 1020, 1470)
    photo = _place(cover, 3, 0.95)
    _person(photo, cover["character"], cover["expression"], 540, 1060, 1.35)
    im.paste(photo.crop((190, 740, 890, 1470)), (px0, py0))
    d.rectangle([px0, py0, px1, py1], outline=INK, width=9)
    cx0 = 800 if side > 0 else 60
    for i in range(15):                                             # unreadable filler columns
        y = 755 + i * 48
        d.line([(cx0, y), (cx0 + (220 if i % 5 != 4 else 130), y)], fill=(160, 150, 135), width=14)
    prop = _prop(cover)
    if prop:
        _centre(im, prop, 890 if side > 0 else 190, 1010)
    _centre(im, _sticker(cover["sticker"], "stamp", paper, accent, 720, tilt=9 * side), W / 2 + 90 * side, 1395)
    d.rectangle([0, 1530, W, 1670], fill=INK)
    _text(im, (60, 1535, W - 60, 1665), [(cover["tag"], YELLOW)], 92, stroke=0)
    for i in range(5):
        d.line([(60, 1725 + i * 44), (W - 60, 1725 + i * 44)], fill=(160, 150, 135), width=14)
    return im

def _duo(cover, turn, side, partner):
    """Two cast members on a split background, headline across the middle."""
    a, b = [((30, 110, 200), (235, 70, 60)), ((110, 50, 160), (250, 160, 20)), ((0, 130, 110), (225, 50, 110))][turn % 3]
    im = Image.new("RGB", (W, H), a); d = ImageDraw.Draw(im)
    d.polygon([(W / 2 + 130 * side, 0), (W, 0), (W, H), (W / 2 - 130 * side, H)], fill=b)
    d.line([(W / 2 + 130 * side, 0), (W / 2 - 130 * side, H)], fill=WHITE, width=16)
    _person(im, partner[0], partner[1], W / 2 + 265 * side, 590, 1.2, tilt=-4 * side)
    _person(im, cover["character"], cover["expression"], W / 2 - 265 * side, 590, 1.3, tilt=4 * side)
    d.rectangle([0, 905, W, 1250], fill=WHITE)
    for y in (905, 1250):
        d.line([(0, y), (W, y)], fill=INK, width=14)
    d.rectangle([0, 1257, W, H], fill=INK)
    _text(im, (40, 925, W - 40, 1230), _head(cover, INK, RED), 126, stroke=0)
    _centre(im, _sticker(cover["sticker"], "label", YELLOW, RED, 860, tilt=-4 * side), W / 2, 1400)
    _text(im, (60, 1535, W - 60, 1675), [(cover["tag"], WHITE)], 94, stroke=0)
    return im

def _chat(cover, turn, side, partner):
    """The headline arrives as chat bubbles on a phone, the cast member reacts below."""
    bg, bar = [((24, 120, 100), (10, 80, 66)), ((90, 70, 190), (58, 42, 140)), ((225, 95, 60), (165, 60, 34))][turn % 3]
    im = Image.new("RGB", (W, H), bg); d = ImageDraw.Draw(im)
    d.rounded_rectangle([50, 225, W - 50, H + 80], 80, fill=(18, 18, 22))
    d.rounded_rectangle([78, 253, W - 78, H + 80], 56, fill=(236, 229, 218))
    d.rounded_rectangle([78, 253, W - 78, 390], 56, fill=bar)
    d.rectangle([78, 330, W - 78, 390], fill=bar)
    d.ellipse([120, 275, 212, 367], fill=(235, 235, 235))
    d.ellipse([150, 290, 182, 322], fill=bar); d.chord([134, 322, 198, 386], 180, 360, fill=bar)
    for i in range(3):
        d.ellipse([W - 150, 296 + i * 20, W - 140, 306 + i * 20], fill=WHITE)
    _text(im, (230, 270, 800, 372), [("Family Group", WHITE)], 50, stroke=0)
    for key, y, right, col in (("line1", 425, False, WHITE), ("line2", 610, True, (205, 245, 190))):
        if not cover[key].strip():
            continue
        size = 112
        while size > 40 and _measure(d, cover[key], size)[1] > 770:
            size -= 4
        w = _measure(d, cover[key], size)[1] + 70
        x = W - 110 - w if right else 110
        d.rounded_rectangle([x, y, x + w, y + 160], 36, fill=col, outline=(190, 180, 165), width=4)
        tail = [(x + w - 40, y + 120), (x + w + 22, y + 160), (x + w - 70, y + 158)] if right else \
               [(x + 40, y + 120), (x - 22, y + 160), (x + 70, y + 158)]
        d.polygon(tail, fill=col)
        _text(im, (x, y, x + w, y + 160), [(cover[key], INK)], size, stroke=0)
    _person(im, cover["character"], cover["expression"], W / 2 - 215 * side, 1210, 1.35, tilt=5 * side)
    prop = _money() if cover.get("prop") == "money" else None      # the cover is already a phone
    if prop:
        _centre(im, prop, W / 2 + 265 * side, 1330)
    _centre(im, _sticker(cover["sticker"], "burst", RED, WHITE, 500, tilt=-7 * side), W / 2 + 240 * side, 1010)
    d.rectangle([0, 1525, W, 1675], fill=YELLOW)
    d.line([(0, 1525), (W, 1525)], fill=INK, width=10); d.line([(0, 1675), (W, 1675)], fill=INK, width=10)
    _text(im, (60, 1530, W - 60, 1670), [(cover["tag"], INK)], 94, stroke=0)
    return im

def _spotlight(cover, turn, side, partner):
    """Dark film-poster look: the face in a bright circle on top, the title below."""
    dark, glow = [((26, 18, 48), (255, 190, 40)), ((10, 40, 44), (255, 120, 90)), ((52, 12, 24), (120, 220, 230))][turn % 3]
    im = Image.new("RGB", (W, H), dark)
    _rays(im, W / 2, 700, (*glow, 38), 14)
    cx, cy, r = W // 2 - 90 * side, 640, 385
    disc = ImageOps.colorize(ImageOps.grayscale(_place(cover, 4, 1.0)), _shade(glow, 0.45), _shade(glow, 1.15))
    _person(disc, cover["character"], cover["expression"], cx, cy - 10, 1.4)
    mask = Image.new("L", (W * 2, H * 2), 0)
    ImageDraw.Draw(mask).ellipse([(cx - r) * 2, (cy - r) * 2, (cx + r) * 2, (cy + r) * 2], fill=255)
    im.paste(disc, (0, 0), mask.resize((W, H), Image.LANCZOS))
    ImageDraw.Draw(im).ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE, width=14)
    prop = _prop(cover)
    if prop:
        prop = prop.resize((int(prop.width * 0.8), int(prop.height * 0.8)), Image.LANCZOS)
        _centre(im, prop, W / 2 + 350 * side, 560)
    _centre(im, _sticker(cover["sticker"], "label", RED, WHITE, 760, tilt=-6 * side), W / 2 + 60 * side, 1030)
    _text(im, (40, 1180, W - 40, 1500), _head(cover, WHITE, glow), 132)
    _text(im, (60, 1520, W - 60, 1660), [(cover["tag"], WHITE)], 86, stroke=0)
    return im

def _shade(col, f):
    return tuple(min(255, int(v * f)) for v in col)

DESIGNS = [_burst, _newspaper, _closeup, _duo, _spotlight, _chat]

def _partner(cover, scenes):
    """The second face for the two-person design: whoever else is most on screen in this reel."""
    seen = [(c["name"], c["expression"]) for s in scenes for c in s.get("characters", []) if c["name"] != cover["character"]]
    if not seen:
        return ("Sasi" if cover["character"] != "Sasi" else "Unni"), "annoyed"
    name = Counter(n for n, _ in seen).most_common(1)[0][0]
    return name, next((e for n, e in seen if n == name and e not in ("neutral", "deadpan")), "annoyed")

def build(cover, out_png, date=None, scenes=()):
    """date (YYYY-MM-DD) picks the design; the same date always gives the same one."""
    cover = {"line1": "", "line2": "", "sticker": "", "tag": "", "character": "Unni", "expression": "shocked", **cover}
    day = (datetime.date.fromisoformat(date) if date else datetime.date.today()).toordinal()
    turn, which = divmod(day, len(DESIGNS))
    im = DESIGNS[which](cover, turn, 1 if turn % 2 else -1, _partner(cover, scenes))
    if WATERMARK:
        ImageDraw.Draw(im).text((W - 40, 120), WATERMARK, font=_f(LAT_B, 40), fill=WHITE, stroke_width=3,
                                stroke_fill=(0, 0, 0), anchor="ra")
    im.save(out_png)
    return out_png

if __name__ == "__main__":  # python -m reelbot.cover script.json cover.png [YYYY-MM-DD]
    reel = json.load(open(sys.argv[1], encoding="utf-8"))
    build(reel["cover"], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None, reel.get("scenes", ()))
