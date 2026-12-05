"""Vern design studio CM — 1080x1920, 30fps, 450 frames. Deterministic: image depends only on frame time.

python src/render.py proof        -> proof/ stills + contact sheet
python src/render.py video        -> output/final.mp4 (with generated audio)
"""
import math, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

JOB = Path(__file__).resolve().parent.parent
W, H, FPS, N = 1080, 1920, 30, 900
BEAT = 15
BLACK, CREAM, LIME = (11, 11, 12), (242, 240, 235), (198, 255, 61)
GRAY = (70, 70, 74)
FONT_DIR = Path('/usr/share/fonts/opentype/inter')

@lru_cache(None)
def font(size, weight='Bold'):
    name = {'Bold': 'InterDisplay-Bold.otf', 'Black': 'InterDisplay-Black.otf', 'Medium': 'Inter-Medium.otf'}[weight]
    return ImageFont.truetype(str(FONT_DIR / name), size)

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def expo_out(u):
    u = clamp(u); return 1.0 if u >= 1 else 1 - 2 ** (-10 * u)
def expo_in(u):
    u = clamp(u); return 0.0 if u <= 0 else 2 ** (10 * (u - 1))
def prog(t, start, dur): return clamp((t - start) / dur)
def lerp(a, b, u): return a + (b - a) * u
def mix(c1, c2, u): return tuple(round(lerp(a, b, u)) for a, b in zip(c1, c2))

# ---------------------------------------------------------------- card geometry
CX, CY = 540, 1000
CW, CH = 760, 860

def card_box(scale=1.0, dx=0.0, dy=0.0, cx=CX, cy=CY):
    w, h = CW * scale, CH * scale
    return (cx - w / 2 + dx, cy - h / 2 + dy, cx + w / 2 + dx, cy + h / 2 + dy)

def text_center(d, y, s, size, fill, weight='Bold', x=W / 2, anchor='ms'):
    d.text((x, y), s, font=font(size, weight), fill=fill, anchor=anchor)

def slam_word(d, t, start, y, s, size, fill, exit_at=None, weight='Black'):
    """Word slides up 70px with expo-out (8f); optional expo-in exit upward (6f)."""
    if t < start: return
    u = expo_out(prog(t, start, 8))
    oy = lerp(70, 0, u)
    if exit_at is not None and t >= exit_at:
        e = expo_in(prog(t, exit_at, 6)); oy -= 260 * e
        if e >= 0.999: return
    layer_alpha = u
    col = mix(BLACK, fill, layer_alpha) if fill != BLACK else fill
    text_center(d, y + oy, s, size, col, weight)

def cursor(d, x, y, scale=1.0, col=LIME):
    pts = [(0, 0), (0, 44), (12, 33), (21, 54), (29, 50), (20, 30), (36, 30)]
    d.polygon([(x + px * scale, y + py * scale) for px, py in pts], fill=col, outline=BLACK)

def ripple(d, x, y, t, start):
    u = prog(t, start, 9)
    if 0 < u < 1:
        r = lerp(6, 70, expo_out(u)); wdt = max(1, round(lerp(8, 1, u)))
        d.ellipse((x - r, y - r, x + r, y + r), outline=LIME, width=wdt)

def grid_bg(d, t, col=(24, 24, 26), speed=6):
    off = (t * speed) % 90
    for x in range(0, W + 90, 90): d.line((x, 0, x, H), fill=col, width=1)
    for y in range(-90, H + 90, 90): d.line((0, y + off, W, y + off), fill=col, width=1)

