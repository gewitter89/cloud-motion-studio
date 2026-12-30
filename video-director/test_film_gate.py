import copy, hashlib, json, pathlib, subprocess, tempfile, unittest
import cv2, numpy as np
import film_gate as f

class FilmGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); cls.root=pathlib.Path(cls.tmp.name)
        rng=np.random.default_rng(3); texture=rng.integers(30,200,(240,136),dtype=np.uint8)
        texture=cv2.cvtColor(texture,cv2.COLOR_GRAY2BGR)
        for kind in ('action','still','pan'):
            path=cls.root/(kind+'.mp4'); writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),24,(136,240))
            assert writer.isOpened()
            for i in range(72):
                fr=texture.copy()
                if kind=='action': cv2.rectangle(fr,(8+i,80),(40+i,132),(20,30,255),-1)
                elif kind=='pan': fr=cv2.warpAffine(fr,np.float32([[1,0,i*.35],[0,1,0]]),(136,240),borderMode=cv2.BORDER_REFLECT)
                writer.write(fr)
            writer.release()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','2','-y',str(cls.root/'music.wav')],check=True)
        def shot(i,stage):
            return {'id':str(i),'start':i,'end':i+1,'stage':stage,'meaning':'synthetic QA; red square moves','required_tags':['square_moves'],'source':'action.mp4','source_start':i,'source_kind':'animation','character_id':'square','lyric_ids':[str(i)],'review':{'sha256':f.sha(cls.root/'action.mp4'),'reviewed_by':'fixture reviewer','observation':'red square moves on a textured background','matched_tags':['square_moves'],'character_id':'square','subject_motion':True,'framing_ok':True,'source_start':i,'source_end':i+1,'rights':'original synthetic fixture'}}
        cls.plan={'mode':'narrative','format':'9:16','audio':'music.wav','audio_sha256':f.sha(cls.root/'music.wav'),'audio_start':0,'duration':2,'lyrics':{'status':'verified','source':'synthetic timing fixture, not an actual song','reviewed_by':'fixture reviewer','audio_sha256':f.sha(cls.root/'music.wav'),'lines':[{'id':str(i),'start':i,'end':i+1,'text':'synthetic cue'} for i in range(2)]},'character_bible':{'square':'same red square'},'shots':[shot(0,'hook'),shot(1,'resolution')]}
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def test_still_and_pan_fail(self):
        self.assertFalse(f.motion(self.root/'still.mp4',0,2)['pass'])
        self.assertFalse(f.motion(self.root/'pan.mp4',0,2)['pass'])
        self.assertTrue(f.motion(self.root/'action.mp4',0,2)['pass'])
    def test_missing_lyrics_block(self):
        p=copy.deepcopy(self.plan); p['lyrics']['status']='unverified'
        self.assertIn('LYRICS_UNVERIFIED',f.preflight(p,self.root)['codes'])
    def test_mismatch_and_bad_crop_block(self):
        p=copy.deepcopy(self.plan); p['shots'][0]['review']['matched_tags']=[];p['shots'][0]['review']['framing_ok']=False
        self.assertTrue({'SEMANTIC_MISMATCH','FRAMING_REJECTED'}<=set(f.preflight(p,self.root)['codes']))
    def test_wrong_character_and_stale_asset(self):
        p=copy.deepcopy(self.plan); p['shots'][0]['review']['character_id']='other';p['shots'][1]['review']['sha256']='0'*64
        self.assertTrue({'CHARACTER_MISMATCH','STALE_REVIEW'}<=set(f.preflight(p,self.root)['codes']))
    def test_image_and_reuse_block(self):
        p=copy.deepcopy(self.plan);p['shots'][0]['source_kind']='slideshow';p['shots'][1]['source_start']=0
        self.assertIn('NOT_MOTION_SOURCE',f.preflight(p,self.root)['codes'])
        p=copy.deepcopy(self.plan);p['shots'][1]['source_start']=0;p['shots'][1]['review']['source_start']=0;p['shots'][1]['review']['source_end']=1
        self.assertIn('REUSED_FOOTAGE',f.preflight(p,self.root)['codes'])
    def test_unreviewed_release_blocked(self):
        p=copy.deepcopy(self.plan);self.assertEqual(f.preflight(p,self.root)['status'],'PASS')
        out=self.root/'preview.mp4'; f.render_preview(p,self.root,out,preview=True)
        review={'reviewed_by':'fixture reviewer','video_sha256':f.sha(out),'plan_sha256':f.plan_sha(p),'shots':[{'id':s['id'],'observation':'red square visibly moving','scores':{k:5 for k in f.SCORES}} for s in p['shots']]}
        self.assertEqual(f.final_review(p,self.root,out,{})['status'],'REJECTED')
        self.assertEqual(f.final_review(p,self.root,out,review)['status'],'PASS')
        review['shots'][0]['scores']['meaning']=1
        self.assertEqual(f.final_review(p,self.root,out,review)['status'],'REJECTED')
        review['shots'][0]['scores']['meaning']=5;review['video_sha256']='0'*64
        self.assertEqual(f.final_review(p,self.root,out,review)['status'],'REJECTED')
    def test_fallback_timing_cannot_be_verified(self):
        p=copy.deepcopy(self.plan); p["lyrics"]["alignment_mode"]="duration_fallback"; p["lyrics"]["asr_words_found"]=0
        self.assertIn("LYRICS_UNVERIFIED",f.preflight(p,self.root)["codes"])
    def test_budget_gate(self):
        self.assertEqual(f.generation_route({'kind':'remote_model','credits':1,'usd':0,'verified_quote':True},0,0)['status'],'BLOCKED')
        self.assertEqual(f.generation_route({'kind':'remote_model','credits':0,'usd':0,'verified_quote':False},0,0)['status'],'BLOCKED')
        self.assertEqual(f.generation_route({'kind':'local_worker','ready':False},0,0)['status'],'BLOCKED')
        self.assertEqual(f.generation_route({'kind':'provided_footage','ready':True},0,0)['status'],'AVAILABLE')
if __name__=='__main__': unittest.main(verbosity=2)
