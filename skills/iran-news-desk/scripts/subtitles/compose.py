# usage: python3 compose.py cues.json pngdir video.mp4 out.mp4 [logo.png]
import json,sys,subprocess,numpy as np
from PIL import Image
cues=json.load(open(sys.argv[1])); pdir=sys.argv[2]; vid=sys.argv[3]; out=sys.argv[4]
logo=sys.argv[5] if len(sys.argv)>5 else None
import os
V=os.environ.get("LAYOUT")=="vertical"
VF=os.environ.get("LAYOUT")=="vfull"  # a clip that is already 9:16: fills the frame, subtitles above Instagram's bottom bar
if VF:
    W,H,FPS=1080,1920,25; BOTTOM=int(os.environ.get("SUB_BOTTOM",H-300)); Y0=980; RH=H-Y0
elif V:  # the page's Instagram format: 1080x1920, video in the upper middle, subtitles right under it
    W,H,FPS=1080,1920,25; VW,VH,VY=1080,608,560; BOXTOP=VY+VH; Y0=VY+VH-40; RH=H-Y0
else:
    W,H,FPS=1920,1080,25; Y0=640; RH=H-Y0
dur=float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",vid],capture_output=True,text=True).stdout)
N=int(round(dur*FPS))
def ss(x): x=min(max(x,0.0),1.0); return x*x*(3-2*x)
# shade: black, from 62% of the frame height down, at most 45% at the bottom, smooth curve
ys=np.arange(Y0,H)+0.5; s=np.clip((ys-0.62*H)/(H-0.62*H),0,1)
shade_a=(0.45*(s*s*(3-2*s))).astype(np.float32)[:,None]
# shade blocks: subtitles closer than 1.5 s share one block
blocks=[]
for c in cues:
    if blocks and c["start"]-blocks[-1][1]<1.5: blocks[-1][1]=max(blocks[-1][1],c["end"])
    else: blocks.append([c["start"],c["end"]])
def shade_f(t):
    v=0.0
    for a,b in blocks:
        if a-0.0<=t<=b+0.8: v=max(v, ss((t-a)/0.6) if t<b else 1-ss((t-b)/0.8))
    return v
pngs=[np.asarray(Image.open(f"{pdir}/{c.get('img',i):04d}.png").convert("RGBA")).astype(np.float32)/255 for i,c in enumerate(cues)]
cmd=["ffmpeg","-v","error","-y","-i",vid,"-f","rawvideo","-pix_fmt","rgba","-s",f"{W}x{RH}","-r",str(FPS),"-i","-"]
if VF:
    fc=(f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},fps={FPS},setsar=1[v];"
        f"[v][1:v]overlay=0:{Y0}:format=auto:shortest=1[o]")
elif V:
    HF=str(__import__("pathlib").Path(""+str(__import__("pathlib").Path(__file__).resolve().parents[2]/"assets/fonts/Vazirmatn-500.ttf")+""))
    fc=(f"color=c=0x0d0e10:s={W}x{H}:r={FPS}[bg];[0:v]scale={VW}:{VH}:flags=lanczos,setsar=1[vv];"
        f"[bg][vv]overlay=0:{VY}:shortest=1,drawtext=fontfile={HF.replace('500','800')}:text='@matthiaskhatibi':fontsize=38:"
        f"fontcolor=0xC9CBD1:x=w-tw-110:y=1826[v];[v][1:v]overlay=0:{Y0}:format=auto:shortest=1[o]")
else:
    VH=830; VW=round(VH*16/9/2)*2
    fc=(f"color=c=0x080a10:s={W}x{H}:r={FPS}[bg];[0:v]scale={VW}:{VH}:flags=lanczos,setsar=1[vv];"
        f"[bg][vv]overlay=({W}-{VW})/2:0:shortest=1[v];[v][1:v]overlay=0:{Y0}:format=auto:shortest=1[o]")
if logo:
    cmd+=["-i",logo]; fc+=f";[2:v]scale=-1:104,format=rgba,colorchannelmixer=aa=0.9[lg];[o][lg]overlay=W-w-40:36[o]"
cmd+=["-filter_complex",fc,"-map","[o]","-map","0:a","-c:v","libx264","-crf","18","-preset","medium","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",out]
p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
blank=np.zeros((RH,W,4),np.uint8).tobytes()
for f in range(N):
    t=f/FPS
    sa=shade_f(t)
    act=[(i,c) for i,c in enumerate(cues) if c["start"]<=t<=c["end"]]
    if sa<=0 and not act: p.stdin.write(blank); continue
    rgb=np.zeros((RH,W,3),np.float32); a=np.broadcast_to(shade_a*sa,(RH,W)).copy()[:,:,None]
    for i,c in act:
        op=min(ss((t-c["start"])/0.2), ss((c["end"]-t)/0.2))
        rise=8*(1-ss((t-c["start"])/0.2))
        im=pngs[i]; h,w=im.shape[:2]
        x0=(W-w)//2; y0=((BOTTOM-h) if VF else (BOXTOP if V else H-40-h))-Y0+int(round(rise))
        y1=min(y0+h,RH); hh=y1-y0
        src=im[:hh]; sa_=src[:,:,3:4]*op
        da=a[y0:y1,x0:x0+w]; dc=rgb[y0:y1,x0:x0+w]
        na=sa_+da*(1-sa_)
        rgb[y0:y1,x0:x0+w]=np.where(na>0,(src[:,:,:3]*sa_+dc*da*(1-sa_))/np.maximum(na,1e-6),0)
        a[y0:y1,x0:x0+w]=na
    p.stdin.write((np.concatenate([rgb,a],2)*255+0.5).clip(0,255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait(); print("done",out,N)
