"""Small painting toolkit: smooth shapes, soft form shading, coloured line art. Pure PIL + numpy, free."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

def hexc(h, a=255):
    h = h.lstrip("#"); return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)

def mix(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)) + ((c1[3],) if len(c1) > 3 else ())

def darker(c, f=0.75):
    return tuple(int(v * f) for v in c[:3]) + ((c[3],) if len(c) > 3 else ())

def lighter(c, f=0.25):
    return mix(c, (255, 255, 255, 255)[:len(c)], f)

def spline(pts, closed=True, n=14):
    """Catmull-Rom through the points -> dense polygon (smooth organic outlines)."""
    P = list(pts)
    if len(P) < 3:
        return P
    out = []
    m = len(P)
    rng = range(m) if closed else range(m - 1)
    for i in rng:
        p0 = P[(i - 1) % m] if closed or i > 0 else P[0]
        p1, p2 = P[i], P[(i + 1) % m]
        p3 = P[(i + 2) % m] if closed or i + 2 < m else P[-1]
        for k in range(n):
            t = k / n; t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    if not closed:
        out.append(P[-1])
    return out

def mirror(half):
    """Points for the right half (x >= 0, top to bottom) -> full symmetric outline."""
    return list(half) + [(-x, y) for x, y in reversed(half)]

class Canvas:
    """Draw in local units (origin at ox, oy; 1 unit = s pixels at supersampling k)."""
    def __init__(self, w, h, ox, oy, k=2):
        self.k = k
        self.im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
        self.ox, self.oy = ox, oy

    def T(self, pts):
        k = self.k
        return [((self.ox + x) * k, (self.oy + y) * k) for x, y in pts]

    def mask(self, pts, smooth=True):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(self.T(spline(pts) if smooth else pts), fill=255)
        return m

    def ellipse_mask(self, x0, y0, x1, y1):
        m = Image.new("L", self.im.size, 0)
        k = self.k
        ImageDraw.Draw(m).ellipse([(self.ox + x0) * k, (self.oy + y0) * k, (self.ox + x1) * k, (self.oy + y1) * k], fill=255)
        return m

    def fill(self, m, color, shade=0.28, light=0.12, depth=14, line=True, clip=None, lw=2.2):
        """Fill a mask with colour, soft form shadow on the lower-right, a light rim upper-left,
        and a thin darker outline in the same hue (illustration style, not black cartoon lines).
        Works on the mask's bounding box only, so it stays fast on big canvases."""
        k = self.k
        if clip is not None:
            m = ImageChops.multiply(m, clip)
        bb = m.getbbox()
        if not bb:
            return m
        dd = int(depth * k)
        pad = dd * 3 + int(lw * k) + 4
        x0, y0 = max(0, bb[0] - pad), max(0, bb[1] - pad)
        x1, y1 = min(m.width, bb[2] + pad), min(m.height, bb[3] + pad)
        box = (x0, y0, x1, y1)
        mc = m.crop(box)
        region = self.im.crop(box)
        region.paste(Image.new("RGBA", mc.size, color), (0, 0), mc)
        if shade > 0:
            core = ImageChops.offset(mc, -dd, -dd)
            sh = ImageChops.subtract(mc, core).filter(ImageFilter.GaussianBlur(dd * 0.8))
            sh = ImageChops.multiply(sh, mc).point(lambda v: int(v * shade))
            region.paste(Image.new("RGBA", mc.size, darker(color, 0.55)), (0, 0), sh)
        if light > 0:
            core = ImageChops.offset(mc, dd // 2, dd // 2)
            hl = ImageChops.subtract(mc, core).filter(ImageFilter.GaussianBlur(max(1, dd * 0.5)))
            hl = ImageChops.multiply(hl, mc).point(lambda v: int(v * light))
            region.paste(Image.new("RGBA", mc.size, (255, 246, 228, 255)), (0, 0), hl)
        if line:
            edge = ImageChops.subtract(mc.filter(ImageFilter.MaxFilter(int(lw * k) * 2 + 1)), mc)
            region.paste(Image.new("RGBA", mc.size, darker(color, 0.45)), (0, 0), edge)
        self.im.paste(region, box)
        return m

    def shape(self, pts, color, smooth=True, **kw):
        return self.fill(self.mask(pts, smooth), color, **kw)

    def oval(self, x0, y0, x1, y1, color, **kw):
        return self.fill(self.ellipse_mask(x0, y0, x1, y1), color, **kw)

    def stroke(self, pts, color, w=3, smooth=True, closed=False):
        k = self.k
        p = self.T(spline(pts, closed=closed) if smooth and len(pts) > 2 else pts)
        ImageDraw.Draw(self.im).line(p, fill=color, width=max(1, int(w * k)), joint="curve")

    def dot(self, x, y, r, color):
        k = self.k
        ImageDraw.Draw(self.im).ellipse([(self.ox + x - r) * k, (self.oy + y - r) * k, (self.ox + x + r) * k, (self.oy + y + r) * k], fill=color)

    def pattern(self, m, draw_fn):
        """Draw a pattern (checks, prints) clipped to a mask."""
        layer = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(layer), self)
        a = ImageChops.multiply(layer.getchannel("A"), m)
        layer.putalpha(a)
        self.im.alpha_composite(layer)

    def shadow_from(self, m, dx, dy, blur, strength, clip):
        """Cast shadow of mask m (e.g. chin on neck) onto the clip region."""
        k = self.k
        sh = ImageChops.offset(m, int(dx * k), int(dy * k)).filter(ImageFilter.GaussianBlur(blur * k))
        sh = ImageChops.multiply(sh, clip)
        sh = ImageChops.subtract(sh, m).point(lambda v: int(v * strength))
        self.im.paste(Image.new("RGBA", self.im.size, (40, 20, 10, 255)), (0, 0), sh)

    def result(self, scale=1.0):
        w, h = self.im.size
        return self.im.resize((max(1, int(w / self.k * scale)), max(1, int(h / self.k * scale))), Image.LANCZOS)