# ---------------------------------------------------------------- S1 + S2 : build
def build_card(img, d, t, box, z=1.0):
    x0, y0, x1, y1 = box
    s = (x1 - x0) / CW
    def R(a, b, c, e): return (x0 + a * s, y0 + b * s, x0 + c * s, y0 + e * s)
    color_u = expo_out(prog(t, 120, 10))
    ink = CREAM
    # color flip: circular reveal from button
    if t >= 120:
        bx, by = x0 + 190 * s, y0 + 560 * s
        r = lerp(0, 1400 * s, color_u)
        mask = Image.new('L', img.size, 0); md = ImageDraw.Draw(mask)
        md.ellipse((bx - r, by - r, bx + r, by + r), fill=255)
        cm = Image.new('L', img.size, 0); ImageDraw.Draw(cm).rounded_rectangle(box, radius=round(36 * s), fill=255)
        mask = Image.fromarray(np.minimum(np.array(mask), np.array(cm)))
        img.paste(CREAM, (0, 0, W, H), mask) if False else img.paste(Image.new('RGB', img.size, CREAM), (0, 0), mask)
    d.rounded_rectangle(box, radius=round(36 * s), outline=CREAM, width=max(2, round(4 * s)))
    def inkc():
        return BLACK if color_u > 0.5 else CREAM
    ink = inkc()
    # nav
    if t >= 60:
        u = expo_out(prog(t, 60, 8))
        d.rounded_rectangle(R(40, 40, 40 + 90 * u, 76), radius=round(8 * s), fill=LIME if color_u < .5 else BLACK)
        for i in range(3):
            uu = expo_out(prog(t, 62 + 2 * i, 8))
            if uu > 0: d.rounded_rectangle(R(470 + i * 85, 50, 470 + i * 85 + 60 * uu, 66), radius=round(6 * s), fill=ink)
    # headline bars
    if t >= 75:
        for i, wd in enumerate((560, 420)):
            uu = expo_out(prog(t, 75 + 2 * i, 9))
            if uu > 0: d.rounded_rectangle(R(40, 130 + i * 70, 40 + wd * uu, 180 + i * 70), radius=round(10 * s), fill=ink)
    # image block
    if t >= 90:
        uu = expo_out(prog(t, 90, 9))
        d.rounded_rectangle(R(40, 290, 720, 290 + 200 * uu), radius=round(22 * s), fill=LIME)
        if uu > .6:
            d.ellipse(R(520, 320, 680, 480), fill=BLACK)
    # button
    if t >= 105:
        uu = expo_out(prog(t, 105, 8))
        d.rounded_rectangle(R(40, 530, 40 + 300 * uu, 600), radius=round(35 * s), fill=BLACK if color_u > .5 else CREAM)
        if uu > .8:
            d.text((x0 + 190 * s, y0 + 575 * s), 'GET STARTED', font=font(max(8, round(26 * s)), 'Bold'), fill=CREAM if color_u > .5 else BLACK, anchor='ms')
    # grid cards
    if t >= 135:
        for i in range(3):
            uu = expo_out(prog(t, 135 + 2 * i, 9))
            if uu <= 0: continue
            oy = lerp(60, 0, uu)
            col = [LIME, BLACK, (200, 198, 192)][i] if color_u > .5 else CREAM
            d.rounded_rectangle(R(40 + i * 232, 640 + oy, 40 + i * 232 + 212, 820 + oy), radius=round(18 * s), fill=col)

def build_cursor(d, t, box):
    x0, y0, x1, y1 = box; s = (x1 - x0) / CW
    if t < 12:
        u = expo_out(prog(t, 0, 10))
        cursor(d, lerp(960, 700, u), lerp(1500, 1060, u))
    elif t < 60:
        cursor(d, 700, 1060)
    elif 96 <= t < 125:
        u = expo_out(prog(t, 96, 10))
        tx, ty = x0 + 250 * s, y0 + 580 * s
        cursor(d, lerp(900, tx, u), lerp(1500, ty, u))
    ripple(d, 700, 1060, t, 12)
    ripple(d, x0 + 250 * s, y0 + 580 * s, t, 112)

STEP_WORDS = [(60, 'WIRE'), (75, 'LAYOUT'), (90, 'IMAGE'), (105, 'CLICK'), (120, 'COLOR'), (135, 'LIVE')]

def scene_build(img, d, t):
    grid_bg(d, t)
    # card pop
    pop = expo_out(prog(t, 12, 10)) if t >= 12 else 0
    whip = expo_in(prog(t, 165, 14))
    zoom = 1 + 0.04 * expo_out(prog(t, 150, 8))
    if pop > 0:
        box = card_box(lerp(0.2, 1.0, pop) * zoom, dx=-1300 * whip)
        if t < 60:
            d.rounded_rectangle(box, radius=36, outline=CREAM, width=4)
            # wireframe corner ticks
            x0, y0, x1, y1 = box
            for (cx, cy) in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                d.rectangle((cx - 7, cy - 7, cx + 7, cy + 7), fill=LIME)
        else:
            build_card(img, d, t, box)
            if t >= 135:
                u = expo_out(prog(t, 135, 9))
                shot = fit_cover(SITES[0], round(box[2] - box[0]), round(box[3] - box[1]))
                m = Image.new('L', img.size, 0)
                yl = lerp(box[3], box[1], u)
                ImageDraw.Draw(m).rounded_rectangle((box[0], max(box[1], yl), box[2], box[3]), radius=36, fill=255)
                img.paste(shot, (round(box[0]), round(box[1])), m.crop((round(box[0]), round(box[1]), round(box[0]) + shot.width, round(box[1]) + shot.height)))
                if u < 1: d.line((box[0] - 20, yl, box[2] + 20, yl), fill=LIME, width=6)
                d.rounded_rectangle(box, radius=36, outline=CREAM, width=4)
        build_cursor(d, t, box)
    else:
        build_cursor(d, t, card_box())
    # top words
    if t < 60:
        slam_word(d, t, 15, 380, 'NEED A', 150, CREAM, exit_at=53)
        slam_word(d, t, 30, 530, 'WEBSITE?', 150, LIME, exit_at=53)
    else:
        cur = [w for (f, w) in STEP_WORDS if t >= f][-1]
        start = [f for (f, w) in STEP_WORDS if t >= f][-1]
        dx = -1300 * whip
        u = expo_out(prog(t, start, 7))
        col = LIME if cur == 'LIVE' else CREAM
        d.text((W / 2 + dx, 480 + lerp(50, 0, u)), cur, font=font(170, 'Black'), fill=col, anchor='ms')
        d.text((90 + dx, 310), f'{STEP_WORDS.index((start, cur)) + 1:02d}/06', font=font(40, 'Medium'), fill=GRAY, anchor='ls')


