import numpy as np, math, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W,H=1920,1080
FPS=24
DUR=[22.452833,22.284417,27.800208,20.137042,24.7265,30.158083,11.884417]
GAP=0.6
STARTS=[]; t=0
for d in DUR: STARTS.append(t); t+=d+GAP
TOTAL=t-GAP+2.0
print("total",TOTAL,STARTS)

FB="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(s,b=True): return ImageFont.truetype(FB if b else FR,s)

def clamp(x,a=0,b=1): return max(a,min(b,x))
def ease(x): x=clamp(x); return x*x*(3-2*x)
def lerp(a,b,x): return a+(b-a)*x
def mix(c1,c2,x): return tuple(int(lerp(c1[i],c2[i],x)) for i in range(3))

# ---------- 3D core ----------
class Cam:
    def __init__(self,pos,look,fov=55):
        self.pos=np.array(pos,float); self.look=np.array(look,float)
        f=self.look-self.pos; f/=np.linalg.norm(f)
        r=np.cross(f,[0,1,0]); r/=np.linalg.norm(r)
        u=np.cross(r,f)
        self.f,self.r,self.u=f,r,u
        self.fl=(H/2)/math.tan(math.radians(fov/2))
    def proj(self,p):
        d=np.array(p,float)-self.pos
        z=d@self.f
        if z<0.3: return None
        x=W/2+(d@self.r)*self.fl/z
        y=H/2-(d@self.u)*self.fl/z
        return (x,y,z)

FACES=[]
GROUND=[]
def face(verts,color,ground=False):
    (GROUND if ground else FACES).append((np.array(verts,float),color))
def box(c,s,color,ry=0):
    c=np.array(c,float); hx,hy,hz=[v/2 for v in s]
    pts=[]
    for x in(-hx,hx):
        for y in(-hy,hy):
            for z in(-hz,hz): pts.append([x,y,z])
    # index: x*4+y*2+z
    idx=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    R=np.array([[math.cos(ry),0,math.sin(ry)],[0,1,0],[-math.sin(ry),0,math.cos(ry)]])
    pts=[c+R@np.array(p) for p in pts]
    shades=[0.75,1.0,0.6,0.85,0.9,0.7]
    for k,ix in enumerate(idx):
        face([pts[i] for i in ix], tuple(int(min(255,v*shades[k])) for v in color))
def sphere(c,r,color,seg=10,rings=7,sy=1.0):
    c=np.array(c,float)
    for i in range(rings):
        th1=math.pi*i/rings; th2=math.pi*(i+1)/rings
        for j in range(seg):
            ph1=2*math.pi*j/seg; ph2=2*math.pi*(j+1)/seg
            def P(th,ph): return c+np.array([r*math.sin(th)*math.cos(ph),r*sy*math.cos(th),r*math.sin(th)*math.sin(ph)])
            sh=0.55+0.45*abs(math.cos(ph1+0.7))* (1-i/rings*0.4)
            face([P(th1,ph1),P(th1,ph2),P(th2,ph2),P(th2,ph1)],tuple(int(min(255,v*sh)) for v in color))
def cyl(p1,p2,r,color,seg=7):
    p1=np.array(p1,float); p2=np.array(p2,float); ax=p2-p1; ax/=np.linalg.norm(ax)
    a=np.array([0,1,0]) if abs(ax[1])<0.9 else np.array([1,0,0])
    u=np.cross(ax,a); u/=np.linalg.norm(u); v=np.cross(ax,u)
    for j in range(seg):
        a1=2*math.pi*j/seg; a2=2*math.pi*(j+1)/seg
        d1=u*math.cos(a1)+v*math.sin(a1); d2=u*math.cos(a2)+v*math.sin(a2)
        sh=0.6+0.4*abs(math.cos(a1))
        face([p1+d1*r,p1+d2*r,p2+d2*r,p2+d1*r],tuple(int(min(255,c*sh)) for c in color))
