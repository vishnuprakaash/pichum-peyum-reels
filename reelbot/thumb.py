"""YouTube thumbnail (1280x720, 16:9) for serial episodes, drawn in the same puppet style as the reel covers.
YouTube asks for 16:9 custom thumbnails even for vertical videos. Text on the left, the big face on the right."""
import math, sys, json
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
from .puppets import sprite, location
from .cover import _f, _runs, ML_B, LAT_B, YELLOW, WHITE, BLUE, RED
from .config import WATERMARK

W, H = 1280, 720
TEXT_W = 700      # left column for text

def _fit_line(d, x, y, s, size, ml_fill, lat_fill=None, max_w=TEXT_W - 40):
    lat_fill = lat_fill or ml_fill
    while True:
        parts = [(t, _f(ML_B if ml else LAT_B, size if ml else int(size * 0.93)), ml) for t, ml in _runs(s)]
        total = sum(d.textlength(t, font=f) for t, f, _ in parts)
        if total <= max_w or size < 36:
            break
        size -= 4
    for t, f, ml in parts:
        d.text((x, y), t, font=f, fill=ml_fill if ml else lat_fill, stroke_width=8, stroke_fill=(0, 0, 0), anchor="lm")
        x += d.textlength(t, font=f)

def build(cover, out_png, episode_label=""):
    loc = cover.get("location", "living_room")
    if loc in ("phone_chat", "video_call"):
        loc = "living_room"
    bg = location(loc, W, H, seed=5).convert("RGB")
    im = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(5))).enhance(0.5)
    burst = Image.new("RGBA", (W, H), (0, 0, 0, 0)); bd = ImageDraw.Draw(burst)
    cx, cy = 980, 420
    for i in range(24):
        pts = [(cx, cy)] + [(cx + 1500 * math.cos(math.radians(a)), cy + 1500 * math.sin(math.radians(a)))
                            for a in (i * 15, i * 15 + 7.5)]
        bd.polygon(pts, fill=(230, 40, 40, 70))
    im.paste(burst, (0, 0), burst)
    u = sprite(cover.get("character", "Appu"), mouth=1, eyes="open", expr=cover.get("expression", "shocked"), scale=1.0)
    u = u.crop((0, 0, u.width, int(u.height * 0.62)))        # head and shoulders: the face sells it
    k = 700 / u.height
    u = u.resize((int(u.width * k), 700), Image.LANCZOS)
    im.paste(u, (W - u.width + 60, H - u.height + 40), u)
    d = ImageDraw.Draw(im)
    if episode_label:
        d.rounded_rectangle([40, 34, 40 + d.textlength(episode_label, font=_f(LAT_B, 34)) + 36, 92], 14, fill=RED)
        d.text((58, 63), episode_label, font=_f(LAT_B, 34), fill=WHITE, anchor="lm")
    _fit_line(d, 48, 170, cover.get("line1", ""), 92, WHITE, BLUE)
    _fit_line(d, 48, 285, cover.get("line2", ""), 92, WHITE, WHITE)
    st_text = cover.get("sticker", "").strip()
    if st_text:          # mixed Malayalam/Latin text: each run gets a font that has its letters
        size = 110
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        while True:
            parts = [(t, _f(ML_B if ml else LAT_B, size if ml else int(size * 0.9))) for t, ml in _runs(st_text)]
            tw = sum(tmp.textlength(t, font=f) for t, f in parts)
            if tw <= 520 or size < 50: break
            size -= 6
        bw, bh = int(tw + 80), size + 70
        st = Image.new("RGBA", (bw + 20, bh + 20), (0, 0, 0, 0)); sd = ImageDraw.Draw(st)
        sd.rounded_rectangle([10, 10, 10 + bw, 10 + bh], 26, fill=YELLOW, outline=(0, 0, 0), width=8)
        x = 10 + (bw - tw) / 2
        for t, f in parts:
            sd.text((x, 10 + bh // 2), t, font=f, fill=RED, anchor="lm")
            x += sd.textlength(t, font=f)
        st = st.rotate(4, expand=True, resample=Image.BICUBIC)
        im.paste(st, (40, 375), st)
    _fit_line(d, 48, 640, cover.get("tag", ""), 70, YELLOW, YELLOW)
    if WATERMARK:
        d.text((W - 30, 30), WATERMARK, font=_f(LAT_B, 30), fill=WHITE, stroke_width=3, stroke_fill=(0, 0, 0), anchor="ra")
    im.save(out_png)
    return out_png

if __name__ == "__main__":  # python -m reelbot.thumb script.json thumb.png
    j = json.load(open(sys.argv[1], encoding="utf-8"))
    build(j["thumbnail"], sys.argv[2], j.get("episode_label", ""))
