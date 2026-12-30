"""Cover for the acted digital arrest reel, in the reel's own character style. Text and faces stay inside the grid crop (y 240-1680)."""
import math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); sys.path.insert(0, str(Path(__file__).parent.parent))
import render as r
from reelbot.cover import _text, _f, LAT_B, YELLOW, WHITE, RED
from PIL import Image, ImageDraw, ImageFilter
W, H = 1080, 1920
def half(room, fx, blur=5): return r.room(room, 1.15, fx, .4, blur)
left = half("bg_office", .5, 4); d = ImageDraw.Draw(left, "RGBA")
for k in range(20):
    a = k * math.pi / 10; b = a + math.pi / 20
    d.polygon([(300, 1000)] + [(300 + 2400 * math.cos(x), 1000 + 2400 * math.sin(x)) for x in (a, b)], fill=(225, 45, 35, 120))
def put(im, name, face_x, face_y, k, lvl):
    f = r.FACE[name]["mouth"]; s = r.acted(name, lvl, False); s = s.resize((int(s.width * k), int(s.height * k)), Image.LANCZOS)
    im.paste(s, (int(face_x - f[0] * k), int(face_y - f[1] * k)), s)
put(left, "officer", 275, 1105, 1.75, 1.0)
right = half("bg_home", .7)
put(right, "ammamma_phone", 815, 1160, 1.75, 0)
mask = Image.new("L", (W * 2, H * 2), 0); ImageDraw.Draw(mask).polygon([(620 * 2, 0), (W * 2, 0), (W * 2, H * 2), (460 * 2, H * 2)], fill=255)
im = Image.composite(right, left, mask.resize((W, H), Image.LANCZOS)); d = ImageDraw.Draw(im, "RGBA")
d.line([(620, -5), (460, H + 5)], fill=(255, 255, 255, 255), width=16)
top = Image.new("RGBA", (W, H), (0, 0, 0, 0)); g = ImageDraw.Draw(top)
for y in range(720): g.line((0, y, W, y), fill=(0, 0, 0, int(190 * min(1, (720 - y) / 300))))
for y in range(1380, H): g.line((0, y, W, y), fill=(0, 0, 0, int(200 * min(1, (y - 1380) / 160))))
im = Image.alpha_composite(im.convert("RGBA"), top).convert("RGB")
_text(im, (50, 250, 1030, 430), [("DIGITAL ARREST!", WHITE)], 112, 12)
_text(im, (50, 1440, 1030, 1660), [("അമ്മൂമ്മയോട് വേണ്ട!", YELLOW)], 120, 13)
st = Image.new("RGBA", (640, 210), (0, 0, 0, 0)); q = ImageDraw.Draw(st); q.rounded_rectangle((8, 8, 632, 202), 28, fill=YELLOW, outline=(0, 0, 0), width=11)
_text(st, (24, 20, 616, 190), [("₹2 ലക്ഷം അയക്ക്!", RED)], 100, 0); st = st.rotate(4, Image.BICUBIC, expand=True)
im.paste(st, (60, 440), st)
ImageDraw.Draw(im).text((1040, 145), "@pottum.podiyum", font=_f(LAT_B, 40), fill=WHITE, stroke_width=4, stroke_fill=(0, 0, 0), anchor="rm")
im.save(sys.argv[1])
