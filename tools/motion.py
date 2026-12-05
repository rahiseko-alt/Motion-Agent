"""Local project state, reference extraction and measurable video QA."""
import argparse, hashlib, json, re, shutil, subprocess, sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / 'jobs'
REVIEW_KEYS = ('story','exact_copy','safe_area','contrast','motion','style_match','audio_sync','rights','independent_review')

def write(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def digest(p):
    with p.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1048576),b''): h.update(block)
    return h.hexdigest()
def run(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=600).stdout
def job(name, existing=True):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',name): raise ValueError('Invalid job ID')
    p=JOBS/name
    if p.resolve()!=JOBS.resolve()/name: raise ValueError('Unsafe job path')
    if existing and not p.is_dir(): raise ValueError('Unknown job')
    return p
def init(p):
    p.mkdir(parents=True,exist_ok=False)
    for d in ('assets','src','proof','analysis','output'): (p/d).mkdir()
    write(p/'brief.json', {'purpose':'','audience':'','reference':None,'duration':10,'width':1920,'height':1080,'fps':30,'brand':{'logo':None,'colors':[],'fonts':[]},'exact_copy':[],'visual_elements':[],'animation_type':'','words_per_scene':None,'audio':{'mode':'silent','bgm':None,'sfx':[],'voice':None,'target_lufs':-14},'banned':['unmotivated linear easing','all elements appear together','generic fade for every element'],'engine':'hyperframes','output_formats':['mp4'],'reference_rights':'','notes':''})
    for f in ('motion-rules.md','storyboard.md'): (p/f).write_text('',encoding='utf-8')
    (p/'assets/rights.md').write_text('# Asset provenance and permissions\n',encoding='utf-8')
    write(p/'state.json', {})
    write(p/'review.json', {'video_sha256':'','items':{k:{'status':'unmeasured','method':'','evidence':''} for k in REVIEW_KEYS}})
def brief(p):
    b=read(p/'brief.json')
    for k in ('width','height','fps'):
        if type(b[k]) is not int or b[k]<=0: raise ValueError('Invalid '+k)
    if not 0<float(b['duration'])<=240 or b['width']>4096 or b['height']>4096 or b['fps']>120: raise ValueError('Unsupported brief dimensions/duration/fps')
    return b
def fingerprints(p, phase):
    paths=['brief.json','motion-rules.md'] + (['storyboard.md'] if phase=='storyboard' else [])
    return {f:digest(p/f) for f in paths}
def valid(p, phase):
    a=read(p/'state.json').get(phase,{})
    return bool(a.get('evidence')) and a.get('hashes')==fingerprints(p,phase) and (phase!='storyboard' or valid(p,'rules'))
def approve(p, phase, evidence):
    if not evidence.strip(): raise ValueError('Approval evidence required')
    b=brief(p)
    if not b['purpose'].strip() or not (p/'motion-rules.md').read_text(encoding='utf-8').strip(): raise ValueError('Complete brief and motion rules first')
    if phase=='storyboard' and (not valid(p,'rules') or not (p/'storyboard.md').read_text(encoding='utf-8').strip()): raise ValueError('Rules approval and storyboard required')
    s=read(p/'state.json'); s[phase]={'evidence':evidence,'hashes':fingerprints(p,phase)}; write(p/'state.json',s)
def probe(path):
    d=json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))
    v=next(s for s in d['streams'] if s['codec_type']=='video')
    return {'width':v['width'],'height':v['height'],'fps':float(Fraction(v['avg_frame_rate'])),'duration':float(v.get('duration') or d['format']['duration']),'audio':any(s['codec_type']=='audio' for s in d['streams'])}
def frame_stats(path, fps):
    cmd=['ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:v:0','-vf','scale=96:54,format=gray','-fps_mode','passthrough','-f','rawvideo','-threads','1','pipe:1']
    prev=None; n=0; diffs=[]; identical=[]; start=None
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            while True:
                a=proc.stdout.read(96*54)
                if not a: break
                if len(a)!=96*54: raise ValueError('Partial decoded frame')
                if n>=30000: raise ValueError('Frame limit exceeded; split video')
                if prev is not None:
                    diff=sum(abs(x-y) for x,y in zip(a,prev))/len(a)
                    diffs.append(round(diff,4))
                    if a==prev:
                        if start is None: start=n-1
                    elif start is not None:
                        identical.append([start,n-1]); start=None
                prev=a; n+=1
            if proc.wait(timeout=10)!=0: raise ValueError('FFmpeg decode failed')
        finally:
            if proc.poll() is None: proc.kill()
    if start is not None: identical.append([start,n-1])
    if n==0: raise ValueError('No decoded frames')
    return {'frame_count':n,'mean_gray_delta':round(sum(diffs)/max(1,len(diffs)),4),'gray_delta_by_frame':diffs,'identical_frame_runs':[{'first':x,'last':y,'seconds_approx':round((y-x+1)/fps,3)} for x,y in identical if y-x+1>=max(2,round(fps*.5))]}
