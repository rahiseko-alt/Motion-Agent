"""Post effects for the Vern CM: glow, RGB split, perspective cards, particles, light sweeps, grain.
All functions are deterministic (fixed seeds / time-based)."""
import math
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops

W, H = 1080, 1920

def bloom(img, strength=0.9, threshold=150, radius=28):
    small = img.resize((W // 4, H // 4), Image.BILINEAR)
    a = np.asarray(small, np.float32)
    lum = a.max(axis=2, keepdims=True)
    a = a * np.clip((lum - threshold) / (255 - threshold), 0, 1)
    glow = Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius / 4)).resize((W, H), Image.BILINEAR)
    g = np.asarray(glow, np.float32) * strength
    return Image.fromarray(np.clip(np.asarray(img, np.float32) + g, 0, 255).astype(np.uint8))

def rgb_split(img, px):
    px = int(round(px))
    if px == 0: return img
    r, g, b = img.split()
    r = ImageChops.offset(r, px, 0); b = ImageChops.offset(b, -px, 0)
    return Image.merge('RGB', (r, g, b))

def grain(img, t, amount=7):
    rng = np.random.default_rng(int(t * 7) % 9973)
    n = rng.integers(-amount, amount + 1, (H // 2, W // 2, 1), dtype=np.int16)
    n = np.repeat(np.repeat(n, 2, 0), 2, 1)
    return Image.fromarray(np.clip(np.asarray(img, np.int16) + n, 0, 255).astype(np.uint8))

@lru_cache(None)
def _radial(r):
    y, x = np.mgrid[-r:r, -r:r]
    d = np.sqrt(x * x + y * y) / r
    return np.clip(1 - d, 0, 1) ** 2.2

def glow_bg(t, base=(11, 11, 12), c1=(198, 255, 61), c2=(120, 70, 255), k1=0.22, k2=0.30):
    """Slowly drifting colored light pools on near-black (computed at 1/4 res)."""
    w, h = W // 4, H // 4
    a = np.zeros((h, w, 3), np.float32) + np.array(base, np.float32)
    for (col, k, phase, r) in ((c1, k1, 0.0, 150), (c2, k2, 2.1, 190)):
        cx = w / 2 + math.sin(t / 40 + phase) * w * 0.35
        cy = h / 2 + math.cos(t / 55 + phase) * h * 0.30
        m = _radial(r)
        x0, y0 = int(cx - r), int(cy - r)
        xs, ys = max(0, x0), max(0, y0); xe, ye = min(w, x0 + 2 * r), min(h, y0 + 2 * r)
        if xe > xs and ye > ys:
            a[ys:ye, xs:xe] += m[ys - y0:ye - y0, xs - x0:xe - x0, None] * np.array(col, np.float32) * k
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)

def _coeffs(dst, src):
    """Perspective coefficients mapping output quad `dst` -> input rect corners `src`."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()

def project(px, py, pz, cx=W / 2, cy=H / 2, f=1400.0):
    s = f / (f + pz)
    return (cx + px * s, cy + py * s)

def card_quad(w, h, x, y, z, ry, rx=0.0, cx=W / 2, cy=H / 2, f=1400.0):
    """3D card of size w x h centred at (x,y,z), rotated ry around Y (and rx around X). Returns 4 projected corners TL,TR,BR,BL."""
    pts = []
    cy_, sy_ = math.cos(ry), math.sin(ry); cx_, sx_ = math.cos(rx), math.sin(rx)
    for (u, v) in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        # rotate X then Y
        yy = v * cx_; zz = v * sx_
        xx = u * cy_ + zz * sy_; zz = -u * sy_ + zz * cy_
        pts.append(project(x + xx, y + yy, z + zz, cx, cy, f))
    return pts

def paste_quad(dst_img, src_img, quad, radius=0, shade=1.0):
    xs = [p[0] for p in quad]; ys = [p[1] for p in quad]
    x0, y0 = int(max(0, math.floor(min(xs)))), int(max(0, math.floor(min(ys))))
    x1, y1 = int(min(W, math.ceil(max(xs)))), int(min(H, math.ceil(max(ys))))
    if x1 - x0 < 2 or y1 - y0 < 2: return
    sw, sh = src_img.size
    local = [(px - x0, py - y0) for px, py in quad]
    try:
        co = _coeffs(local, [(0, 0), (sw, 0), (sw, sh), (0, sh)])
    except np.linalg.LinAlgError:
        return
    warped = src_img.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, co, Image.BILINEAR)
    m = Image.new('L', (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(m).polygon(local, fill=255)
    if shade != 1.0:
        warped = Image.fromarray(np.clip(np.asarray(warped, np.float32) * shade, 0, 255).astype(np.uint8))
    dst_img.paste(warped, (x0, y0), m)

def sweep(img, t, start, box, width=160, color=(255, 255, 255), alpha=0.35, dur=10):
    """Diagonal light band crossing `box` between start..start+dur frames."""
    u = (t - start) / dur
    if not 0 <= u <= 1: return
    x0, y0, x1, y1 = box
    bx = x0 - width * 2 + (x1 - x0 + width * 4) * u
    ov = Image.new('L', (W, H), 0); d = ImageDraw.Draw(ov)
    d.polygon([(bx, y0), (bx + width, y0), (bx + width - 300, y1), (bx - 300, y1)], fill=int(255 * alpha))
    clip = Image.new('L', (W, H), 0); ImageDraw.Draw(clip).rounded_rectangle(box, radius=30, fill=255)
    ov = ImageChops.multiply(ov, clip).filter(ImageFilter.GaussianBlur(18))
    img.paste(color, (0, 0, W, H), ov)

def burst(d, t, start, x, y, seed, n=26, color=(198, 255, 61), dur=14, speed=520):
    u = (t - start) / dur
    if not 0 <= u <= 1: return
    rng = np.random.default_rng(seed)
    e = 1 - (1 - u) ** 3
    for i in range(n):
        ang = rng.uniform(0, 2 * math.pi); sp = rng.uniform(0.35, 1.0) * speed
        r0 = e * sp; r1 = max(0, r0 - 40 * (1 - u) - 10)
        x0, y0 = x + math.cos(ang) * r1, y + math.sin(ang) * r1
        x1, y1 = x + math.cos(ang) * r0, y + math.sin(ang) * r0
        wdt = max(1, round(5 * (1 - u)))
        d.line((x0, y0, x1, y1), fill=color, width=wdt)

def streaks(d, t, start, seed, n=40, dur=12, color=(242, 240, 235)):
    """Speed lines rushing out from centre (warp)."""
    u = (t - start) / dur
    if not 0 <= u <= 1: return
    rng = np.random.default_rng(seed)
    for i in range(n):
        ang = rng.uniform(0, 2 * math.pi); r = rng.uniform(80, 700)
        a = r + 1400 * u; b = a + 120 + 500 * u
        d.line((W / 2 + math.cos(ang) * a, H / 2 + math.sin(ang) * a, W / 2 + math.cos(ang) * b, H / 2 + math.sin(ang) * b),
               fill=color, width=max(1, round(4 * (1 - u))))
