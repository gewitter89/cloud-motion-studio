"""Narrative film gate: evidence-bound editorial review + measured motion and audio QA.

Human/vision observations are required; this module does not recognize characters,
understand lyrics, or generate photoreal footage by itself. Fail closed on missing evidence.
"""
import argparse, hashlib, json, math, pathlib, subprocess, tempfile, shutil
import cv2
import numpy as np

SCORES=('meaning','action','continuity','framing','sync')
SIZES={'9:16':(1080,1920),'16:9':(1920,1080),'1:1':(1080,1080)}
VIDEO={'.mp4','.mov','.mkv','.webm'}
AUDIO={'.mp3','.wav','.m4a','.flac','.aac','.ogg'}

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''): h.update(b)
    return h.hexdigest()

def plan_sha(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def run(args, timeout=180):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=True)
    return p.stdout

def ff(*args, timeout=180):
    return run(['ffmpeg','-v','error','-nostdin','-threads','1','-filter_threads','1',*map(str,args)],timeout)

def probe(p):
    return json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)]))

def finite(x): return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def nonempty(x): return isinstance(x,str) and bool(x.strip())

def asset(root,name,exts):
    if not isinstance(name,str) or pathlib.Path(name).name!=name or name in {'.','..'}: raise ValueError('asset basename required')
    p=(pathlib.Path(root).resolve()/name).resolve(strict=True)
    if p.parent!=pathlib.Path(root).resolve() or not p.is_file() or p.suffix.lower() not in exts: raise ValueError('asset outside permitted directory or wrong type')
    return p

def motion(path,start,duration):
    # Uniform samples, remove dominant global camera transform before measuring residuals.
    # This is a conservative heuristic; cuts, lighting, moving backgrounds can mislead it.
    if not finite(start) or not finite(duration) or start<0 or not .5<=duration<=9: raise ValueError('invalid motion window')
    raw=ff('-ss',start,'-i',path,'-t',duration,'-an','-vf','fps=6,scale=136:240,format=bgr24','-f','rawvideo','-')
    frames=np.frombuffer(raw,dtype=np.uint8).reshape(-1,240,136,3)
    rates=[]; global_ok=0
    for a,b in zip(frames,frames[1:]):
        ag=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY); bg=cv2.cvtColor(b,cv2.COLOR_BGR2GRAY)
        p=cv2.goodFeaturesToTrack(ag,maxCorners=160,qualityLevel=.02,minDistance=4)
        warp=a
        if p is not None and len(p)>=8:
            q,st,_=cv2.calcOpticalFlowPyrLK(ag,bg,p,None,winSize=(19,19),maxLevel=2)
            if q is not None and st is not None and int(st.sum())>=8:
                keep=st.reshape(-1)==1
                m,ins=cv2.estimateAffinePartial2D(p[keep],q[keep],method=cv2.RANSAC,ransacReprojThreshold=1.3)
                if m is not None and ins is not None and float(ins.mean())>=.55:
                    warp=cv2.warpAffine(a,m,(136,240),borderMode=cv2.BORDER_REFLECT); global_ok+=1
        x=cv2.GaussianBlur(warp,(3,3),0).astype(np.int16); y=cv2.GaussianBlur(b,(3,3),0).astype(np.int16)
        d=np.max(np.abs(x-y),axis=2)[12:-12,8:-8]
        # Suppress whole-frame exposure changes and compression artifacts.
        d=np.maximum(d-np.median(d),0)
        rates.append(float((d>22).mean()))
    active=sum(v>=.007 for v in rates)/max(1,len(rates))
    return {'pass':bool(len(rates)>=3 and active>=.4),'samples':int(len(frames)),'active_pair_fraction':round(active,4),'median_residual_fraction':round(float(np.median(rates)) if rates else 0,4),'global_transform_pairs':global_ok,'method':'sampled residual after camera stabilization; not semantic proof'}