def analyze(p, filename):
    from PIL import Image, ImageDraw
    if Path(filename).name!=filename or filename in ('.','..'): raise ValueError('Use file name in assets only')
    path=p/'assets'/filename
    if not path.is_file() or path.is_symlink(): raise ValueError('Reference not found or symlink')
    meta=probe(path)
    if meta['fps']*meta['duration']>7200 or meta['width']*meta['height']*meta['fps']*meta['duration']>12_000_000_000: raise ValueError('Reference too large: split or downscale a working copy first')
    target=p/'analysis'/'frames'; target.mkdir(exist_ok=False)
    run(['ffmpeg','-nostdin','-v','error','-i',str(path),'-map','0:v:0','-fps_mode','passthrough','-threads','1',str(target/'%06d.png')])
    fs=sorted(target.glob('*.png')); count=len(fs)
    if not count: raise ValueError('No extracted frames')
    chosen=sorted(set(round(i*(count-1)/min(23,max(1,count-1))) for i in range(min(24,count))))
    sheet=Image.new('RGB',(960,160*((len(chosen)+3)//4)), '#171717'); d=ImageDraw.Draw(sheet)
    for i,k in enumerate(chosen):
        with Image.open(fs[k]) as src:
            src.thumbnail((236,136)); x=(i%4)*240; y=(i//4)*160; sheet.paste(src,(x+(236-src.width)//2,y)); d.text((x+4,y+138),f'Frame {k} ~{k/meta["fps"]:.2f}s',fill='white')
    sheet.save(p/'analysis'/'contact.jpg'); write(p/'analysis'/'reference.json',{'source_sha256':digest(path),**meta,**frame_stats(path,meta['fps'])})
def qa(p):
    if not valid(p,'storyboard'): raise ValueError('Current storyboard approval required')
    b=brief(p); path=p/'output'/'final.mp4'
    m=probe(path); s=frame_stats(path,m['fps']); target=round(b['duration']*b['fps'])
    checks={'resolution':m['width']==b['width'] and m['height']==b['height'],'average_fps':abs(m['fps']-b['fps'])<.01,'frame_count':s['frame_count']==target,'duration':abs(m['duration']-b['duration'])<=1/b['fps']+.005,'audio_presence':m['audio']==(b['audio']['mode']!='silent')}
    loudness=None
    if m['audio']:
        r=subprocess.run(['ffmpeg','-nostdin','-hide_banner','-i',str(path),'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True,check=True,timeout=600)
        l=re.findall(r'I:\s*([-\d.]+) LUFS',r.stderr); pk=re.findall(r'Peak:\s*([-\d.]+) dBFS',r.stderr)
        if l and pk:
            loudness={'integrated_lufs':float(l[-1]),'true_peak_dbfs':float(pk[-1])}; checks['loudness']=abs(loudness['integrated_lufs']-b['audio']['target_lufs'])<=2; checks['true_peak']=loudness['true_peak_dbfs']<=-1
        else: checks['audio_measurement']=False
    result={'video_sha256':digest(path),'approved_storyboard':fingerprints(p,'storyboard'),'measurements':m,'motion':s,'loudness':loudness,'checks':checks,'mechanical_pass':all(checks.values()),'not_measured':['text accuracy','safe area','contrast','aesthetic','sound-event sync','constant frame interval','rights']}
    write(p/'output'/'qa.json',result); print(json.dumps({'checks':checks,'mechanical_pass':result['mechanical_pass']},indent=2))
def deliver(p):
    if not valid(p,'storyboard'): raise ValueError('Approval missing or stale')
    q=read(p/'output'/'qa.json'); v=digest(p/'output'/'final.mp4'); r=read(p/'review.json'); b=brief(p)
    if q['video_sha256']!=v or q['approved_storyboard']!=fingerprints(p,'storyboard') or not q['mechanical_pass'] or r['video_sha256']!=v: raise ValueError('QA/review missing, failed or stale')
    for k in REVIEW_KEYS:
        item=r['items'][k]; allowed={'pass'}
        if (k=='style_match' and not b['reference']) or (k=='audio_sync' and b['audio']['mode']=='silent'): allowed.add('na')
        if item['status'] not in allowed or not item['method'].strip() or not item['evidence'].strip(): raise ValueError('Review incomplete: '+k)
    if not any(x.is_file() for x in (p/'src').rglob('*')): raise ValueError('Editable source missing')
    if not (p/'assets'/'rights.md').read_text(encoding='utf-8').strip().removeprefix('# Asset provenance and permissions').strip(): raise ValueError('Asset provenance required')
    write(p/'output'/'delivery.json',{'status':'gates_passed','video_sha256':v,'qa_sha256':digest(p/'output'/'qa.json'),'review_sha256':digest(p/'review.json'),'approval':fingerprints(p,'storyboard'),'note':'Recorded review evidence is not independently authenticated by this CLI.'}); print('Delivery gates passed')
def main():
    a=argparse.ArgumentParser(); sub=a.add_subparsers(dest='cmd',required=True)
    sub.add_parser('doctor')
    for name in ('init','status','analyze','approve','qa','deliver'):
        x=sub.add_parser(name); x.add_argument('job')
        if name=='analyze': x.add_argument('file')
        if name=='approve': x.add_argument('phase',choices=['rules','storyboard']); x.add_argument('--evidence',required=True)
    c=a.parse_args()
    if c.cmd=='doctor':
        print(json.dumps({x:shutil.which(x) for x in ('python','ffmpeg','ffprobe','node','npm')},indent=2)); return
    p=job(c.job,c.cmd!='init')
    if c.cmd=='init': init(p)
    elif c.cmd=='status': print(json.dumps({k:valid(p,k) for k in ('rules','storyboard')},indent=2))
    elif c.cmd=='approve': approve(p,c.phase,c.evidence)
    elif c.cmd=='analyze': analyze(p,c.file)
    elif c.cmd=='qa': qa(p)
    elif c.cmd=='deliver': deliver(p)
if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,StopIteration,OSError,subprocess.SubprocessError) as e: print(f'ERROR: {e}',file=sys.stderr); sys.exit(1)