# ---------------------------------------------------------------- captured footage (assets/clips, assets/fx; see src/prep.py)
CLIPS = JOB / 'assets' / 'clips'
FXDIR = JOB / 'assets' / 'fx'
PW, PH = 600, 1066
ORDER = ['nagi-nail-tokyo', 'mindmarket', 'carter-ogunsola', 'ever', 'neue-montreal', 'ironside-computers', 'sui-nail-atelier',
         'telescope', 'chillhouse-soho', 'christen-dijoux', 'paint-box', 'aoi-beauty-atelier', 'bratiiev', 'slate-teams',
         'townhouse', 'maxima-therapy', 'emcell', 'utsuroi-nail-spa', 'tenoverten', 'eliza-doltu', 'arkskinclinic',
         'longleage', 'nail-cotty', 'herzel-zahnarzt', 'rive-field-studies']
NS = len(ORDER)
FX_IDS = [f'c{i:02d}' for i in range(1, 31)]

@lru_cache(None)
def clip(site, k, w=PW, h=PH):
    im = Image.open(CLIPS / site / f'{k}.jpg').convert('RGB')
    return im if (w, h) == (PW, PH) else im.resize((w, h), Image.LANCZOS)

@lru_cache(None)
def fx(cid, k, w, h):
    im = ImageOps.autocontrast(Image.open(FXDIR / f'{cid}-{k}.jpg').convert('RGB'), cutoff=1)
    sc = max(w / im.width, h / im.height)
    im = im.resize((max(w, round(im.width * sc)), max(h, round(im.height * sc))), Image.LANCZOS)
    x = (im.width - w) // 2; y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))

@lru_cache(None)
def rounded_mask(w, h, r):
    m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255); return m

def fit_cover(site, w, h, kind='hero'):
    # used by the build scene: first frame of the nagi clip fills the wireframe card
    return clip(site if isinstance(site, str) else 'nagi-nail-tokyo', 0, max(1, w), max(1, h))
SITES = ['nagi-nail-tokyo']

def phone_frame(img, d, im, cx, cy, scale=1.0):
    w, h = round(PW * scale), round(PH * scale)
    if im.size != (w, h): im = im.resize((w, h), Image.BILINEAR)
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    d.rounded_rectangle((x0 - 14, y0 - 14, x0 + w + 14, y0 + h + 14), radius=round(62 * scale), fill=(28, 28, 30))
    img.paste(im, (x0, y0), rounded_mask(w, h, round(48 * scale)))
    return (x0, y0, x0 + w, y0 + h)

# ---------------------------------------------------------------- timeline
S2_END, S3_END, S4_END, BLACK_AT, LOGO_AT = 90, 450, 720, 810, 825
FX_LEN = 20   # frames per effect
CUTS = [S2_END + round(i * 14.4) for i in range(NS + 1)]  # 25 cuts, ~0.48 s each

def build_time(t):
    """Compress the original 0-150f build into 0-90f: hook x1.33, build x2."""
    return t * 60 / 45 if t < 45 else 60 + (t - 45) * 2

def scene_build2(img, d, t):
    scene_build(img, d, build_time(t))

BANNER_SITES = {'herzel-zahnarzt', 'christen-dijoux', 'tenoverten', 'telescope'}

@lru_cache(None)
def phone_clip(site, k):
    im = clip(site, k)
    if site in BANNER_SITES:   # cookie banner sits in the lower part: show the top 66% enlarged
        f = 0.5 if site == 'herzel-zahnarzt' else 0.66
        im = im.crop((round(PW * (1 - f) / 2), 0, round(PW * (1 + f) / 2), round(PH * f))).resize((PW, PH), Image.LANCZOS)
    return im

