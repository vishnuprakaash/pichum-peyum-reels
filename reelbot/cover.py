"""Click-bait Instagram cover (1080x1920), drawn in the reel's own puppet style. Free, no image AI.
Key text and the face stay inside the profile-grid crop (roughly y 240-1680)."""
import math, re, sys, json
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
from .puppets import sprite, location
from .config import WATERMARK

W, H = 1080, 1920
ML_B = "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf"
LAT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
YELLOW, WHITE, BLUE, RED = (255, 214, 0), (255, 255, 255), (66, 200, 255), (200, 20, 20)

def _f(path, size):
    return ImageFont.truetype(path, size)

def _runs(s):
    """Split text into Malayalam / non-Malayalam runs so each gets a font that has its glyphs."""
    return [(m.group(), bool(re.match(r"[ഀ-ൿ]", m.group())))
            for m in re.finditer(r"[ഀ-ൿ‌‍]+|[^ഀ-ൿ‌‍]+", s)]

def _line(d, y, s, size, ml_fill=WHITE, lat_fill=None, max_w=W - 80):
    lat_fill = lat_fill or ml_fill
    while True:
        parts = [(t, _f(ML_B if ml else LAT_B, size if ml else int(size * 0.93)), ml) for t, ml in _runs(s)]
        total = sum(d.textlength(t, font=f) for t, f, _ in parts)
        if total <= max_w or size < 50:
            break
        size -= 6
    x = (W - total) / 2
    for t, f, ml in parts:
        d.text((x, y), t, font=f, fill=ml_fill if ml else lat_fill, stroke_width=10, stroke_fill=(0, 0, 0), anchor="lm")
        x += d.textlength(t, font=f)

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

def build(cover, out_png):
    loc = cover.get("location", "tea_shop")
    if loc in ("phone_chat", "video_call"):
        loc = "living_room"
    bg = location(loc, W, H, seed=3).convert("RGB")
    im = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(6))).enhance(0.55)
    burst = Image.new("RGBA", (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(burst)
    cx, cy = W // 2, 1150
    for i in range(24):
        pts = [(cx, cy)] + [(cx + 1500 * math.cos(math.radians(a)), cy + 1500 * math.sin(math.radians(a)))
                            for a in (i * 15, i * 15 + 7.5)]
        bd.polygon(pts, fill=(230, 40, 40, 70))
    im.paste(burst, (0, 0), burst)
    prop = cover.get("prop", "none")
    u = sprite(cover.get("character", "Unni"), mouth=1, eyes="open", expr=cover.get("expression", "shocked"), scale=1.35)
    ux = (W - u.width) // 2 - (150 if prop != "none" else 0)
    im.paste(u, (ux, 960), u)
    if prop in ("phone_buffering", "phone_message"):
        p = _phone(prop); im.paste(p, (660, 1250), p)
    elif prop == "money":
        p = _money(); im.paste(p, (680, 1330), p)
    d = ImageDraw.Draw(im)
    _line(d, 360, cover.get("line1", ""), 120, WHITE, BLUE)
    _line(d, 500, cover.get("line2", ""), 120, WHITE, WHITE)
    st_text = cover.get("sticker", "").strip()
    if st_text:
        st = Image.new("RGBA", (900, 250), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
        ml = any(m for _, m in _runs(st_text))
        size = 150
        while True:
            f = _f(ML_B if ml else LAT_B, size)
            tw = sd.textlength(st_text, font=f)
            if tw <= 780 or size < 60: break
            size -= 8
        bw = int(tw + 100)
        x0 = (900 - bw) // 2
        sd.rounded_rectangle([x0, 10, x0 + bw, 240], 30, fill=YELLOW, outline=(0, 0, 0), width=10)
        sd.text((450, 125), st_text, font=f, fill=RED, anchor="mm")
        st = st.rotate(5, expand=True, resample=Image.BICUBIC)
        im.paste(st, ((W - st.width) // 2, 590), st)
    _line(d, 900, cover.get("tag", ""), 96, YELLOW, YELLOW)
    if WATERMARK:
        d.text((W - 40, 120), WATERMARK, font=_f(LAT_B, 40), fill=WHITE, stroke_width=3, stroke_fill=(0, 0, 0), anchor="ra")
    im.save(out_png)
    return out_png

if __name__ == "__main__":  # python -m reelbot.cover script.json cover.png
    build(json.load(open(sys.argv[1], encoding="utf-8"))["cover"], sys.argv[2])
