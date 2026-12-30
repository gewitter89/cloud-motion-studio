"""CPU-only rotating 3D cube intro; projected mesh, face depth and directional shading."""
import math, pathlib, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def render(out):
    out=pathlib.Path(out).resolve()
    if out.exists(): raise FileExistsError(out)
    w,h,fps=540,960,30
    bg=Image.new('RGB',(w,h)); d=ImageDraw.Draw(bg)
    for y in range(h):
        t=y/h; d.line((0,y,w,y),fill=(int(13+8*t),int(25+15*t),int(43+18*t)))
    font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',42)
    small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',19)
    verts=np.array([[-1,-1,-1],[1,-1,-1],[1,1,-1],[-1,1,-1],[-1,-1,1],[1,-1,1],[1,1,1],[-1,1,1]],dtype=float)
    faces=[[0,3,2,1],[4,5,6,7],[0,1,5,4],[3,7,6,2],[0,4,7,3],[1,2,6,5]]
    light=np.array([-.4,-.6,-1.]);light/=np.linalg.norm(light)
    with subprocess.Popen(['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-c:v','libx264','-threads','2','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE) as proc:
        for i in range(120):
            t=i/fps; a=t*1.7; b=.45+.2*math.sin(t*2)
            Ry=np.array([[math.cos(a),0,math.sin(a)],[0,1,0],[-math.sin(a),0,math.cos(a)]])
            Rx=np.array([[1,0,0],[0,math.cos(b),-math.sin(b)],[0,math.sin(b),math.cos(b)]])
            q=verts@Ry.T@Rx.T; p=q[:,:2]*(460/(q[:,2:]+5)); p+=np.array([w/2,h*.41])
            im=bg.copy(); draw=ImageDraw.Draw(im)
            for k in range(6):
                rad=120+k*22; draw.ellipse((w/2-rad,h*.41-rad,w/2+rad,h*.41+rad),outline=(27,53,73),width=1)
            for f in sorted(faces,key=lambda f:float(q[f,2].mean()),reverse=True):
                v=q[f]; n=np.cross(v[1]-v[0],v[2]-v[0]); n/=np.linalg.norm(n)
                shade=max(0,float(n@light)); color=tuple(int(c*(.38+.62*shade)) for c in (53,218,196))
                pts=[tuple(p[j]) for j in f]; draw.polygon(pts,fill=color); draw.line(pts+[pts[0]],fill=(155,245,232),width=2)
            draw.text((w/2,h*.72),'NAUM',font=font,fill='white',anchor='mm'); draw.text((w/2,h*.78),'VIDEO DIRECTOR  /  3D MOTION',font=small,fill=(126,221,211),anchor='mm')
            draw.rounded_rectangle((55,842,485,848),radius=3,fill=(42,67,83));draw.rounded_rectangle((55,842,55+430*(i+1)/120,848),radius=3,fill=(53,218,196))
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        if proc.wait()!=0: raise RuntimeError('Encoding failed')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(out),'-f','null','-'],check=True,timeout=60)
if __name__=='__main__': render(sys.argv[1])
