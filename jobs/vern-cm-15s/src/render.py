"""Vern design studio CM — 1080x1920, 30fps, 450 frames. Deterministic: image depends only on frame time.

python src/render.py proof        -> proof/ stills + contact sheet
python src/render.py video        -> output/final.mp4 (with generated audio)
"""
import math, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

JOB = Path(__file__).resolve().parent.parent
W, H, FPS, N = 1080, 1920, 30, 450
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
        cursor(d, lerp(1150, 700, u), lerp(1750, 1060, u))
    elif t < 60:
        cursor(d, 700, 1060)
    elif 96 <= t < 125:
        u = expo_out(prog(t, 96, 10))
        tx, ty = x0 + 250 * s, y0 + 580 * s
        cursor(d, lerp(900, tx, u), lerp(1500, ty, u))
    ripple(d, 700, 1060, t, 12)
    ripple(d, x0 + 250 * s, y0 + 580 * s, t, 112)

STEP_WORDS = [(60, 'WIRE'), (75, 'LAYOUT'), (90, 'IMAGE'), (105, 'CLICK'), (120, 'COLOR'), (135, 'LIVE.')]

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
        slam_word(d, t, 15, 330, 'NEED A', 150, CREAM, exit_at=53)
        slam_word(d, t, 30, 480, 'WEBSITE?', 150, LIME, exit_at=53)
    else:
        cur = [w for (f, w) in STEP_WORDS if t >= f][-1]
        start = [f for (f, w) in STEP_WORDS if t >= f][-1]
        dx = -1300 * whip
        u = expo_out(prog(t, start, 7))
        col = LIME if cur == 'LIVE.' else CREAM
        d.text((W / 2 + dx, 440 + lerp(50, 0, u)), cur, font=font(170, 'Black'), fill=col, anchor='ms')
        d.text((90 + dx, 250), f'{STEP_WORDS.index((start, cur)) + 1:02d}/06', font=font(40, 'Medium'), fill=GRAY, anchor='ls')


# ---------------------------------------------------------------- captured sites (codex-site-1126, fictional salon concepts)
CAP = JOB / 'assets' / 'captures'
SITE_META = [('nagi-nail-tokyo', 'nagi nail studio'), ('sui-nail-atelier', 'sui nail atelier'),
             ('aoi-beauty-atelier', 'aoi beauty atelier'), ('utsuroi-nail-spa', 'utsuroi nail & spa')]
PW, PH = 600, 1066   # phone screen (390x693 viewport ratio)

class _Sites(list):
    def __getitem__(self, i):
        if not len(self): self._load()
        return list.__getitem__(self, i)
    def __iter__(self):
        if not len(self): self._load()
        return list.__iter__(self)
    def _load(self):
        for key, label in SITE_META:
            hero = Image.open(CAP / f'{key}-m-hero.png').convert('RGB')
            full = Image.open(CAP / f'{key}-m-full.png').convert('RGB')
            full = full.resize((PW, round(full.height * PW / full.width)), Image.LANCZOS)
            desk = Image.open(CAP / f'{key}-d-hero.png').convert('RGB')
            self.append({'key': key, 'label': label, 'hero': hero, 'full': full, 'desk': desk})
Image.MAX_IMAGE_PIXELS = None
SITES = _Sites()

@lru_cache(None)
def _fit(key, kind, w, h):
    src = next(s for s in SITES if s['key'] == key)[kind]
    sc = max(w / src.width, h / src.height)
    im = src.resize((max(w, round(src.width * sc)), max(h, round(src.height * sc))), Image.LANCZOS)
    return im.crop((0, 0, w, h))
def fit_cover(site, w, h, kind='hero'): return _fit(site['key'], kind, max(1, w), max(1, h))

def rounded_mask(w, h, r):
    m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255); return m

def phone(img, d, site, cx, cy, scroll, scale=1.0):
    w, h = round(PW * scale), round(PH * scale)
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    full = site['full']
    top = round(clamp(scroll) * max(0, full.height - PH))
    view = full.crop((0, top, PW, top + PH))
    if scroll <= 0: view = fit_cover(site, PW, PH)
    if scale != 1.0: view = view.resize((w, h), Image.BILINEAR)
    d.rounded_rectangle((x0 - 14, y0 - 14, x0 + w + 14, y0 + h + 14), radius=round(62 * scale), fill=(28, 28, 30))
    img.paste(view, (x0, y0), rounded_mask(w, h, round(48 * scale)))
    return (x0, y0, x0 + w, y0 + h)