def cone(c,r,h,color,seg=10):
    c=np.array(c,float); apex=c+[0,h,0]
    for j in range(seg):
        a1=2*math.pi*j/seg; a2=2*math.pi*(j+1)/seg
        p1=c+[r*math.cos(a1),0,r*math.sin(a1)]; p2=c+[r*math.cos(a2),0,r*math.sin(a2)]
        sh=0.55+0.45*abs(math.cos(a1+0.6))
        face([p1,p2,apex],tuple(int(min(255,v*sh)) for v in color))

def render_faces(draw,cam):
    items=[]
    for verts,color,is_ground in [(v,c,True) for v,c in GROUND]+[(v,c,False) for v,c in FACES]:
        ps=[cam.proj(v) for v in verts]
        if any(p is None for p in ps): continue
        z=sum(p[2] for p in ps)/len(ps)
        if is_ground: z=999
        # fog
        fog=clamp((z-14)/22)*0.45
        col=mix(color,(16,22,38),fog)
        items.append((z,[(p[0],p[1]) for p in ps],col))
    items.sort(key=lambda x:-x[0])
    for z,poly,col in items:
        draw.polygon(poly,fill=col)

# ---------- characters ----------
AGENT_COLORS=[(20,184,166),(139,92,246),(245,158,11),(59,130,246),(236,72,153)]
AGENT_NAMES=["Device","Identity","Money","Memory","Arbiter"]
def character(pos,color,scale=1.0,walk=0,arm=0,hood=False,skin=(232,184,150),visor=True,face_dir=1):
    x,y,z=pos; s=scale
    bob=abs(math.sin(walk))*0.07*s if walk else 0
    hip=np.array([x,y+0.95*s+bob,z])
    # legs
    sw=math.sin(walk)*0.42*s if walk else 0.14*s
    cyl(hip+[-0.16*s,0,0],[x-0.18*s,y, z+sw],0.11*s,(38,42,58))
    cyl(hip+[0.16*s,0,0],[x+0.18*s,y, z-sw],0.11*s,(30,34,48))
    # body tapered box
    box([x,y+1.38*s+bob,z],[0.72*s,0.95*s,0.44*s],color)
    box([x,y+1.55*s+bob,z+0.24*s*face_dir],[0.4*s,0.34*s,0.05*s],mix(color,(255,255,255),0.35))
    # arms
    shL=np.array([x-0.42*s,y+1.72*s+bob,z]); shR=np.array([x+0.42*s,y+1.72*s+bob,z])
    raise_a=arm
    handL=shL+[-0.25*s,-0.62*s+raise_a*0.5*s,0.15*s]
    handR=shR+[0.25*s,-0.62*s+raise_a*1.05*s,0.3*s*face_dir]
    cyl(shL,handL,0.1*s,mix(color,(0,0,0),0.15)); cyl(shR,handR,0.1*s,mix(color,(0,0,0),0.15))
    sphere(handL,0.11*s,skin,seg=6,rings=4); sphere(handR,0.11*s,skin,seg=6,rings=4)
    # head
    hc=np.array([x,y+2.18*s+bob,z])
    sphere(hc,0.34*s,skin,seg=9,rings=6)
    if hood:
        cone([x,y+2.18*s+bob,z-0.05*s],0.46*s,0.75*s,(24,26,36),seg=11)
        box([x,y+2.2*s+bob,z+0.3*s],[0.5*s,0.16*s,0.06*s],(10,10,16))
        sphere([x-0.12*s,y+2.22*s+bob,z+0.34*s],0.045*s,(255,80,60),seg=6,rings=4)
        sphere([x+0.12*s,y+2.22*s+bob,z+0.34*s],0.045*s,(255,80,60),seg=6,rings=4)
    elif visor:
        box([x,y+2.26*s+bob,z+0.3*s],[0.52*s,0.15*s,0.06*s],(12,18,30))
        box([x,y+2.26*s+bob,z+0.34*s],[0.44*s,0.06*s,0.02*s],mix(color,(255,255,255),0.5))
        box([x,y+2.52*s+bob,z],[0.56*s,0.12*s,0.5*s],mix(color,(0,0,0),0.25))

