"""Vern design studio CM — 1080x1920, 30fps, 450 frames. Deterministic: image depends only on frame time.

python src/render.py proof        -> proof/ stills + contact sheet
python src/render.py video        -> output/final.mp4 (with generated audio)
"""
import math, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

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
        cursor(d, lerp(960, 700, u), lerp(1500, 1060, u))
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
        slam_word(d, t, 15, 380, 'NEED A', 150, CREAM, exit_at=53)
        slam_word(d, t, 30, 530, 'WEBSITE?', 150, LIME, exit_at=53)
    else:
        cur = [w for (f, w) in STEP_WORDS if t >= f][-1]
        start = [f for (f, w) in STEP_WORDS if t >= f][-1]
        dx = -1300 * whip
        u = expo_out(prog(t, start, 7))
        col = LIME if cur == 'LIVE.' else CREAM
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
S2_END, S3_END, S4_END, BLACK_AT, LOGO_AT = 90, 278, 360, 390, 405
CUTS = [S2_END + round(i * 7.5) for i in range(NS + 1)]   # 25 cuts on half-beats

def build_time(t):
    """Compress the original 0-150f build into 0-90f: hook x1.33, build x2."""
    return t * 60 / 45 if t < 45 else 60 + (t - 45) * 2

def scene_build2(img, d, t):
    scene_build(img, d, build_time(t))

def scene_montage(img, d, t):
    grid_bg(d, t)
    i = max(k for k in range(NS) if CUTS[k] <= t)
    lt = t - CUTS[i]
    k = min(7, int(lt))
    style = i % 4
    cx, cy, sc = CX, 1140, 0.8
    if style == 1:   # whip in from right
        cx += 700 * (1 - expo_out(lt / 4))
    elif style == 2: # punch zoom
        sc *= lerp(1.12, 1.0, expo_out(lt / 5))
    elif style == 3: # whip in from left
        cx -= 700 * (1 - expo_out(lt / 4))
    if style in (1, 3) and lt < 4 and i > 0:  # previous clip leaves the other way
        px = CX - (700 if style == 1 else -700) * expo_in(lt / 4)
        phone_frame(img, d, clip(ORDER[i - 1], 7), px, cy, 0.8)
    box = phone_frame(img, d, clip(ORDER[i], k), cx, cy, sc)
    if style == 0 and lt < 3:  # lime scan line on hard cut
        yl = lerp(box[3], box[1], lt / 3); d.line((box[0] - 30, yl, box[2] + 30, yl), fill=LIME, width=6)
    # header
    d.text((90, 310), f'{i + 1:02d}', font=font(44, 'Bold'), fill=LIME, anchor='ls')
    d.text((150, 310), f'/ {NS}', font=font(44, 'Medium'), fill=GRAY, anchor='ls')
    if t < 180:
        slam_word(d, t, 90, 450, 'ANY', 140, CREAM)
        slam_word(d, t, 98, 580, 'STYLE.', 140, LIME)
    else:
        slam_word(d, t, 180, 450, 'ANY', 140, CREAM)
        slam_word(d, t, 188, 580, 'MOOD.', 140, LIME)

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
    slam_word(d, t, S3_END + 15, 500, 'EFFECTS.', 120, CREAM)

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
        slam_word(d, t, S4_END + 8, 1080, 'MOVES.', 190, LIME)
        return
    u = expo_out(prog(t, LOGO_AT, 8))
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
        uu = expo_out(prog(t, 420, 8)); w2 = 300 * uu
        d.rounded_rectangle((W / 2 - w2, 1170, W / 2 + w2, 1290), radius=60, fill=LIME)
        if uu > .7: d.text((W / 2, 1252), 'DM for a quote', font=font(62, 'Bold'), fill=BLACK, anchor='ms')

def frame(t):
    img = Image.new('RGB', (W, H), BLACK); d = ImageDraw.Draw(img)
    if t < S2_END: scene_build2(img, d, t)
    elif t < S3_END: scene_montage(img, d, t)
    elif t < S4_END: scene_effects(img, d, t)
    else: scene_finale(img, d, t)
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
    for b in range(26):            # beats 0-25; beat 26 (390f) silent; logo at 405
        fr = b * BEAT
        add(kick, fr, .9)
        if b >= 3: add(bass(roots[(b // 2) % 4]), fr + 7.5, .35)
        if b < 6 or b >= 19: add(hat, fr + 7.5, .25)
    for c in CUTS[:-1]: add(hat, c, .35); add(click, c, .25)               # every site cut
    for fr in (6, 52, 59, 67, 74, 79): add(click, fr, .5)                   # build clicks
    for k in range(0, 30, 3): add(click, S3_END + k, .3)                   # effect tiles
    for fr in (S2_END, S3_END, S4_END): add(whoosh, fr - 4, .6)
    rt = np.arange(at(BLACK_AT) - at(345)) / SR
    fhz = 200 + 1800 * (rt / rt[-1]) ** 2
    riser = (np.sin(2 * np.pi * np.cumsum(fhz) / SR) * 0.4 + 0.3 * rng.standard_normal(len(rt))) * (rt / rt[-1]) ** 2
    add(riser, 345, .5)
    add(impact, LOGO_AT, 1.0); add(click, 420, .5)
    out[at(BLACK_AT):at(LOGO_AT)] = 0.0          # true silent beat
    out /= max(1e-6, np.abs(out).max())
    out = np.tanh(out * 3.0) / np.tanh(3.0)   # gentle saturation to tame peaks
    return out * 0.8

def write_wav(path, sig):
    pcm = (np.clip(sig, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

def proof(frames=(15, 40, 70, 86, 120, 200, 250, 300, 340, 375, 420)):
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

def video():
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
           '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', str(N / FPS), '-movflags', '+faststart', str(out / 'final.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for f in range(N):
            p.stdin.write(frame_blur(f).tobytes())
        p.stdin.close()
        if p.wait(): raise RuntimeError('ffmpeg failed')

if __name__ == '__main__':
    {'proof': proof, 'video': video}[sys.argv[1] if len(sys.argv) > 1 else 'proof']()