@lru_cache(None)
def backdrop(site, k):
    im = phone_clip(site, k).resize((W // 8, H // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    return Image.fromarray((np.asarray(im, np.float32) * 0.42).astype(np.uint8))

def scene_montage(img, d, t):
    i = max(k for k in range(NS) if CUTS[k] <= t)
    lt = t - CUTS[i]
    k = min(14, int(lt))
    site = ORDER[i]
    img.paste(backdrop(site, k // 3 * 3), (0, 0)); d = ImageDraw.Draw(img)
    style = i % 4
    side = 1 if i % 2 == 0 else -1
    ry = side * lerp(0.55, 0.22, expo_out(lt / 8))          # card swings toward camera on every cut
    rx = 0.06
    x = side * lerp(-260, 0, expo_out(lt / 7)) if style in (1, 3) else 0
    z = lerp(-380, 0, expo_out(lt / 6)) if style == 2 else lerp(250, 0, expo_out(lt / 8))
    beat_punch = 1 - expo_out(prog((t - CUTS[0]) % 15, 0, 6))
    z -= 60 * beat_punch
    im = phone_clip(site, k)
    q = vfx.card_quad(PW * 0.92, PH * 0.92, x, 200, z, ry, rx)
    vfx.paste_quad(img, im, q)
    d = ImageDraw.Draw(img)
    d.line(q + [q[0]], fill=LIME if style == 0 else (240, 240, 240), width=4)
    xs = [p_[0] for p_ in q]; ys = [p_[1] for p_ in q]
    vfx.sweep(img, t, CUTS[i], (min(xs), min(ys), max(xs), max(ys)), dur=8, alpha=0.28)
    d = ImageDraw.Draw(img)
    # header with dark backing
    band = Image.new('L', (W, H), 0); ImageDraw.Draw(band).rectangle((0, 230, W, 640), fill=200)
    img.paste(BLACK, (0, 0, W, H), band.filter(ImageFilter.GaussianBlur(40))); d = ImageDraw.Draw(img)
    d.text((90, 310), f'{i + 1:02d}', font=font(44, 'Bold'), fill=LIME, anchor='ls')
    d.text((150, 310), f'/ {NS}', font=font(44, 'Medium'), fill=(150, 150, 155), anchor='ls')
    if t < 270:
        slam_word(d, t, 90, 450, 'ANY', 140, CREAM)
        slam_word(d, t, 98, 580, 'STYLE', 140, LIME)
    else:
        slam_word(d, t, 270, 450, 'ANY', 140, CREAM)
        slam_word(d, t, 278, 580, 'MOOD', 140, LIME)

def scene_effects(img, d, t):
    grid_bg(d, t)
    zoom = 1 + 0.05 * expo_out(prog(t, 330, 8)) + 0.04 * expo_out(prog(t, 345, 8))
    cols, rows, tw, th, gap = 5, 6, 180, 170, 10
    gw, gh = cols * tw + (cols - 1) * gap, rows * th + (rows - 1) * gap
    ox, oy = (W - gw) / 2, 580
    for n, cid in enumerate(FX_IDS):
        u = expo_out(prog(t, S3_END + n, 6))
        if u <= 0: continue
        c, r = n % cols, n // cols
        cx = ox + c * (tw + gap) + tw / 2; cy = oy + r * (th + gap) + th / 2
        cx = W / 2 + (cx - W / 2) * zoom; cy = 1180 + (cy - 1180) * zoom
        s = lerp(0.4, 1.0, u) * zoom
        w, h = max(2, round(tw * s)), max(2, round(th * s))
        k = int((t // 2 + n) % 10)
        img.paste(fx(cid, k, w, h), (round(cx - w / 2), round(cy - h / 2)), rounded_mask(w, h, 12))
    slam_word(d, t, S3_END, 390, '+30', 170, LIME)
    slam_word(d, t, S3_END + 15, 500, 'EFFECTS', 120, CREAM)

def scene_finale(img, d, t):
    if BLACK_AT <= t < LOGO_AT: return
    if t < BLACK_AT:
        tw, th = 200, 356
        for r in range(4):
            y = 260 + r * (th + 20)
            off = (t - S4_END) * (9 if r % 2 == 0 else -9) + r * 130
            for j in range(-1, 8):
                site = ORDER[(r * 7 + j) % NS]
                x = round(j * (tw + 20) + off % (tw + 20) - 60)
                img.paste(clip(site, 0, tw, th), (x, y), rounded_mask(tw, th, 18))
        # darken behind words
        ov = Image.new('L', (W, H), 0); ImageDraw.Draw(ov).rectangle((0, 760, W, 1160), fill=210)
        img.paste(BLACK, (0, 0, W, H), ov)
        slam_word(d, t, S4_END, 900, 'DESIGN THAT', 120, CREAM)
        slam_word(d, t, S4_END + 8, 1080, 'MOVES', 190, LIME)
        return
    u = expo_out(prog(t, LOGO_AT, 8))
    sc = lerp(1.15, 1.0, u) * (1 + 0.012 * math.sin((t - LOGO_AT) / 6))
    vfx.burst(d, t, LOGO_AT, W / 2, 940, seed=21, n=40, speed=760)
    for j, bt in enumerate(range(LOGO_AT + 30, N, 15)):
        if t >= bt:
            uu = expo_out(prog(t, bt, 8)); y = 1360 + j * 26
            d.rounded_rectangle((W / 2 - 150 * uu, y, W / 2 + 150 * uu, y + 8), radius=4, fill=LIME if j % 2 == 0 else (90, 90, 96))
    f = font(round(300 * sc), 'Black')
    d.text((W / 2, 980), 'Vern', font=f, fill=CREAM, anchor='ms')
    # (logo period removed per user request)
    if t >= LOGO_AT + 6:
        uu = expo_out(prog(t, LOGO_AT + 6, 8))
        d.text((W / 2, 1080 + lerp(30, 0, uu)), 'design studio', font=font(64, 'Medium'), fill=mix(BLACK, CREAM, uu), anchor='ms')
    if t >= LOGO_AT + 15:
        uu = expo_out(prog(t, LOGO_AT + 15, 8)); w2 = 300 * uu
        d.rounded_rectangle((W / 2 - w2, 1170, W / 2 + w2, 1290), radius=60, fill=LIME)
        if uu > .7: d.text((W / 2, 1252), 'DM for a quote', font=font(62, 'Bold'), fill=BLACK, anchor='ms')

# ---------------------------------------------------------------- v3: VFX hook and effects carousel
import vfx
FXSEQ = JOB / 'assets' / 'fxseq'
FXSEQ_IDS = ['c25', 'c16', 'c01', 'c17', 'c21', 'c28']

@lru_cache(None)
def fxseq(cid, k, w, h):
    im = Image.open(FXSEQ / cid / f'{k % 60:03d}.jpg').convert('RGB')
    im = ImageOps.autocontrast(im, cutoff=0.5)
    return im.resize((w, h), Image.LANCZOS)

def char_slam(img, d, t, start, y, s, size, fill, exit_at=None):
    """Per-character slam: each glyph drops from scale 1.9 with 1f stagger."""
    if t < start: return
    f = font(size, 'Black')
    total = d.textlength(s, font=f); x = W / 2 - total / 2
    oy_exit = 0
    if exit_at is not None and t >= exit_at:
        e = expo_in(prog(t, exit_at, 6)); oy_exit = -300 * e
        if e > 0.999: return
    for i, ch in enumerate(s):
        cw = d.textlength(ch, font=f)
        u = expo_out(prog(t, start + i, 6))
        if u <= 0: x += cw; continue
        sc = lerp(1.9, 1.0, u)
        fs = max(8, round(size * sc))
        col = mix(BLACK, fill, min(1, u * 1.6))
        d.text((x + cw / 2, y + oy_exit + lerp(-40, 0, u)), ch, font=font(fs, 'Black'), fill=col, anchor='ms')
        x += cw

def scene_hook(img, d, t):
    img.paste(vfx.glow_bg(t), (0, 0)); d = ImageDraw.Draw(img)
    grid_bg(d, t, col=(30, 30, 34))
    tb = build_time(t)
    # flat card content
    card = Image.new('RGB', (CW, CH), BLACK); cd = ImageDraw.Draw(card)
    box = (0, 0, CW - 1, CH - 1)
    if tb >= 60: build_card(card, cd, tb, box)
    else:
        cd.rounded_rectangle(box, radius=36, outline=CREAM, width=5)
        for (cx, cy) in ((0, 0), (CW - 1, 0), (0, CH - 1), (CW - 1, CH - 1)): cd.rectangle((cx - 9, cy - 9, cx + 9, cy + 9), fill=LIME)
    for gs, gsite in ((15, 'mindmarket'), (24, 'ever'), (33, 'neue-montreal'), (42, 'sui-nail-atelier')):
        if gs <= t < gs + 4:
            g = fit_cover(gsite, CW, CH); a_ = int(150 * (1 - (t - gs) / 4))
            card.paste(g, (0, 0), Image.new('L', (CW, CH), a_))
    if tb >= 135:  # real site wipes in
        u = expo_out(prog(tb, 135, 9)); shot = fit_cover('nagi-nail-tokyo', CW, CH)
        yl = round(lerp(CH, 0, u)); card.paste(shot.crop((0, yl, CW, CH)), (0, yl))
        if u < 1: cd.line((0, yl, CW, yl), fill=LIME, width=8)
        cd.rounded_rectangle(box, radius=36, outline=CREAM, width=4)
    # 3D motion: fly in from depth, swing, then push through the camera
    a = expo_out(prog(t, 3, 16))
    z = lerp(3200, 0, a) - 1400 * expo_in(prog(t, 82, 8))
    ry = lerp(1.15, 0.32, a) + lerp(0, -0.52, expo_out(prog(t, 45, 30)))
    rx = lerp(0.35, 0.08, a)
    bob = math.sin(t / 9) * 10
    if t >= 3:
        q = vfx.card_quad(CW, CH, 0, 120 + bob, z, ry, rx)
        vfx.paste_quad(img, card, q)
        xs = [p[0] for p in q]; ys = [p[1] for p in q]
        cbox = (min(xs), min(ys), max(xs), max(ys))
        for s in (45, 60, 75): vfx.sweep(img, t, s, cbox, dur=9)
        d = ImageDraw.Draw(img)
        bx, by = q[0][0] + (q[1][0] - q[0][0]) * 0.33, q[0][1] + (q[3][1] - q[0][1]) * 0.66
        vfx.burst(d, t, 3, W / 2, 1080, seed=7, n=34, speed=700)
        vfx.burst(d, t, 71, bx, by, seed=9, n=26, speed=420)
        if 52 <= t < 74: cursor(d, lerp(bx + 220, bx, expo_out(prog(t, 52, 8))), lerp(by + 260, by, expo_out(prog(t, 52, 8))), 1.3)
    vfx.streaks(d, t, 80, seed=3, n=60, dur=10)
    # type
    if t < 45:
        char_slam(img, d, t, 9, 400, 'NEED A', 150, CREAM, exit_at=40)
        char_slam(img, d, t, 20, 550, 'WEBSITE?', 150, LIME, exit_at=40)
    else:
        cur = [w for (f, w) in STEP_WORDS if tb >= f][-1]
        start = build_time_inv([f for (f, w) in STEP_WORDS if tb >= f][-1])
        char_slam(img, d, t, start, 480, cur, 170, LIME if cur == 'LIVE' else CREAM)
        d.text((90, 310), f'{STEP_WORDS.index([x for x in STEP_WORDS if x[1] == cur][0]) + 1:02d}/06', font=font(40, 'Medium'), fill=GRAY, anchor='ls')

def build_time_inv(tb):
    return tb * 45 / 60 if tb < 60 else 45 + (tb - 60) / 2

def scene_fx(img, d, t):
    img.paste(vfx.glow_bg(t, c1=(150, 80, 255), c2=(198, 255, 61), k1=0.35, k2=0.18), (0, 0)); d = ImageDraw.Draw(img)
    lt = t - S3_END
    # outer ring: 30 small effect tiles drifting behind (shows quantity)
    spin = lt * 0.012
    fly = expo_in(prog(t, 332, 26))
    cam = -2600 * fly
    items = []
    for n, cid in enumerate(FX_IDS):
        th = spin + n * 2 * math.pi / 30
        x, z = math.sin(th) * 1100, math.cos(th) * 600 + 1700
        y = -330 + ((n * 7) % 5 - 2) * 120
        items.append((z, 'small', n, cid, x, y, th))
    # inner carousel: 6 big live effect cards, steps 60deg on each beat with expo ease
    steps = sum(expo_out(prog(t, S3_END + 4 + 15 * b, 9)) for b in range(5))
    base = steps * (2 * math.pi / 6) + lt * 0.01
    for j, cid in enumerate(FXSEQ_IDS):
        th = base + j * 2 * math.pi / 6
        x, z = math.sin(th) * 560, -math.cos(th) * 560 + 520
        items.append((z, 'big', j, cid, x, 0, th))
    appear = expo_out(prog(t, S3_END, 10))
    for z, kind, n, cid, x, y, th in sorted(items, key=lambda it: -it[0]):
        zc = z + cam + lerp(2000, 0, appear)
        if zc < -1250: continue
        if kind == 'small':
            w, h = 200, 166
            im = fx(cid, int((t // 2 + n) % 10), w, h)
            q = vfx.card_quad(w, h, x, y, zc, th, 0.0, cy=1100)
            vfx.paste_quad(img, im, q, shade=0.55)
        else:
            w, h = 520, 503
            im = fxseq(cid, int(lt * 1.5 + n * 7), w, h)
            q = vfx.card_quad(w, h, x, 60, zc, th * 0.85, 0.05, cy=1100)
            depth = (z - (-40)) / 1120
            vfx.paste_quad(img, im, q, shade=lerp(1.15, 0.45, clamp(depth)))
            d = ImageDraw.Draw(img)
            d.line(q + [q[0]], fill=LIME if depth < 0.2 else (60, 60, 70), width=3)
    d = ImageDraw.Draw(img)
    vfx.streaks(d, t, 340, seed=11, n=70, dur=18)
    band = Image.new('L', (W, H), 0); ImageDraw.Draw(band).rectangle((0, 230, W, 600), fill=170)
    img.paste(BLACK, (0, 0, W, H), band.filter(ImageFilter.GaussianBlur(40))); d = ImageDraw.Draw(img)
    char_slam(img, d, t, S3_END, 420, '+30', 220, LIME)
    char_slam(img, d, t, S3_END + 8, 545, 'EFFECTS', 120, CREAM)

import fxlib
FX_SITES = ['mindmarket', 'ever', 'nagi-nail-tokyo', 'telescope', 'aoi-beauty-atelier', 'carter-ogunsola', 'sui-nail-atelier',
            'ironside-computers', 'utsuroi-nail-spa', 'neue-montreal', 'chillhouse-soho', 'paint-box', 'slate-teams']

@lru_cache(None)
def full_clip(site, k):
    return np.asarray(clip(site, k, W, round(PH * W / PW))[:H] if False else clip(site, k).resize((W, H), Image.LANCZOS))

def scene_fx2(img, d, t):
    lt = t - S3_END
    idx = min(len(fxlib.EFFECTS) - 1, int(lt // FX_LEN)); u = (lt - idx * FX_LEN) / FX_LEN
    name, fn = fxlib.EFFECTS[idx]
    site = FX_SITES[idx % len(FX_SITES)]
    base = full_clip(site, min(14, int((lt - idx * FX_LEN) * 0.75)))
    img.paste(Image.fromarray(fn(base, u, t)), (0, 0)); d = ImageDraw.Draw(img)
    band = Image.new('L', (W, H), 0); bd = ImageDraw.Draw(band)
    bd.rectangle((0, 180, W, 760), fill=255)
    img.paste(BLACK, (0, 0, W, H), band.filter(ImageFilter.GaussianBlur(24))); d = ImageDraw.Draw(img)
    char_slam(img, d, t, S3_END, 450, 'ANY', 150, CREAM)
    hit_u = expo_out(prog(t, S3_END + idx * FX_LEN, 5))
    char_slam(img, d, t, S3_END + 6, 600, 'EFFECT', 150, LIME) if idx == 0 else d.text((W / 2, 600), 'EFFECT', font=font(round(150 * lerp(1.18, 1.0, hit_u)), 'Black'), fill=LIME, anchor='ms')
    st = S3_END + idx * FX_LEN
    uu = expo_out(prog(t, st, 6))
    d.text((90, 700), f'{idx + 1:02d}', font=font(48, 'Bold'), fill=LIME, anchor='ls')
    d.text((170 + lerp(40, 0, uu), 700), name, font=font(48, 'Bold'), fill=mix(BLACK, CREAM, uu), anchor='ls')

def frame(t):
    img = Image.new('RGB', (W, H), BLACK); d = ImageDraw.Draw(img)
    if t < S2_END: scene_hook(img, d, t)
    elif t < S3_END: scene_montage(img, d, t)
    elif t < S4_END: scene_fx2(img, d, t)
    else: scene_finale(img, d, t)
    return post(img, t)

HITS = (0, S2_END, S4_END, LOGO_AT) + tuple(range(S3_END, S4_END, FX_LEN))
def post(img, t):
    if t < S2_END:
        img = vfx.bloom(img, 0.5, threshold=205)
    hit = max((1 - (t - h) / 5) for h in HITS if 0 <= t - h < 5) if any(0 <= t - h < 5 for h in HITS) else 0
    if hit > 0: img = vfx.rgb_split(img, 14 * hit)
    # white/lime flash on section hits
    for h, col in ((0, LIME), (S3_END, (255, 255, 255))) + tuple((x, LIME) for x in range(S3_END + FX_LEN, S4_END, FX_LEN * 2)):
        if 0 <= t - h < 3:
            a = int((200 if h in (0, S3_END) else 110) * (1 - (t - h) / 3))
            img.paste(col, (0, 0, W, H), Image.new('L', (W, H), a))
    return vfx.grain(img, t, 6)

def frame_blur(f, sub=3):
    """Average sub-frame samples within the frame interval (shutter 0.5) for motion blur."""
    acc = np.zeros((H, W, 3), np.float32)
    for i in range(sub):
        acc += np.asarray(frame(f + 0.5 * i / sub), np.float32)
    return (acc / sub).astype(np.uint8)

# ---------------------------------------------------------------- audio (generated, seed fixed)
SR = 48000
def audio():
    rng = np.random.default_rng(1126)
    n = int(SR * N / FPS); out = np.zeros(n, np.float32)
    def at(fr): return int(fr / FPS * SR)
    def add(sig, fr, gain):
        i = at(fr); j = min(n, i + len(sig)); out[i:j] += gain * sig[: j - i]
    tt = np.arange(int(SR * .45)) / SR
    kick = np.sin(2 * np.pi * (45 + 110 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 9)
    ht = np.arange(int(SR * .06)) / SR
    hat = np.diff(rng.standard_normal(len(ht)) * np.exp(-ht * 70), prepend=0)
    ct = np.arange(int(SR * .03)) / SR
    click = np.sin(2 * np.pi * 2400 * ct) * np.exp(-ct * 220)
    wt = np.arange(int(SR * .35)) / SR
    whoosh = np.convolve(rng.standard_normal(len(wt)), np.ones(12) / 12, 'same') * np.sin(np.pi * wt / wt[-1]) ** 2
    it = np.arange(int(SR * 1.2)) / SR
    impact = np.sin(2 * np.pi * (38 + 90 * np.exp(-it * 12)) * it) * np.exp(-it * 3.2) + 0.25 * rng.standard_normal(len(it)) * np.exp(-it * 18)
    bt = np.arange(int(SR * .5)) / SR
    def bass(hz): return np.sin(2 * np.pi * hz * bt) * np.minimum(1, bt * 200) * np.exp(-bt * 4)
    roots = [55.0, 55.0, 65.41, 49.0]
    for b in range(BLACK_AT // BEAT):   # every beat until the silent beat
        fr = b * BEAT
        add(kick, fr, .9)
        if b >= 3: add(bass(roots[(b // 2) % 4]), fr + 7.5, .35)
        if b < 6 or b >= S3_END // BEAT: add(hat, fr + 7.5, .25)
    for c in CUTS[:-1]: add(hat, c, .35); add(click, c, .25)               # every site cut
    for fr in (6, 52, 59, 67, 74, 79): add(click, fr, .5)                   # build clicks
    for k in range(S3_END, S4_END - 10, FX_LEN): add(click, k, .45); add(whoosh, k - 4, .35)   # each effect
    for fr in (S2_END, S3_END, S4_END): add(whoosh, fr - 4, .6)
    rt = np.arange(at(BLACK_AT) - at(BLACK_AT - 45)) / SR
    fhz = 200 + 1800 * (rt / rt[-1]) ** 2
    riser = (np.sin(2 * np.pi * np.cumsum(fhz) / SR) * 0.4 + 0.3 * rng.standard_normal(len(rt))) * (rt / rt[-1]) ** 2
    add(riser, BLACK_AT - 45, .5)
    add(impact, LOGO_AT, 1.0); add(click, LOGO_AT + 15, .5)
    for fr in range(LOGO_AT + 15, N, 15):
        add(kick, fr, .55); add(hat, fr + 7.5, .2)
        add(bass(55.0), fr + 7.5, .25)
    out[at(BLACK_AT):at(LOGO_AT)] = 0.0          # true silent beat
    out /= max(1e-6, np.abs(out).max())
    out = np.tanh(out * 3.0) / np.tanh(3.0)   # gentle saturation to tame peaks
    return out * 0.8

def write_wav(path, sig):
    pcm = (np.clip(sig, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

def proof(frames=(15, 60, 86, 150, 300, 420, 470, 530, 590, 650, 760, 850)):
    out = JOB / 'proof'; out.mkdir(exist_ok=True)
    thumbs = []
    for f in frames:
        im = frame(f); im.save(out / f'f{f:03d}.png')
        th = im.resize((270, 480)); thumbs.append((f, th))
    sheet = Image.new('RGB', (6 * 280 + 10, 2 * 520 + 10), (30, 30, 32)); d = ImageDraw.Draw(sheet)
    for i, (f, th) in enumerate(thumbs):
        x, y = 10 + (i % 6) * 280, 10 + (i // 6) * 520
        sheet.paste(th, (x, y)); d.text((x, y + 485), f'{f}f  {f / FPS:.2f}s', font=font(24, 'Medium'), fill=CREAM)
    sheet.save(out / 'contact.png')

def video(name='final.mp4'):
    out = JOB / 'output'; out.mkdir(exist_ok=True)
    raw = out / 'audio_raw.wav'; write_wav(raw, audio())
    wav = out / 'audio.wav'
    # loudness: measure, apply static gain to -14 LUFS, then limit peaks (true peak target <= -1.5 dBTP)
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(raw), '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True, check=True)
    import re as _re
    lufs = float(_re.findall(r'I:\s*([-\d.]+) LUFS', r.stderr)[-1])
    gain = -14.0 - lufs + 2.2   # limiter removes ~2 dB; pre-compensate
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(raw), '-af',
                    f'lowpass=f=15000,volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.68:attack=1:release=40:level=false,aresample=48000', '-ar', '48000', str(wav)], check=True)
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0',
           '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', str(N / FPS), '-movflags', '+faststart', str(out / name)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for f in range(N):
            p.stdin.write(frame_blur(f).tobytes())
        p.stdin.close()
        if p.wait(): raise RuntimeError('ffmpeg failed')

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'proof'
    if cmd == 'preview': video('preview.mp4')
    else: {'proof': proof, 'video': video}[cmd]()
