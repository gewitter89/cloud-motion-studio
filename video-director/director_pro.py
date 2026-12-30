#!/usr/bin/env python3
"""Offline v0.2: fade-through-black transitions, timed karaoke and multi-format QC."""
import argparse, json, math, pathlib, subprocess, tempfile, shutil
from render import render, FORMATS

def cmd(*args, capture=False):
    return subprocess.run(args, check=True, timeout=900, text=True, capture_output=capture).stdout

def num(v, lo, hi):
    if isinstance(v, bool) or not isinstance(v, (float,int)) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f'Expected number {lo}..{hi}')
    return float(v)

def stamp(t):
    cs=round(t*100); h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f'{h}:{m:02}:{s:02}.{cs:02}'

def safe_text(s):
    if not isinstance(s,str) or not s or len(s)>120 or any(ord(c)<32 or c in '{}\\' for c in s):
        raise ValueError('Invalid subtitle text')
    return s

def karaoke_ass(groups,w,h,total):
    if not isinstance(groups,list) or len(groups)>500: raise ValueError('Invalid karaoke groups')
    size=max(18,round(min(w,h)*.047)); margin=round(w*.08)
    header=f'''[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,DejaVu Sans,{size},&H00FFFFFF,&H00FFFFFF,&H00101920,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,8,{margin},{margin},{round(h*.21)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    events=[]; last=0
    for group in groups:
        if not isinstance(group,list) or not 1<=len(group)<=8: raise ValueError('Use 1–8 words per group')
        words=[]
        for word in group:
            a=num(word['start'],0,total); b=num(word['end'],0,total); txt=safe_text(word['text'])
            if a<last-1e-6 or b-a<.02: raise ValueError('Word timings overlap or are too short')
            words.append((a,b,txt)); last=b
        if sum(len(x[2]) for x in words)>80: raise ValueError('Subtitle group too long')
        for i,(a,b,_) in enumerate(words):
            line=' '.join((r'{\c&H0056E2FF&}'+x[2]+r'{\c&H00FFFFFF&}') if j==i else x[2] for j,x in enumerate(words))
            events.append(f'Dialogue: 0,{stamp(a)},{stamp(b)},Karaoke,,0,0,0,,{line}')
    return header+'\n'.join(events)+'\n'

def export(spec,assets,out,preview=False):
    out=pathlib.Path(out).resolve(); report=out.with_suffix('.qa.json')
    if out.exists() or report.exists() or out.suffix.lower()!='.mp4': raise ValueError('Choose a fresh MP4 output')
    durations=[round(num(s['duration'],.5,30)*30)/30 for s in spec['scenes']]
    total=sum(durations); fade=num(spec.get('fade_seconds',0),0,1)
    gain=num(spec.get('audio_gain_db',0),-18,6)
    w,h=FORMATS[spec['format']]; w,h=(w//2,h//2) if preview else (w,h)
    groups=spec.get('karaoke',[]); ass=karaoke_ass(groups,w,h,total)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='naum-pro-') as tmp:
        root=pathlib.Path(tmp); base=root/'base.mp4'; final=root/'final.mp4'
        render(spec,assets,base,preview)
        filters=[]
        if fade:
            terms=[]; pos=0
            for i,d in enumerate(durations):
                f=min(fade,d/3); end=pos+d
                if i>0: terms.append(f'if(between(t,{pos:.6f},{pos+f:.6f}),max(0,1-(t-{pos:.6f})/{f:.6f}),0)')
                if i<len(durations)-1: terms.append(f'if(between(t,{end-f:.6f},{end:.6f}),max(0,(t-{end-f:.6f})/{f:.6f}),0)')
                pos=end
            if terms:
                k=f'max(0,1-min(1,{"+".join(terms)}))'
                filters.append(f"eq=contrast='{k}':brightness='-0.5*(1-({k}))':saturation='{k}':eval=frame")
        if groups:
            path=root/'karaoke.ass'; path.write_text(ass,encoding='utf-8'); filters.append(f'ass={path}')
        args=['ffmpeg','-v','error','-nostdin','-y','-filter_threads','1','-i',str(base),'-map','0:v:0','-map','0:a?']
        if filters: args+=['-vf',','.join(filters),'-c:v','libx264','-threads','2','-preset','veryfast','-crf','20','-pix_fmt','yuv420p']
        else: args+=['-c:v','copy']
        if spec.get('audio'): args+=['-af',f'volume={gain}dB,alimiter=limit=0.95','-c:a','aac','-b:a','192k']
        else: args+=['-an']
        cmd(*args,'-movflags','+faststart',str(final))
        cmd('ffmpeg','-v','error','-xerror','-i',str(final),'-f','null','-')
        info=json.loads(cmd('ffprobe','-v','error','-show_streams','-show_format','-of','json',str(final),capture=True))
        video=next(s for s in info['streams'] if s['codec_type']=='video'); audio=any(s['codec_type']=='audio' for s in info['streams'])
        duration=float(info['format']['duration'])
        if (video['width'],video['height'])!=(w,h) or video['codec_name']!='h264' or abs(duration-total)>.15 or audio!=bool(spec.get('audio')): raise RuntimeError('QC failed')
        qc={'status':'PASS','width':w,'height':h,'duration_seconds':duration,'expected_seconds':total,'codec':'h264','audio':audio,'full_decode':True,'karaoke_groups':len(groups),'transition':'fade-through-black' if fade else 'cut'}
        shutil.copyfile(final,out); report.write_text(json.dumps(qc,indent=2),encoding='utf-8')
        print(json.dumps(qc))

def main():
    p=argparse.ArgumentParser(); p.add_argument('spec'); p.add_argument('assets'); p.add_argument('output'); p.add_argument('--preview',action='store_true'); p.add_argument('--batch',action='store_true'); a=p.parse_args()
    spec=json.loads(pathlib.Path(a.spec).read_text(encoding='utf-8'))
    if a.batch:
        for fmt in FORMATS:
            export(dict(spec,format=fmt),a.assets,pathlib.Path(a.output)/('director-'+fmt.replace(':','x')+'.mp4'),a.preview)
    else: export(spec,a.assets,a.output,a.preview)

if __name__=='__main__': main()