def shadow(draw,cam,pos,r=0.7):
    p=cam.proj([pos[0],0.02,pos[2]])
    if not p: return
    rr=r*cam.fl/p[2]
    draw.ellipse([p[0]-rr,p[1]-rr*0.28,p[0]+rr,p[1]+rr*0.28],fill=(8,12,22))

def bank(dim=False):
    base=(52,64,92) if not dim else (40,46,62)
    box([0,0.25,-6],[11,0.5,4.5],mix(base,(0,0,0),0.2))
    box([0,2.2,-7.2],[9.5,3.6,1.2],base)
    for i,x in enumerate(np.linspace(-4,4,5)):
        cyl([x,0.5,-5.2],[x,3.9,-5.2],0.32,(196,204,220) if not dim else (120,128,145),seg=9)
        box([x,4.05,-5.2],[0.85,0.3,0.85],(220,226,238))
    # roof prism approx boxes
    box([0,4.55,-6.2],[10.6,0.55,3.6],(178,34,52) if not dim else (90,50,60))
    box([0,5.05,-6.2],[7.5,0.5,2.6],(198,44,62) if not dim else (100,55,65))
    # door + vault glow
    box([0,1.7,-6.55],[2.0,2.8,0.15],(14,20,34))
    box([0,1.7,-6.45],[1.5,2.3,0.1],(255,190,70))
    # money stacks
    for dx in(-0.45,0.45):
        box([dx,0.85,-5.9],[0.7,0.5,0.5],(46,160,90))
        box([dx,1.15,-5.9],[0.7,0.12,0.5],(240,220,120))

def ground(draw,cam):
    face([[-14,0,-13],[14,0,-13],[14,0,10],[-14,0,10]],(24,33,52),ground=True)
    for ix in range(-8,9):
        face([[ix*1.6-0.03,0.01,-13],[ix*1.6+0.03,0.01,-13],[ix*1.6+0.03,0.01,10],[ix*1.6-0.03,0.01,10]],(34,46,70),ground=True)
    for iz in range(-8,7):
        face([[-14,0.01,iz*1.6-0.03],[14,0.01,iz*1.6-0.03],[14,0.01,iz*1.6+0.03],[-14,0.01,iz*1.6+0.03]],(34,46,70),ground=True)

def orb(c,r,t,glow=True,dim=False):
    col=(90,95,110) if dim else (255,150,40)
    sphere(c,r,mix(col,(255,230,180),0.25) if glow else col,seg=12,rings=8)
    # orbiting rings as small spheres
    for k in range(3):
        for j in range(12):
            a=t*(0.7+k*0.25)+j*2*math.pi/12
            tilt=[0.5,-0.35,0.9][k]
            p=np.array(c)+np.array([math.cos(a)*r*1.45,math.sin(a)*r*0.55*tilt+math.sin(t+k)*0.05,math.sin(a)*r*1.45])
            sphere(p,0.055,(255,200,110) if not dim else (130,135,150),seg=6,rings=4)

def trail(points,t,color=(255,140,30),width=0.07,progress=1.0):
    n=max(2,int(len(points)*clamp(progress)))
    for i in range(n-1):
        cyl(points[i],points[i+1],width,color,seg=6)
    if n<len(points):
        sphere(points[n-1],0.16,(255,210,130),seg=8,rings=6)

def curve(p1,p2,lift=2.2,n=26):
    pts=[]
    for i in range(n+1):
        x=i/n
        p=lerp(np.array(p1,float),np.array(p2,float),x)
        p[1]+=math.sin(x*math.pi)*lift
        pts.append(p)
    return pts

def chip(pos,color,scale=1.0,check=False):
    box(pos,[0.62*scale,0.42*scale,0.08],color)
    box(np.array(pos)+[0,0,0.06],[0.44*scale,0.24*scale,0.03],(245,248,255))

