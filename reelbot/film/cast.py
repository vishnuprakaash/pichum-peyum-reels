"""Redrawn cast for the serial: semi-realistic shaded illustration (about 6 heads tall), expressive faces,
posable arms and real clothes. Original characters only. Head and body are drawn separately and cached,
so lip sync only redraws the head."""
import math
from functools import lru_cache
from PIL import Image, ImageDraw, ImageChops, ImageFilter
from .paint import Canvas, hexc, darker, lighter, mix, mirror

EXPRESSIONS = ["neutral", "deadpan", "smile", "shocked", "annoyed", "sad", "excited"]
POSES = ["rest", "talk", "point", "hips", "phone", "shrug"]

FIG_W, FIG_H = 760, 1880          # full figure canvas (1x units)
HEAD_C = (380, 290)               # head centre inside the figure
HEAD_W, HEAD_H = 440, 560         # head canvas

CAST = {
    "Unni": dict(skin="#b07655", hair="#1a1412", style="messy", jaw=1.0, chin=1.0, eye=1.0, brow=1.0, lips="#8a4a40",
                 glasses=True, beard="stubble", age=0, build=1.0, height=1.0,
                 top="check", top_c="#4f79a8", top_c2="#2f4f78", sleeve="half", lower="mundu", lower_c="#f4f1e6", border="#c9a44a",
                 shoes="sandal", acc=[]),
    "Appu": dict(skin="#bf8a62", hair="#120d0b", style="quiff", jaw=0.94, chin=1.05, eye=1.05, brow=0.9, lips="#94574a",
                 glasses=False, beard=None, age=0, build=0.92, height=1.02,
                 top="hoodie", top_c="#33343f", top_c2="#ff8a3d", sleeve="long", lower="jeans", lower_c="#2d4466", border=None,
                 shoes="sneaker", acc=["earbuds"]),
    "Amma": dict(skin="#b97f5a", hair="#1d1513", style="plait", jaw=0.95, chin=0.95, eye=1.05, brow=0.8, lips="#9a4b45",
                 glasses=False, beard=None, age=1, build=0.98, height=0.93, fem=True,
                 top="kurta", top_c="#9e2f3a", top_c2="#e6b84a", sleeve="threeq", lower="churidar", lower_c="#e6c98a", border=None,
                 shoes="sandal", acc=["dupatta", "bangles", "chain"]),
    "Achan": dict(skin="#a46d4b", hair="#8e8b87", style="bald", jaw=1.08, chin=1.0, eye=0.95, brow=1.1, lips="#7e4a3e",
                  glasses=False, beard="moustache_grey", age=1, build=1.12, height=0.99,
                  top="shirt", top_c="#f3f2ec", top_c2="#d9d7cd", sleeve="half", lower="mundu", lower_c="#f4f1e6", border="#c9a44a",
                  shoes="sandal", acc=["pen"]),
    "Ammamma": dict(skin="#b58763", hair="#ecebe6", style="bun", jaw=0.92, chin=0.9, eye=0.95, brow=0.7, lips="#8f5a50",
                    glasses=False, beard=None, age=2, build=0.95, height=0.86, fem=True,
                    top="setmundu", top_c="#f7f3e6", top_c2="#d1a33a", sleeve="half", lower="mundu", lower_c="#f7f3e6", border="#d1a33a",
                    shoes="none", acc=["cord_glasses"]),
    "Sasi": dict(skin="#95603f", hair="#17110f", style="short", jaw=1.15, chin=1.05, eye=0.95, brow=1.2, lips="#73423a",
                 glasses=False, beard="moustache_big", age=1, build=1.28, height=0.96,
                 top="shirt", top_c="#e8dcc0", top_c2="#c8b890", sleeve="half", lower="mundu", lower_c="#f4f1e6", border=None,
                 shoes="sandal", acc=["scarf", "towel"]),
    "Reshma": dict(skin="#c2906b", hair="#1b1311", style="tied", jaw=0.92, chin=0.95, eye=1.08, brow=0.8, lips="#a0514b",
                   glasses=False, beard=None, age=0, build=0.92, height=0.94, fem=True,
                   top="jacket", top_c="#2c5d63", top_c2="#e9e4da", sleeve="long", lower="jeans", lower_c="#2b3550", border=None,
                   shoes="sneaker", acc=["studs"]),
}