# ---------------------------------------------------------------- S3 : industries
INDUSTRIES = [
    ('CAFE', (59, 42, 32), (242, 230, 216), (217, 142, 74), 'circle'),
    ('SALON', (244, 217, 208), (42, 27, 27), (180, 101, 111), 'arch'),
    ('GYM', (17, 17, 17), (242, 240, 235), (255, 77, 46), 'bars'),
    ('HOTEL', (28, 43, 58), (233, 226, 208), (201, 169, 110), 'window'),
    ('STUDIO', (242, 240, 235), (11, 11, 12), (198, 255, 61), 'blob'),
]

def site(img, d, t_local, box, ind, stagger=True):
    name, bg, fg, ac, motif = ind
    x0, y0, x1, y1 = box; s = (x1 - x0) / CW
    def R(a, b, c, e): return (x0 + a * s, y0 + b * s, x0 + c * s, y0 + e * s)
    d.rounded_rectangle(box, radius=round(36 * s), fill=bg)
    def k(i): return expo_out((t_local - 2 * i) / 8) if stagger else 1.0
    # nav
    u = k(0)
    d.text((x0 + 40 * s, y0 + 72 * s), name.title() + ' & Co.', font=font(max(8, round(30 * s)), 'Bold'), fill=fg, anchor='ls')
    for i in range(3):
        d.rounded_rectangle(R(500 + i * 75, 55, 500 + i * 75 + 50 * u, 66), radius=round(5 * s), fill=fg)
    # headline
    u = k(1)
    d.text((x0 + 40 * s, y0 + (250 + 40 * (1 - u)) * s), name, font=font(max(8, round(170 * s)), 'Black'), fill=fg, anchor='ls')
    # motif image
    u = k(2)
    top = 300
    d.rounded_rectangle(R(40, top, 720, top + 330 * u), radius=round(24 * s), fill=ac)
    if u > .5:
        if motif == 'circle': d.ellipse(R(250, top + 50, 510, top + 310), fill=bg)
        elif motif == 'arch': d.rounded_rectangle(R(270, top + 40, 490, top + 330), radius=round(110 * s), fill=bg)
        elif motif == 'bars':
            for i in range(5): d.rectangle(R(110 + i * 110, top + 260 - i * 45, 170 + i * 110, top + 300), fill=bg)
        elif motif == 'window':
            for i in range(3):
                for j in range(2): d.rectangle(R(150 + i * 160, top + 50 + j * 130, 250 + i * 160, top + 150 + j * 130), fill=bg)
        else: d.ellipse(R(180, top + 40, 560, top + 290), fill=BLACK)
    # text lines + button
    u = k(3)
    for i, wd in enumerate((600, 520, 380)):
        d.rounded_rectangle(R(40, 670 + i * 34, 40 + wd * u, 688 + i * 34), radius=round(6 * s), fill=mix(bg, fg, .55))
    u = k(4)
    d.rounded_rectangle(R(40, 790 - 0, 40 + 260 * u, 840), radius=round(25 * s), fill=ac)

