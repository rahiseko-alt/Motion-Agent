"""Extract the short clips the CM uses from raw captures (assets/captures/rec, assets/captures/rive).

Raw captures are large and not committed; the extracted clips in assets/clips and assets/fx are.
Selection is deterministic: for each site, the 0.5 s window with the most visual change that is not blank.
"""
import json
from pathlib import Path
import numpy as np
from PIL import Image

JOB = Path(__file__).resolve().parent.parent
REC = JOB / 'assets' / 'captures' / 'rec'
RIVE = JOB / 'assets' / 'captures' / 'rive'
CLIPS = JOB / 'assets' / 'clips'
FX = JOB / 'assets' / 'fx'
CW, CH = 600, 1066          # phone screen
OUT_FRAMES = 15             # one cut = up to 15 output frames
SPEED = 2.0                 # footage plays at 2x

def frame_at(frames, t0, t):
    best = frames[0][0]
    for name, ts in frames:
        if ts - t0 <= t: best = name
        else: break
    return best

def small(path):
    return np.asarray(Image.open(path).convert('L').resize((54, 96)), np.float32)

def pick_start(site, meta):
    frames, t0, mk = meta['frames'], meta['t0'], meta['marks']
    cands = np.arange(mk['loaded'] + 0.4, mk['end'] - 0.6, 0.25)
    best, best_score = cands[0], -1
    for c in cands:
        names = [frame_at(frames, t0, c + k * SPEED / 30) for k in range(0, OUT_FRAMES, 2)]
        arrs = [small(REC / site / n) for n in names]
        change = np.mean([np.abs(a - b).mean() for a, b in zip(arrs, arrs[1:])])
        detail = np.mean([a.std() for a in arrs])
        score = change * 0.6 + min(detail, 60) * 0.4 if detail > 18 else -1
        if score > best_score: best, best_score = c, score
    return float(best), float(best_score)

def main():
    CLIPS.mkdir(parents=True, exist_ok=True); FX.mkdir(parents=True, exist_ok=True)
    index = {}
    for site in sorted(p.name for p in REC.iterdir() if p.is_dir()):
        meta = json.loads((REC / site / 'meta.json').read_text())
        start, score = pick_start(site, meta)
        out = CLIPS / site; out.mkdir(exist_ok=True)
        for k in range(OUT_FRAMES):
            n = frame_at(meta['frames'], meta['t0'], start + k * SPEED / 30)
            im = Image.open(REC / site / n).convert('RGB')
            sc = max(CW / im.width, CH / im.height)
            im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS).crop((0, 0, CW, CH))
            im.save(out / f'{k}.jpg', quality=88)
        index[site] = {'start_s': round(start, 3), 'score': round(score, 2)}
        print(site, index[site])
    (CLIPS / 'index.json').write_text(json.dumps(index, indent=1) + '\n')
    n = 0
    for c in sorted({p.name.split('-')[0] for p in RIVE.glob('c*-0.png')}):
        for k in range(10):
            p = RIVE / f'{c}-{k}.png'
            if not p.exists(): continue
            im = Image.open(p).convert('RGB'); im.thumbnail((360, 360), Image.LANCZOS)
            im.save(FX / f'{c}-{k}.jpg', quality=88); n += 1
    print('fx frames', n)

if __name__ == '__main__':
    main()
