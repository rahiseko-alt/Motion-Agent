"""Original deterministic, silent test composition. No external assets."""
from pathlib import Path
import math, subprocess, sys
from PIL import Image, ImageDraw

def render(dest):
    w,h,fps=640,360,30
    dest.parent.mkdir(parents=True,exist_ok=True)
    cmd=['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r',str(fps),'-i','pipe:0','-an','-c:v','libx264','-pix_fmt','yuv420p',str(dest)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as p:
        for i in range(90):
            t=i/30; im=Image.new('RGB',(w,h),'#101b2c'); d=ImageDraw.Draw(im)
            for j in range(5):
                u=max(0,min(1,(t-j*.13)/1.1)); e=1-(1-u)**3
                x=round(60+j*103); y=round(260-145*e+25*math.sin(t*4+j)); d.rounded_rectangle((x,y,x+70,300),radius=12,fill=['#39b6a0','#51bfa8','#6cc7b1','#8ed5c1','#b4e6d8'][j])
            d.text((60,45),'MOTION / SYSTEM TEST',fill='#f4f6f8',font_size=24)
            d.text((60,325),f'FRAME {i:03d} / 090',fill='#b7c7db',font_size=12)
            p.stdin.write(im.tobytes())
        p.stdin.close()
        if p.wait(): raise RuntimeError('FFmpeg failed')
if __name__=='__main__': render(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/'sample.mp4')
