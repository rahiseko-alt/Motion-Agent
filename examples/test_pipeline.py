"""Test fixture only: synthetic approvals are not human production approvals."""
import sys, tempfile, shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import motion
from render_sample import render
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'fixture'; motion.init(p)
    b=motion.read(p/'brief.json'); b.update(purpose='Synthetic smoke test',width=640,height=360,fps=30,duration=3,engine='python'); motion.write(p/'brief.json',b)
    (p/'motion-rules.md').write_text('Ease-out bars, fixed timeline'); (p/'storyboard.md').write_text('0–90 frames: bars rise and oscillate',encoding='utf-8')
    assert not motion.valid(p,'storyboard')
    motion.approve(p,'rules','TEST FIXTURE ONLY'); motion.approve(p,'storyboard','TEST FIXTURE ONLY'); assert motion.valid(p,'storyboard')
    render(p/'output'/'final.mp4'); motion.qa(p); assert motion.read(p/'output'/'qa.json')['mechanical_pass']
    shutil.copy(p/'output'/'final.mp4',p/'assets'/'reference.mp4'); motion.analyze(p,'reference.mp4'); assert (p/'analysis'/'contact.jpg').exists()
    assert len(list((p/'analysis'/'frames').glob('*.png')))==90
    try: motion.deliver(p)
    except ValueError: pass
    else: raise AssertionError('Missing review allowed delivery')
    (p/'storyboard.md').write_text('modified'); assert not motion.valid(p,'storyboard')
    print('PASS: render, 90-frame extraction, contact sheet, mechanical QA, delivery rejection, approval invalidation')