def generation_route(provider,max_usd=0,max_credits=0):
    kind=provider.get('kind')
    if kind=='remote_model':
        c,u=provider.get('credits'),provider.get('usd')
        if not provider.get('verified_quote') or not finite(c) or not finite(u) or c<0 or u<0 or c>max_credits or u>max_usd:
            return {'status':'BLOCKED','reason':'missing verified price or exceeds approved budget'}
        if provider.get('ready') is not True: return {'status':'BLOCKED','reason':'provider not verified ready'}
    elif kind not in {'local_worker','provided_footage','licensed_stock','procedural_animation'} or provider.get('ready') is not True:
        return {'status':'BLOCKED','reason':'motion source unavailable'}
    return {'status':'AVAILABLE','kind':kind,'note':'route eligibility only; generation and visual review still required'}

def preflight(plan,root):
    issues=[]; metrics=[]
    def issue(code,shot=None,detail=''): issues.append({'code':code,'shot':shot,'detail':detail})
    def result(): return {'status':'REJECTED' if issues else 'PASS','codes':sorted(set(x['code'] for x in issues)),'issues':issues,'motion':metrics,'plan_sha256':plan_sha(plan),'scope':'pre-render editorial evidence and motion; final review still required'}
    if not isinstance(plan,dict): raise ValueError('plan object required')
    if plan.get('mode')!='narrative' or plan.get('format') not in SIZES: issue('INVALID_PROFILE')
    duration=plan.get('duration'); offset=plan.get('audio_start',0)
    if not finite(duration) or not 1<=duration<=90 or not finite(offset) or offset<0: issue('INVALID_TIMELINE'); return result()
    music=None
    try:
        music=asset(root,plan.get('audio'),AUDIO)
        if sha(music)!=plan.get('audio_sha256'): issue('AUDIO_HASH_MISMATCH')
        p=probe(music)
        if not any(x.get('codec_type')=='audio' for x in p['streams']) or float(p['format']['duration'])+0.05<offset+duration: issue('AUDIO_TOO_SHORT')
    except Exception as e: issue('AUDIO_UNAVAILABLE',detail=str(e))
    lyrics=plan.get('lyrics') or {}; lines=lyrics.get('lines') or []; line_map={}
    if lyrics.get('alignment_mode') in {'duration_fallback','estimated','uniform'} or lyrics.get('asr_words_found')==0 or lyrics.get('status')!='verified' or lyrics.get('audio_sha256')!=plan.get('audio_sha256') or not nonempty(lyrics.get('source')) or not nonempty(lyrics.get('reviewed_by')) or not isinstance(lines,list) or not lines: issue('LYRICS_UNVERIFIED')
    for l in lines if isinstance(lines,list) else []:
        if not isinstance(l,dict) or not nonempty(l.get('id')) or l['id'] in line_map or not nonempty(l.get('text')) or not finite(l.get('start')) or not finite(l.get('end')) or not 0<=l['start']<l['end']<=duration+.05:
            issue('INVALID_LYRIC_CUE'); continue
        line_map[l['id']]=l
    shots=plan.get('shots')
    if not isinstance(shots,list) or not 2<=len(shots)<=60 or any(not isinstance(s,dict) for s in shots): issue('INVALID_SHOTS');return result()
    if shots[0].get('stage')!='hook' or shots[-1].get('stage')!='resolution': issue('MISSING_STORY_ARC')
    bible=plan.get('character_bible') or {}; used=[]; seen=set(); covered=set(); prev=0
    for i,s in enumerate(shots):
        sid=s.get('id'); a=s.get('start'); b=s.get('end'); ss=s.get('source_start'); review=s.get('review') or {}
        if not nonempty(sid) or sid in seen: issue('DUPLICATE_SHOT',sid)
        seen.add(sid)
        if not finite(a) or not finite(b) or abs(a-prev)>.05 or not .5<=b-a<=9 or b>duration+.05:
            issue('INVALID_SHOT_TIMING',sid); continue
        if i==0 and b-a>3.5: issue('SLOW_HOOK',sid)
        if b-a>8: issue('SHOT_TOO_LONG',sid)
        prev=b; length=b-a
        if s.get('stage') not in {'hook','development','turn','resolution'} or not nonempty(s.get('meaning')): issue('MISSING_SHOT_PURPOSE',sid)
        ids=s.get('lyric_ids') or []
        if not isinstance(ids,list) or any(not isinstance(x,str) for x in ids): issue('INVALID_LYRIC_LINK',sid); ids=[]
        if not ids and not nonempty(s.get('instrumental_reason')): issue('MISSING_LYRIC_LINK',sid)
        for lid in ids:
            l=line_map.get(lid)
            if l is None or min(b,l['end'])-max(a,l['start'])<=0: issue('LYRIC_TIME_MISMATCH',sid,lid)
            else: covered.add(lid)
        tags=s.get('required_tags')
        if not isinstance(tags,list) or not tags or any(not nonempty(x) for x in tags): issue('MISSING_ACTION_REQUIREMENTS',sid); tags=[]
        matched=review.get('matched_tags') or []
        if not isinstance(matched,list) or any(not isinstance(x,str) for x in matched) or not set(tags)<=set(matched): issue('SEMANTIC_MISMATCH',sid)
        if not nonempty(review.get('reviewed_by')) or not nonempty(review.get('observation')): issue('UNREVIEWED_SOURCE',sid)
        if review.get('framing_ok') is not True: issue('FRAMING_REJECTED',sid)
        if review.get('subject_motion') is not True: issue('SUBJECT_MOTION_UNCONFIRMED',sid)
        ch=s.get('character_id')
        if ch is not None and (not isinstance(ch,str) or ch not in bible or review.get('character_id')!=ch): issue('CHARACTER_MISMATCH',sid)
        if not nonempty(review.get('rights')): issue('RIGHTS_UNVERIFIED',sid)
        if s.get('source_kind') not in {'footage','generated_video','animation'}: issue('NOT_MOTION_SOURCE',sid);continue
        if not finite(ss) or ss<0: issue('INVALID_SOURCE_WINDOW',sid);continue
        try:
            f=asset(root,s.get('source'),VIDEO); h=sha(f); meta=probe(f); end=ss+length
            if not any(x.get('codec_type')=='video' for x in meta['streams']) or float(meta['format']['duration'])+.05<end: issue('SOURCE_TOO_SHORT',sid);continue
            if h!=review.get('sha256') or not finite(review.get('source_start')) or not finite(review.get('source_end')) or abs(ss-review['source_start'])>.05 or abs(end-review['source_end'])>.05: issue('STALE_REVIEW',sid)
            if any(h==hh and min(end,ee)-max(ss,aa)>.05 for hh,aa,ee in used): issue('REUSED_FOOTAGE',sid)
            used.append((h,ss,end)); m=motion(f,ss,length);metrics.append({'shot':sid,**m})
            if not m['pass']: issue('NO_VERIFIED_RESIDUAL_MOTION',sid)
        except Exception as e: issue('SOURCE_UNAVAILABLE',sid,str(e))
    if abs(prev-duration)>.05: issue('TIMELINE_NOT_COVERED')
    if set(line_map)-covered: issue('UNCOVERED_LYRICS',detail=','.join(sorted(set(line_map)-covered)))
    return result()

