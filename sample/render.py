"""Acted-story sample: cut-out characters act over drawn rooms. Lips follow the voice, eyes blink, shots cut on each line."""
import json, math, random, re, subprocess, sys
from multiprocessing import Pool
from pathlib import Path
import cv2, numpy as np, soundfile as sf
cv2.setNumThreads(1)
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = Path(__file__).parent; ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
W, H, FPS, SR = 1080, 1920, 30, 24000
OUT = Path("/tmp/w")
FACE = json.load(open(HERE / "faces.json"))       # mouth and eye positions per picture
REQ = json.load(open(HERE / "request.json", encoding="utf-8"))
LINES = {i: (w, t) for i, w, t in REQ["lines"]}

# ---------- timeline ----------
GAP = {"01": .12, "02": .15, "03": .12, "04": .1, "05": .1, "06": .25, "07": .15, "08": .15, "09": .35, "10": 1.0, "11": .3, "12": .3, "13": .3, "14": .55, "15": .55, "16": .7}
PACE = {"16": 1.06, "12": 1.12}
def take(i):
    """The voice take, long pauses shortened and played slightly faster (same pitch) so the dialogue stays snappy."""
    out = OUT / f"v{i}.wav"
    if not out.exists():
        a, sr = sf.read(HERE / "voice" / f"{i}.wav", dtype="float32"); quiet = np.convolve(np.abs(a), np.ones(480) / 480, "same") < .008
        keep = np.ones(len(a), bool); run = 0; lim = int((.5 if i == "16" else .22) * SR)
        for n, q in enumerate(quiet):
            run = run + 1 if q else 0
            if run > lim: keep[n] = False
        sf.write(OUT / f"x{i}.wav", a[keep], SR)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(OUT / f"x{i}.wav"), "-af", f"atempo={PACE.get(i, 1.15)}", str(out)], check=True)
    return sf.read(out, dtype="float32")
def timeline():
    t, tl, parts = 0.15, {}, [np.zeros(int(.15 * SR), np.float32)]
    for i in LINES:
        a, sr = take(i)
        ref = np.sqrt(np.mean(a[np.abs(a) > .02] ** 2)); a = a * (.13 / ref); a = np.tanh(a * 1.15) / 1.15
        tl[i] = (t, t + len(a) / SR); parts += [a, np.zeros(int(GAP[i] * SR), np.float32)]
        t = sum(len(p) for p in parts) / SR
    return tl, np.concatenate(parts)

def tone(f, d, v=.12, decay=0.):
    n = np.arange(int(d * SR)) / SR
    e = np.minimum(1, np.minimum(n / .01, (d - n) / .02)) * np.exp(-n * decay)
    return (np.sin(2 * np.pi * f * n) * v * e).astype(np.float32)
def noise(d, v, lo, up=False):
    n = int(d * SR); x = np.random.default_rng(1).normal(size=n); k = np.ones(lo) / lo
    x = np.convolve(x, k, "same"); x /= np.abs(x).max(); p = np.linspace(0, 1, n)
    return (x * v * (np.sin(np.pi * p) if up else np.exp(-p * 6))).astype(np.float32)
def add(mix, at, s):
    a = int(at * SR); s = s[:len(mix) - a]; mix[a:a + len(s)] += s

# ---------- pictures ----------
def cutout(name):
    p = HERE / "art" / f"{name}.png"
    im = Image.open(p if p.exists() else ROOT / "assets/characters" / f"{name}.jpg").convert("RGB")
    a = np.asarray(im).astype(int); bgc = np.median(np.concatenate([a[:20, :20].reshape(-1, 3), a[:20, -20:].reshape(-1, 3)]), 0)
    from scipy import ndimage as nd
    green = bgc[1] > bgc[0] + 60
    if green:  near = (a[..., 1] > a[..., 0] + 45) & (a[..., 1] > a[..., 2] + 45)
    else:      near = (np.abs(a - bgc).max(-1) < 26)
    lab, _ = nd.label(near); edge = set(lab[0]) | set(lab[:, 0]) | set(lab[:, -1]) | (set(lab[-1]) if not green else set())
    if green or name == "Unni":                 # gaps between arms and body
        sizes = np.bincount(lab.ravel()); edge |= {k for k in range(1, len(sizes)) if sizes[k] > 150}
    bg = np.isin(lab, [k for k in edge if k]); bg = nd.binary_dilation(bg, iterations=1)
    keep, n = nd.label(~bg); big = np.bincount(keep.ravel()); big[0] = 0; fg = keep == big.argmax()
    al = Image.fromarray((fg * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(.9))
    if green:                                   # no green fringe
        g = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2])); rim = nd.binary_dilation(bg, iterations=4)
        a[..., 1] = np.where(rim, g, a[..., 1])
    out = Image.fromarray(a.astype("uint8")).convert("RGBA"); out.putalpha(al); return out

