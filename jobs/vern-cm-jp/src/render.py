"""Vern design studio CM, Japanese / shop-owner version. 1080x1920, 30fps, 900 frames.
Deterministic: every frame depends only on its time; audio uses a fixed seed.

python src/render.py proof   -> proof/ stills + contact sheet
python src/render.py video   -> output/final.mp4 (with generated audio)
"""
import json, math, re, subprocess, sys, wave
from functools import lru_cache
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import vfx

JOB = Path(__file__).resolve().parent.parent
W, H, FPS, N = 1080, 1920, 30, 900
BEAT = 15
BLACK, CREAM, LIME = (11, 11, 12), (242, 240, 235), (198, 255, 61)
INTER = Path('/usr/share/fonts/opentype/inter')
JP = '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'   # Noto Sans CJK JP Bold (index 0)
JP_REG = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'

# ---------------------------------------------------------------- timeline (frames)
S1, S2, S3, S4, S5 = 0, 90, 180, 600, 750
LOGO_AT = 97
HEROES = [  # site, label, first capture shot, start frame
    ('nagi-nail-tokyo', 'ネイルサロン', 10, 180),
    ('aoi-beauty-atelier', 'まつげ・美容サロン', 85, 320),
    ('utsuroi-nail-spa', 'ネイル＆スパ', 20, 460),
]
HERO_LEN = 140
TAP_AT = 540
WIDE = ['sui-nail-atelier', 'utsuroi-nail-spa', 'nagi-nail-tokyo', 'aoi-beauty-atelier']   # own demo sites only
WIDE_CUT = 22.5
WALL_AT = 690
DM_TAP = 810
ALL25 = ['nagi-nail-tokyo', 'mindmarket', 'carter-ogunsola', 'ever', 'neue-montreal', 'ironside-computers', 'sui-nail-atelier',
         'telescope', 'chillhouse-soho', 'christen-dijoux', 'paint-box', 'aoi-beauty-atelier', 'bratiiev', 'slate-teams',
         'townhouse', 'maxima-therapy', 'emcell', 'utsuroi-nail-spa', 'tenoverten', 'eliza-doltu', 'arkskinclinic',
         'longleage', 'nail-cotty', 'herzel-zahnarzt', 'rive-field-studies']

# ---------------------------------------------------------------- helpers
@lru_cache(None)
def inter(size, weight='Bold'):
    name = {'Bold': 'InterDisplay-Bold.otf', 'Black': 'InterDisplay-Black.otf', 'Medium': 'Inter-Medium.otf'}[weight]
    return ImageFont.truetype(str(INTER / name), size)

@lru_cache(None)
def jfont(size, bold=True): return ImageFont.truetype(JP if bold else JP_REG, size, index=0)

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def expo_out(u):
    u = clamp(u); return 1.0 if u >= 1 else 1 - 2 ** (-10 * u)
def expo_in(u):
    u = clamp(u); return 0.0 if u <= 0 else 2 ** (10 * (u - 1))
def prog(t, start, dur): return clamp((t - start) / dur)
def lerp(a, b, u): return a + (b - a) * u

def jtext(img, t, start, y, parts, size, exit_at=None, x=W / 2, bold=True, rise=8):
    """One line of Japanese text rising out of a mask (expo-out). parts = [(text, color), ...]."""
    if t < start: return
    u = expo_out(prog(t, start, rise))
    oy = lerp(size * 1.1, 0, u)
    if exit_at is not None and t >= exit_at:
        e = expo_in(prog(t, exit_at, 6))
        if e >= 0.999: return
        oy -= size * 1.2 * e
    f = jfont(size, bold); sw = round(size * 0.022) if bold else 0
    widths = [f.getlength(s) + 2 * sw for s, _ in parts]
    tw = sum(widths); h = int(size * 1.4)
    layer = Image.new('RGBA', (int(tw) + 8, h), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    cx = 4
    for (s, col), wd in zip(parts, widths):
        d.text((cx + sw, h * 0.5 + oy), s, font=f, fill=col, anchor='lm', stroke_width=sw, stroke_fill=col)
        cx += wd
    img.paste(layer, (round(x - layer.width / 2), round(y - h / 2)), layer)

def band(img, y0, y1, alpha=0.78):
    """Dark backing so text stays readable over footage."""
    a = np.asarray(img, np.float32)
    a[y0:y1] *= (1 - alpha)
    img.paste(Image.fromarray(a.astype(np.uint8)))

@lru_cache(None)
def rounded_mask(w, h, r):
    m = Image.new('L', (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255); return m

def phone(img, im, cx, cy, w):
    h = round(w * 693 / 390)
    if im.size != (w, h): im = im.resize((w, h), Image.BILINEAR)
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    d = ImageDraw.Draw(img)
    b = round(w * 0.022)
    d.rounded_rectangle((x0 - b, y0 - b, x0 + w + b, y0 + h + b), radius=round(w * 0.11), fill=(30, 30, 32))
    img.paste(im, (x0, y0), rounded_mask(w, h, round(w * 0.085)))
    return (x0, y0, x0 + w, y0 + h)

def finger(img, x, y, press=0.0):
    """Simple translucent fingertip circle with press ring."""
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    r = lerp(46, 38, press)
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 120), outline=(255, 255, 255, 220), width=4)
    img.paste(ov, (0, 0), ov)

