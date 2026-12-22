# Blender 內執行：髮片頭髮（髮旋＋分線流向、成束收尖、沿頭皮）。go(暫存資料夾)
import bpy,bmesh,numpy as np,math
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
ZE=1.5859;CY=.045;ip=np.interp
HL=([0,35,55,66,74,82,96,112,140,180],[.068,.066,.05,.02,-.012,.012,.026,-.012,-.05,-.06])      # 髮際線（離眼高）
def go(T,seed=3,part=-.030,M=1500,seg=15,name='H_hair',wk=1.0):   # M＝髮根數、seg＝每片段數（減面用）
    sc=bpy.data.scenes['HERO'];h=sc.objects['H_head'];me=h.data;bv=BVHTree.FromPolygons([v.co[:] for v in me.vertices],[p.vertices[:] for p in me.polygons]);R=np.random.default_rng(seed)
    C0=V((0,CY,ZE+.03));az=lambda p:math.degrees(math.atan2(p.x,p.y-CY))
    def surf(p):
        q,n,_,_=bv.find_nearest(p);return q,(n if n.dot(q-C0)>0 else -n)
    def zstop(a):       # 髮尾高度（a：0 正前、＋往人物右手 +X）
        b=abs(a)
        s=ip(b,[0,18,34,50,62,72,80,90,104,118,150,180],[.010,.006,.001,-.002,-.014,-.036,-.024,.012,.010,-.045,-.076,-.080])
        if -34<a<-6:s+=.020*math.exp(-((a+19)/9)**2)     # 分線下方露額頭
        return ZE+s
    def flow(p,n,root):
        a=az(p);cr=V((-.006,CY-.045,ZE+.115));rad=(p-cr)
        front=max(0,min(1,(root.y-(CY-.005))/.05));
        side=math.tanh((root.x-part-.004*math.sin(root.y*300))/.012)      # 分線兩側連續過渡：靠近分線的往前直落，越遠越往旁邊
        sw=V((side*(1.0 if side>0 else .8),.55+.35*(1-abs(side)),-.25))
        d=rad.normalized()*(1-front)+sw*front*1.5;low=max(0,min(1,(ZE+.075-p.z)/.06));d+=V((0,0,-1))*(.35+(1.5-.75*front)*low)
        d+=V((.35*(1-low*.6)*max(0,side)*front,0,0))
        ba=max(0,1-abs(abs(a)-85)/45);d+=V((0,-1,0))*ba*1.15*(1-front*.5)       # 兩側往後梳
        rr=rad.length
        if rr<.05:d=(d-n*d.dot(n));d+=n.cross(d)*(1.3*(1-rr/.05))      # 髮旋：打轉長出
        d-=n*d.dot(n);return d.normalized() if d.length>1e-6 else V((0,0,-1))
    def path(root,vol,step=.0075,dz=0,wv=0,ph=0):
        q,n=surf(root);p=q+n*.001;P=[p.copy()];N=[n.copy()];L=0;d=None
        for i in range(44):
            f=flow(p,n,root);d=f if d is None else (d*.62+f*.38).normalized();L+=step
            t=p+d*step;q,n2=surf(t);lift=vol*(1-math.exp(-L/.030));hang=max(0,min(1,(ZE+.055-t.z)/.05));lift*=1-.45*hang
            dist=(t-q).dot(n2);t=t+n2*(lift-dist)*.55 if dist<lift else t-n2*(dist-lift)*.12
            if wv:t+=n2.cross(d)*wv*math.sin(L*70+ph)*step
            p=t;n=n2;P.append(p.copy());N.append(n.copy())
            if p.z<zstop(az(p))+dz:break
        return P,N
    # 髮根：頭皮均勻散佈
    roots=[]
    ga=math.pi*(3-5**.5)
    for i in range(M):
        z=1-2*(i+.5)/M;r=(1-z*z)**.5;dr=V((r*math.cos(i*ga),r*math.sin(i*ga),z));hit=bv.ray_cast(C0+dr*.4,-dr)
        if hit[0] is None:continue
        q=hit[0]
        if q.z>ZE+ip(abs(az(q)),*HL)+.004:roots.append(q)
    R.shuffle(roots);print('髮根',len(roots))
    bm=bmesh.new();uv=bm.loops.layers.uv.new('UVMap');cl=bm.loops.layers.color.new('c');nrm=[]
    def card(P,N,w,tex,tone,roll,cup=.18):
        n=len(P);k=max(3 if n<10 else 5,min(seg,n));ix=np.linspace(0,n-1,k);pts=[P[int(i)].lerp(P[min(int(i)+1,n-1)],i-int(i)) for i in ix];ns=[N[int(round(i))] for i in ix];prev=None;u0=tex*.25
        for a in range(k):
            t=(pts[min(a+1,k-1)]-pts[max(a-1,0)]).normalized();s=t.cross(ns[a]).normalized();s=(s*math.cos(roll)+t.cross(s)*math.sin(roll)).normalized();v=a/(k-1);ww=w*(.55+.45*min(1,v/.25))*(1-.45*max(0,(v-.55)/.45));o=s.cross(t);o=o if o.dot(ns[a])>0 else -o
            row=[bm.verts.new(pts[a]-s*ww/2),bm.verts.new(pts[a]+o*ww*cup),bm.verts.new(pts[a]+s*ww/2)]
            for j,e in enumerate((-.45,0,.45)):nrm.append((ns[a]*.75+o*.4+s*e*.8+V((0,0,.25))).normalized())
            if prev:
                for j in(0,1):
                    f=bm.faces.new((prev[j],prev[j+1],row[j+1],row[j]));f.smooth=True
                    for l,(uu,vv) in zip(f.loops,((j,a-1),(j+1,a-1),(j+1,a),(j,a))):l[uv].uv=(u0+.006+uu*.119,.012+.970*vv/(k-1));l[cl]=(tone,vv/(k-1),0,1)
            prev=row
    nc=0;G=[]      # 髮束：每束一條導引線，尾端往導引線收
    for q in roots[:190]:
        P,N=path(q,.015*R.uniform(.7,1.35)+(.002 if q.z>ZE+.08 else 0),dz=R.normal(-.002,.015 if q.y>CY-.03 else .017),wv=R.normal(0,.12),ph=R.random()*6)
        if len(P)>5:G.append((q,P,N))
    def gather(q,P,k):
        g=min(G,key=lambda g:(g[0]-q).length_squared)[1];n=len(P);out=[]
        for a,p in enumerate(P):
            f=a/(n-1);x=f*(len(g)-1);i=int(x);t=g[i].lerp(g[min(i+1,len(g)-1)],x-i);out.append(p.lerp(t,k*f**1.4))
        return out
    for i,q in enumerate(roots):
        front=q.y>CY+.03;lay=i/len(roots)      # 前面＝底層、後面＝表層
        vol=.004+.0145*lay+(.002*lay if q.z>ZE+.09 else 0);dz=R.normal(.002,.010 if abs(az(q))<40 else .018)+(.012*(1-lay) if not front else .004*(1-lay));P,N=path(q,vol,dz=dz,wv=R.normal(0,.05),ph=R.random()*6)
        if len(P)<5:continue
        P=gather(q,P,(.45 if front else .25) if lay<.4 else R.uniform(.55,.92) if front else R.uniform(.30,.72))
        tone=.35+.5*R.random();w=wk*(.020 if lay<.45 else .0145)*R.uniform(.8,1.25);card(P,N,w,0 if lay<.3 else int(R.integers(0,2)) if lay<.6 else int(R.integers(1,3)),tone,R.normal(0,.22));nc+=1
        if lay>.62 and R.random()<.55:  # 表層細束：同一路徑、尾端岔開
            of=V(R.normal(0,.005,3));Q=[p+of*(a/len(P))**1.5+N[a]*.0018 for a,p in enumerate(P)];card(Q,N,w*.5,3 if R.random()<.5 else 2,tone+.1,R.normal(0,.4));nc+=1
    # 髮際線細毛：短、貼頭皮、稀疏，讓頭髮慢慢長出來，不是一條硬邊
    nb=0;MB=int(M*2.6)
    for i in range(MB):
        z=1-2*(i+.5)/MB;rr=(1-z*z)**.5;dr=V((rr*math.cos(i*ga+.7),rr*math.sin(i*ga+.7),z));hit=bv.ray_cast(C0+dr*.4,-dr)
        if hit[0] is None:continue
        q=hit[0];e=q.z-ZE-ip(abs(az(q)),*HL)
        if not -.007<e<.010 or R.random()>.75 or (abs(az(q))>78 and abs(az(q))<104 and abs(q.x)>.078):continue
        P,N=path(q,R.uniform(.0012,.004),step=.0032,dz=-.2,wv=R.normal(0,.2),ph=R.random()*6);n=int(R.integers(4,9)) if e>0 else int(R.integers(3,6));P,N=P[:n],N[:n]
        if len(P)>3:card(P,N,R.uniform(.006,.011),3,.3+.4*R.random(),R.normal(0,.3));nb+=1
    print('細毛',nb)
    o=sc.objects.get(name)
    if o:bpy.data.objects.remove(o,do_unlink=True)
    bm.verts.index_update();m2=bpy.data.meshes.new(name);bm.to_mesh(m2);bm.free();m2.normals_split_custom_set_from_vertices([n[:] for n in nrm]);o=bpy.data.objects.new(name,m2);sc.collection.objects.link(o)
    m=bpy.data.materials.get('H_hair')
    if m:bpy.data.materials.remove(m)
    m=bpy.data.materials.new('H_hair');m.use_nodes=True;nt=m.node_tree;b=next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED');im=bpy.data.images.get('hair_cards.png')
    if im:bpy.data.images.remove(im)
    x=nt.nodes.new('ShaderNodeTexImage');x.image=bpy.data.images.load(T+'/hair_cards.png');a=nt.nodes.new('ShaderNodeVertexColor');a.layer_name='c';s=nt.nodes.new('ShaderNodeSeparateColor');mu=nt.nodes.new('ShaderNodeMath');mu.operation='MULTIPLY';r=nt.nodes.new('ShaderNodeValToRGB');e=r.color_ramp.elements;e[0].color=(.0025,.0022,.0025,1);e[1].color=(.040,.035,.037,1);e[1].position=.85
    L=nt.links.new;L(a.outputs['Color'],s.inputs[0]);L(s.outputs[0],mu.inputs[0]);L(x.outputs['Color'],mu.inputs[1]);L(mu.outputs[0],r.inputs[0]);L(r.outputs[0],b.inputs['Base Color'])
    L(x.outputs['Alpha'],b.inputs['Alpha']);b.inputs['Roughness'].default_value=.5;b.inputs['Specular IOR Level'].default_value=.3;b.inputs['IOR'].default_value=1.18
    m2.materials.append(m);print('髮片',nc,'三角形',len(m2.polygons)*2)