def scene_industries(img, d, t):
    grid_bg(d, t)
    lt = t - 180
    if t < 300:
        idx = int(lt // 30); tl = lt - idx * 30
        enter = expo_out(prog(t, 180, 9)); dx = lerp(1300, 0, enter)
        # fast scroll through the real page: hold 4f, expo in-out to ~60% of page
        sc = 0 if tl < 4 else 0.6 * (expo_in(prog(tl, 4, 10)) * 0.5 + expo_out(prog(tl, 9, 16)) * 0.5)
        if idx > 0 and tl < 8:
            phone(img, d, SITES[idx - 1], CX + dx, 1000, 0.6, 0.9)
            layer = img.copy(); ld = ImageDraw.Draw(layer)
            box = phone(layer, ld, SITES[idx], CX + dx, 1000, 0, 0.9)
            u = expo_out(tl / 7); yl = lerp(box[3] + 14, box[1] - 14, u)
            m = Image.new('L', img.size, 0); ImageDraw.Draw(m).rectangle((0, yl, W, H), fill=255)
            img.paste(layer, (0, 0), m)
            d.line((box[0] - 40, yl, box[2] + 40, yl), fill=LIME, width=6)
        else:
            phone(img, d, SITES[idx], CX + dx, 1000, sc, 0.9)
        lab = SITES[idx]['label']
        d.text((90, 250), f'{idx + 1:02d}', font=font(40, 'Medium'), fill=LIME, anchor='ls')
        d.text((150, 250), lab, font=font(40, 'Medium'), fill=CREAM, anchor='ls')
    else:
        # 300-329: desktop versions slam in a 2x2 grid
        for i, site in enumerate(SITES):
            u = expo_out(prog(t, 300 + 2 * i, 8))
            if u <= 0: continue
            w, h = 440, 275
            x = 90 + (i % 2) * 460 + w / 2; y = 760 + (i // 2) * 300 + h / 2
            sc = lerp(1.25, 1.0, u)
            ww, hh = round(w * sc), round(h * sc)
            shot = fit_cover(site, ww, hh, 'desk')
            img.paste(shot, (round(x - ww / 2), round(y - hh / 2)), rounded_mask(ww, hh, 16))
        d.text((90, 1440), 'MOBILE + DESKTOP', font=font(40, 'Medium'), fill=CREAM, anchor='ls')
    slam_word(d, t, 180, 330, 'ANY', 150, CREAM)
    slam_word(d, t, 195, 480, 'BRAND.', 150, LIME)

# ---------------------------------------------------------------- S4 : payoff
def scene_payoff(img, d, t):
    if 390 <= t < 405: return  # one beat of pure black
    if t < 390:
        grid_bg(d, t)
        for i, site in enumerate(SITES):
            u = expo_out(prog(t, 330 + 2 * i, 10))
            ang = (i - 1.5) * 10
            tx, ty = 540 + (i - 1.5) * 190, 1230 + abs(i - 1.5) * 40
            sx, sy = lerp(540, tx, u), lerp(1040, ty, u)
            sc = lerp(1.0, 0.42, u)
            w, h = round(PW * sc), round(PH * sc)
            tile = Image.new('RGBA', (w + 20, h + 20), (0, 0, 0, 0)); td = ImageDraw.Draw(tile)
            td.rounded_rectangle((0, 0, w + 19, h + 19), radius=round(60 * sc), fill=(28, 28, 30, 255))
            tile.paste(fit_cover(site, w, h), (10, 10), rounded_mask(w, h, round(46 * sc)))
            tile = tile.rotate(-ang * u, expand=True, resample=Image.BICUBIC)
            img.paste(tile, (round(sx - tile.width / 2), round(sy - tile.height / 2)), tile)
        slam_word(d, t, 345, 560, 'DESIGN THAT', 120, CREAM)
        slam_word(d, t, 360, 720, 'MOVES.', 190, LIME)
        return
    # logo
    u = expo_out(prog(t, 405, 8))
    sc = lerp(1.15, 1.0, u)
    f = font(round(300 * sc), 'Black')
    d.text((W / 2 - 20, 980), 'Vern', font=f, fill=CREAM, anchor='ms')
    bb = d.textbbox((W / 2 - 20, 980), 'Vern', font=f, anchor='ms')
    r = 26 * sc
    d.ellipse((bb[2] + 14, 980 - 2 * r, bb[2] + 14 + 2 * r, 980), fill=LIME)
    if t >= 411:
        uu = expo_out(prog(t, 411, 8))
        d.text((W / 2, 1080 + lerp(30, 0, uu)), 'design studio', font=font(64, 'Medium'), fill=mix(BLACK, CREAM, uu), anchor='ms')
    if t >= 420:
        uu = expo_out(prog(t, 420, 8))
        w2 = 220 * uu
        d.rounded_rectangle((W / 2 - w2, 1180, W / 2 + w2, 1270), radius=45, fill=LIME)
        if uu > .7: d.text((W / 2, 1240), 'DM for a quote', font=font(44, 'Bold'), fill=BLACK, anchor='ms')

def frame(t):
    img = Image.new('RGB', (W, H), BLACK); d = ImageDraw.Draw(img)
    if t < 180: scene_build(img, d, t)
    elif t < 330: scene_industries(img, d, t)
    else: scene_payoff(img, d, t)
    return img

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
    hat_t = np.arange(int(SR * .06)) / SR
    hat = rng.standard_normal(len(hat_t)) * np.exp(-hat_t * 70); hat = np.diff(hat, prepend=0)
    ct = np.arange(int(SR * .03)) / SR
    click = np.sin(2 * np.pi * 2400 * ct) * np.exp(-ct * 220)
    wt = np.arange(int(SR * .35)) / SR
    noise = rng.standard_normal(len(wt))
    sweep = np.convolve(noise, np.ones(12) / 12, 'same') * np.sin(np.pi * wt / wt[-1]) ** 2
    whoosh = sweep * 0.9
    it = np.arange(int(SR * 1.2)) / SR
    impact = (np.sin(2 * np.pi * (38 + 90 * np.exp(-it * 12)) * it) * np.exp(-it * 3.2)
              + 0.25 * rng.standard_normal(len(it)) * np.exp(-it * 18))
    bt = np.arange(int(SR * .5)) / SR
    bass_note = lambda hz: np.sin(2 * np.pi * hz * bt) * np.minimum(1, bt * 200) * np.exp(-bt * 4)
    roots = [55.0, 55.0, 65.41, 49.0]
    for b in range(30):
        fr = b * BEAT
        if 26 <= b <= 26 or b in (27,): pass
        if b == 26: continue  # 390f silent beat
        if b >= 27: break
        add(kick, fr, .9)
        add(hat, fr + 7.5, .25)
        if b >= 4: add(bass_note(roots[(b // 2) % 4]), fr + 7.5, .35)
    for fr in (12, 60, 75, 90, 105, 112, 302, 304, 306, 308): add(click, fr, .5)
    add(impact * .5, 120, .6)
    for fr in (135, 165, 210, 240, 270, 300, 330): add(whoosh, fr - 4, .55)
    # riser 330 -> 390
    rt = np.arange(at(390) - at(330)) / SR
    fr_hz = 200 + 1800 * (rt / rt[-1]) ** 2
    riser = (np.sin(2 * np.pi * np.cumsum(fr_hz) / SR) * 0.4 + 0.3 * rng.standard_normal(len(rt))) * (rt / rt[-1]) ** 2
    add(riser, 330, .5)
    add(impact, 405, 1.0)
    add(click, 420, .5)
    out /= max(1e-6, np.abs(out).max()) / 0.8
    return out

def write_wav(path, sig):
    pcm = (np.clip(sig, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

def proof(frames=(20, 45, 100, 128, 145, 195, 252, 318, 370, 430)):
    out = JOB / 'proof'; out.mkdir(exist_ok=True)
    thumbs = []
    for f in frames:
        im = frame(f); im.save(out / f'f{f:03d}.png')
        th = im.resize((270, 480)); thumbs.append((f, th))
    sheet = Image.new('RGB', (5 * 280 + 10, 2 * 520 + 10), (30, 30, 32)); d = ImageDraw.Draw(sheet)
    for i, (f, th) in enumerate(thumbs):
        x, y = 10 + (i % 5) * 280, 10 + (i // 5) * 520
        sheet.paste(th, (x, y)); d.text((x, y + 485), f'{f}f  {f / FPS:.2f}s', font=font(24, 'Medium'), fill=CREAM)
    sheet.save(out / 'contact.png')

def video():
    out = JOB / 'output'; out.mkdir(exist_ok=True)
    wav = out / 'audio.wav'; write_wav(wav, audio())
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0',
           '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p',
           '-af', 'loudnorm=I=-14:TP=-1.5:LRA=7', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', str(N / FPS), '-movflags', '+faststart', str(out / 'final.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for f in range(N):
            p.stdin.write(frame_blur(f).tobytes())
        p.stdin.close()
        if p.wait(): raise RuntimeError('ffmpeg failed')

if __name__ == '__main__':
    {'proof': proof, 'video': video}[sys.argv[1] if len(sys.argv) > 1 else 'proof']()
