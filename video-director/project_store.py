"""Local trusted-worker project store; no network or arbitrary paths."""
import contextlib, io, json, os, pathlib, re, tempfile, uuid
from director_pro import export, num, karaoke_ass
from render import FORMATS, asset

ID=re.compile(r'[a-f0-9]{32}\Z')
class Store:
    def __init__(self, root):
        self.root=pathlib.Path(root).resolve(); self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
    def folder(self, project_id):
        if not isinstance(project_id,str) or not ID.fullmatch(project_id): raise ValueError('Invalid project ID')
        path=(self.root/project_id).resolve(strict=True)
        if path.parent!=self.root or not path.is_dir(): raise ValueError('Invalid project directory')
        return path
    def get(self, project_id):
        return json.loads((self.folder(project_id)/'project.json').read_text(encoding='utf-8'))
    def validate(self,spec,assets):
        if not isinstance(spec,dict) or spec.get('format') not in FORMATS: raise ValueError('Invalid format')
        scenes=spec.get('scenes'); total=0
        if not isinstance(scenes,list) or not 1<=len(scenes)<=30: raise ValueError('1–30 scenes')
        for s in scenes:
            total+=round(num(s['duration'],.5,30)*30)/30
            for key,n in [('title',72),('caption',160)]:
                if not isinstance(s.get(key,''),str) or len(s.get(key,''))>n: raise ValueError('Invalid text')
            if s.get('media'): asset(assets,s['media'],{'.mp4','.mov','.webm','.jpg','.jpeg','.png','.webp'})
        if total>180: raise ValueError('180 seconds maximum')
        num(spec.get('fade_seconds',0),0,1); num(spec.get('audio_gain_db',0),-18,6)
        if spec.get('audio'): asset(assets,spec['audio'],{'.mp3','.wav','.m4a','.flac','.ogg','.aac'})
        karaoke_ass(spec.get('karaoke',[]),*FORMATS[spec['format']],total)
    def write(self, path, obj):
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            json.dump(obj,f,ensure_ascii=False,indent=2); name=f.name
        os.replace(name,path)
    def create(self, spec):
        pid=uuid.uuid4().hex; path=self.root/pid; path.mkdir(mode=0o700); (path/'assets').mkdir(); (path/'outputs').mkdir()
        try: self.validate(spec,path/'assets')
        except Exception:
            (path/'assets').rmdir(); (path/'outputs').rmdir(); path.rmdir(); raise
        obj={'id':pid,'revision':1,'spec':spec}; self.write(path/'project.json',obj); return obj
    def list(self):
        return [self.get(p.name) for p in sorted(self.root.iterdir()) if ID.fullmatch(p.name) and p.is_dir() and not p.is_symlink() and (p/'project.json').is_file()][:100]
    def update(self,pid,expected_revision,spec):
        path=self.folder(pid); old=self.get(pid)
        if expected_revision!=old['revision']: raise ValueError('Revision conflict; reload project')
        self.validate(spec,path/'assets'); self.write(path/f"revision-{old['revision']}.json",old)
        obj={'id':pid,'revision':old['revision']+1,'spec':spec}; self.write(path/'project.json',obj); return obj
    def render(self,pid,expected_revision,preview=True):
        path=self.folder(pid); obj=self.get(pid)
        if obj['revision']!=expected_revision: raise ValueError('Revision conflict; reload project')
        self.validate(obj['spec'],path/'assets'); job=uuid.uuid4().hex; out=path/'outputs'/f'{job}.mp4'
        with contextlib.redirect_stdout(io.StringIO()): export(obj['spec'],path/'assets',out,preview)
        return {'project_id':pid,'revision':expected_revision,'artifact':out.name,'qa':json.loads(out.with_suffix('.qa.json').read_text())}
