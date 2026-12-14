"""Painted 16:9 locations for the serial, drawn by code (free): gradients, soft light, depth haze and texture.
Each set gives a background plate, an optional foreground layer (for parallax), the floor line where
feet stand, and the light colour used to tint the cast."""
import math, random
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

SW, SH = 2304, 1296            # 1.2x of 1920x1080, room for camera moves

def _grad(w, h, top, bot, horizontal=False):
    a = np.linspace(0, 1, w if horizontal else h)[None, :, None] if horizontal else np.linspace(0, 1, h)[:, None, None]
    t, b = np.array(top, np.float32), np.array(bot, np.float32)
    g = t + (b - t) * a
    g = np.broadcast_to(g, (h, w, 3))
    return Image.fromarray(g.astype(np.uint8), "RGB")

def _rect_grad(im, box, top, bot):
    x0, y0, x1, y1 = [int(v) for v in box]
    if x1 <= x0 or y1 <= y0: return
    im.paste(_grad(x1 - x0, y1 - y0, top, bot), (x0, y0))

def _texture(im, amount=7, seed=0):
    rng = np.random.default_rng(seed)
    a = np.asarray(im).astype(np.int16)
    n = rng.normal(0, amount, a.shape[:2])
    n = np.asarray(Image.fromarray(np.clip(n * 4 + 128, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))).astype(np.int16) - 128
    a = np.clip(a + (n // 4)[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(a, "RGB")

def _soft(layer, r):
    return layer.filter(ImageFilter.GaussianBlur(r))

def _light_shaft(im, pts, color=(255, 230, 170), strength=70, blur=40):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).polygon(pts, fill=strength)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    return Image.composite(Image.new("RGB", im.size, color), im, m)

def _shadow(im, box, strength=90, blur=30):
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).ellipse(box, fill=strength)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    return Image.composite(Image.new("RGB", im.size, (30, 18, 10)), im, m)

def _palm(d, x, y, s, col):
    d.line([(x, y), (x + 30 * s, y - 380 * s)], fill=(92, 70, 48), width=int(22 * s))
    tx, ty = x + 30 * s, y - 380 * s
    for a in range(0, 360, 30):
        r = math.radians(a)
        ex, ey = tx + math.cos(r) * 190 * s, ty + math.sin(r) * 70 * s + 40 * s
        d.line([(tx, ty), ((tx + ex) / 2, ty - 30 * s), (ex, ey)], fill=col, width=int(14 * s), joint="curve")

def _banana(d, x, y, s, col):
    d.line([(x, y), (x, y - 220 * s)], fill=(110, 130, 70), width=int(20 * s))
    for a in (-60, -20, 20, 60, 100, -100):
        r = math.radians(a - 90)
        d.polygon([(x, y - 200 * s), (x + math.cos(r) * 230 * s, y - 200 * s + math.sin(r) * 120 * s - 40 * s),
                   (x + math.cos(r) * 200 * s, y - 200 * s + math.sin(r) * 120 * s)], fill=col)

