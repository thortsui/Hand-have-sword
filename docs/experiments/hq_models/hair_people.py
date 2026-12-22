# Blender 內執行：其他人物的頭髮、鬍子、辮子（髮片）。go(暫存資料夾, 人物編號, 畫質 'h'|'u')。頭在原點（還沒上移）
# 每人一種流向：03 長捲髮、04 蓬鬆短髮＋鬍子、05 瀏海＋側邊辮子＋小花、06 白髮往後梳＋白鬍子、13 平頭
import bpy,bmesh,numpy as np,math,json
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
CY=.045;ip=np.interp
def ss(x,a,b):t=max(0,min(1,(x-a)/(b-a)));return t*t*(3-2*t)
HL=([0,35,55,66,74,82,96,112,140,180],[.068,.066,.05,.02,-.012,.012,.026,-.012,-.05,-.06])
COL={'03':((.006,.0036,.003),(.105,.060,.042)),'04':((.0028,.0024,.0024),(.045,.038,.036)),'05':((.007,.0042,.003),(.095,.055,.036)),'06':((.42,.41,.39),(1,.985,.95)),'13':((.0025,.0022,.0025),(.036,.032,.034))}
def go(T,who,lv='u'):
    sc=bpy.data.scenes['HERO'];h=sc.objects['H_head'];me=h.data;C=json.load(open(T+'/head_cam.json'));ZE=C['zE'];zN,zL,zC=C['zk'][1:];bv=BVHTree.FromPolygons([v.co[:] for v in me.vertices],[p.vertices[:] for p in me.polygons]);R=np.random.default_rng(int(who));U=lv=='u'
    if who in('03','05'):HL[1][:5]=[.064,.058,.036,.006,-.012]      # 女性額角較圓、髮際線略低
    hup={'06':.014}.get(who,0);C0=V((0,CY,ZE+.03));az=lambda p:math.degrees(math.atan2(p.x,p.y-CY));part={'03':-.018,'05':-.004,'04':.02}.get(who,-.02);topz=max(v.co.z for v in me.vertices);cr=V((-.004,CY-.045,topz-.002));ga=math.pi*(3-5**.5)
    def surf(p):
        q,n,_,_=bv.find_nearest(p);n=n if n.length>.5 else V((0,0,1));return q,(n if n.dot(q-V((0,CY if q.z>ZE-.06 else .02,q.z)))>0 else -n)
    bm=bmesh.new();uv=bm.loops.layers.uv.new('UVMap');cl=bm.loops.layers.color.new('c');nrm=[]
    def card(P,N,w,tex,tone,roll,seg,cup=.18,taper=.45):
        n=len(P);k=max(3,min(seg,n));ix=np.linspace(0,n-1,k);pts=[P[int(i)].lerp(P[min(int(i)+1,n-1)],i-int(i)) for i in ix];ns=[N[int(round(i))] for i in ix];prev=None;u0=tex*.25
        for a in range(k):
            t=(pts[min(a+1,k-1)]-pts[max(a-1,0)]).normalized();s=t.cross(ns[a]).normalized();s=(s*math.cos(roll)+t.cross(s)*math.sin(roll)).normalized();v=a/(k-1);ww=w*(.55+.45*min(1,v/.25))*(1-taper*max(0,(v-.55)/.45));o=s.cross(t);o=o if o.dot(ns[a])>0 else -o
            row=[bm.verts.new(pts[a]-s*ww/2),bm.verts.new(pts[a]+o*ww*cup),bm.verts.new(pts[a]+s*ww/2)]
            for e in(-.45,0,.45):nrm.append((ns[a]*.75+o*.4+s*e*.8+V((0,0,.25))).normalized())
            if prev:
                for j in(0,1):
                    f=bm.faces.new((prev[j],prev[j+1],row[j+1],row[j]));f.smooth=True
                    for l,(uu,vv) in zip(f.loops,((j,a-1),(j+1,a-1),(j+1,a),(j,a))):l[uv].uv=(u0+.006+uu*.119,.012+.970*vv/(k-1));l[cl]=(tone,vv/(k-1),0,1)
            prev=row
    # ---- 各髮型：回傳（方向、長度 m、蓬度 m、波浪）
    ty=bv.ray_cast(V((.010,-.4,ZE-.092)),V((0,1,0)))[0].y;TIE=V((.010,ty-.011,ZE-.092))
    def style(p,n,root):
        a=az(p);b=abs(a);hi=ss(root.z,ZE+.03,ZE+.09);fr=ss(root.y,CY,CY+.05);sd=math.tanh((root.x-part)/.012);rad=(p-cr);r0=rad.length;rad=rad.normalized();low=ss(ZE+.075-p.z,0,.06)
        if who=='13':d=V((.25*math.sin(root.x*90),.9,-.10))*hi+V((0,-.25,-1))*(1-hi)+rad*.25+n*.30*hi;return d,.016+.021*hi-.006*fr*hi,.004+.011*hi,.25
        if who=='04':d=rad*(1-fr)+V((sd*.95,.30,.05))*fr+V((0,-.3,-1))*(.3+1.0*low)*(1-.45*fr*hi);return d,.058-.012*fr,.010+.012*hi,1.3
        if who=='06':d=V((.30*np.sign(root.x)*(1-hi),-1,.10*fr))*(.4+.6*max(fr,hi))+V((0,-.35,-1))*(.15+1.2*low)*(1-.6*fr);return d,.085-.03*(1-hi),.008+.012*hi,.7
        if who=='05' and fr>.55 and root.z>ZE+.012 and abs(root.x)<.078:   # 瀏海：中分薄瀏海往兩側落
            d=V((sd*(.42+.5*low),.45,-.35-1.0*low));return d,.078+.075*ss(abs(root.x),.028,.062),.010,.45
        if who=='05':
            d=(TIE-p).normalized()*(.35+1.3*ss((p-root).length,.01,.07))+V((sd*.75*fr,-.25,-.25*fr));return d,.32,.007+.007*hi,.15
        # 長髮：正面先沿髮際線往兩側走（切線方向），過了太陽穴才往下垂，不蓋臉
        pf=ss(62-b,0,34)*ss(p.y,CY,CY+.04);r2=math.radians(b);sg_=1 if root.x>part else -1;tn=V((sg_*max(.15,math.cos(r2)),-math.sin(r2)*.9,0));down=V((0,-.12,-1))*(.35+1.7*low)
        d=(rad*(1-fr)+down)*(1-pf)+(tn*1.25+V((0,0,-.30 if p.z>ZE+.075 else .10)))*pf+V((0,-1,0))*max(0,1-abs(b-80)/45)*.75*(1-low*.4);return d,.46,.006+.005*hi,.15+.95*ss(ZE+.02-p.z,0,.07)
    zend={'03':ZE-.315}.get(who)
    def path(root,step,dv=1,wm=1,ph=0,vs=1):
        q,n=surf(root);p=q+n*.0008;P=[p.copy()];N=[n.copy()];d=None;L=0;_,LL,vol,wv=style(root,n,root);LL*=dv
        while L<LL and len(P)<90:
            free=who=='03' and p.z<ZE-.045
            if free:      # 長髮離開頭以後自然垂下，碰到脖子肩膀就往外推
                ax=V((p.x,p.y-.015,0));m=ax.normalized() if ax.length>1e-5 else V((0,-1,0));w=wm*(.95 if who=='03' else wv);f=V((0,0,-1))+m*.10*ss(ZE-.10-p.z,0,.08)+V((m.y,-m.x,0))*.50*w*math.sin(L*48+ph)+m*.34*w*math.cos(L*48+ph);f=f.normalized();d=f if d is None else (d*.5+f*.5).normalized();d=(d+V(((1 if p.x>0 else -1)*.9*ss(.070-abs(p.x),0,.02)*ss(p.y,.05,.075),0,0))).normalized();t=p+d*step;q,n2=surf(t);dist=(t-q).dot(n2)
                if dist<.006*vs+.004 and (t-q).length<.03:t+=n2*(.006*vs+.004-dist)
                n2=(m*.8+n*.2).normalized()
            else:
                f,_,_,_=style(p,n,root);f=f-n*f.dot(n)*(.8 if who=='13' else 1)
                if (p-cr).length<.04 and who!='13':f+=n.cross(f)*.8
                f=f.normalized() if f.length>1e-6 else V((0,0,-1));d=f if d is None else (d*.6+f*.4).normalized();t=p+d*step;q,n2=surf(t);lift=vol*vs*(1-math.exp(-(L+step)/.026));dist=(t-q).dot(n2)
                t=t+n2*(lift-dist)*.6 if dist<lift else t-n2*(dist-lift)*.12
                if wv:t+=n2.cross(d)*wv*wm*.5*math.sin(L*75+ph)*step
            L+=step;p=t;n=n2;P.append(p.copy());N.append(n.copy())
            if who=='03' and p.z<zend+(dv-1)*.35:break
            if who=='05' and (p-TIE).length<.016:break
            if who=='06' and p.z<ZE-.075 or who=='04' and p.z<ZE-.070:break
        return P,N
    M={'03':1500,'04':1500,'05':1400,'06':1500,'13':2300}[who];M=int(M*(1 if U else .62));wk=1 if U else 1.27;sg={'03':16,'04':7,'05':11,'06':8,'13':4}[who];sg=sg if U else max(4,int(sg*.65));roots=[]
    for i in range(M):
        z=1-2*(i+.5)/M;r=(1-z*z)**.5;dr=V((r*math.cos(i*ga),r*math.sin(i*ga),z));q=bv.ray_cast(C0+dr*.4,-dr)[0]
        if q and q.z>ZE+hup*(abs(az(q))<70)+ip(abs(az(q)),*HL)+.003 and not(abs(q.x)>.079 and q.z<ZE+.022 and q.y>-.01):roots.append(q)
    R.shuffle(roots);nc=0;W={'03':.019,'04':.015,'05':.017,'06':.015,'13':.0105}[who]*wk;st={'13':.004}.get(who,.0075);G=[]
    for q in roots[:150]:
        P,N=path(q,st,dv=R.uniform(.88,1.1),wm=R.uniform(.7,1.3),ph=q.x*60+R.normal(0,.5),vs=R.uniform(.9,1.3) if who!='03' else 1)
        if len(P)>4:G.append((q,P))
    for i,q in enumerate(roots):
        lay=i/len(roots);fr=q.y>CY+.03;P,N=path(q,st,dv=R.uniform(.80,1.12) if who!='13' else R.uniform(.7,1.25),wm=R.uniform(.6,1.3),ph=q.x*60+R.normal(0,.6),vs=.35+.85*lay)
        if len(P)<4:continue
        k={'03':.80,'04':.72,'05':.25,'06':.5,'13':.25}[who]*R.uniform(.5,1.15)*(.5 if lay<.35 else 1);g=min(G,key=lambda g:(g[0]-q).length_squared)[1];n=len(P);O=[]
        for a,p in enumerate(P):f=a/(n-1);x=f*(len(g)-1);j=int(x);O.append(p.lerp(g[j].lerp(g[min(j+1,len(g)-1)],x-j),min(.95,k*f**1.3)))
        if who=='03' and any(p.y>.02 and abs(p.x)<.060 and p.z<ZE-.055 for p in O) or who=='05' and any(abs(p.x)>.074 and p.y>-.012 and ZE-.055<p.z<ZE+.012 for p in O) and q.y<CY+.03:continue      # 穿過脖子、壓在耳朵上的不要
        P=O;card(P,N,W*(1.15 if lay<.4 else .8)*R.uniform(.8,1.25),0 if lay<.3 or who=='13' and q.z<ZE+.06 else int(R.integers(0,2)) if lay<.6 else int(R.integers(1,3)),.32+.5*R.random(),R.normal(0,.22),sg);nc+=1
        if lay>.6 and R.random()<.5:of=V(R.normal(0,.006,3));card([p+of*(a/len(P))**1.5+N[a]*.0018 for a,p in enumerate(P)],N,W*.5,3 if R.random()<.5 else 2,.45+.5*R.random(),R.normal(0,.4),sg);nc+=1
    nb=0;MB=int(M*2.4)      # 髮際線細毛
    for i in range(MB):
        z=1-2*(i+.5)/MB;rr=(1-z*z)**.5;dr=V((rr*math.cos(i*ga+.7),rr*math.sin(i*ga+.7),z));q=bv.ray_cast(C0+dr*.4,-dr)[0]
        if q is None:continue
        b=abs(az(q));e=q.z-ZE-hup*(b<70)-ip(b,*HL)
        if not (-.0035 if who=='03' else -.007)<e<.009 or R.random()>.7 or(66<b<125 and abs(q.x)>.071):continue
        P,N=path(q,.0032,vs=.2);P,N=P[:int(R.integers(4,8))],N[:8]
        if len(P)>3:card(P,N[:len(P)],R.uniform(.006,.010),3,.3+.4*R.random(),R.normal(0,.3),3);nb+=1
    # ---- 鬍子
    if who in('04','06'):
        LB={'04':.014,'06':.024}[who];me.calc_loop_triangles();ar=[];TR=[]
        for t in me.loop_triangles:
            c=t.center
            if c.y>.01 and zC-.012<c.z<zN:ar.append(t.area);TR.append(t)
        ar=np.array(ar);nbd=int((2600 if U else 1500));nn=0
        for ti in R.choice(len(TR),nbd*4,p=ar/ar.sum()):
            t=TR[ti];w=R.dirichlet((1,1,1));p=sum((me.vertices[v].co*float(x) for v,x in zip(t.vertices,w)),V());q,n=surf(p+V((0,.002,0)));x=abs(p.x);mu=x<.034 and zL+.0045+.05*max(0,x-.02)<p.z<zN-.017 and p.y>.05;lipz=(x/.029)**2+((p.z-zL+.001)/.0118)**2<1
            line=ip(p.y,[.02,.045,.085,.12],[ZE-.012,ZE-.050,zL-.004,zL-.004]);ch=p.z<line+R.normal(0,.003) and p.z>ip(p.y,[.02,.05,.085,.115],[ZE-.078,ZE-.092,zC+.002,zC-.006])+R.normal(0,.002) and not(lipz) and n.z>-.75 and not(x<.024 and zL-.006<p.z)
            if who=='04' and ch and x>.030 and p.z>zL-.012:ch=R.random()<.8
            if not(mu or ch) or n.y<-.3:continue
            if nn>=nbd:break
            nn+=1;s=1 if p.x>0 else -1;d=V((s*(.95 if x>.004 else .3),.25,-.75)) if mu else V((s*.10,.32 if p.y>.08 else .08,-1));L=LB*(R.uniform(.55,.8) if mu else R.uniform(.6,1.2)*(1 if p.y>.075 else .62));P=[p.copy()];N=[n.copy()];d=(d-n*d.dot(n)*.75+n*.28).normalized();c=p.copy()
            for a in range(4):
                c=c+d*L/4;d=(d+V((-s*.05,.02,-.22))+V(R.normal(0,.10 if who=='04' else .07,3))).normalized();qq,m=surf(c)
                if (c-qq).dot(m)<.0015:c=qq+m*.0015
                P.append(c.copy());N.append(n.copy())
            card(P,N,(.0055 if mu else .0068)*wk*R.uniform(.7,1.3),int(R.integers(2,4)),.35+.5*R.random(),R.normal(0,.4),3,taper=.7)
        print('鬍子',nn)
    extra=[]
    if who=='05':      # 三股辮：從後頸繞到人物右肩前
        K=[TIE,V((.048,ty+.006,ZE-.116)),V((.082,-.004,ZE-.150)),V((.090,.050,ZE-.190)),V((.080,.082,ZE-.250)),V((.074,.090,ZE-.330)),V((.072,.088,ZE-.390))];ns=90 if U else 54
        def sp(t):
            x=t*(len(K)-1);i=min(int(x),len(K)-2);f=x-i;g=lambda j:K[max(0,min(len(K)-1,j))];a,b,c,e=g(i-1),g(i),g(i+1),g(i+2);return ((b*2)+(c-a)*f+(a*2-b*5+c*4-e)*f*f+(b*3-a-c*3+e)*f**3)*.5
        for s in range(3):
            prev=None;m=8
            for a in range(ns+1):
                t=a/ns;p=sp(t);tg=(sp(min(1,t+.01))-sp(max(0,t-.01))).normalized();o=V((p.x,p.y-.02,0)).normalized();sd=tg.cross(o).normalized();o=sd.cross(tg);ph=t*2*math.pi*6.5+s*2*math.pi/3;sz=(.0165-.0050*t)*(.8+.2*ss(t,0,.12));c=p+sd*math.sin(ph)*sz*.86+o*math.sin(2*ph)*sz*.44;dt=(sd*math.cos(ph)*sz*.86*41+o*2*math.cos(2*ph)*sz*.44*41+tg*.47).normalized();u=dt.cross(o).normalized();w=u.cross(dt)
                row=[]
                for j in range(m+1):
                    th=2*math.pi*j/m;nn=(u*math.cos(th)+w*math.sin(th));row.append(bm.verts.new(c+u*math.cos(th)*sz*.72+w*math.sin(th)*sz*.52));nrm.append(nn.normalized())
                if prev:
                    for j in range(m):
                        f=bm.faces.new((prev[j],prev[j+1],row[j+1],row[j]));f.smooth=True
                        for l,(uu,vv) in zip(f.loops,((j,a-1),(j+1,a-1),(j+1,a),(j,a))):l[uv].uv=(.07+uu/m*.11,.05+.20*abs((vv/7+s*.3)%2-1));l[cl]=(.30+.20*math.sin(uu/m*2*math.pi*2+s),.3,0,1)
                prev=row
        e=K[-1]      # 髮尾
        for i in range(46 if U else 26):
            d=V(R.normal(0,1,3))*.16+V((0,0,-1));P=[e+V(R.normal(0,.003,3))+V((0,0,.006))];
            for a in range(6):P.append(P[-1]+d.normalized()*.011);d+=V((-d.x*.12,-d.y*.12,-.05))
            card(P,[V((R.normal(),abs(R.normal())+.3,0)).normalized()]*7,.009,int(R.integers(1,4)),.4+.4*R.random(),R.random()*3,4)
        for i in range(60 if U else 30):      # 辮子外的細毛
            t=R.uniform(.05,.95);p=sp(t);o=V((p.x,p.y-.02,0)).normalized();d=(sp(min(1,t+.02))-p).normalized();P=[p+o*.012+V(R.normal(0,.006,3))]
            for a in range(4):P.append(P[-1]+(d+o*.25+V(R.normal(0,.2,3))).normalized()*.008)
            card(P,[o]*5,.007,3,.6,R.random(),3)
        fb=bmesh.new();fc=fb.loops.layers.color.new('c')      # 小花：兩側鬢邊
        for sx in(1,-1):
            for i in range(9 if U else 7):
                t=i/8;q,n=surf(V((sx*.09,CY+.012-.055*t+R.normal(0,.007),ZE+.072-.055*t+R.normal(0,.009))));c=q+n*.019;up=n.orthogonal().normalized();si=n.cross(up);r=R.uniform(.0085,.0125);ph=R.random()*6;pk=R.uniform(.75,1)
                for a in range(5):
                    th=ph+a*2*math.pi/5;ax=up*math.cos(th)+si*math.sin(th);bx=n.cross(ax);vs=[fb.verts.new(c+ax*r*x+bx*r*y+n*r*zz) for x,y,zz in((.10,0,0),(.55,.36,.16),(.98,.17,.30),(.90,0,.24),(.98,-.17,.30),(.55,-.36,.16),(.55,0,.05))]
                    for tr in((0,1,6),(1,2,3,6),(6,3,4,5),(0,6,5)):
                        f=fb.faces.new([vs[j] for j in tr]);f.smooth=True
                        for l,j in zip(f.loops,tr):l[fc]=(.86*pk,.60*pk,.74*pk,1) if j else (.62,.25,.42,1)
                ct=[fb.verts.new(c+(up*math.cos(k)+si*math.sin(k))*r*.17+n*r*.18) for k in np.linspace(0,2*math.pi,6,endpoint=False)];f=fb.faces.new(ct)
                for l in f.loops:l[fc]=(.9,.62,.12,1)
        extra.append(('Hh_flower',fb))
        rb=bmesh.new();rc=rb.loops.layers.color.new('c');bmesh.ops.create_cone(rb,cap_ends=True,segments=14,radius1=.0105,radius2=.0100,depth=.012);[setattr(v,'co',v.co+e+V((0,0,.010))) for v in rb.verts]
        for f in rb.faces:
            f.smooth=True
            for l in f.loops:l[rc]=(.10,.035,.02,1)
        extra.append(('Hh_tie',rb))
    name='Hh_'+lv
    for nm in [name]+[e[0] for e in extra]:
        o=sc.objects.get(nm)
        if o:bpy.data.objects.remove(o,do_unlink=True)
    bm.verts.index_update();m2=bpy.data.meshes.new(name);bm.to_mesh(m2);bm.free();m2.normals_split_custom_set_from_vertices([n[:] for n in nrm]);o=bpy.data.objects.new(name,m2);sc.collection.objects.link(o)
    m=bpy.data.materials.new('H_hair_'+who);m.use_nodes=True;nt=m.node_tree;b=next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED');x=nt.nodes.new('ShaderNodeTexImage');x.image=bpy.data.images.load(T+'/hair_cards.png');a=nt.nodes.new('ShaderNodeVertexColor');a.layer_name='c';s=nt.nodes.new('ShaderNodeSeparateColor');mu=nt.nodes.new('ShaderNodeMath');mu.operation='MULTIPLY';r=nt.nodes.new('ShaderNodeValToRGB');e=r.color_ramp.elements;e[0].color=(*COL[who][0],1);e[1].color=(*COL[who][1],1);e[1].position=.85;K=nt.links.new
    K(a.outputs['Color'],s.inputs[0]);K(s.outputs[0],mu.inputs[0]);K(x.outputs['Color'],mu.inputs[1]);K(mu.outputs[0],r.inputs[0]);K(r.outputs[0],b.inputs['Base Color']);K(x.outputs['Alpha'],b.inputs['Alpha']);b.inputs['Roughness'].default_value=.5;b.inputs['Specular IOR Level'].default_value=.3;b.inputs['IOR'].default_value=1.18;m2.materials.append(m)
    for nm,fb in extra:
        fm=bpy.data.meshes.new(nm);fb.to_mesh(fm);fb.free();fo=bpy.data.objects.new(nm,fm);sc.collection.objects.link(fo);vm=bpy.data.materials.get('H_vcol') or bpy.data.materials.new('H_vcol');vm.use_nodes=True;vb=next(n for n in vm.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        if not vb.inputs['Base Color'].is_linked:va=vm.node_tree.nodes.new('ShaderNodeVertexColor');va.layer_name='c';vm.node_tree.links.new(va.outputs['Color'],vb.inputs['Base Color'])
        vb.inputs['Roughness'].default_value=.6;fm.materials.append(vm)
    if who=='06':glasses(sc,bv,ZE,C)
    print('髮片',nc,'細毛',nb,'三角形',len(m2.polygons)*2)
def glasses(sc,bv,ZE,C):      # 工匠的圓框眼鏡：半徑由概念圖量（58 px × 比例）
    s=C['s'];o=sc.objects.get('Hh_glasses')
    if o:bpy.data.objects.remove(o,do_unlink=True)
    bm=bmesh.new();r=.0197;yf=max(bv.ray_cast(V((x,.4,ZE-.008)),V((0,-1,0)))[0].y for x in(.012,.03,-.03,.048))+.009;cz=ZE-.007
    def tube(P,rad,close=False,m=7):
        n=len(P);rows=[]
        for i,p in enumerate(P):
            t=(P[(i+1)%n]-P[i-1]) if close else (P[min(i+1,n-1)]-P[max(i-1,0)]);t.normalize();u=t.cross(V((0,1,.01)) if abs(t.y)<.9 else V((0,0,1))).normalized();w=t.cross(u);rows.append([bm.verts.new(p+(u*math.cos(a)+w*math.sin(a))*rad) for a in np.linspace(0,2*math.pi,m,endpoint=False)])
        for i in range(n if close else n-1):
            for j in range(m):f=bm.faces.new((rows[i][j],rows[i][(j+1)%m],rows[(i+1)%n][(j+1)%m],rows[(i+1)%n][j]));f.smooth=True
    for sx in(1,-1):
        cx=sx*.0305;tube([V((cx+r*math.cos(a),yf-.10*abs(cx+r*math.cos(a))*.6,cz+r*math.sin(a))) for a in np.linspace(0,2*math.pi,36,endpoint=False)],.0012,True)
        a=V((sx*(.0305+r),yf-.004,cz+.004));e=V((sx*.079,.028,ZE+.004));tube([a,V((sx*.066,yf-.008,cz+.005)),V((sx*.076,.065,ZE+.002)),e,V((sx*.081,.012,ZE-.014))],.0010)
    tube([V((x,yf+.001-abs(x)*.1,cz+.004+.0035*math.cos(x/.0108*1.4))) for x in np.linspace(-.0110,.0110,9)],.0012)
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces);me=bpy.data.meshes.new('Hh_glasses');bm.to_mesh(me);bm.free();o=bpy.data.objects.new('Hh_glasses',me);sc.collection.objects.link(o);m=bpy.data.materials.new('H_brass');m.use_nodes=True;b=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED');b.inputs['Base Color'].default_value=(.42,.27,.09,1);b.inputs['Metallic'].default_value=.85;b.inputs['Roughness'].default_value=.35;me.materials.append(m)