def render_preview(plan,root,out,preview=True):
    check=preflight(plan,root)
    if check['status']!='PASS': raise ValueError('PREVIEW BLOCKED: '+','.join(check['codes']))
    out=pathlib.Path(out).resolve()
    if out.exists() or out.suffix.lower()!='.mp4': raise ValueError('fresh MP4 required')
    w,h=SIZES[plan['format']]
    if preview: w//=2;h//=2
    with tempfile.TemporaryDirectory(prefix='film-gate-') as t:
        t=pathlib.Path(t); clips=[]
        for i,s in enumerate(plan['shots']):
            p=t/f'{i:03}.mp4'; length=s['end']-s['start']; src=asset(root,s['source'],VIDEO)
            # Exact source window; fill canvas with center crop, no blurred padding or source loops.
            ff('-y','-ss',s['source_start'],'-i',src,'-t',length,'-an','-vf',f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=24','-c:v','libx264','-threads','2','-preset','veryfast','-crf','20','-pix_fmt','yuv420p',p);clips.append(p)
        lst=t/'concat.txt';lst.write_text(''.join(f"file '{p.name}'\n" for p in clips))
        temp=t/'preview.mp4'; music=asset(root,plan['audio'],AUDIO)
        ff('-y','-f','concat','-safe','1','-i',lst,'-ss',plan.get('audio_start',0),'-i',music,'-map','0:v:0','-map','1:a:0','-t',plan['duration'],'-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-movflags','+faststart',temp)
        ff('-xerror','-i',temp,'-f','null','-'); out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(temp,out)
    return {'status':'PREVIEW_ONLY','video_sha256':sha(out),'plan_sha256':plan_sha(plan),'path':str(out)}

def audio_match(a,b,start,duration):
    def pcm(p,s): return np.frombuffer(ff('-ss',s,'-i',p,'-t',duration,'-vn','-ac','1','-ar','8000','-f','f32le','-'),dtype='<f4').astype(np.float64)
    x,y=pcm(a,start),pcm(b,0); n=min(len(x),len(y)); n=min(n,8000*90)
    if n<4000:return 0.
    x,y=x[:n],y[:n]; vals=[]
    for k in range(-240,241,8):
        xx,yy=(x[k:],y[:n-k]) if k>0 else ((x[:n+k],y[-k:]) if k<0 else (x,y))
        xx=xx-xx.mean();yy=yy-yy.mean(); denom=np.linalg.norm(xx)*np.linalg.norm(yy)
        vals.append(float(np.dot(xx,yy)/denom) if denom>1e-8 else 0.)
    return max(vals)

def final_review(plan,root,video,review):
    pre=preflight(plan,root); codes=list(pre['codes']); details=[]; video=pathlib.Path(video).resolve()
    if not isinstance(review,dict): review={}
    if review.get('video_sha256')!=sha(video) or review.get('plan_sha256')!=plan_sha(plan) or not nonempty(review.get('reviewed_by')): codes.append('FINAL_REVIEW_MISSING_OR_STALE')
    rshots=review.get('shots') or []; byid={x.get('id'):x for x in rshots if isinstance(x,dict)} if isinstance(rshots,list) else {}
    if len(byid)!=len(plan.get('shots',[])): codes.append('FINAL_SHOT_REVIEW_INCOMPLETE')
    for s in plan.get('shots',[]):
        rr=byid.get(s.get('id'),{}); scores=rr.get('scores') or {}
        if not nonempty(rr.get('observation')) or any(not finite(scores.get(k)) or not 4<=scores[k]<=5 for k in SCORES): codes.append('CREATIVE_REVIEW_FAILED');details.append(s.get('id'))
    corr=0.; dimensions=None
    try:
        p=probe(video); v=next(x for x in p['streams'] if x['codec_type']=='video'); dimensions=[v['width'],v['height']]; want=SIZES[plan['format']]
        if tuple(dimensions) not in {want,(want[0]//2,want[1]//2)} or v.get('codec_name')!='h264':codes.append('FINAL_FORMAT_MISMATCH')
        if abs(float(p['format']['duration'])-plan['duration'])>.16:codes.append('FINAL_DURATION_MISMATCH')
        ff('-xerror','-i',video,'-f','null','-')
        corr=audio_match(asset(root,plan['audio'],AUDIO),video,plan.get('audio_start',0),plan['duration'])
        if corr<.96: codes.append('WRONG_OR_DESYNCED_AUDIO')
        for s in plan['shots']:
            if not motion(video,s['start'],s['end']-s['start'])['pass']:codes.append('FINAL_MOTION_FAILED')
    except Exception as e:codes.append('FINAL_TECHNICAL_ERROR');details.append(str(e))
    return {'status':'REJECTED' if codes else 'PASS','codes':sorted(set(codes)),'details':details,'audio_similarity':round(corr,5),'dimensions':dimensions,'video_sha256':sha(video),'plan_sha256':plan_sha(plan),'scope':'technical checks plus provided independent creative review; not automatic understanding'}

def main():
    ap=argparse.ArgumentParser();sub=ap.add_subparsers(dest='cmd',required=True)
    for name in ('preflight','preview','final-review'):
        a=sub.add_parser(name);a.add_argument('plan');a.add_argument('assets')
        if name!='preflight':a.add_argument('video')
        if name=='preview':a.add_argument('--full',action='store_true')
        if name=='final-review':a.add_argument('review')
    a=ap.parse_args();p=json.loads(pathlib.Path(a.plan).read_text(encoding='utf-8'))
    if a.cmd=='preflight':r=preflight(p,a.assets)
    elif a.cmd=='preview':r=render_preview(p,a.assets,a.video,not a.full)
    else:r=final_review(p,a.assets,a.video,json.loads(pathlib.Path(a.review).read_text(encoding='utf-8')))
    print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['status']=='REJECTED' else 0)
if __name__=='__main__':main()