# ---------------------------------------------------------------- head
@lru_cache(maxsize=600)
def head(name, expr="neutral", mouth=0, eyes="open", look=0.0):
    s = CAST[name]; fem = s.get("fem", False)
    cv = Canvas(HEAD_W, HEAD_H, HEAD_W // 2, HEAD_H // 2 + 10)
    skin, hair = hexc(s["skin"]), hexc(s["hair"])
    jw, ch = s["jaw"], s["chin"]
    face_half = [(0, -150), (70, -140), (112, -98), (124, -30), (122, 30), (112, 82), (88 * jw, 124), (52 * jw, 152 * ch), (0, 164 * ch)]
    outline = [(0, -150)] + face_half[1:] + [(-x, y) for x, y in reversed(face_half[1:-1])]
    # hair behind the head
    st = s["style"]
    if st in ("plait", "tied"):
        cv.shape([(0, -168), (96, -150), (140, -80), (146, 20), (128, 90), (-128, 90), (-146, 20), (-140, -80), (-96, -150)], hair, shade=0.35)
    if st == "bun":
        cv.shape([(0, -160), (90, -146), (128, -80), (132, -10), (-132, -10), (-128, -80), (-90, -146)], darker(hair, 0.9), shade=0.35)
    if st == "bun":
        cv.oval(-46, -214, 46, -140, darker(hair, 0.93), shade=0.45, depth=10)
        cv.stroke([(-30, -190), (0, -204), (30, -190)], (190, 188, 182, 255), 2)
    if st == "tied":
        cv.shape([(110, -60), (172, 0), (178, 110), (150, 200), (120, 150), (128, 40)], hair, shade=0.4)
    # ears
    for sg in (-1, 1):
        cv.shape([(sg * 112, -24), (sg * 140, -34), (sg * 150, 0), (sg * 140, 44), (sg * 116, 52)], darker(skin, 0.95), shade=0.3, light=0.05, depth=6)
        cv.stroke([(sg * 128, -10), (sg * 138, 8), (sg * 128, 30)], darker(skin, 0.7), 2)
    fm = cv.shape(outline, skin, shade=0.32, light=0.14, depth=22)
    # cheek warmth
    for sg in (-1, 1):
        m = cv.ellipse_mask(sg * 62 - 34, 46, sg * 62 + 34, 86).filter(ImageFilter.GaussianBlur(14 * cv.k))
        cv.im.paste(Image.new("RGBA", cv.im.size, (205, 95, 80, 255)), (0, 0), m.point(lambda v: int(v * 0.22)))
    # age
    lw = darker(skin, 0.72)
    if s["age"] >= 1:
        cv.stroke([(-50, -112), (0, -118), (50, -112)], lw, 1.6)
        for sg in (-1, 1):
            cv.stroke([(sg * 40, 62), (sg * 56, 98), (sg * 52, 120)], lw, 1.6)
    if s["age"] >= 2:
        cv.stroke([(-58, -96), (0, -101), (58, -96)], lw, 1.6)
        for sg in (-1, 1):
            cv.stroke([(sg * 96, -6), (sg * 108, 4)], lw, 1.5); cv.stroke([(sg * 94, 6), (sg * 106, 18)], lw, 1.5)
            cv.stroke([(sg * 30, 140), (sg * 46, 126)], lw, 1.5)
    # stubble / beard
    if s["beard"] == "stubble":
        m = cv.mask([(0, 168), (56, 154), (92, 124), (114, 70), (100, 70), (70, 110), (30, 120), (0, 124), (-30, 120), (-70, 110), (-100, 70), (-114, 70), (-92, 124), (-56, 154)])
        m = m.filter(ImageFilter.GaussianBlur(8 * cv.k)).point(lambda v: int(v * 0.2))
        cv.im.paste(Image.new("RGBA", cv.im.size, darker(skin, 0.5)), (0, 0), m)
    # eyes
    big = {"shocked": 1.22, "excited": 1.08}.get(expr, 1.0) * s["eye"]
    lid = {"deadpan": 0.45, "annoyed": 0.32, "sad": 0.2, "smile": 0.12}.get(expr, 0.0)
    ey = -8
    for sg in (-1, 1):
        ex = sg * 50
        if eyes == "closed" or (expr == "smile" and mouth == 0 and False):
            cv.stroke([(ex - 26, ey + 2), (ex, ey + 9), (ex + 26, ey + 2)], (40, 25, 20, 255), 3.2)
        else:
            w, h = 28 * big, 17 * big
            eye_pts = [(ex - w, ey + 2), (ex - w * 0.4, ey - h), (ex + w * 0.5, ey - h * 0.95), (ex + w, ey + 1), (ex + w * 0.3, ey + h * 0.75), (ex - w * 0.5, ey + h * 0.7)]
            em = cv.mask(eye_pts)
            cv.fill(em, (250, 246, 240, 255), shade=0.25, light=0, depth=6, line=False)
            ir = 12.5 * big
            ix = ex + look * 8
            iris = cv.ellipse_mask(ix - ir, ey - ir - 1, ix + ir, ey + ir - 1)
            cv.fill(iris, (78, 46, 30, 255), shade=0.5, light=0, depth=5, line=False, clip=em)
            cv.fill(cv.ellipse_mask(ix - ir * 0.5, ey - ir * 0.5 - 1, ix + ir * 0.5, ey + ir * 0.5 - 1), (18, 10, 8, 255), shade=0, light=0, line=False, clip=em)
            cv.dot(ix - 4, ey - 6, 3.6, (255, 255, 255, 235))
            if lid > 0:      # heavy upper lid
                cut = ey - h + 2 * h * lid
                lm = Image.new("L", cv.im.size, 0)
                ImageDraw.Draw(lm).rectangle([0, 0, cv.im.size[0], (cv.oy + cut) * cv.k], fill=255)
                cv.fill(ImageChops.multiply(lm, em), darker(skin, 0.9), shade=0, light=0, line=False)
                cv.stroke([(ex - w, cut + 2), (ex + w, cut + 1)], (35, 22, 18, 255), 3)
            # upper lash line and lower lid
            cv.stroke([(ex - w - 2, ey + 3), (ex - w * 0.4, ey - h - 1), (ex + w * 0.5, ey - h - 0.5), (ex + w + 3, ey)], (30, 18, 14, 255), 3.6 if fem else 3)
            cv.stroke([(ex - w * 0.6, ey + h * 0.8), (ex + w * 0.4, ey + h * 0.85)], darker(skin, 0.68), 1.4)
            if s["age"] >= 1:
                cv.stroke([(ex - w * 0.6, ey + h + 8), (ex + w * 0.4, ey + h + 9)], darker(skin, 0.78), 1.3)
        # brows
        bt = s["brow"]
        bcol = (150, 146, 140, 255) if s["hair"] in ("#ecebe6", "#8e8b87") else darker(hair, 1.0)
        by = ey - 40 + {"shocked": -16, "excited": -10, "annoyed": 6, "sad": -2, "smile": -3}.get(expr, 0)
        inner, outer = {"annoyed": (10, -4), "sad": (-10, 6), "shocked": (-4, 0)}.get(expr, (0, 0))
        bp = [(ex - sg * 30, by + inner), (ex, by - 7 + (inner + outer) / 2), (ex + sg * 32, by + outer + 2)]
        cv.stroke(bp, bcol, 7.5 * bt)
    # glasses
    if s["glasses"]:
        g = (28, 26, 30, 255)
        for sg in (-1, 1):
            ex = sg * 50
            k = cv.k
            ImageDraw.Draw(cv.im).rounded_rectangle([(cv.ox + ex - 40) * k, (cv.oy + ey - 28) * k, (cv.ox + ex + 40) * k, (cv.oy + ey + 26) * k],
                                                    radius=16 * k, outline=g, width=int(4.5 * k))
            glare = cv.mask([(ex - 30, ey - 20), (ex - 14, ey - 22), (ex - 30, ey + 8)], smooth=False).filter(ImageFilter.GaussianBlur(3 * k))
            cv.im.paste(Image.new("RGBA", cv.im.size, (255, 255, 255, 255)), (0, 0), glare.point(lambda v: int(v * 0.35)))
        cv.stroke([(-11, ey - 6), (0, ey - 9), (11, ey - 6)], g, 4)
        cv.stroke([(-90, ey - 8), (-124, ey - 14)], g, 4, smooth=False); cv.stroke([(90, ey - 8), (124, ey - 14)], g, 4, smooth=False)
    # nose: side shadow, tip and nostrils
    nm = cv.mask([(6, 20), (16, 52), (18, 64), (8, 68)]).filter(ImageFilter.GaussianBlur(4 * cv.k))
    cv.im.paste(Image.new("RGBA", cv.im.size, darker(skin, 0.7)), (0, 0), nm.point(lambda v: int(v * 0.22)))
    cv.stroke([(-18, 66), (-10, 72), (0, 70), (10, 72), (18, 66)], darker(skin, 0.55), 2.4)
    cv.dot(-9, 67, 3.2, darker(skin, 0.4)); cv.dot(9, 67, 3.2, darker(skin, 0.4))
    # moustache
    if s["beard"] == "moustache_grey":
        cv.shape([(0, 82), (30, 78), (62, 96), (50, 104), (20, 96), (0, 100), (-20, 96), (-50, 104), (-62, 96), (-30, 78)], (120, 118, 114, 255), shade=0.3, depth=5)
    elif s["beard"] == "moustache_big":
        cv.shape([(0, 80), (36, 74), (78, 92), (88, 110), (60, 102), (24, 98), (0, 102), (-24, 98), (-60, 102), (-88, 110), (-78, 92), (-36, 74)], hexc("#141010"), shade=0.3, depth=5)
    # mouth
    my = 110
    lips = hexc(s["lips"])
    smile = expr in ("smile", "excited")
    if mouth == 0:
        if expr == "shocked":
            cv.oval(-14, my - 10, 14, my + 22, (70, 22, 24, 255), shade=0.2, light=0, depth=4)
        elif smile:
            cv.shape([(-40, my - 6), (0, my + 4), (40, my - 6), (24, my + 16), (0, my + 22), (-24, my + 16)], lips, shade=0.2, depth=4)
            cv.stroke([(-40, my - 6), (0, my + 6), (40, my - 6)], darker(lips, 0.55), 2.6)
        elif expr == "sad":
            cv.stroke([(-30, my + 10), (0, my + 2), (30, my + 10)], darker(lips, 0.6), 3.4)
        else:
            tilt = 4 if expr in ("deadpan", "annoyed") else 0
            cv.shape([(-30, my + tilt), (0, my - 3), (30, my), (14, my + 10), (-14, my + 10)], lips, shade=0.2, depth=4, light=0.05)
            cv.stroke([(-30, my + tilt), (0, my + 1), (30, my)], darker(lips, 0.5), 2.4)
    else:
        h = {1: 12, 2: 24, 3: 36}[mouth]; w = {1: 26, 2: 30, 3: 34}[mouth] + (8 if smile else 0)
        mm = cv.mask([(-w, my), (-w * 0.5, my - 6), (0, my - 5), (w * 0.5, my - 6), (w, my), (w * 0.6, my + h * 0.8), (0, my + h), (-w * 0.6, my + h * 0.8)])
        cv.fill(mm, (60, 18, 20, 255), shade=0.2, light=0, depth=4, line=False)
        cv.fill(cv.mask([(-w * 0.8, my - 2), (0, my - 4), (w * 0.8, my - 2), (w * 0.6, my + min(9, h * 0.4)), (-w * 0.6, my + min(9, h * 0.4))]),
                (244, 240, 232, 255), shade=0.1, light=0, line=False, clip=mm)
        if mouth >= 2:
            cv.fill(cv.ellipse_mask(-w * 0.55, my + h * 0.45, w * 0.55, my + h + 6), (190, 80, 82, 255), shade=0.2, light=0, line=False, clip=mm)
        cv.fill(ImageChops.subtract(mm.filter(ImageFilter.MaxFilter(int(5 * cv.k) * 2 + 1)), mm), lips, shade=0.15, light=0.05, depth=3, line=False)
    # front hair
    if st == "messy":
        cv.shape([(-128, -10), (-132, -90), (-100, -150), (-40, -186), (20, -192), (84, -172), (124, -120), (132, -40), (118, -20),
                  (110, -84), (78, -104), (54, -86), (30, -118), (2, -92), (-30, -116), (-60, -92), (-92, -110), (-110, -60)], hair, shade=0.35, light=0.18, depth=10)
        for p in ([(-60, -150), (-20, -170), (30, -168)], [(40, -150), (80, -140)]):
            cv.stroke(p, lighter(hair, 0.25), 2.2)
    elif st == "quiff":
        cv.shape([(-126, -20), (-130, -110), (-96, -170), (-30, -214), (50, -224), (110, -190), (132, -120), (128, -30), (112, -60),
                  (96, -112), (40, -128), (-20, -124), (-80, -116), (-108, -74)], hair, shade=0.35, light=0.2, depth=10)
        cv.stroke([(-40, -190), (20, -206), (80, -184)], lighter(hair, 0.3), 2.4)
        cv.stroke([(-20, -170), (40, -180), (90, -160)], lighter(hair, 0.22), 2)
        for sg in (-1, 1):
            cv.shape([(sg * 112, -40), (sg * 128, -36), (sg * 124, 10), (sg * 114, 6)], darker(hair, 1.0), shade=0, light=0, line=False)
    elif st == "short":
        cv.shape([(-128, -20), (-130, -100), (-90, -158), (-20, -180), (60, -176), (116, -136), (130, -60), (126, -20), (108, -88),
                  (60, -110), (0, -112), (-60, -110), (-108, -88)], hair, shade=0.35, light=0.15, depth=10)
    elif st == "bald":
        for sg in (-1, 1):
            cv.shape([(sg * 104, -100), (sg * 130, -70), (sg * 134, 0), (sg * 120, 20), (sg * 110, -40)], hair, shade=0.25, light=0.1, depth=6)
        sh = cv.ellipse_mask(-70, -150, 10, -100).filter(ImageFilter.GaussianBlur(10 * cv.k))
        cv.im.paste(Image.new("RGBA", cv.im.size, (255, 240, 220, 255)), (0, 0), sh.point(lambda v: int(v * 0.25)))
    elif st in ("plait", "bun", "tied"):
        cv.shape([(-126, 0), (-128, -80), (-96, -136), (-40, -160), (0, -158), (6, -140), (40, -160), (96, -136), (128, -80), (126, 0),
                  (110, -60), (70, -112), (10, -124), (-50, -116), (-104, -64)], hair, shade=0.35, light=0.18, depth=10)
        cv.stroke([(0, -158), (2, -126)], darker(hair, 0.6), 2.4)
        if s["hair"] == "#ecebe6":
            cv.stroke([(-80, -120), (-30, -146)], (200, 198, 192, 255), 2); cv.stroke([(30, -146), (80, -120)], (200, 198, 192, 255), 2)
    # accessories on the head
    if "earbuds" in s["acc"]:
        for sg in (-1, 1):
            cv.oval(sg * 140 - 9, 10, sg * 140 + 9, 30, (245, 245, 245, 255), shade=0.2, depth=3)
    if "studs" in s["acc"]:
        for sg in (-1, 1):
            cv.dot(sg * 138, 42, 5, (230, 200, 120, 255))
    return cv.result()

# ---------------------------------------------------------------- body
def _arm_points(side, sx, sy, a1, a2, L1, L2):
    ex = sx + side * L1 * math.sin(math.radians(a1)); ey = sy + L1 * math.cos(math.radians(a1))
    wx = ex + side * L2 * math.sin(math.radians(a2)); wy = ey + L2 * math.cos(math.radians(a2))
    return (ex, ey), (wx, wy)

def _capsule(cv, p0, p1, r0, r1):
    m = Image.new("L", cv.im.size, 0); d = ImageDraw.Draw(m); k = cv.k
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0]); nx, ny = -math.sin(ang), math.cos(ang)
    pts = [(p0[0] + nx * r0, p0[1] + ny * r0), (p1[0] + nx * r1, p1[1] + ny * r1), (p1[0] - nx * r1, p1[1] - ny * r1), (p0[0] - nx * r0, p0[1] - ny * r0)]
    d.polygon(cv.T(pts), fill=255)
    for (x, y), r in ((p0, r0), (p1, r1)):
        d.ellipse([(cv.ox + x - r) * k, (cv.oy + y - r) * k, (cv.ox + x + r) * k, (cv.oy + y + r) * k], fill=255)
    return m