def ripple(img, x, y, t, start, col=LIME):
    u = prog(t, start, 10)
    if 0 < u < 1:
        d = ImageDraw.Draw(img); r = lerp(20, 130, expo_out(u)); wd = max(1, round(lerp(10, 1, u)))
        d.ellipse((x - r, y - r, x + r, y + r), outline=col, width=wd)

# ---------------------------------------------------------------- footage
HD = JOB / 'assets' / 'captures' / 'hd'
CLIPS = JOB / 'assets' / 'clips'

@lru_cache(None)
def hd_meta(site): return json.loads((HD / site / 'meta.json').read_text())['frames']

@lru_cache(None)
def hd_frame(site, shot): return Image.open(HD / site / f'{shot:04d}.jpg').convert('RGB')

def hero_frame(site, first, lt):
    """Capture shot at lt seconds after `first` (real time)."""
    fr = hd_meta(site); t0 = fr[first][1]; best = len(fr) - 1
    for i in range(first, len(fr)):
        if fr[i][1] - t0 > lt: best = max(first, i - 1); break
    return hd_frame(site, best)

@lru_cache(None)
def clip(site, k): return Image.open(CLIPS / site / f'{k}.jpg').convert('RGB')

_BLUR = {}
def blurred(key, im):
    if key in _BLUR: return _BLUR[key]
    sm = im.resize((W // 8, H // 8), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    _BLUR[key] = Image.fromarray((np.asarray(sm, np.float32) * 0.35).astype(np.uint8)); return _BLUR[key]

def backdrop(img, key, im):
    img.paste(blurred(key, im))

# ---------------------------------------------------------------- S1: the problem
def plain_site():
    """A dull, generic shop page (drawn here, not a real site)."""
    w, h = 390 * 2, 693 * 2
    im = Image.new('RGB', (w, h), (232, 232, 232)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, 120), fill=(200, 200, 200))
    d.text((40, 60), '〇〇サロン', font=jfont(46), fill=(110, 110, 110), anchor='lm')
    d.rectangle((40, 170, w - 40, 620), fill=(205, 205, 205))
    d.line((40, 170, w - 40, 620), fill=(185, 185, 185), width=4); d.line((w - 40, 170, 40, 620), fill=(185, 185, 185), width=4)
    d.text((40, 700), 'ようこそ', font=jfont(56), fill=(120, 120, 120), anchor='lm')
    for i in range(7):
        d.rectangle((40, 780 + i * 56, w - 40 - (i % 3) * 120, 806 + i * 56), fill=(212, 212, 212))
    d.rectangle((40, 1200, 360, 1290), fill=(200, 200, 200))
    d.text((200, 1245), 'お問い合わせ', font=jfont(34), fill=(120, 120, 120), anchor='mm')
    return im
PLAIN = None

def scene_problem(img, t):
    global PLAIN
    if PLAIN is None: PLAIN = plain_site()
    img.paste(Image.new('RGB', (W, H), (20, 20, 22)))
    # phone: rises in 0-8f, gets swiped up 75-89f
    up = lerp(260, 0, expo_out(prog(t, 0, 10)))
    sw = expo_in(prog(t, 75, 12))
    cy = 1260 + up - 1700 * sw
    phone(img, PLAIN, 540, cy, 560)
    if 66 <= t < 88:
        press = expo_out(prog(t, 68, 4))
        fy = lerp(1500, 1500, 0) - 900 * expo_in(prog(t, 75, 12))
        finger(img, 600, fy, press)
    jtext(img, t, 6, 330, [('お店のサイト、', CREAM)], 92, exit_at=84)
    jtext(img, t, 21, 455, [('スマホで', CREAM), ('3秒', LIME), ('で', CREAM)], 92, exit_at=85)
    jtext(img, t, 36, 580, [('閉じられてない？', CREAM)], 92, exit_at=86)

# ---------------------------------------------------------------- S2: who we are
HERO_CX, HERO_CY, HERO_W = 540, 1150, 680

def logo(img, t, start, y, scale=1.0):
    if t < start: return
    d = ImageDraw.Draw(img)
    u = expo_out(prog(t, start, 6))
    s = lerp(1.35, 1.0, u) * scale
    d.text((W / 2, y), 'Vern', font=inter(round(230 * s), 'Black'), fill=CREAM, anchor='ms')
    if t >= start + 4:
        uu = expo_out(prog(t, start + 4, 6))
        d.text((W / 2, y + round(80 * scale) + lerp(30, 0, uu)), 'design studio', font=inter(round(66 * scale), 'Bold'), fill=CREAM, anchor='ms')

def scene_who(img, t):
    d = ImageDraw.Draw(img)
    if t < LOGO_AT: return                      # half-beat of black before the name
    # logo slams in, then moves up to make room for the build at 150f
    mv = expo_out(prog(t, 150, 14))
    y = lerp(780, 400, mv); sc = lerp(1.0, 0.62, mv)
    if t < 176: logo(img, t, LOGO_AT, y, sc)
    else:
        e = expo_in(prog(t, 176, 4)); logo(img, LOGO_AT + 99, LOGO_AT, y - 300 * e, sc)
    ty = lerp(1000, 560, mv)
    if t < 176:
        jtext(img, t, 118, ty, [('お店の', CREAM), ('Webサイト', LIME), ('制作', CREAM)], 80)
        if t >= 122:
            u = expo_out(prog(t, 122, 8)); bw = 480 * u
            d.rectangle((W / 2 - bw / 2, ty + 58, W / 2 + bw / 2, ty + 64), fill=LIME)
    # wireframe of the first example builds in the hero phone position
    if t >= 152:
        h = round(HERO_W * 693 / 390); x0, y0 = HERO_CX - HERO_W / 2, HERO_CY - h / 2 + 120
        u = expo_out(prog(t, 152, 8))
        d.rounded_rectangle((x0, y0 + 200 * (1 - u), x0 + HERO_W, y0 + h), radius=60, outline=CREAM, width=4)
        boxes = [(40, 40, 160, 80), (40, 130, 560, 190), (40, 210, 420, 260), (40, 300, 640, 700), (40, 740, 300, 810)]
        for i, (a, b, c, e) in enumerate(boxes):
            uu = expo_out(prog(t, 154 + 2 * i, 6))
            if uu > 0: d.rounded_rectangle((x0 + a, y0 + b, x0 + a + (c - a) * uu, y0 + e), radius=12, fill=LIME if i == 3 else CREAM)
        if t >= 168:   # real page wipes in from the button
            im = hero_frame('nagi-nail-tokyo', 10, 0).resize((HERO_W, h), Image.BILINEAR)
            r = lerp(0, 1700, expo_out(prog(t, 168, 8)))
            m = Image.new('L', (HERO_W, h), 0); ImageDraw.Draw(m).ellipse((170 - r, 775 - r, 170 + r, 775 + r), fill=255)
            m = Image.fromarray(np.minimum(np.asarray(m), np.asarray(rounded_mask(HERO_W, h, 58))))
            img.paste(im, (round(x0), round(y0)), m)

# ---------------------------------------------------------------- S3: three examples
def scene_examples(img, t):
    i = min(2, int((t - S3) // HERO_LEN))
    site, label, first, start = HEROES[i]
    lt = t - start
    ft = lt
    if site == 'aoi-beauty-atelier': ft = lt * 0.6                     # stay on the interior photo, not the blurred leaves
    if site == 'utsuroi-nail-spa': ft = min(lt, TAP_AT - 10 - start) + max(0, lt - (TAP_AT + 16 - start))   # hold still for the tap
    im = hero_frame(site, first, max(0, ft) / FPS)
    backdrop(img, (site, int(ft) // 6), hero_frame(site, first, (int(ft) // 6 * 6) / FPS))
    # whip in from the right / out to the left, slight push-in while it plays
    xin = lerp(620, 0, expo_out(prog(lt, 0, 8)))
    xout = -1150 * expo_in(prog(lt, HERO_LEN - 6, 6)) if i < 2 or t >= S4 - 6 else 0
    wpx = round(HERO_W * lerp(1.0, 1.04, lt / HERO_LEN))
    box = phone(img, im, HERO_CX + xin + xout, HERO_CY + 120, wpx)
    band(img, 230, 520, 0.6)
    jtext(img, t, start, 300, [(f'制作例（デモ）  0{i + 1} / 03', LIME)], 46, exit_at=start + HERO_LEN - 6, bold=False)
    jtext(img, t, start + 2, 420, [(label, CREAM)], 104, exit_at=start + HERO_LEN - 6)
    if site == 'utsuroi-nail-spa' and TAP_AT - 8 <= t < TAP_AT + 14:
        tx, ty = box[0] + (box[2] - box[0]) * TAP_X, box[1] + (box[3] - box[1]) * TAP_Y
        finger(img, tx + lerp(60, 0, expo_out(prog(t, TAP_AT - 8, 6))), ty + lerp(140, 0, expo_out(prog(t, TAP_AT - 8, 6))),
               expo_out(prog(t, TAP_AT, 3)) * (1 - prog(t, TAP_AT + 6, 4)))
        ripple(img, tx, ty, t, TAP_AT)
TAP_X, TAP_Y = 0.5, 0.235   # header 予約する button position in the utsuroi footage at TAP_AT

# ---------------------------------------------------------------- S4: range
def scene_range(img, t):
    if t < WALL_AT:
        k = int((t - S4) // WIDE_CUT); site = WIDE[min(k, len(WIDE) - 1)]
        f = min(14, int((t - S4 - k * WIDE_CUT) * 2))
        im = clip(site, f)
        backdrop(img, (site, 0), clip(site, 0))
        lt = t - S4 - k * WIDE_CUT
        x = lerp(160 * (1 if k % 2 else -1), 0, expo_out(lt / 5))
        phone(img, im, 540 + x, 1190, 560)
    else:
        img.paste(Image.new('RGB', (W, H), (16, 16, 18)))
        u = expo_out(prog(t, WALL_AT, 10))
        cw, ch, g = 196, 348, 14
        off = (t - WALL_AT) * 6
        for j, site in enumerate(ALL25 + ALL25[:5]):
            c, r = j % 5, j // 5
            x = 22 + c * (cw + g); y = 640 + r * (ch + g) - off + lerp(400, 0, expo_out(prog(t, WALL_AT + c * 2, 10)))
            if -ch < y < H:
                img.paste(clip(site, 7).resize((cw, ch), Image.BILINEAR), (round(x), round(y)), rounded_mask(cw, ch, 18))
    band(img, 280, 620, 0.82)
    if t < WALL_AT:
        band(img, 1395, 1475, 0.75)
        ImageDraw.Draw(img).text((W / 2, 1435), '制作例（デモ）', font=jfont(44, False), fill=CREAM, anchor='mm')
    jtext(img, t, S4 + 2, 380, [('業種に合わせて', CREAM)], 96, exit_at=S5 - 6)
    jtext(img, t, S4 + 45, 510, [('動きまで', LIME), ('デザイン', CREAM)], 96, exit_at=S5 - 6)

# ---------------------------------------------------------------- S5: call to action
def scene_dm(img, t):
    d = ImageDraw.Draw(img)
    logo(img, t, S5, 700, 0.9)
    jtext(img, t, S5 + 15, 960, [('Webサイト制作のご相談は', CREAM)], 66)
    if t >= S5 + 30:
        u = expo_out(prog(t, S5 + 30, 8))
        press = expo_out(prog(t, DM_TAP, 3)) * (1 - expo_out(prog(t, DM_TAP + 6, 6)))
        s = lerp(0.6, 1.0, u) * (1 - 0.06 * press)
        bw, bh = 760 * s, 160 * s; cy = 1170
        d.rounded_rectangle((W / 2 - bw / 2, cy - bh / 2, W / 2 + bw / 2, cy + bh / 2), radius=round(80 * s), fill=LIME)
        f = jfont(round(76 * s)); sw = round(3 * s)
        d.text((W / 2, cy), 'DMで相談する', font=f, fill=BLACK, anchor='mm', stroke_width=sw, stroke_fill=BLACK)
        # breathing glow ring on each beat after the tap
        if t > DM_TAP + 12:
            bu = ((t - DM_TAP) % BEAT) / BEAT
            gr = 10 + 40 * expo_out(bu)
            d.rounded_rectangle((W / 2 - bw / 2 - gr, cy - bh / 2 - gr, W / 2 + bw / 2 + gr, cy + bh / 2 + gr), radius=round(80 * s + gr),
                                outline=tuple(round(c * (1 - bu)) for c in LIME), width=3)
    if DM_TAP - 10 <= t < DM_TAP + 16:
        a = expo_out(prog(t, DM_TAP - 10, 8))
        finger(img, lerp(960, 850, a), lerp(1500, 1195, a), expo_out(prog(t, DM_TAP, 3)) * (1 - prog(t, DM_TAP + 6, 4)))
    ripple(img, 850, 1195, t, DM_TAP)

# ---------------------------------------------------------------- frame
HITS = (0, LOGO_AT, S3, S4, S5)
def frame(t):
    img = Image.new('RGB', (W, H), BLACK)
    if t < S2: scene_problem(img, t)
    elif t < S3: scene_who(img, t)
    elif t < S4: scene_examples(img, t)
    elif t < S5: scene_range(img, t)
    else: scene_dm(img, t)
    hit = max([1 - (t - h) / 3 for h in HITS if 0 <= t - h < 3] or [0])
    if hit > 0: img = vfx.rgb_split(img, 10 * hit)
    return vfx.grain(img, t, 5)

def frame_blur(f, sub=3):
    acc = np.zeros((H, W, 3), np.float32)
    for i in range(sub): acc += np.asarray(frame(f + 0.5 * i / sub), np.float32)
    return (acc / sub).astype(np.uint8)

# ---------------------------------------------------------------- audio (generated, fixed seed)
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
    for b in range(N // BEAT):
        fr = b * BEAT
        if S2 <= fr < LOGO_AT: continue                       # half-beat of silence before the name
        add(kick, fr, .45 if fr < S2 else .85)
        if fr >= S3: add(bass(roots[(b // 2) % 4]), fr + 7.5, .32); add(hat, fr + 7.5, .22)
    add(whoosh, 73, .6)
    add(impact, LOGO_AT, 1.0)
    for k in range(5): add(click, 154 + 2 * k, .35)
    for _, _, _, st in HEROES: add(whoosh, st - 4, .55)
    add(whoosh, S4 - 4, .55)
    add(click, TAP_AT, .6)
    for k in range(len(WIDE)): add(hat, S4 + k * WIDE_CUT, .35)
    rt = np.arange(at(S5) - at(S5 - 30)) / SR
    fhz = 200 + 1600 * (rt / rt[-1]) ** 2
    add((np.sin(2 * np.pi * np.cumsum(fhz) / SR) * 0.4 + 0.3 * rng.standard_normal(len(rt))) * (rt / rt[-1]) ** 2, S5 - 30, .45)
    add(impact, S5, .9); add(click, DM_TAP, .7)
    out /= max(1e-6, np.abs(out).max())
    return np.tanh(out * 3.0) / np.tanh(3.0) * 0.8

def write_wav(path, sig):
    pcm = (np.clip(sig, -1, 1) * 32767).astype('<i2')
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

PROOF = (45, 130, 172, 250, 390, 540, 640, 720, 830)
def proof(frames=PROOF):
    out = JOB / 'proof'; out.mkdir(exist_ok=True)
    sheet = Image.new('RGB', (len(frames) * 250 + 10, 520), (30, 30, 32)); d = ImageDraw.Draw(sheet)
    for i, f in enumerate(frames):
        im = frame(f); im.save(out / f'f{f:03d}.png')
        sheet.paste(im.resize((240, 427)), (10 + i * 250, 10)); d.text((10 + i * 250, 450), f'{f}f {f / FPS:.1f}s', font=inter(24, 'Medium'), fill=CREAM)
    sheet.save(out / 'contact.png')

def video(name='final.mp4'):
    out = JOB / 'output'; out.mkdir(exist_ok=True)
    raw = out / 'audio_raw.wav'; write_wav(raw, audio())
    wav = out / 'audio.wav'
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(raw), '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True, check=True)
    lufs = float(re.findall(r'I:\s*([-\d.]+) LUFS', r.stderr)[-1])
    gain = -14.0 - lufs + 2.2
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(raw), '-af',
                    f'lowpass=f=15000,volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.68:attack=1:release=40:level=false,aresample=48000', '-ar', '48000', str(wav)], check=True)
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', 'pipe:0',
           '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '19', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-t', str(N / FPS), '-movflags', '+faststart', str(out / name)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for f in range(N): p.stdin.write(frame_blur(f).tobytes())
        p.stdin.close()
        if p.wait(): raise RuntimeError('ffmpeg failed')

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'proof'
    if cmd == 'preview': video('preview.mp4')
    else: {'proof': proof, 'video': video}[cmd]()
