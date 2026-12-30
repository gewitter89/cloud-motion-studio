#!/usr/bin/env python3
"""Heuristic highlights and beat-aware edit planning; offline, no semantic claims."""
import argparse,json,math,pathlib,subprocess,tempfile,shutil
import numpy as np

def ff(*args):
    return subprocess.check_output(args,timeout=180)
def probe(p):
    return json.loads(ff('ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)))
def duration(info):
    d=float(info['format']['duration'])
    if not math.isfinite(d) or not .5<=d<=600: raise ValueError('Media duration must be 0.5–600 seconds')
    return d
def samples(p):
    data=ff('ffmpeg','-v','error','-nostdin','-threads','1','-i',str(p),'-vn','-ac','1','-ar','16000','-f','f32le','-')
    return np.frombuffer(data,dtype='<f4')
def onsets(a):
    hop=320; win=640
    if len(a)<16000: return []
    frames=np.lib.stride_tricks.sliding_window_view(a,win)[::hop]
    mag=np.log1p(np.abs(np.fft.rfft(frames*np.hanning(win),axis=1)))
    flux=np.maximum(0,np.diff(mag,axis=0)).mean(axis=1)
    if float(flux.max())<1e-6: return []
    med=float(np.median(flux)); threshold=max(med+2*float(np.median(np.abs(flux-med))),float(flux.max())*.12)
    peaks=[]
    for i in range(1,len(flux)-1):
        if flux[i]>=threshold and flux[i]>=flux[i-1] and flux[i]>flux[i+1]:
            t=(i+1)*.02
            if not peaks or t-peaks[-1]>=.20: peaks.append(round(t,3))
    return peaks
def analyze(p,goal=15,clip=3,music=None):
    info=probe(p); d=duration(info)
    if not any(s['codec_type']=='video' for s in info['streams']): raise ValueError('Video required')
    goal=float(goal); clip=float(clip)
    if not 1<=goal<=min(90,d) or not 1<=clip<=10: raise ValueError('Invalid goal/clip duration')
    data=ff('ffmpeg','-v','error','-nostdin','-threads','1','-filter_threads','1','-i',str(p),'-an','-vf','fps=4,scale=96:54,format=gray','-f','rawvideo','-')
    f=np.frombuffer(data,dtype=np.uint8).reshape(-1,54,96).astype(np.float32)/255
    if not len(f): raise ValueError('No decoded frames')
    motion=np.r_[0,np.abs(np.diff(f,axis=0)).mean(axis=(1,2))]
    sharp=(np.abs(np.diff(f,axis=1)).mean(axis=(1,2))+np.abs(np.diff(f,axis=2)).mean(axis=(1,2)))/2
    light=f.mean(axis=(1,2)); quality=np.clip(1-2*np.abs(light-.5),0,1)
    score=.45*np.clip(motion/.12,0,1)+.35*np.clip(sharp/.10,0,1)+.20*quality
    cuts=(np.flatnonzero(motion>.18)/4).tolist()
    has_audio=any(s['codec_type']=='audio' for s in info['streams'])
    beats=[]
    if music:
        mi=probe(music); duration(mi)
        if not any(s['codec_type']=='audio' for s in mi['streams']): raise ValueError('Music audio required')
        beats=[x for x in onsets(samples(music)) if x<goal]
        if float(mi['format']['duration'])<goal: raise ValueError('Music shorter than target')
    boundaries=[0.0]
    while goal-boundaries[-1]>clip+.5:
        target=boundaries[-1]+clip
        near=[x for x in beats if abs(x-target)<=.45 and x-boundaries[-1]>=1 and goal-x>=1]
        boundaries.append(min(near,key=lambda x:abs(x-target)) if near else target)
    boundaries.append(goal)
    segments=[]
    for a,b in zip(boundaries,boundaries[1:]):
        length=b-a
        starts=sorted(set([round(x/4,3) for x in range(max(0,int((d-length)*4)+1))]+[round(min(x,d-length),3) for x in cuts if 0<=x<=d-length]))
        ranked=[]
        for st in starts:
            en=st+length
            if any(st<x['end']-1e-6 and en>x['start']+1e-6 for x in segments): continue
            window=score[int(st*4):max(int(st*4)+1,math.ceil(en*4))]
            if not len(window): continue
            value=float(window.mean())+.04*int(any(abs(st-c)<.13 for c in cuts))
            ranked.append((value,-st,st,en))
        if not ranked:
            # Deterministic contiguous fallback keeps exact target length, never repeats footage.
            segments=[{'start':round(x,3),'end':round(y,3),'score':None} for x,y in zip(boundaries,boundaries[1:])]
            break
        v,_,st,en=max(ranked); segments.append({'start':round(st,3),'end':round(en,3),'score':round(v,4)})
    if not music: segments.sort(key=lambda x:x['start'])
    return {'method':'motion-sharpness-exposure heuristic','source_duration':round(d,3),'target_duration':goal,'scene_candidates':len(cuts),'onset_candidates':beats,'rhythm_boundaries':boundaries,'source_audio':has_audio,'music':bool(music),'segments':segments}
def render(p,plan,out,music=None):
    out=pathlib.Path(out).resolve()
    if out.exists() or out.suffix.lower()!='.mp4': raise ValueError('Choose new MP4 output')
    out.parent.mkdir(parents=True,exist_ok=True)
    base=['ffmpeg','-v','error','-nostdin','-y','-threads','2','-filter_threads','1']
    with tempfile.TemporaryDirectory() as tmp:
        t=pathlib.Path(tmp)
        for i,s in enumerate(plan['segments']):
            args=base+['-ss',str(s['start']),'-i',str(p)]
            if not music and not plan['source_audio']: args+=['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            args+=['-t',str(s['end']-s['start']),'-map','0:v:0','-vf','scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p']
            if music: args+=['-an']
            else: args+=['-map','0:a:0' if plan['source_audio'] else '1:a:0','-af','apad','-c:a','aac','-ar','48000','-ac','2']
            ff(*args,str(t/f'{i}.mp4'))
        manifest=t/'list.txt'; manifest.write_text(''.join(f"file '{i}.mp4'\n" for i in range(len(plan['segments']))))
        args=base+['-f','concat','-safe','1','-i',str(manifest)]
        if music: args+=['-i',str(music),'-map','0:v:0','-map','1:a:0','-af','alimiter=limit=0.95','-c:a','aac','-b:a','192k']
        else: args+=['-map','0:v:0','-map','0:a:0','-c:a','copy']
        final=t/'result.mp4'; ff(*args,'-c:v','copy','-t',str(plan['target_duration']),'-movflags','+faststart',str(final))
        ff('ffmpeg','-v','error','-xerror','-i',str(final),'-f','null','-')
        info=probe(final); v=next(s for s in info['streams'] if s['codec_type']=='video')
        actual=float(info['format']['duration'])
        if abs(actual-plan['target_duration'])>.35 or (v['width'],v['height'],v['codec_name'])!=(720,1280,'h264'): raise RuntimeError('QC duration or codec mismatch')
        shutil.copyfile(final,out)
    return {'status':'PASS','duration':actual,'width':720,'height':1280,'codec':'h264','full_decode':True}
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('source'); ap.add_argument('output'); ap.add_argument('--seconds',type=float,default=15); ap.add_argument('--clip',type=float,default=3); ap.add_argument('--music'); a=ap.parse_args()
    p=analyze(a.source,a.seconds,a.clip,a.music); p['qc']=render(a.source,p,a.output,a.music)
    pathlib.Path(a.output).with_suffix('.plan.json').write_text(json.dumps(p,indent=2),encoding='utf-8'); print(json.dumps(p))