# ---------- overlay text ----------
def text(draw,xy,s,f,fill=(255,255,255),anchor="la",stroke=2):
    draw.text(xy,s,font=f,fill=fill,anchor=anchor,stroke_width=stroke,stroke_fill=(8,10,18))
def panel(draw,boxxy,fill=(10,16,30),alpha=215):
    ov=Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(ov)
    d.rounded_rectangle(boxxy,radius=24,fill=fill+(alpha,),outline=(255,170,70,255),width=3)
    return ov
def score_card(img,title,big,sub,color):
    ov=panel(ImageDraw.Draw(img),[W-470,150,W-60,390])
    img.alpha_composite(ov); d=ImageDraw.Draw(img)
    text(d,(W-265,185),title,font(34 if len(title)<=18 else 27),fill=(200,215,240),anchor="ma",stroke=1)
    text(d,(W-265,235),big,font(92 if len(big)<=6 else 64),fill=color,anchor="ma")
    text(d,(W-265,340),sub,font(36 if len(sub)<=18 else 27),fill=(255,255,255),anchor="ma",stroke=1)
    return d
def title_bar(img,main,sub=None):
    d=ImageDraw.Draw(img)
    text(d,(60,48),main,font(64),fill=(255,255,255))
    if sub: text(d,(62,126),sub,font(36,False),fill=(255,205,130),stroke=1)
    return d

BG=Image.new("RGBA",(W,H),(13,19,34,255))
_bd=ImageDraw.Draw(BG)
for _y in range(H):
    _bd.line([(0,_y),(W,_y)],fill=mix((18,26,48),(8,12,24),_y/H)+(255,))
AGENT_POS=[(-5.2,0,-1.2),(-2.7,0,-2.0),(0,0,-2.5),(2.7,0,-2.0),(5.2,0,-1.2)]

def scene_at(t):
    for i in range(7):
        if t<STARTS[i]+DUR[i]+GAP: return i, clamp((t-STARTS[i])/DUR[i])
    return 6,1.0

