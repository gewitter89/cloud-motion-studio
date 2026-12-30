#!/usr/bin/env python3
"""NAUM Director: deterministic, offline FFmpeg renderer (no API keys)."""
import argparse, json, math, pathlib, re, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

FORMATS = {'9:16':(1080,1920), '16:9':(1920,1080), '1:1':(1080,1080)}
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def run(*args):
    subprocess.run(args, check=True, timeout=900)

def asset(root, name, suffixes):
    if not isinstance(name,str) or pathlib.Path(name).name != name:
        raise ValueError('Use local basenames only')
    p=(root/name).resolve(strict=True)
    if p.parent!=root or not p.is_file() or p.suffix.lower() not in suffixes:
        raise ValueError('Invalid asset')
    return p

def lines(draw, text, font, width):
    out=[]
    for paragraph in text.splitlines():
        row=''
        for word in paragraph.split():
            candidate=(row+' '+word).strip()
            if row and draw.textlength(candidate,font=font)>width:
                out.append(row); row=word
            else: row=candidate
        if row: out.append(row)
    if any(draw.textlength(x,font=font)>width for x in out):
        raise ValueError('Text exceeds safe width')
    return out

def overlay(path,w,h,scene,i,n):
    im=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(im)
    margin=int(w*.08); maxw=w-2*margin-44
    title=ImageFont.truetype(BOLD,max(24,int(min(w*.065,h*.09))))
    small=ImageFont.truetype(FONT,max(18,int(min(w*.035,h*.055))))
    header=ImageFont.truetype(BOLD,max(14,int(min(w*.024,h*.04))))
    a=lines(d,scene.get('title',''),title,maxw); b=lines(d,scene.get('caption',''),small,maxw)
    step1=title.size+12; step2=small.size+10; height=len(a)*step1+len(b)*step2+60
    y=int(h*.80)-height
    if y<int(h*.20): raise ValueError('Too much text for safe area')
    d.rounded_rectangle((margin,y,w-margin,y+height),radius=24,fill=(10,19,30,230))
    d.rounded_rectangle((margin,y,margin+8,y+height),radius=4,fill='#4dd9ba')
    yy=y+23
    for row in a:
        d.text((margin+22,yy),row,font=title,fill='white'); yy+=step1
    yy+=6
    for row in b:
        d.text((margin+22,yy),row,font=small,fill='#d2e4e8'); yy+=step2
    d.text((margin,int(h*.09)),f'NAUM  /  {i+1:02d} — {n:02d}',font=header,fill='white',stroke_width=1,stroke_fill='#17202e')
    d.rounded_rectangle((margin,int(h*.85),w-margin,int(h*.85)+6),radius=3,fill='#314557')
    d.rounded_rectangle((margin,int(h*.85),margin+int((w-2*margin)*(i+1)/n),int(h*.85)+6),radius=3,fill='#4dd9ba')
    im.save(path)

def render(spec,root,out,preview=False):
    root=pathlib.Path(root).resolve(strict=True); out=pathlib.Path(out).resolve()
    if out.exists() or out.suffix.lower()!='.mp4': raise ValueError('Choose a new MP4 output')
    w,h=FORMATS[spec['format']]; w,h=(w//2,h//2) if preview else (w,h)
    scenes=spec['scenes']; fps=30
    if not isinstance(scenes,list) or not 1<=len(scenes)<=30: raise ValueError('1–30 scenes')
    durations=[]
    for scene in scenes:
        dur=scene['duration']
        if isinstance(dur,bool) or not isinstance(dur,(float,int)) or not math.isfinite(dur) or not .5<=dur<=30: raise ValueError('Duration 0.5–30 seconds')
        durations.append(round(dur*fps)/fps)
        for field,limit in [('title',72),('caption',160)]:
            if not isinstance(scene.get(field,''),str) or len(scene.get(field,''))>limit: raise ValueError('Invalid text')
    total=sum(durations)
    if total>180: raise ValueError('180s maximum')
    out.parent.mkdir(parents=True,exist_ok=True)
    ff=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-filter_complex_threads','1']
    with tempfile.TemporaryDirectory(prefix='naum-director-') as tmp:
        t=pathlib.Path(tmp); cuts=[]
        for i,(scene,dur) in enumerate(zip(scenes,durations)):
            png=t/f'{i}.png'; overlay(png,w,h,scene,i,len(scenes))
            inp=['-f','lavfi','-i',f'color=c={ ["0x132638","0x173c3e","0x302b45"][i%3]}:s={w}x{h}:r={fps}']
            if scene.get('media'):
                p=asset(root,scene['media'],{'.mp4','.mov','.webm','.jpg','.jpeg','.png','.webp'})
                inp=(['-loop','1'] if p.suffix.lower() in {'.jpg','.jpeg','.png','.webp'} else ['-stream_loop','-1'])+['-i',str(p)]
            cut=t/f'{i}.mp4'; cuts.append(cut)
            vf=f'[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps}[base];[base][1:v]overlay=0:0,format=yuv420p[v]'
            run(*ff,*inp,'-loop','1','-framerate',str(fps),'-i',str(png),'-filter_complex',vf,'-map','[v]','-an','-t',str(dur),'-c:v','libx264','-threads','2','-preset','veryfast','-crf','20',str(cut))
        manifest=t/'concat.txt'; manifest.write_text(''.join(f"file '{p.name}'\n" for p in cuts))
        cmd=ff+['-f','concat','-safe','1','-i',str(manifest)]
        if spec.get('audio'):
            p=asset(root,spec['audio'],{'.mp3','.wav','.m4a','.flac','.ogg','.aac'})
            cmd+=['-i',str(p),'-map','0:v:0','-map','1:a:0','-af','apad,alimiter=limit=0.95','-c:a','aac','-b:a','192k']
        else: cmd+=['-map','0:v:0','-an']
        final=t/'final.mp4'
        run(*cmd,'-c:v','copy','-t',str(total),'-movflags','+faststart',str(final))
        run('ffmpeg','-v','error','-xerror','-i',str(final),'-f','null','-')
        import shutil; shutil.copyfile(final,out)
    print(out)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('spec'); p.add_argument('assets'); p.add_argument('output'); p.add_argument('--preview',action='store_true'); a=p.parse_args()
    render(json.loads(pathlib.Path(a.spec).read_text(encoding='utf-8')),a.assets,a.output,a.preview)