POSE_ANGLES = {   # (right upper, right fore), (left upper, left fore): degrees from straight down, + = outward
    "rest":  ((7, 3), (7, 3)),
    "talk":  ((14, 160), (7, 3)),
    "point": ((80, 86), (7, 3)),
    "hips":  ((40, -22), (40, -22)),
    "phone": ((8, -150), (7, 3)),
    "shrug": ((22, 120), (22, 120)),
}

@lru_cache(maxsize=120)
def body(name, pose="rest", scarf=None):
    s = CAST[name]; b = s["build"]; fem = s.get("fem", False)
    cv = Canvas(FIG_W, FIG_H, FIG_W // 2, 0)
    skin = hexc(s["skin"]); top, top2 = hexc(s["top_c"]), hexc(s["top_c2"]); low = hexc(s["lower_c"])
    sw = 150 * b                          # half shoulder width
    y_sh, y_waist, y_hip, y_feet = 520, 930, 990, 1840
    # legs / lower garment
    if s["lower"] == "mundu":
        lm = cv.shape([(-sw * 0.9, y_waist - 20), (sw * 0.9, y_waist - 20), (sw * 0.98, y_hip + 200), (sw * 1.0, y_feet - 40),
                       (0, y_feet - 30), (-sw * 1.0, y_feet - 40), (-sw * 0.98, y_hip + 200)], low, shade=0.25, depth=26)
        for x0, x1 in ((sw * 0.25, sw * 0.42), (-sw * 0.1, -sw * 0.02), (sw * 0.6, sw * 0.7)):
            cv.stroke([(x0, y_waist + 40), (x0 * 1.02 + 4, y_hip + 300), (x1, y_feet - 50)], darker(low, 0.85), 2)
        if s["border"]:
            cv.stroke([(sw * 0.98, y_feet - 64), (0, y_feet - 54), (-sw * 0.98, y_feet - 64)], hexc(s["border"]), 8)
            cv.stroke([(sw * 0.55, y_waist + 10), (sw * 0.65, y_feet - 60)], hexc(s["border"]), 5)
        feet_y = y_feet - 30
    else:
        for sg in (-1, 1):
            lp = [(sg * 6, y_hip), (sg * sw * 0.85, y_waist - 10), (sg * sw * 0.8, y_hip + 300), (sg * sw * 0.62, y_feet - 50), (sg * sw * 0.18, y_feet - 50), (sg * 12, y_hip + 300)]
            cv.shape(lp, low, shade=0.3, depth=20)
            if s["lower"] == "jeans":
                cv.stroke([(sg * sw * 0.45, y_hip + 80), (sg * sw * 0.42, y_feet - 60)], darker(low, 0.8), 1.6)
        cv.shape([(-sw * 0.88, y_waist - 20), (sw * 0.88, y_waist - 20), (sw * 0.86, y_hip + 10), (-sw * 0.86, y_hip + 10)], low, smooth=False, shade=0.2, depth=10)
        feet_y = y_feet - 50
    # feet
    for sg in (-1, 1):
        fx = sg * sw * 0.42
        if s["shoes"] == "sneaker":
            cv.shape([(fx - 50, feet_y), (fx + 50, feet_y), (fx + 62 * sg if sg > 0 else fx + 56, feet_y + 40), (fx - 62, feet_y + 44)], (240, 240, 236, 255), shade=0.25, depth=8)
            cv.stroke([(fx - 58, feet_y + 36), (fx + 58, feet_y + 36)], (200, 70, 50, 255), 4)
        elif s["shoes"] == "sandal":
            cv.shape([(fx - 40, feet_y - 4), (fx + 40, feet_y - 4), (fx + 50, feet_y + 34), (fx - 50, feet_y + 36)], skin, shade=0.25, depth=8)
            cv.shape([(fx - 52, feet_y + 30), (fx + 52, feet_y + 28), (fx + 54, feet_y + 42), (fx - 54, feet_y + 44)], (90, 60, 40, 255), shade=0.2, depth=4)
        else:
            cv.shape([(fx - 40, feet_y - 4), (fx + 40, feet_y - 4), (fx + 50, feet_y + 36), (fx - 50, feet_y + 38)], skin, shade=0.25, depth=8)
    # upper arms (behind the torso, so the shoulder joint is hidden)
    angles = POSE_ANGLES.get(pose, POSE_ANGLES["rest"])
    L1, L2 = 250 * (0.96 if fem else 1.0), 230 * (0.96 if fem else 1.0)
    sleeve = s["sleeve"]
    ra, rf = 28 * b ** 0.5, 23 * b ** 0.5
    joints = {}
    for side, (a1, a2) in ((1, angles[0]), (-1, angles[1])):
        sx, sy = side * (sw - 16), y_sh + 40
        (ex, ey), (wx, wy) = _arm_points(side, sx, sy, a1, a2, L1, L2)
        joints[side] = (sx, sy, ex, ey, wx, wy)
        upper_col = top if sleeve != "none" else skin
        if sleeve == "half":
            cv.fill(_capsule(cv, (sx, sy), (ex, ey), ra, ra * 0.92), skin, shade=0.3, depth=10)
            cv.fill(_capsule(cv, (sx, sy), (sx + (ex - sx) * 0.6, sy + (ey - sy) * 0.6), ra + 5, ra + 6), top, shade=0.3, depth=10)
        else:
            cv.fill(_capsule(cv, (sx, sy), (ex, ey), ra + 3, ra), upper_col, shade=0.3, depth=12)
    # neck
    nm = cv.shape([(-38, 420), (38, 420), (44, 540), (-44, 540)], darker(skin, 0.97), smooth=False, shade=0.2, light=0.05, depth=8)
    # torso
    waist = sw * (0.86 if not fem else 0.78)
    torso = [(0, y_sh - 26), (sw * 0.55, y_sh - 18), (sw, y_sh + 22), (sw * 1.02, y_sh + 120), (sw * 0.94, y_sh + 260),
             (waist, y_waist), (waist * 1.02 if s["top"] != "kurta" else sw * 1.05, y_hip + (40 if s["top"] in ("kurta", "hoodie", "jacket") else 0) + (260 if s["top"] == "kurta" else 0)),
             (0, y_hip + (40 if s["top"] in ("kurta", "hoodie", "jacket") else 0) + (270 if s["top"] == "kurta" else 0))]
    tpts = torso + [(-x, y) for x, y in reversed(torso[1:-1])]
    tm = cv.shape(tpts, top, shade=0.3, light=0.12, depth=26)
    T = s["top"]
    if T == "check":
        def checks(d, c):
            for i in range(-12, 13):
                x = i * 34
                d.line(c.T([(x, y_sh - 40), (x + 6, y_hip + 20)]), fill=top2 + (0,) if False else (*top2[:3], 150), width=int(7 * c.k))
            for j in range(0, 16):
                y = y_sh - 20 + j * 34
                d.line(c.T([(-sw * 1.1, y), (sw * 1.1, y)]), fill=(*top2[:3], 150), width=int(7 * c.k))
            for i in range(-12, 13):
                d.line(c.T([(i * 34 + 17, y_sh - 40), (i * 34 + 23, y_hip + 20)]), fill=(255, 255, 255, 60), width=int(2 * c.k))
        cv.pattern(tm, checks)
        cv.shape([(0, y_sh - 24), (-40, y_sh - 30), (-46, y_sh + 4), (0, y_sh + 50)], lighter(top, 0.08), shade=0.2, depth=5)
        cv.shape([(0, y_sh - 24), (40, y_sh - 30), (46, y_sh + 4), (0, y_sh + 50)], lighter(top, 0.08), shade=0.2, depth=5)
        cv.stroke([(4, y_sh + 70), (6, y_hip)], darker(top, 0.6), 2)
        for j in range(5):
            cv.dot(-8, y_sh + 110 + j * 80, 5, (236, 236, 236, 255))
        cv.shape([(sw * 0.3, y_sh + 90), (sw * 0.7, y_sh + 86), (sw * 0.7, y_sh + 170), (sw * 0.32, y_sh + 172)], top, shade=0.15, depth=4)
    elif T == "shirt":
        cv.shape([(0, y_sh - 26), (-50, y_sh - 32), (-60, y_sh + 6), (0, y_sh + 80)], lighter(top, 0.1), shade=0.15, depth=6)
        cv.shape([(0, y_sh - 26), (50, y_sh - 32), (60, y_sh + 6), (0, y_sh + 80)], lighter(top, 0.1), shade=0.15, depth=6)
        cv.stroke([(4, y_sh + 80), (6, y_hip)], top2, 2.2)
        for j in range(5):
            cv.dot(-8, y_sh + 120 + j * 76, 5, (250, 250, 250, 255))
        cv.shape([(sw * 0.3, y_sh + 96), (sw * 0.72, y_sh + 92), (sw * 0.7, y_sh + 178), (sw * 0.32, y_sh + 180)], top, shade=0.18, depth=4)
        if "pen" in s["acc"]:
            cv.shape([(sw * 0.4, y_sh + 70), (sw * 0.46, y_sh + 70), (sw * 0.46, y_sh + 130), (sw * 0.4, y_sh + 130)], (30, 60, 140, 255), shade=0.2, depth=3)
        cv.stroke([(-sw * 0.6, y_sh + 300), (-sw * 0.3, y_waist - 30)], darker(top, 0.85), 1.6)
    elif T == "hoodie":
        cv.shape([(-110, y_sh - 40), (0, y_sh + 60), (110, y_sh - 40), (70, y_sh - 60), (0, y_sh + 10), (-70, y_sh - 60)], darker(top, 0.8), shade=0.25, depth=10)
        for sg in (-1, 1):
            cv.stroke([(sg * 24, y_sh + 40), (sg * 26, y_sh + 170)], top2, 4.5)
            cv.dot(sg * 26, y_sh + 176, 6, top2)
        cv.shape([(-sw * 0.55, y_waist - 90), (sw * 0.55, y_waist - 90), (sw * 0.66, y_waist + 30), (-sw * 0.66, y_waist + 30)], darker(top, 0.92), shade=0.15, depth=6)
        cv.stroke([(-sw * 0.86, y_hip + 4), (sw * 0.86, y_hip + 4)], darker(top, 0.7), 3)
    elif T == "kurta":
        def buttis(d, c):
            for j in range(12):
                for i in range(-6, 7):
                    x, y = i * 52 + (26 if j % 2 else 0), y_sh + 60 + j * 62
                    (x0, y0), (x1, y1) = c.T([(x - 7, y - 7), (x + 7, y + 7)])
                    d.ellipse([x0, y0, x1, y1], fill=(*top2[:3], 220))
        cv.pattern(tm, buttis)
        cv.shape([(-58, y_sh - 28), (0, y_sh + 60), (58, y_sh - 28), (40, y_sh - 34), (0, y_sh + 20), (-40, y_sh - 34)], top2, shade=0.2, depth=4)
    elif T == "setmundu":
        cv.shape([(-sw * 0.95, y_sh + 20), (-sw * 0.5, y_sh - 20), (sw * 1.0, y_waist - 40), (sw * 0.94, y_waist + 40), (sw * 0.5, y_waist + 30)], hexc("#fbf8ee"), shade=0.25, depth=14)
        cv.stroke([(-sw * 0.5, y_sh - 18), (sw * 1.0, y_waist - 38)], top2, 10)
        cv.stroke([(sw * 0.5, y_waist + 30), (sw * 0.94, y_waist + 40)], top2, 8)
    elif T == "jacket":
        cv.stroke([(0, y_sh + 40), (2, y_hip + 30)], darker(top, 0.5), 3)
        cv.shape([(-44, y_sh - 28), (44, y_sh - 28), (30, y_sh + 40), (0, y_sh + 80), (-30, y_sh + 40)], top2, smooth=False, shade=0.1, depth=4)
        for sg in (-1, 1):
            cv.shape([(sg * 22, y_sh + 50), (sg * 62, y_sh - 26), (sg * 82, y_sh - 6), (sg * 40, y_sh + 150)], darker(top, 0.85), smooth=False, shade=0.2, depth=6)
    # accessories on the body
    if "dupatta" in s["acc"]:
        dup = hexc("#e2b23c")
        cv.shape([(-sw * 1.0, y_sh + 10), (-sw * 0.6, y_sh - 20), (sw * 0.2, y_sh + 200), (sw * 1.0, y_waist), (sw * 0.9, y_waist + 80), (sw * 0.1, y_sh + 300), (-sw * 0.8, y_sh + 120)],
                 dup, shade=0.3, light=0.15, depth=16)
        cv.shape([(-sw * 0.98, y_sh + 14), (-sw * 0.84, y_sh + 24), (-sw * 0.92, y_sh + 330), (-sw * 1.04, y_sh + 320)], darker(dup, 0.92), shade=0.3, depth=8)
    if "chain" in s["acc"]:
        cv.stroke([(-36, y_sh - 20), (0, y_sh + 26), (36, y_sh - 20)], (226, 186, 90, 255), 3)
    if "scarf" in s["acc"] or scarf:
        col = scarf or (196, 52, 44, 255)
        cv.shape([(-70, y_sh - 34), (0, y_sh - 10), (70, y_sh - 34), (80, y_sh - 10), (0, y_sh + 14), (-80, y_sh - 10)], darker(col, 0.85), smooth=False, shade=0.2, depth=6)
        for sg in (-1, 1):
            cv.shape([(sg * 40, y_sh - 34), (sg * 96, y_sh - 22), (sg * 92, y_waist - 70), (sg * 100, y_waist - 40), (sg * 46, y_waist - 42), (sg * 40, y_sh + 20)],
                     col, smooth=False, shade=0.22, light=0.1, depth=8)
            cv.stroke([(sg * 48, y_waist - 50), (sg * 98, y_waist - 50)], lighter(col, 0.35), 3, smooth=False)
    if "towel" in s["acc"]:
        cv.shape([(sw * 0.4, y_sh - 30), (sw * 1.05, y_sh), (sw * 1.12, y_sh + 120), (sw * 0.85, y_sh + 130), (sw * 0.7, y_sh + 20)], (246, 244, 238, 255), shade=0.25, depth=10)
        cv.stroke([(sw * 0.85, y_sh + 110), (sw * 1.1, y_sh + 104)], (200, 70, 60, 255), 4)
    if "cord_glasses" in s["acc"]:
        cv.stroke([(-90, y_sh - 60), (-50, y_sh + 90), (0, y_sh + 120), (50, y_sh + 90), (90, y_sh - 60)], (140, 100, 50, 255), 2)
        cv.oval(-48, y_sh + 96, -6, y_sh + 128, (200, 220, 230, 180), shade=0.1, depth=3)
        cv.oval(6, y_sh + 96, 48, y_sh + 128, (200, 220, 230, 180), shade=0.1, depth=3)
    # chin shadow on the neck
    cv.shadow_from(cv.ellipse_mask(-110, 280, 110, 440), 0, 16, 8, 0.45, nm)
    # forearms and hands (in front)
    for side in (1, -1):
        sx, sy, ex, ey, wx, wy = joints[side]
        fore_col = top if sleeve == "long" else skin
        if sleeve == "threeq":
            mid = (ex + (wx - ex) * 0.45, ey + (wy - ey) * 0.45)
            cv.fill(_capsule(cv, (ex, ey), (wx, wy), rf, rf * 0.85), skin, shade=0.3, depth=10)
            cv.fill(_capsule(cv, (ex, ey), mid, ra, rf + 2), top, shade=0.3, depth=10)
        else:
            cv.fill(_capsule(cv, (ex, ey), (wx, wy), rf + (4 if sleeve == "long" else 0), rf * 0.85 + (4 if sleeve == "long" else 0)), fore_col, shade=0.3, depth=10)
        if "bangles" in s["acc"]:
            for t in (0.78, 0.84):
                bx, by = ex + (wx - ex) * t, ey + (wy - ey) * t
                cv.oval(bx - 24, by - 6, bx + 24, by + 6, (226, 186, 90, 255), shade=0.2, depth=2)
        # hand: palm + thumb, pointing along the forearm
        ang = math.atan2(wy - ey, wx - ex)
        hx, hy = wx + math.cos(ang) * 26, wy + math.sin(ang) * 26
        cv.fill(_capsule(cv, (wx, wy), (hx, hy), 19, 21), skin, shade=0.3, depth=8)
        for fo in (-8, 0, 8):
            cv.stroke([(hx + math.cos(ang + 1.57) * fo, hy + math.sin(ang + 1.57) * fo), (hx + math.cos(ang + 1.57) * fo + math.cos(ang) * 12, hy + math.sin(ang + 1.57) * fo + math.sin(ang) * 12)], darker(skin, 0.7), 1.4, smooth=False)
        tx, ty = wx + math.cos(ang - side * 0.9) * 24, wy + math.sin(ang - side * 0.9) * 24
        cv.fill(_capsule(cv, (wx, wy), (tx, ty), 8, 7), skin, shade=0.3, depth=4)
        if pose == "point" and side == 1:
            fx, fy = hx + math.cos(ang) * 44, hy + math.sin(ang) * 44
            cv.fill(_capsule(cv, (hx, hy), (fx, fy), 9, 7), skin, shade=0.3, depth=4)
        if pose == "phone" and side == 1:
            pm = Image.new("L", cv.im.size, 0)
            ImageDraw.Draw(pm).polygon(cv.T([(hx - 34, hy - 70), (hx + 30, hy - 76), (hx + 36, hy + 40), (hx - 28, hy + 46)]), fill=255)
            cv.fill(pm, (26, 26, 32, 255), shade=0.2, light=0.2, depth=4)
            sm = Image.new("L", cv.im.size, 0)
            ImageDraw.Draw(sm).polygon(cv.T([(hx - 26, hy - 60), (hx + 22, hy - 64), (hx + 27, hy + 30), (hx - 21, hy + 34)]), fill=255)
            cv.fill(sm, (120, 190, 225, 255), shade=0, light=0.3, depth=4, line=False)
    return cv.result()

def figure(name, expr="neutral", mouth=0, eyes="open", pose="rest", scale=1.0, look=0.0, scarf=None):
    """Full figure (RGBA). Sized by the character's height; scale multiplies it."""
    b = body(name, pose, scarf).copy()
    h = head(name, expr, mouth, eyes, round(look, 1))
    b.alpha_composite(h, (HEAD_C[0] - HEAD_W // 2, HEAD_C[1] - HEAD_H // 2 - 10))
    f = CAST[name]["height"] * scale
    if f != 1.0:
        b = b.resize((int(b.width * f), int(b.height * f)), Image.LANCZOS)
    return b