def frame(t):
    global FACES,GROUND; FACES=[]; GROUND=[]
    si,p=scene_at(t)
    # background gradient
    img=BG.copy()
    d=ImageDraw.Draw(img)
    # stars/particles
    rng=np.random.RandomState(7)
    for i in range(90):
        x,y=rng.rand()*W,rng.rand()*620
        tw=0.5+0.5*math.sin(t*2+i)
        d.ellipse([x,y,x+3,y+3],fill=(255,220,170,int(60+120*tw)))
    # camera per scene
    ang=math.radians(lerp(-16,14,ease(p))) if si!=6 else math.radians(lerp(10,0,ease(p)))
    dist=15.5-2.2*math.sin(p*math.pi)
    if si==1: dist=14.5
    if si==5: dist=16.5
    cam=Cam([math.sin(ang)*dist,5.2+math.sin(p*math.pi)*0.8,math.cos(ang)*dist-1],[0,2.0,-3.2],fov=52)
    dim=(si==3)
    ground(d,cam); bank(dim=dim)
    # background city silhouettes + lamps for depth
    for bx,bh in [(-11,5),(-8.5,7),(8.5,6),(11,4.5),(-13,3.5),(13,6.5)]:
        box([bx,bh/2,-11],[2.2,bh,2],(24,34,58))
        for wy in range(1,int(bh)):
            box([bx-0.5,wy,-9.95],[0.35,0.35,0.06],(255,205,120))
            box([bx+0.5,wy+0.4,-9.95],[0.35,0.35,0.06],(170,215,255))
    for lx in(-7.5,7.5):
        cyl([lx,0,1.5],[lx,3.4,1.5],0.07,(60,70,95),seg=6)
        sphere([lx,3.6,1.5],0.24,(255,214,140),seg=9,rings=7)
    orb_c=np.array([0,6.3,-4.6])
    # shadows first (drawn on bg before faces; approx)
    shadows=[]
    # --- scene logic positions ---
    hacker=None; customer=None; victim=None; analyst=None
    agent_arm=[0]*5; agent_pos=[list(a) for a in AGENT_POS]
    gate=0; gate_color=(220,50,60); trail_prog=0; chips=[]
    if si==0:
        hx=lerp(-7.5,-1.6,ease(clamp(p*1.5))); hz=lerp(2.5,-3.4,ease(clamp(p*1.5)))
        hacker=([hx,0,hz], t*7 if p<0.66 else 0, 0.9 if p>0.7 else 0)
        victim=([2.2,0,-4.2],0,0)
        agent_arm=[ease(clamp((p-0.55)*3))]*5
        trail_prog=clamp((p-0.6)*2.5)
    elif si==1:
        hacker=([-1.6,0,-3.4],0,0.4)
        victim=([2.2,0,-4.2],0,0)
        for i in range(5):
            agent_arm[i]=1 if 0.08+i*0.13<p<0.75 else 0.25
        trail_prog=1
        for i in range(6):
            cp=clamp((p-0.35-i*0.07)*3)
            if cp>0:
                src=np.array([-1.6,2.4,-3.4])+np.array([(i-2.5)*0.35,0.3*math.sin(i),0])
                pos=lerp(src,orb_c,ease(cp)); pos[1]+=math.sin(cp*math.pi)*0.8
                chips.append((pos,AGENT_COLORS[i%5]))
    elif si==2:
        hx=lerp(7.5,1.7,ease(clamp(p*1.6))); hz=lerp(2.5,-3.2,ease(clamp(p*1.6)))
        hacker=([hx,0,hz],t*7 if p<0.62 else 0,0.9 if p>0.68 else 0)
        victim=([-2.4,0,-4.2],0,0)
        agent_arm=[ease(clamp((p-0.5)*3))]*5
        trail_prog=clamp((p-0.35)*2)
        gate=ease(clamp((p-0.72)*4))
        for i in range(6):
            if p>0.45+i*0.045:
                chips.append((np.array([(i-2.5)*1.15,4.35,-3.6]),(34,197,94)))
    elif si==3:
        hacker=([1.7,0,-3.2],0,0.9)
        victim=([-2.4,0,-4.2],0,0)
        agent_pos=[[-6.4,0,-0.6],[-3.4,0,-2.6],[0,0,-1.0],[3.4,0,-2.6],[6.4,0,-0.6]]
        for i,x in enumerate([-4.9,-1.7,1.7,4.9]):
            box([x,1.6,-1.6],[0.18,3.2,3.4],(70,80,105))
        trail_prog=clamp(p*1.4)
    elif si==4:
        if p<0.55:
            cx=lerp(-6.5,0.8,ease(clamp(p*2.2))); customer=([cx,0,-3.4],t*6 if p<0.45 else 0,0.2)
            gate=ease(clamp((p-0.3)*3)); gate_color=(34,197,94)
        else:
            customer=([0.8,0,-3.4],0,0.2)
            hacker=([3.4,0,-3.0],0,0.3)
            analyst=([-3.2,0,-1.6],0,0.8)
            gate=ease(clamp((p-0.62)*3)); gate_color=(245,158,11)
            for i in range(6):
                chips.append((np.array([(i-2.5)*1.15,4.35,-3.6]),(34,197,94) if i<3 else (100,110,130)))
        agent_arm=[0.3]*5
    elif si==5:
        analyst=([-6.6,0,-0.6],0,0.8); victim=([6.6,0,-0.6],0,0.3)
        agent_arm=[0.6]*5; trail_prog=1
    else:
        agent_pos=[[-6.2,0,-0.8],[-3.6,0,-1.8],[3.6,0,-1.8],[6.2,0,-0.8],[0,0,0.6]]
        hacker=([0,0,-4.4],0,0)
        agent_arm=[1]*5; trail_prog=1
        gate=1
    # trail under orb
    if trail_prog>0 and si!=3:
        trail(curve([-1.6,2.6,-3.4],orb_c,1.6),t,progress=trail_prog)
        if si in(2,5,6): trail(curve([1.7,2.6,-3.2],orb_c,1.6),t,progress=trail_prog)
    if si==3 and trail_prog>0:
        pts=curve([1.7,2.6,-3.2],[0,4.6,-4.2],1.0)
        trail(pts[:14],t,color=(120,125,140),progress=trail_prog)
    # gate bars in front of vault
    if gate>0:
        for i,x in enumerate(np.linspace(-1.5,1.5,7)):
            top=lerp(5.2,3.4,gate)
            cyl([x,top,-4.7],[x,top-3.1,-4.7],0.07,gate_color,seg=6)
        box([0,lerp(5.35,3.55,gate),-4.7],[3.6,0.28,0.22],gate_color)
    # orb + nodes scene6
    orb(orb_c,0.85+0.12*math.sin(t*2.4),t,dim=dim)
    node_labels=[]
    if si==5:
        labels=["Memory","Knowledge","Conversations","Artifacts","Tracing","Learning","Sharing"]
        for i,lab in enumerate(labels):
            a=t*0.45+i*2*math.pi/7
            pos=orb_c+np.array([math.cos(a)*4.8,math.sin(a)*1.7,math.sin(a)*1.2])
            sphere(pos,0.34,AGENT_COLORS[i%5],seg=10,rings=7)
            cyl(orb_c,pos,0.025,(255,180,90),seg=5)
            node_labels.append((pos,lab))
    for pos,col in chips: chip(pos,col)
    # characters
    for i,pos in enumerate(agent_pos):
        shadows.append(pos)
        character(pos,AGENT_COLORS[i],scale=1.02,walk=0,arm=agent_arm[i])
    if victim: shadows.append(victim[0]); character(victim[0],(96,165,250),scale=0.95,arm=victim[2],visor=False,skin=(198,138,96))
    if customer: shadows.append(customer[0]); character(customer[0],(52,199,123),scale=1.0,walk=customer[1],arm=customer[2],visor=False,skin=(232,184,150))
    if analyst: shadows.append(analyst[0]); character(analyst[0],(226,232,240),scale=1.05,arm=analyst[2],visor=False,skin=(160,105,70))
    if hacker:
        shadows.append(hacker[0])
        character(hacker[0],(28,30,42),scale=1.08,walk=hacker[1],arm=hacker[2],hood=True,skin=(210,165,130))
    # money bag near hacker scene0/2
    if hacker and si in(0,2):
        sphere(np.array(hacker[0])+[0.75,1.15,0.35],0.34,(46,160,90),seg=9,rings=7,sy=1.15)
    for s in shadows: shadow(d,cam,s,0.75)
    render_faces(d,cam)
    d=ImageDraw.Draw(img)
    bp=cam.proj([0,4.62,-4.35])
    if bp and si!=6: text(d,(bp[0],bp[1]),"B A N K",font(40),fill=(255,235,200),anchor="ma")
    # agent name labels scene2 (projected, small)
    if si==1:
        for i,pos in enumerate(agent_pos):
            pp=cam.proj([pos[0],3.05,pos[2]])
            if pp: text(d,(pp[0],pp[1]),AGENT_NAMES[i],font(30),fill=(255,255,255),anchor="ma")
    if si==5:
        for pos,lab in node_labels:
            pp=cam.proj(pos+[0,0.62,0])
            if pp: text(d,(pp[0],pp[1]),lab,font(32),fill=(255,230,190),anchor="ma")
    if si==2:
        for i in range(6):
            if p>0.45+i*0.045:
                pp=cam.proj([(i-2.5)*1.15,4.35,-3.5])
                if pp: text(d,(pp[0],pp[1]-8),"✓",font(44),fill=(20,90,45),anchor="ma",stroke=0)
    if si==4 and p>=0.55:
        for i in range(6):
            pp=cam.proj([(i-2.5)*1.15,4.35,-3.5])
            if pp: text(d,(pp[0],pp[1]-8),"✓" if i<3 else "?",font(40),fill=(20,90,45) if i<3 else (90,100,120),anchor="ma",stroke=0)
    # titles / cards
    if si==0:
        if p<0.28: title_bar(img,"HE RETURNED. THEY REMEMBERED.","Five agents. One shared memory.")
        elif p<0.68: title_bar(img,"DAY 0","He reaches for the money")
        else:
            title_bar(img,"DAY 0","Five agents are watching")
            score_card(img,"RISK","80.3","BLOCK",(255,90,80))
    elif si==1:
        title_bar(img,"FIVE AGENTS. ONE MEMORY.","Every clue saved in Meko")
        if p>0.72: score_card(img,"DAY 0 RESULT","80.3","BLOCKED",(255,90,80))
    elif si==2:
        title_bar(img,"DAY 23","New victim. New address. Same attacker.")
        if p>0.55: score_card(img,"SIGNS MATCHED","6 / 6","BLOCKED BEFORE PAYOUT",(255,90,80))
        if p>0.82:
            ov=panel(d,[60,790,760,880],fill=(8,60,44)); img.alpha_composite(ov); d=ImageDraw.Draw(img)
            text(d,(90,812),"✓  MEKO CLOUD LIVE-VERIFIED",font(40),fill=(140,255,200),stroke=1)
    elif si==3:
        title_bar(img,"WITHOUT MEMORY","Each agent works alone")
        if p>0.45: score_card(img,"SIGNS MATCHED","0 / 6","45.1 · ONLY ESCALATE",(255,190,80))
    elif si==4:
        if p<0.55:
            title_bar(img,"DAY 24 — REAL CUSTOMER","Memory also knows when not to block")
            if p>0.3: score_card(img,"RISK","13.8","ALLOWED",(90,255,160))
        else:
            title_bar(img,"ONLY 3 OF 6 MATCH","Partial proof gets a human, not a punishment")
            score_card(img,"RISK","50.9","HUMAN DECIDES",(255,190,80))
    elif si==5:
        title_bar(img,"ONE SHARED CONTEXT","Every decision can be replayed")
        if p>0.55: score_card(img,"SYNTHETIC TEST · 2,700","95% vs 0%","WITH MEMORY vs WITHOUT",(255,205,120))
    else:
        d=ImageDraw.Draw(img)
        text(d,(W/2,120),"AttackerTrail",font(120),fill=(255,255,255),anchor="ma")
        text(d,(W/2,262),"He returned. They remembered.",font(54),fill=(255,205,130),anchor="ma")
        text(d,(W/2,800),"github.com/alfrid420/attackertrail",font(48),fill=(160,225,255),anchor="ma")
        text(d,(W/2,868),"Run it:  python3 app.py",font(40,False),fill=(230,238,250),anchor="ma",stroke=1)
    # caption band
    d=ImageDraw.Draw(img)
    d.rectangle([0,H-118,W,H],fill=(5,8,16,235))
    d.line([(0,H-118),(W,H-118)],fill=(255,150,50),width=3)
    return img.convert("RGB")

if __name__=="__main__":
    import multiprocessing as mp
    total_frames=int(TOTAL*FPS)
    def job(rng):
        a,b=rng
        for f in range(a,b):
            out=f"frames/{f:05d}.jpg"
            if os.path.exists(out): continue
            frame(f/FPS).save(out,quality=90)
        return (a,b)
    if len(sys.argv)>1 and sys.argv[1]=="test":
        import time; st=time.time()
        for tt in [1,15,35,55,80,100,125,150,162]:
            frame(tt).save(f"test_{int(tt):03d}.jpg",quality=90)
        print("test frames",time.time()-st)
    else:
        chunks=[(i,min(total_frames,i+200)) for i in range(0,total_frames,200)]
        with mp.Pool(4) as pool:
            for r in pool.imap_unordered(job,chunks): print("done",r,flush=True)
        print("ALL",total_frames)
