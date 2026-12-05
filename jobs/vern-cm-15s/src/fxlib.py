"""Original full-screen effects applied to site footage (made for this job, no third-party code).
Each effect: f(base: HxWx3 uint8 array, u: 0..1 progress, t: frame) -> HxWx3 uint8 array."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

H, W = 1920, 1080
LIME = np.array([198, 255, 61], np.float32)
VIOLET = np.array([110, 60, 255], np.float32)
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)

def _remap(a, sx, sy):
    xi = np.clip(sx, 0, W - 1).astype(np.int32); yi = np.clip(sy, 0, H - 1).astype(np.int32)
    return a[yi, xi]

def liquid(a, u, t):
    amp = 70 * math.sin(math.pi * u) + 12
    ph = t * 0.45
    sx = XX + amp * np.sin(YY / 95 + ph) + 0.5 * amp * np.sin((XX + YY) / 160 - ph)
    sy = YY + amp * np.cos(XX / 120 - ph)
    return _remap(a, sx, sy)

def glitch(a, u, t):
    rng = np.random.default_rng(int(t * 3) + 5)
    out = a.copy()
    y = 0
    while y < H:
        h = int(rng.integers(20, 160))
        if rng.random() < 0.55:
            s = int(rng.integers(-180, 180) * (0.4 + u))
            out[y:y + h] = np.roll(a[y:y + h], s, axis=1)
        y += h
    r = np.roll(out[..., 0], 18, axis=1); b = np.roll(out[..., 2], -18, axis=1)
    out = np.stack([r, out[..., 1], b], -1)
    if rng.random() < 0.5:
        y0 = int(rng.integers(0, H - 200)); out[y0:y0 + 14] = LIME.astype(np.uint8)
    return out

def mosaic(a, u, t):
    s = max(1, int(round(lerp(90, 1, ease(u)))))
    im = Image.fromarray(a).resize((max(1, W // s), max(1, H // s)), Image.BILINEAR).resize((W, H), Image.NEAREST)
    return np.asarray(im)

def halftone(a, u, t):
    g = np.asarray(Image.fromarray(a).convert('L').resize((W // 24, H // 24), Image.BILINEAR), np.float32) / 255
    im = Image.new('RGB', (W, H), (11, 11, 12)); d = ImageDraw.Draw(im)
    wob = 1 + 0.25 * math.sin(t * 0.6)
    for j in range(g.shape[0]):
        for i in range(g.shape[1]):
            r = g[j, i] * 13 * wob
            if r > 1.2:
                cx, cy = i * 24 + 12, j * 24 + 12
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(242, 240, 235))
    return np.asarray(im)

def kaleido(a, u, t):
    ang = t * 0.05
    cx, cy = W / 2, H / 2
    dx, dy = XX - cx, YY - cy
    r = np.sqrt(dx * dx + dy * dy); th = np.arctan2(dy, dx) + ang
    seg = math.pi / 3
    th = np.abs(((th % (2 * seg)) - seg))
    sx = cx + r * np.cos(th) * 0.9; sy = cy + r * np.sin(th) * 0.9
    return _remap(a, sx, sy)

def zoomblur(a, u, t):
    acc = np.zeros_like(a, np.float32)
    n = 7
    for k in range(n):
        s = 1 + 0.06 * k * (0.5 + u)
        w, h = int(W * s), int(H * s)
        im = np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR))
        x0, y0 = (w - W) // 2, (h - H) // 2
        acc += im[y0:y0 + H, x0:x0 + W]
    return (acc / n).astype(np.uint8)

def duotone(a, u, t):
    l = (a.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32))[..., None] / 255
    l = np.clip((l - 0.15) * 1.4, 0, 1)
    out = (1 - l) * np.array([40, 20, 90], np.float32) + l * np.array([255, 150, 190], np.float32)
    return out.astype(np.uint8)

def textmask(a, u, t, word='FX'):
    from render import font
    m = Image.new('L', (W, H), 0); d = ImageDraw.Draw(m)
    size = int(lerp(1400, 760, ease(u)))
    d.text((W / 2, H / 2 + size * 0.36), word, font=font(size, 'Black'), fill=255, anchor='ms')
    bg = (a.astype(np.float32) * 0.12).astype(np.uint8)
    mk = np.asarray(m, np.float32)[..., None] / 255
    out = bg * (1 - mk) + a * mk
    edge = np.asarray(m.filter(ImageFilter.FIND_EDGES), np.float32)[..., None] / 255
    out = out * (1 - edge) + LIME * edge
    return out.astype(np.uint8)

def tunnel(a, u, t):
    out = np.full_like(a, 11)
    im = Image.fromarray(a)
    img = Image.fromarray(out)
    ph = (t * 0.08) % 1
    for k in range(8, 0, -1):
        s = 0.62 ** (k - ph)
        w, h = max(2, int(W * s)), max(2, int(H * s))
        tile = im.resize((w, h), Image.BILINEAR).rotate((k - ph) * 6, expand=False)
        img.paste(tile, ((W - w) // 2, (H - h) // 2))
        ImageDraw.Draw(img).rectangle(((W - w) // 2, (H - h) // 2, (W + w) // 2, (H + h) // 2), outline=(198, 255, 61), width=3)
    return np.asarray(img)

def neon(a, u, t):
    base = Image.fromarray((a.astype(np.float32) * 0.65).astype(np.uint8))
    lay = Image.new('RGB', (W, H), 0); d = ImageDraw.Draw(lay)
    for k in range(9):
        pts = []
        for i in range(70):
            s = i / 69
            x = W / 2 + math.sin(s * 6.3 + t * 0.12 + k * 0.7) * (380 + 40 * k) * math.cos(s * 2 + k)
            y = H * (0.12 + 0.76 * s) + math.sin(s * 9 + t * 0.2 + k) * 60
            pts.append((x, y))
        n = int(len(pts) * min(1, 0.25 + u * 1.2))
        col = (198, 255, 61) if k % 2 == 0 else (150, 110, 255)
        d.line(pts[:n], fill=col, width=6, joint='curve')
    glow = lay.filter(ImageFilter.GaussianBlur(14))
    out = np.asarray(base, np.float32) + np.asarray(glow, np.float32) * 1.6 + np.asarray(lay, np.float32)
    return np.clip(out, 0, 255).astype(np.uint8)

def particles(a, u, t):
    rng = np.random.default_rng(42)
    step = 18
    ys, xs = np.mgrid[step // 2:H:step, step // 2:W:step]
    cols = a[ys, xs].reshape(-1, 3)
    xs = xs.reshape(-1).astype(np.float32); ys = ys.reshape(-1).astype(np.float32)
    ang = rng.uniform(0, 2 * math.pi, xs.size); sp = rng.uniform(0.2, 1.0, xs.size)
    e = 0.8 * math.sin(math.pi * min(1.0, u / 0.8))   # scatter, re-form by u=0.8, then hold the site
    px = xs + np.cos(ang) * sp * 900 * e + (xs - W / 2) * 0.6 * e
    py = ys + np.sin(ang) * sp * 900 * e - 300 * e
    img = Image.fromarray((a.astype(np.float32) * 0.45 * (1 - e)).astype(np.uint8)); d = ImageDraw.Draw(img)
    r = max(2, int(step * 0.45 * (1 - 0.5 * e)))
    for x, y, c in zip(px, py, cols):
        if 0 <= x < W and 0 <= y < H:
            d.rectangle((x - r, y - r, x + r, y + r), fill=tuple(int(v) for v in c))
    w = 1 - min(1.0, e / 0.25)   # near rest the intact site shows through
    return (np.asarray(img, np.float32) * (1 - w) + a.astype(np.float32) * w).astype(np.uint8)

def crt(a, u, t):
    out = a.astype(np.float32)
    lines = (np.sin(YY * math.pi / 3) * 0.5 + 0.5)[..., None]
    out = out * (0.55 + 0.45 * lines)
    r = np.roll(out[..., 0], 6, 1); b = np.roll(out[..., 2], -6, 1)
    out = np.stack([r, out[..., 1], b], -1)
    vig = 1 - 0.55 * (((XX - W / 2) / (W / 2)) ** 2 + ((YY - H / 2) / (H / 2)) ** 2)[..., None]
    roll = int((t * 40) % H); out[roll:roll + 40] *= 1.6
    return np.clip(out * vig * 1.15, 0, 255).astype(np.uint8)

def slices(a, u, t):
    out = np.full_like(a, 11)
    n = 9; bw = W // n
    for i in range(n):
        off = int(math.sin(t * 0.25 + i) * 320 * (1 - ease(u)) * (1 if i % 2 else -1))
        x0 = i * bw
        out[:, x0:x0 + bw] = np.roll(a[:, x0:x0 + bw], off, axis=0)
    return out

def lerp(a, b, u): return a + (b - a) * u
def ease(u): u = max(0.0, min(1.0, u)); return 1 - 2 ** (-10 * u) if u < 1 else 1.0

EFFECTS = [('LIQUID', liquid), ('GLITCH', glitch), ('PARTICLES', particles), ('HALFTONE', halftone),
           ('KALEIDO', kaleido), ('NEON', neon), ('TUNNEL', tunnel), ('PIXEL', mosaic),
           ('SLICE', slices), ('ZOOM BLUR', zoomblur), ('DUOTONE', duotone), ('CRT', crt), ('MASK', textmask)]
