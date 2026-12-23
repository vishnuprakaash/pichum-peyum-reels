"""Animate the code-drawn scenes over the locked narration: lip sync from the voice, blinks,
camera moves, crossfades, Malayalam captions, on-screen numbers and the AI label."""
import math, random, re, subprocess, datetime
import numpy as np, soundfile as sf
from PIL import Image
from . import puppets as P
from .config import WATERMARK

W, H, FPS = 1080, 1920, 30
CW, CH = int(W * 1.15), int(H * 1.15)
FADE = 0.35
SPLIT_Y = 520   # where the characters' half starts in the full-screen picture
SCARF = [(196, 52, 44), (232, 140, 40), (40, 130, 70), (40, 80, 170), (245, 245, 240)]

def clean(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text)).strip()

# ---------- audio envelope -> mouth ----------
def mouth_track(narration):
    a, sr = sf.read(narration, dtype="float32")
    if a.ndim > 1: a = a.mean(axis=1)
    hop = sr // FPS
    n = len(a) // hop + 1
    rms = np.array([np.sqrt(np.mean(a[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(a) else 0 for i in range(n)])
    ref = np.percentile(rms[rms > 1e-4], 90) if np.any(rms > 1e-4) else 1.0
    lv = rms / (ref + 1e-9)
    m = np.zeros(n, dtype=int)
    m[lv > 0.12] = 1; m[lv > 0.45] = 2; m[lv > 0.8] = 3
    return m

# ---------- scene layout ----------
class SceneRender:
    def __init__(self, scene, idx, start, end, date):
        self.sc, self.start, self.end = scene, start, end
        self.loc = scene.get("location", "verandah")
        self.bg = P.location(self.loc, CW, CH, seed=idx)
        self.cast = [c for c in scene.get("characters", []) if c.get("name") in P.CHAR][:3]
        speaker = scene.get("speaker", "Unni")
        names = [c["name"] for c in self.cast]
        self.talker = speaker if speaker in names else None
        rnd = random.Random(idx * 7 + 3)
        self.blinks = {c["name"]: self._blink_times(rnd, end - start + 1) for c in self.cast}
        month = int(date[5:7]) if date else 1
        self.scarf = SCARF[(month - 1) // 3 % len(SCARF)]
        n = len(self.cast)
        if self.loc == "video_call":
            self.scale, self.xs, self.base_y = (0.9 if n == 1 else 0.7), ([0.42] if n == 1 else [0.3, 0.64, 0.5][:n]), int(CH * 0.13)
        else:
            self.scale = {1: 1.0, 2: 0.88, 3: 0.74}.get(n, 1.0)
            self.xs = {1: [0.5], 2: [0.29, 0.71], 3: [0.18, 0.5, 0.82]}.get(n, [0.5])
            self.base_y = int(CH * 0.25)

    @staticmethod
    def _blink_times(rnd, dur):
        t, out = rnd.uniform(0.5, 2.0), []
        while t < dur:
            out.append(t); t += rnd.uniform(2.2, 4.8)
        return out

    def frame(self, t_local, mouth_level):
        img = self.bg.copy()
        layer = img if self.loc != "video_call" else Image.new("RGBA", img.size, (0, 0, 0, 0))
        for i, c in enumerate(self.cast):
            name, expr = c["name"], c.get("expression", "neutral")
            if expr not in P.EXPRESSIONS: expr = "neutral"
            talking = name == self.talker
            mouth = int(mouth_level) if talking else 0
            eyes = "closed" if any(0 <= t_local - b < 0.13 for b in self.blinks[name]) else "open"
            spr = P.sprite(name, mouth, eyes, expr, round(self.scale * 1.2, 3),
                           self.scarf if name == "Sasi" else None)
            bob = (-6 * math.sin(t_local * 9) if talking and mouth else 0) + 3 * math.sin(t_local * 1.6 + i)
            x = int(CW * self.xs[i] - spr.width / 2)
            y = int(self.base_y + (P.SH * 1.2 * self.scale - spr.height) + bob)  # shorter people stand lower
            layer.paste(spr, (x, y), spr)
        if self.loc == "video_call":  # keep callers inside the screen
            box = (int(CW * 0.06) + 14, int(CH * 0.05) + 14, int(CW * 0.94) - 14, int(CH * 0.72) - 14)
            img.paste(layer.crop(box), box[:2], layer.crop(box))
        return img

def camera(img, motion, p, half=False):
    e = 0.5 - 0.5 * math.cos(math.pi * min(max(p, 0), 1))
    if motion == "push_in":   z, fx, fy = 1 + 0.12 * e, 0.5, 0.42
    elif motion == "pull_out": z, fx, fy = 1.12 - 0.12 * e, 0.5, 0.42
    elif motion == "pan_left": z, fx, fy = 1.05, 1 - e, 0.45
    elif motion == "pan_right": z, fx, fy = 1.05, e, 0.45
    else:                      z, fx, fy = 1.02 + 0.02 * e, 0.5, 0.45
    cw = CW / z; ch = CH / z
    # keep the crop inside the canvas and at least the output size
    x0 = (CW - cw) * fx; y0 = (CH - ch) * fy
    if half:   # split screen: only the part with faces and shoulders, for the bottom half
        y0 += ch * SPLIT_Y / H
        return img.resize((W, H // 2), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch / 2))
    return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))

# ---------- captions ----------
def _ass_time(s):
    return f"{int(s//3600)}:{int(s%3600//60):02d}:{s%60:05.2f}"

def _chunks(text, start, end, max_chars=26):
    words, chunks, cur = clean(text).split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            chunks.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur: chunks.append(cur)
    total = sum(len(c) for c in chunks) or 1
    out, t = [], start
    for c in chunks:
        d = (end - start) * len(c) / total
        out.append((t, t + d, c)); t += d
    return out

def write_ass(scenes, timings, path, label, captions=None, split=False):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Noto Sans Malayalam,74,&H00FFFFFF,&H00FFFFFF,&H00151515,&H78000000,1,0,0,0,100,100,0,0,1,6,2,2,70,70,300,1
Style: Speaker,Noto Sans Malayalam,74,&H0050C8F5,&H0050C8F5,&H00151515,&H78000000,1,0,0,0,100,100,0,0,1,6,2,2,70,70,300,1
Style: Sticker,Noto Sans Malayalam,96,&H00101010,&H00101010,&H0040C8F8,&H00000000,1,0,0,0,100,100,0,-4,3,18,0,8,80,80,250,1
Style: Mark,DejaVu Sans,40,&H40FFFFFF,&H40FFFFFF,&H90000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,9,40,40,100,1
Style: Label,DejaVu Sans,32,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,3,3,0,9,36,36,140,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if WATERMARK:
        ev.append(f"Dialogue: 4,{_ass_time(0)},{_ass_time(timings[-1][1])},Mark,,0,0,0,,{WATERMARK}")
    if label:
        ev.append(f"Dialogue: 3,{_ass_time(0)},{_ass_time(timings[-1][1])},Label,,0,0,0,,{label}")
    for si, (sc, (s, e)) in enumerate(zip(scenes, timings)):
        style = "Cap" if sc.get("speaker", "Unni") == "Unni" else "Speaker"
        chunks = [(cs, ce, c) for i, cs, ce, c in captions if i == si] if captions else _chunks(sc["line_ml"], s, e)
        for cs, ce, c in chunks:
            ev.append(f"Dialogue: 0,{_ass_time(cs)},{_ass_time(ce)},{style},,0,0,0,,{{\\fad(80,0)}}{c}")
        if sc.get("on_screen_text"):
            place = f"\\an5\\pos({W // 2},{H // 2 - 30})\\fs66" if split else ""   # on the split line, clear of both halves
            ev.append(f"Dialogue: 1,{_ass_time(s + 0.15)},{_ass_time(e)},Sticker,,0,0,0,,"
                      f"{{{place}\\fad(120,0)\\t(0,180,\\fscx112\\fscy112)\\t(180,320,\\fscx100\\fscy100)\\frz-3}}{clean(sc['on_screen_text'])}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(head + "\n".join(ev) + "\n")

# ---------- render ----------
def build(scenes, timings, narration, out_mp4, work, date="", label="", captions=None, top=None):
    """top: optional cartoon.Top; it draws the upper half and the characters move to the lower half."""
    import os
    os.makedirs(work, exist_ok=True)
    total = timings[-1][1]
    renders = [SceneRender(sc, i, s, e, date) for i, (sc, (s, e)) in enumerate(zip(scenes, timings))]
    mouth = mouth_track(narration)
    ass = f"{work}/captions.ass"; write_ass(scenes, timings, ass, label, captions, split=top is not None)
    nframes = int(math.ceil(total * FPS))
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", narration, "-vf", f"ass={ass},format=yuv420p",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-level", "4.1", "-g", "60", "-keyint_min", "60",
                           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart", out_mp4],
                          stdin=subprocess.PIPE)
    starts = [s for s, _ in timings]
    def render(i, t):
        r = renders[i]
        dur = max(r.end - r.start, 0.01)
        lvl = mouth[min(int(t * FPS), len(mouth) - 1)]
        return camera(r.frame(t - r.start, lvl), scenes[i].get("motion", "still"), (t - r.start) / dur, half=top is not None)
    try:
        for f in range(nframes):
            t = f / FPS
            i = max(j for j, s in enumerate(starts) if s <= t + 1e-6)
            img = render(i, t)
            if i > 0 and t - starts[i] < FADE:
                prev = render(i - 1, t)
                img = Image.blend(prev, img, (t - starts[i]) / FADE)
            if top:
                both = Image.new("RGB", (W, H)); both.paste(top.frame(t), (0, 0)); both.paste(img, (0, H // 2)); img = both
            ff.stdin.write(img.tobytes())
            if f % (FPS * 10) == 0:
                print(f"   rendered {t:.0f}s / {total:.0f}s")
    except BaseException:
        ff.kill(); ff.wait()   # let go of the output file so another build can write it
        raise
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg failed while encoding the reel")
    return out_mp4