def verandah(seed=0):
    rnd = random.Random(seed)
    im = _grad(SW, SH, (250, 214, 160), (238, 196, 140))
    d = ImageDraw.Draw(im)
    # garden beyond (hazy, warm afternoon)
    _rect_grad(im, (0, 330, SW, 900), (196, 214, 170), (120, 160, 96))
    g = Image.new("RGBA", im.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
    for i in range(9):
        _palm(gd, 120 + i * 270 + rnd.randint(-60, 60), 880, rnd.uniform(0.9, 1.3), (60, 118, 70, 255))
    for i in range(6):
        _banana(gd, 200 + i * 380 + rnd.randint(-40, 40), 900, rnd.uniform(0.8, 1.1), (84, 140, 76, 255))
    im.paste(_soft(g, 4), (0, 0), _soft(g, 4))
    im = Image.blend(im, Image.new("RGB", im.size, (255, 226, 180)), 0.25)       # atmospheric haze
    d = ImageDraw.Draw(im)
    # low half-wall and red oxide floor
    _rect_grad(im, (0, 860, SW, 960), (236, 226, 206), (214, 200, 176))
    d.line([(0, 860), (SW, 860)], fill=(190, 172, 146), width=6)
    _rect_grad(im, (0, 960, SW, SH), (168, 64, 44), (120, 40, 28))
    for x in range(-600, SW + 600, 160):        # floor seams in perspective
        d.line([(SW / 2 + (x - SW / 2) * 0.55, 960), (SW / 2 + (x - SW / 2) * 1.6, SH)], fill=(140, 50, 34), width=2)
    # floor shine
    sh = Image.new("L", im.size, 0); ImageDraw.Draw(sh).ellipse([300, 1010, 2000, 1200], fill=60)
    im = Image.composite(Image.new("RGB", im.size, (230, 140, 110)), im, sh.filter(ImageFilter.GaussianBlur(60)))
    d = ImageDraw.Draw(im)
    # roof eave with tiles
    _rect_grad(im, (0, 0, SW, 230), (120, 62, 40), (92, 44, 28))
    for x in range(0, SW, 46):
        d.polygon([(x, 230), (x + 23, 268), (x + 46, 230)], fill=(150, 72, 44))
    d.rectangle([0, 222, SW, 240], fill=(84, 52, 34))
    # wooden pillars
    for x in (260, 1150, 2040):
        _rect_grad(im, (x - 40, 240, x + 40, 960), (128, 84, 52), (96, 60, 36))
        d.rectangle([x - 52, 940, x + 52, 980], fill=(110, 70, 44))
        d.line([(x - 26, 250), (x - 26, 940)], fill=(160, 110, 70), width=5)
    im = _light_shaft(im, [(1300, 240), (1700, 240), (2200, 1296), (1400, 1296)], strength=55)
    im = _texture(im, seed=seed)
    fg = Image.new("RGBA", im.size, (0, 0, 0, 0)); fd = ImageDraw.Draw(fg)
    fd.rectangle([SW - 150, 0, SW, SH], fill=(70, 44, 28, 255))                   # near pillar, out of focus
    fd.ellipse([-120, 1060, 260, 1400], fill=(60, 110, 60, 255))                  # potted plant
    fd.rectangle([0, 1180, 200, SH], fill=(150, 70, 40, 255))
    return dict(bg=im, fg=_soft(fg, 10), floor=1060, light=(255, 214, 160))

def living_room(seed=0):
    im = _grad(SW, SH, (222, 214, 190), (206, 196, 168))
    d = ImageDraw.Draw(im)
    _rect_grad(im, (0, 940, SW, SH), (150, 110, 80), (112, 80, 56))
    for y in range(980, SH, 70):
        d.line([(0, y), (SW, y)], fill=(126, 92, 66), width=2)
    # window with curtains and soft daylight
    _rect_grad(im, (1500, 200, 2050, 720), (210, 232, 236), (180, 214, 200))
    d.rectangle([1500, 200, 2050, 720], outline=(120, 90, 60), width=14)
    d.line([(1775, 200), (1775, 720)], fill=(120, 90, 60), width=10)
    for x0 in (1420, 1980):
        d.polygon([(x0, 170), (x0 + 150, 170), (x0 + 120, 760), (x0 + 10, 760)], fill=(176, 70, 60))
    im = _light_shaft(im, [(1500, 300), (2050, 300), (1700, 1296), (900, 1296)], color=(255, 246, 220), strength=60, blur=50)
    d = ImageDraw.Draw(im)
    # sofa
    d.rounded_rectangle([380, 700, 1300, 1000], 40, fill=(86, 104, 96))
    d.rounded_rectangle([340, 820, 1340, 1030], 30, fill=(98, 118, 108))
    for x in (470, 800, 1130):
        d.rounded_rectangle([x - 150, 720, x + 150, 840], 30, fill=(110, 132, 120))
    # clock, calendar, family photo
    d.ellipse([700, 230, 860, 390], fill=(246, 240, 226), outline=(90, 60, 40), width=8)
    d.line([(780, 310), (780, 260)], fill=(40, 30, 20), width=6); d.line([(780, 310), (822, 330)], fill=(40, 30, 20), width=6)
    d.rectangle([300, 300, 480, 520], fill=(250, 248, 240), outline=(200, 190, 170), width=3)
    d.rectangle([300, 300, 480, 350], fill=(200, 50, 40))
    for r in range(4):
        for c in range(5):
            d.rectangle([314 + c * 32, 370 + r * 34, 334 + c * 32, 390 + r * 34], fill=(220, 214, 200))
    d.rectangle([1000, 240, 1260, 420], fill=(120, 84, 50)); d.rectangle([1020, 260, 1240, 400], fill=(160, 150, 130))
    # ceiling fan shadow and a side table with a steel tumbler
    d.rectangle([1420, 880, 1640, 1000], fill=(120, 80, 50)); d.rectangle([1450, 830, 1490, 880], fill=(196, 200, 206))
    im = _shadow(im, (300, 960, 1420, 1080), 80, 30)
    return dict(bg=_texture(im, seed=seed), fg=None, floor=1080, light=(255, 238, 210))

def kitchen(seed=0):
    im = _grad(SW, SH, (236, 232, 220), (220, 214, 200))
    d = ImageDraw.Draw(im)
    for x in range(0, SW, 80):                     # wall tiles
        for y in range(380, 900, 80):
            d.rectangle([x + 2, y + 2, x + 78, y + 78], fill=(226, 230, 228), outline=(200, 204, 200))
    _rect_grad(im, (0, 880, SW, 960), (90, 90, 96), (70, 70, 76))             # granite counter
    _rect_grad(im, (0, 960, SW, SH), (150, 116, 84), (120, 90, 64))           # cabinets
    for x in range(0, SW, 300):
        d.rectangle([x + 10, 990, x + 290, SH], outline=(110, 80, 56), width=6)
        d.rectangle([x + 140, 1030, x + 160, 1080], fill=(200, 200, 200))
    # stove, pressure cooker, steel vessels
    d.rounded_rectangle([700, 830, 1200, 890], 10, fill=(40, 40, 44))
    d.rounded_rectangle([760, 690, 920, 840], 30, fill=(186, 190, 196)); d.rectangle([820, 650, 860, 700], fill=(40, 40, 44))
    d.ellipse([980, 760, 1140, 840], fill=(170, 174, 180))
    d.rectangle([100, 220, 1300, 240], fill=(120, 86, 56))
    for i, x in enumerate(range(140, 1260, 110)):
        h = 60 + (i % 3) * 25
        d.rounded_rectangle([x, 220 - h, x + 80, 220], 10, fill=(196, 200, 206) if i % 2 else (180, 186, 194))
    # window with light and a fridge
    _rect_grad(im, (1450, 300, 1850, 700), (220, 240, 236), (190, 220, 204))
    d.rectangle([1450, 300, 1850, 700], outline=(110, 90, 70), width=12)
    d.rounded_rectangle([1950, 260, 2280, 1296], 20, fill=(224, 228, 230)); d.line([(1950, 640), (2280, 640)], fill=(180, 184, 188), width=4)
    for i, c in enumerate([(220, 80, 60), (60, 140, 200), (240, 190, 60)]):
        d.rectangle([2000 + i * 70, 420, 2040 + i * 70, 470], fill=c)
    im = _light_shaft(im, [(1450, 340), (1850, 340), (1400, 1296), (800, 1296)], strength=55, blur=50)
    return dict(bg=_texture(im, seed=seed), fg=None, floor=1110, light=(255, 244, 222))

def tea_shop(seed=0):
    """Sasi's tea shop, halfway into a café ("Sasi's Brew")."""
    im = _grad(SW, SH, (240, 200, 140), (220, 170, 110))
    d = ImageDraw.Draw(im)
    _rect_grad(im, (0, 0, SW, 180), (40, 90, 70), (30, 70, 54))                 # old green awning
    for x in range(0, SW, 120):
        d.polygon([(x, 180), (x + 60, 220), (x + 120, 180)], fill=(220, 190, 80) if (x // 120) % 2 else (40, 90, 70))
    # half-painted wall: old yellow / new teal
    _rect_grad(im, (1200, 180, SW, 900), (64, 134, 140), (50, 110, 116))
    for y in range(200, 900, 60):
        d.line([(1180 + (y % 120) / 4, y), (1220 + (y % 120) / 4, y + 40)], fill=(90, 150, 150), width=10)
    # sign boards
    d.rounded_rectangle([200, 260, 900, 420], 12, fill=(250, 246, 232), outline=(120, 90, 60), width=8)
    d.rounded_rectangle([1400, 260, 2000, 420], 30, fill=(30, 40, 46), outline=(230, 200, 120), width=6)
    # counter with glass jars and a kettle
    _rect_grad(im, (0, 760, SW, 860), (130, 90, 60), (110, 76, 50))
    _rect_grad(im, (0, 860, SW, SH), (90, 64, 44), (70, 48, 32))
    for i, x in enumerate(range(160, 1100, 150)):
        d.rounded_rectangle([x, 620, x + 110, 760], 16, fill=(214, 230, 232), outline=(170, 190, 196), width=4)
        d.rounded_rectangle([x + 10, 680, x + 100, 752], 10, fill=[(214, 150, 70), (236, 200, 120), (190, 90, 60)][i % 3])
        d.rectangle([x + 20, 600, x + 90, 624], fill=(200, 60, 50))
    d.ellipse([1250, 620, 1420, 760], fill=(186, 190, 196)); d.line([(1420, 670), (1480, 640)], fill=(160, 164, 170), width=14)
    # string lights for the new café
    pts = [(x, 470 + 40 * math.sin(x / 260)) for x in range(0, SW + 40, 40)]
    d.line(pts, fill=(60, 50, 40), width=3)
    glow = Image.new("L", im.size, 0); gd = ImageDraw.Draw(glow)
    for x, y in pts[::3]:
        d.ellipse([x - 9, y + 4, x + 9, y + 24], fill=(255, 230, 150)); gd.ellipse([x - 40, y - 26, x + 40, y + 54], fill=110)
    im = Image.composite(Image.new("RGB", im.size, (255, 220, 140)), im, glow.filter(ImageFilter.GaussianBlur(20)))
    fg = Image.new("RGBA", im.size, (0, 0, 0, 0)); fd = ImageDraw.Draw(fg)
    fd.rounded_rectangle([1900, 1000, 2400, 1400], 20, fill=(120, 84, 56, 255))         # near bench
    fd.rounded_rectangle([60, 1040, 260, 1300], 30, fill=(226, 236, 236, 230))          # glass in the foreground
    return dict(bg=_texture(im, seed=seed), fg=_soft(fg, 12), floor=1100, light=(255, 220, 160))

def road(seed=0):
    rnd = random.Random(seed)
    im = _grad(SW, SH, (170, 206, 232), (236, 222, 196))
    d = ImageDraw.Draw(im)
    for i in range(7):                                   # shop fronts
        x = i * 340 - 40
        h = rnd.randint(380, 520)
        c = rnd.choice([(230, 196, 120), (200, 120, 90), (150, 180, 160), (226, 220, 206), (180, 150, 200)])
        d.rectangle([x, 900 - h, x + 330, 900], fill=c)
        d.rectangle([x + 20, 900 - h + 30, x + 310, 900 - h + 120], fill=(250, 248, 240))         # blank flex board
        d.rectangle([x + 40, 700, x + 290, 900], fill=(60, 50, 44))
    for x in (300, 1300, 2200):                         # electric poles and sagging wires
        d.rectangle([x - 12, 120, x + 12, 960], fill=(130, 130, 126))
    for y0 in (170, 200, 230):
        d.line([(x, y0 + 40 * math.sin(x / 300)) for x in range(0, SW, 30)], fill=(50, 50, 50), width=3)
    g = Image.new("RGBA", im.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(g)
    for i in range(4):
        _palm(gd, 150 + i * 650, 420, 0.8, (70, 120, 70, 255))
    im.paste(_soft(g, 3), (0, 0), _soft(g, 3))
    im = Image.blend(im, Image.new("RGB", im.size, (240, 226, 200)), 0.18)
    d = ImageDraw.Draw(im)
    _rect_grad(im, (0, 900, SW, SH), (90, 90, 92), (60, 60, 64))
    d.line([(SW / 2, 900), (SW / 2 - 200, SH)], fill=(230, 230, 220), width=14)
    d.ellipse([900, 1080, 1300, 1170], fill=(44, 44, 46)); d.ellipse([930, 1090, 1270, 1150], fill=(80, 100, 110))    # pothole
    return dict(bg=_texture(im, seed=seed), fg=None, floor=1150, light=(255, 240, 214))

def wedding_hall(seed=0):
    im = _grad(SW, SH, (120, 40, 50), (70, 24, 32))
    d = ImageDraw.Draw(im)
    for x in range(0, SW, 180):                          # flower strings
        for y in range(0, 700, 36):
            d.ellipse([x + 80, y, x + 104, y + 24], fill=(250, 190, 60) if (y // 36) % 2 else (250, 250, 240))
    d.rounded_rectangle([500, 520, 1800, 960], 30, fill=(150, 50, 60), outline=(230, 190, 90), width=10)
    _rect_grad(im, (0, 960, SW, SH), (190, 150, 110), (150, 110, 80))
    for i in range(8):
        x = 100 + i * 290
        d.rounded_rectangle([x, 1020, x + 200, 1140], 16, fill=(230, 220, 200))
    glow = Image.new("L", im.size, 0); ImageDraw.Draw(glow).ellipse([700, 200, 1600, 900], fill=120)
    im = Image.composite(Image.new("RGB", im.size, (255, 210, 150)), im, glow.filter(ImageFilter.GaussianBlur(120)))
    return dict(bg=_texture(im, seed=seed), fg=None, floor=1120, light=(255, 214, 170))

def video_call(seed=0):
    """A laptop call: Reshma's flat in Germany (grey winter light) inside a laptop frame on Unni's desk."""
    room = _grad(SW, SH, (190, 196, 204), (150, 156, 166))
    d = ImageDraw.Draw(room)
    _rect_grad(room, (1500, 160, 2100, 800), (226, 232, 240), (206, 214, 226))
    d.rectangle([1500, 160, 2100, 800], outline=(240, 240, 240), width=20)
    for i in range(60):
        x, y = random.Random(i).randint(1520, 2080), random.Random(i * 7).randint(180, 780)
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(255, 255, 255))          # snow
    d.rectangle([200, 300, 700, 900], fill=(214, 206, 190)); d.rectangle([200, 300, 700, 330], fill=(120, 110, 100))   # shelf
    return dict(bg=_texture(room, seed=seed), fg=None, floor=1180, light=(214, 226, 240), frame=True)

def phone_chat(seed=0):
    im = _grad(SW, SH, (36, 40, 46), (24, 26, 30))
    return dict(bg=im, fg=None, floor=1150, light=(220, 230, 255), chat=True)

SETS = {"verandah": verandah, "living_room": living_room, "kitchen": kitchen, "tea_shop": tea_shop,
        "road": road, "wedding_hall": wedding_hall, "video_call": video_call, "phone_chat": phone_chat}

@lru_cache(maxsize=16)
def get(name, seed=0):
    return SETS.get(name, living_room)(seed)