_c = {}
def art(name):
    if name not in _c:
        _c[name] = Image.open(OUT / f"cut_{name}.png")
    return _c[name]
def bg(name, blur=0):
    key = name; name = f"{name}~{blur}"
    if name not in _c:
        im = Image.open(HERE / "art" / f"{key}.png").convert("RGB"); s = max(W * 1.2 / im.width, H * 1.2 / im.height)
        im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS); _c[name] = im.filter(ImageFilter.GaussianBlur(blur)) if blur else im
    return _c[name]

def acted(name, lvl, blink):
    """The character with its mouth opened by lvl (0..1) and its eyes shut when blinking."""
    q = round(lvl * 5) / 5; key = (name, q, blink)
    if key in _c: return _c[key]
    im = art(name).copy(); f = FACE.get(name)
    if f and (q > 0 or blink):
        S = 4; x, y, mw = f["mouth"]; R = int(mw * 1.6)
        def patch(cx, cy, r, fn):
            box = (int(cx - r), int(cy - r), int(cx + r), int(cy + r)); p = im.crop(box); p = p.resize((p.width * S, p.height * S), Image.LANCZOS)
            fn(ImageDraw.Draw(p), r * S); im.paste(p.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS), box)
        skin = tuple(f["skin"])
        if q > 0 and not f.get('open'):
            def m(d, c):
                w = mw * S * (.42 + .1 * (1 - q)); h = mw * S * (.12 + .42 * q); top = c - h * .35
                pad = f.get("pad", 5) * S
                d.rounded_rectangle((c - mw * S * .62, c - pad, c + mw * S * .62, c + pad), pad, fill=skin)  # hide the drawn closed lips
                d.ellipse((c - w, top, c + w, top + h), fill=(70, 18, 20), outline=(25, 12, 10), width=3 * S)
                if q > .3:
                    d.chord((c - w * .62, top + h * .5, c + w * .62, top + h * 1.02 - 3 * S), 0, 360, fill=(214, 92, 92))
                    d.chord((c - w * .8, top + 3 * S, c + w * .8, top + h * .5), 180, 360, fill=(250, 250, 245))
            patch(x, y, R, m)
        if blink:
            for ex, ey, er in f["eyes"]:
                def e(d, c, er=er):
                    r = er * S; d.ellipse((c - r, c - r, c + r, c + r), fill=skin); d.arc((c - r, c - r * .9, c + r, c + r * .7), 15, 165, fill=(30, 18, 14), width=3 * S)
                patch(ex, ey, er * 1.4, e)
    _c[key] = im; return im

def ease(p): p = min(max(p, 0), 1); return p * p * (3 - 2 * p)
def back(p): p = min(max(p, 0), 1) - 1; return 1 + p * p * (2.7 * p + 1.7)

# ---------- shots: (line, from fraction, to fraction, layout) ----------
def sprite(img, name, cx, top, k, lvl, t, seed, rot=0.):
    blink = ((t + seed * 1.37) % 3.1) < .12
    s = acted(name, lvl, blink); sway = math.sin(t * 1.7 + seed) * .5 + rot + math.sin(t * 7) * .7 * lvl
    ky = k * (1 + .012 * lvl + .004 * math.sin(t * 2.4 + seed)); r = math.radians(-sway); c, n = math.cos(r), math.sin(r)
    px, py = s.width * k / 2, s.height * ky                              # sways around the feet
    M = np.float32([[c * k, -n * ky, cx - c * px + n * py], [n * k, c * ky, top - 5 * lvl + py - n * px - c * py]])
    lay = cv2.warpAffine(np.asarray(s), M, (W, H), flags=cv2.INTER_LINEAR); al = cv2.merge([lay[..., 3]] * 3)
    base = np.asarray(img); out = cv2.add(cv2.multiply(lay[..., :3], al, scale=1 / 255), cv2.multiply(base, 255 - al, scale=1 / 255))
    img.paste(Image.fromarray(out))

def room(name, z, fx=.5, fy=.5, blur=0):
    b = bg(name, blur); w, h = W * 1.2 / z, H * 1.2 / z
    x, y = (b.width - w) * fx, (b.height - h) * fy
    im = Image.fromarray(cv2.warpAffine(np.asarray(b), np.float32([[W / w, 0, -x * W / w], [0, H / h, -y * H / h]]), (W, H), flags=cv2.INTER_LINEAR))
    return im

FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def call_ui(img, t, pip, lvl=0, live=True):
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle((0, 0, W, 250), fill=(0, 0, 0, 110)); f = ImageFont.truetype(FB, 46); g = ImageFont.truetype(FB, 36)
    d.text((60, 90), "Unknown number", font=f, fill="white"); d.text((60, 155), f"Video call  04:{int(t) % 60:02d}", font=g, fill=(210, 230, 210))
    x, y, w, h = 800, 280, 240, 330                                   # self view of whoever holds the phone
    p = room("bg_home", 1.6, .5, .3).resize((W // 3, H // 3)).crop((30, 60, 30 + w, 60 + h)); fc = FACE[pip]; k = .8
    mx, my, _ = fc["mouth"]; s = acted(pip, lvl, (t % 2.7) < .12); s = s.resize((int(s.width * k), int(s.height * k)), Image.BILINEAR)
    p.paste(s, (int(w / 2 - mx * k), int(h * .62 - my * k)), s); m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 28, fill=255)
    d.rounded_rectangle((x - 5, y - 5, x + w + 5, y + h + 5), 32, fill="white"); img.paste(p, (x, y), m)

def burst(img, t):
    """red alarm rays behind a shouting face"""
    d = ImageDraw.Draw(img, "RGBA")
    for k in range(18):
        a = k * math.pi / 9 + t * .35; b = a + math.pi / 18
        d.polygon([(540, 900), (540 + 2200 * math.cos(a), 900 + 2200 * math.sin(a)), (540 + 2200 * math.cos(b), 900 + 2200 * math.sin(b))], fill=(230, 60, 40, 70))

def scene(shot, t, lt, p, lvl):
    """shot name, absolute time, seconds since the shot began, 0..1 progress, mouth level"""
    L = lambda who, talker: lvl if who == talker else 0
    if shot in ("off1", "off2", "off3", "off4"):
        k = {"off1": 1.5, "off2": 1.62, "off3": 1.85, "off4": 1.6}[shot] * (1 + .1 * ease(p)); im = room("bg_office", 1.05 + .05 * p, .5, .3)
        if shot in ("off1", "off3"): burst(im, t)
        fc = FACE["officer"]; sh = 9 * lvl * math.sin(t * 38) if shot != "off2" else 0
        sprite(im, "officer", 510 + sh - (fc["mouth"][0] - 384) * k, 980 - fc["mouth"][1] * k, k, lvl, t, 1)
        call_ui(im, t, "ammamma_phone" if shot == "off4" else "achan_scared"); return im
    if shot == "reveal":                         # the curtain is down: the "police station" is a bedroom, the uniform stops at the waist
        z = 1.35 - .35 * ease(lt / .5); im = room("bg_mess", 1.0 + (z - 1) * .5, .5, .6)
        k = 1.5 * z; hop = -abs(math.sin(t * 9)) * 26
        sprite(im, "officer_panic", 480 + 30 * math.sin(t * 5), 1830 - 1024 * k + hop, k, lvl, t, 2, 2 * math.sin(t * 9)); call_ui(im, t, "ammamma_phone")
        if lt < .45:                             # falling cloth
            q = (lt / .45) ** 2; cur = room("bg_office", 1.05, .5, .1); off = int(H * 1.1 * q); im.paste(cur.crop((0, 0, W, max(H - off, 1))), (0, off)) if off < H else None
        return im
    if shot == "ended":
        im = Image.new("RGB", (W, H), (18, 24, 28)); d = ImageDraw.Draw(im); d.ellipse((400, 640, 680, 920), fill=(200, 45, 45))
        d.rounded_rectangle((455, 755, 625, 805), 25, fill="white"); f = ImageFont.truetype(FB, 70); d.text((540, 1040), "Call ended", font=f, fill="white", anchor="mm"); return im
    solo = {  # picture, talker?, face scale, camera x, enters from
        "ach_scared": ("achan_scared", 1.75, .35, 0), "ach_turn": ("achan_scared", 1.45, .6, 0), "unni_in": ("unni_stop", 1.55, .7, 1),
        "amm_in": ("ammamma_phone", 1.45, .3, -1), "amm_close": ("ammamma_phone", 2.15, .35, 0), "ach_soft": ("Achan", 1.75, .5, 0),
        "unni_talk": ("unni_talk", 1.5, .55, 0), "unni_close": ("unni_talk", 2.0, .6, 0), "ach_proud": ("achan_proud", 1.55, .4, 0), "unni_cam": ("Unni", 1.65, .5, 0), "unni_end": ("Unni", 1.45, .5, 0)}
    if shot in solo:
        n, k, fx, side = solo[shot]; k *= 1 + .07 * ease(p); im = room("bg_home", 1.12 + .1 * p, fx, .55, 3)
        fc = FACE[n]; x = 540 - (fc["mouth"][0] - 384) * k; y = 900 - fc["mouth"][1] * k
        if side: x += side * 1100 * (1 - back(lt / .4))
        if shot in ("ach_scared", "ach_turn"): x += 5 * math.sin(t * 45)      # trembling
        sprite(im, n, x, y, k, lvl, t, len(n)); return im
    if shot in ("two_a", "two_b"):               # Achan with the phone, Unni beside him
        im = room("bg_home", 1.0 + .06 * p, .5, .8); z = 1 + .05 * ease(p)
        sprite(im, "achan_scared", 300, 1960 - 1010 * 1.25 * z, 1.25 * z, L("a", "a" if shot == "two_a" else "u"), t, 3)
        sprite(im, "unni_stop", 790 + 900 * (1 - back(lt / .4)) * (shot == "two_a"), 1990 - 1024 * 1.28 * z, 1.28 * z, L("u", "a" if shot == "two_a" else "u"), t, 5); return im
    if shot in ("fam_a", "fam_b"):               # everyone, after the call
        im = room("bg_home", 1.0 + .06 * p, .5, .8); a = shot == "fam_a"
        sprite(im, "Unni", 540, 2010 - 1024 * 1.35, 1.35, 0, t, 5)
        sprite(im, "achan_proud", 235, 2010 - 1010 * 1.15, 1.15, lvl if a else 0, t, 3)
        sprite(im, "ammamma_phone", 850, 2010 - 1010 * 1.05, 1.05, 0 if a else lvl, t, 8); return im
    raise KeyError(shot)

PLAN = [("01", 0, 1, "off1"), ("02", 0, 1, "ach_scared"), ("03", 0, .5, "off2"), ("03", .5, 1, "off3"), ("04", 0, .35, "ach_turn"), ("04", .35, 1, "two_a"),
        ("05", 0, .45, "unni_in"), ("05", .45, 1, "two_b"), ("06", 0, 1, "off3"), ("07", 0, .45, "amm_in"), ("07", .45, 1, "amm_close"), ("08", 0, 1, "off4"),
        ("09", 0, .4, "amm_in2"), ("09", .4, 1, "amm_close"), ("10", 0, 1, "reveal"), ("11", 0, 1, "ach_soft"),
        ("12", 0, .4, "unni_talk"), ("12", .4, .62, "unni_close"), ("12", .62, 1, "unni_talk"), ("13", 0, .5, "ach_proud"), ("13", .5, 1, "fam_a"), ("14", 0, .5, "fam_b"), ("14", .5, 1, "amm_close"),
        ("15", 0, 1, "unni_cam"), ("16", 0, 1, "unni_end")]
STICK = [("03", .5, 1, "₹2 ലക്ഷം!"), ("12", .06, .4, "Digital arrest = തട്ടിപ്പ്"), ("12", .4, .7, "Call cut ചെയ്യുക"), ("12", .72, 1, "Cyber helpline: 1930"), ("10", .15, 1, "വ്യാജ police!")]
CAPCOL = {"Officer": "&H009C9CFF", "Achan": "&H0050C8F5", "Ammamma": "&H00A0F0A0", "Unni": "&H00FFFFFF"}

def shots(tl):
    out = []
    ids = list(tl)
    for n, (i, a, b, s) in enumerate(PLAN):
        st, en = tl[i]; nxt = tl[ids[ids.index(i) + 1]][0] if i != ids[-1] else en + GAP[i]
        x = st + (en - st) * a if a else st - .04; y = st + (en - st) * b if b < 1 else nxt - .04
        if i == "10": out.append((x, en + .15, s)); out.append((en + .15, y, "ended")); continue
        out.append((x, y, s))
    out[0] = (0, out[0][1], out[0][2]); return out

def render(args):
    k0, k1, total = args; tl, _ = timeline(); sh = shots(tl); env = np.load(OUT / "env.npy")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", f"setpts=PTS+{k0 / FPS}/TB,ass={OUT}/c.ass,setpts=PTS-STARTPTS,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-profile:v", "high", "-level", "4.1", "-g", "60", "-threads", "1", str(OUT / f"p{k0:05d}.mp4")], stdin=subprocess.PIPE)
    for f in range(k0, k1): ff.stdin.write(frame(f / FPS, sh, env).tobytes())
    ff.stdin.close(); ff.wait(); return k0
def frame(t, sh, env):
    j = max(k for k, s in enumerate(sh) if s[0] <= t + 1e-6); a, b, s = sh[j]
    return scene("amm_in" if s == "amm_in2" else s, t, 9 if s == "amm_in2" else t - a, (t - a) / (b - a), float(env[min(int(t * FPS), len(env) - 1)]))

def chunks(text, cap=24):
    out, cur = [], ""
    for w in re.sub(r"<[^>]+>", "", text).split():
        if cur and len(cur) + 1 + len(w) > cap: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
        if cur[-1] in ".!?" and len(cur) > 9: out.append(cur); cur = ""
    if cur: out.append(cur)
    return out
def ass(tl, end):
    from reelbot.video import _ass_time as T
    st = lambda n, size, col, back, bs, ol, al, mv: f"Style: {n},Noto Sans Malayalam,{size},{col},{col},{back},&H78000000,1,0,0,0,100,100,0,0,{bs},{ol},{0 if bs == 3 else 2},{al},60,60,{mv},1"
    ev = [f"Dialogue: 4,{T(0)},{T(end)},Mark,,0,0,0,,@pottum.podiyum"]
    for i, (who, text) in LINES.items():
        a, b = tl[i]; text = text.replace("ഒന്ന് ഒമ്പത് മൂന്ന് പൂജ്യത്തിൽ", "1930-ൽ"); cs = chunks(text); spoken = [len(c) + (22 if "1930" in c else 0) for c in cs]
        au, sr = take(i); e = np.convolve(np.abs(au), np.ones(960) / 960, "same"); x = [a]; acc = 0
        for w in spoken[:-1]:                                          # cut captions at the pause nearest to where the words should end
            acc += w; g = (b - a) * acc / sum(spoken); lo, hi = [int(max(0, min(g + d, b - a)) * SR) for d in (-.35, .35)]
            idx = np.arange(lo, hi); x.append(a + float(idx[np.argmin(e[lo:hi] + .02 * np.abs(idx / SR - g))]) / SR)
        x.append(b + min(GAP[i], .3) - .05)
        for c, s, z in zip(cs, x, x[1:]): ev.append(f"Dialogue: 0,{T(s)},{T(z)},Cap,,0,0,0,,{{\\c{CAPCOL[who]}\\fad(60,0)\\t(0,90,\\fscx106\\fscy106)\\t(90,170,\\fscx100\\fscy100)}}{c}")
    for i, f0, f1, tx in STICK:
        a, b = tl[i]; pos = "\\an5\\pos(480,1120)" if i == "10" else ""; ev.append(f"Dialogue: 2,{T(a + (b - a) * f0)},{T(a + (b - a) * f1)},Stick,,0,0,0,,{{{pos}\\fad(80,60)\\t(0,140,\\fscx114\\fscy114)\\t(140,260,\\fscx100\\fscy100)\\frz2}}{tx}")
    (OUT / "c.ass").write_text(f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        + "\n".join([st("Cap", 78, "&H00FFFFFF", "&H00151515", 1, 7, 2, 380), st("Stick", 84, "&H00101010", "&H0040C8F8", 3, 18, 8, 300), st("Mark", 40, "&H40FFFFFF", "&H90000000", 1, 3, 9, 60).replace("Noto Sans Malayalam", "DejaVu Sans")])
        + "\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ev) + "\n", encoding="utf-8")

def shot_frames(out):
    """One finished frame (captions included) from the middle of every shot, for anatomy.check_shots."""
    out.mkdir(parents=True, exist_ok=True); tl, _ = timeline()
    for k, (a, b, s) in enumerate(shots(tl)):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a + (b - a) * .6:.2f}", "-i", str(OUT / "reel.mp4"), "-frames:v", "1", "-vf", "scale=540:-1", str(out / f"shot{k + 1:02d}_{s}.jpg")], check=True)

def prep():
    for p in OUT.glob("[vx]*.wav"): p.unlink()
    for n in FACE: cutout(n).save(OUT / f"cut_{n}.png")
    tl, mix = timeline(); n = int(len(mix) / SR * FPS); hop = SR // FPS
    r = np.array([np.sqrt(np.mean(mix[i * hop:(i + 1) * hop] ** 2)) for i in range(n)]); r = np.clip(r / np.percentile(r[r > .01], 88), 0, 1)
    np.save(OUT / "env.npy", np.where(r < .12, 0, np.convolve(r, [.2, .6, .2], "same"))); sh = shots(tl)
    fx = mix * .95; prev = None
    for a, b, s in sh:
        if s in ("unni_in", "amm_in", "two_a"): add(fx, max(a - .05, 0), noise(.3, .12, 8, True))
        if s == "reveal": add(fx, a, noise(.45, .3, 25)); add(fx, a + .38, tone(75, .3, .4, 9))
        if s == "ended": [add(fx, a + .05 + .28 * k, tone(480, .16, .13)) for k in range(3)]
    for i, f0, _, _ in STICK: add(fx, tl[i][0] + (tl[i][1] - tl[i][0]) * f0, tone(880, .12, .1, 18))
    add(fx, tl["01"][0] - .1, tone(110, .5, .25, 6)); fx = np.clip(fx / np.abs(fx).max() * .92, -1, 1); sf.write(OUT / "mix.wav", fx, SR)
    ass(tl, n / FPS); return tl, sh, n
if __name__ == "__main__":
    if sys.argv[1:] == ["shots"]: shot_frames(OUT / "shots"); sys.exit()
    tl, sh, n = prep(); print("length", n / FPS)
    if sys.argv[1:] == ["stills"]:
        env = np.load(OUT / "env.npy"); ims = []
        for a, b, s in sh: ims.append((s, frame(a + (b - a) * .55, sh, env)))
        sheet = Image.new("RGB", (9 * 270, 3 * 480))
        for k, (s, im) in enumerate(ims): sheet.paste(im.resize((270, 480)), (k % 9 * 270, k // 9 * 480))
        sheet.save(OUT / "sheet.png"); sys.exit()
    for p in OUT.glob("p*.mp4"): p.unlink()
    step = FPS * 4
    with Pool(4) as pool: pool.map(render, [(k, min(k + step, n), n) for k in range(0, n, step)], chunksize=1)
    (OUT / "l.txt").write_text("\n".join(f"file '{p}'" for p in sorted(OUT.glob("p*.mp4"))))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(OUT / "l.txt"), "-i", str(OUT / "mix.wav"), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart", str(OUT / "reel.mp4")], check=True)
