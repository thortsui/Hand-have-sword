# 主角衣服重建（照 characters-v5/01-hero-turnaround-d.jpg 量到的輪廓）。前＝+Y，人物左手＝-X。在 Blender 場景 HERO（已匯入 01-hero.glb）裡執行
import bpy,math
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
def go(TEX):
    sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc
    for o in list(sc.objects):
        if o.name.startswith('N_') or o.type in('LIGHT','CAMERA') or o.name.startswith('Icosphere'): bpy.data.objects.remove(o,do_unlink=True)
    for n in('robe','cape','shirt','pants','boots','boot_metal','cuffs','belt','brooch'):
        o=sc.objects.get('hero01_'+n)
        if o:o.hide_render=True;o.hide_set(True)
    G=4;CI=dict(front=(0,0),tail=(1,0),torso=(2,0),sleeve=(3,0),cape=(0,1),ctail=(1,1),collar=(2,1),cuff=(3,1),shirt=(0,2),pants=(1,2),boot=(2,2),lining=(3,2))
    def img(f,cs): i=bpy.data.images.load(TEX+'/'+f,check_existing=True);i.reload();i.colorspace_settings.name=cs;return i
    def mk(n,tex=True,col=(.5,.3,.1),rough=.35,metal=1):
        m=bpy.data.materials.get('N_'+n)
        if m:bpy.data.materials.remove(m)
        m=bpy.data.materials.new('N_'+n);m.use_nodes=True;nt=m.node_tree;b=next(x for x in nt.nodes if x.type=='BSDF_PRINCIPLED');b.inputs['Base Color'].default_value=(*col,1);b.inputs['Roughness'].default_value=rough;b.inputs['Metallic'].default_value=metal
        if tex:
            def t(f,cs): x=nt.nodes.new('ShaderNodeTexImage');x.image=img(f,cs);return x
            nt.links.new(t('hero_col.png','sRGB').outputs[0],b.inputs['Base Color']);s=nt.nodes.new('ShaderNodeSeparateColor');nt.links.new(t('hero_orm.png','Non-Color').outputs[0],s.inputs[0]);nt.links.new(s.outputs[1],b.inputs['Roughness']);nt.links.new(s.outputs[2],b.inputs['Metallic'])
            q=nt.nodes.new('ShaderNodeNormalMap');nt.links.new(t('hero_nrm.png','Non-Color').outputs[0],q.inputs['Color']);bm=nt.nodes.new('ShaderNodeBump');bm.inputs['Strength'].default_value=.22;bm.inputs['Distance'].default_value=.02;nz=nt.nodes.new('ShaderNodeTexNoise');nz.inputs['Scale'].default_value=11;nz.inputs['Detail'].default_value=3;gc=nt.nodes.new('ShaderNodeTexCoord');nt.links.new(gc.outputs['Object'],nz.inputs['Vector']);nt.links.new(nz.outputs[0],bm.inputs['Height']);nt.links.new(q.outputs[0],bm.inputs['Normal']);nt.links.new(bm.outputs[0],b.inputs['Normal'])
        return m
    cloth=mk('cloth');gold=mk('gold',False,(.42,.27,.10),.36,1);leath=mk('leather',False,(.055,.030,.017),.5,0)
    def grid(n,f,nu,nv,cell,th=.004,trim='',closed=False,mat=None,tr=.0034,sm=True,lin=False):
        """f(u,v)→點；u 橫、v 由上往下。trim：L R T B 哪幾邊加金滾條"""
        vs=[f(i/nu,j/nv) for j in range(nv+1) for i in range(nu+1)];me=bpy.data.meshes.new('N_'+n);W=nu+1
        me.from_pydata(vs,[],[(j*W+i,j*W+i+1,(j+1)*W+i+1,(j+1)*W+i) for j in range(nv) for i in range(nu)]);uv=me.uv_layers.new(name='UVMap');cx,cy=CI[cell]
        for p in me.polygons:
            p.use_smooth=sm
            for li,vi in zip(p.loop_indices,p.vertices): i,j=vi%W,vi//W;uv.data[li].uv=((cx+.004+.992*i/nu)/G,1-(cy+.004+.992*j/nv)/G)
        me.materials.append(mat or cloth);o=bpy.data.objects.new('N_'+n,me);sc.collection.objects.link(o)
        if th:x=o.modifiers.new('s','SOLIDIFY');x.thickness=th;x.offset=-1
        E=dict(T=[(i/nu,0) for i in range(nu+1)],B=[(i/nu,1) for i in range(nu+1)],L=[(0,j/nv) for j in range(nv+1)],R=[(1,j/nv) for j in range(nv+1)])
        for k in trim: tube(n+'_'+k,[f(*e) for e in E[k]],tr,gold)
        return o
    def tube(n,P,r,m,seg=6,flat=1):
        cu=bpy.data.curves.new('N_t','CURVE');cu.dimensions='3D';cu.bevel_depth=r;cu.bevel_resolution=1;cu.use_fill_caps=True;s=cu.splines.new('POLY');s.points.add(len(P)-1)
        for q,p in zip(s.points,P):q.co=(*p,1)
        o=bpy.data.objects.new('N_'+n,cu);cu.materials.append(m);sc.collection.objects.link(o);return o
    def lerp(T,x):
        if x<=T[0][0]:return T[0][1:]
        for a,b in zip(T,T[1:]):
            if x<=b[0]:
                k=(x-a[0])/(b[0]-a[0]);k=k*k*(3-2*k) if len(T)<4 else k;return [p+(q-p)*k for p,q in zip(a[1:],b[1:])]
        return T[-1][1:]
    sm=lambda a,b,x:(lambda t:t*t*(3-2*t))(max(0,min(1,(x-a)/(b-a))))
    # z: 半寬 a, 半深 b, 中心 y
    TOR=[(.92,.150,.112,.004),(1.00,.146,.108,.003),(1.08,.150,.112,.002),(1.18,.158,.117,.002),(1.27,.170,.120,.0),(1.34,.176,.112,-.004),(1.385,.150,.094,-.006),(1.42,.105,.082,.006),(1.45,.072,.072,.022),(1.50,.064,.066,.030)]
    def ring(T,z,ph,off=0,p=2.35):   # ph：0＝正前方，往 +X 轉
        a,b,c=lerp(T,z);s,k=math.sin(ph),math.cos(ph);r=(abs(s)**p+abs(k)**p)**(-1/p);return V(((a+off)*s*r,c+(b+off)*k*r,z))
    # 襯衫（前胸露出來的部分）＋立領
    grid('shirt',lambda u,v:ring(TOR,1.47-.53*v,(u-.5)*1.7,.002),20,30,'shirt',.002)
    COL=lambda u,v,h,o,cg=.32:V((0,.030,0))+V(((.060+o)*math.sin(cg+u*(math.tau-2*cg)),(.066+o)*math.cos(cg+u*(math.tau-2*cg)),1.455+h*(1-v)+.010*math.cos(cg+u*(math.tau-2*cg))*-1))
    grid('scollar',lambda u,v:COL(u,v,.060,-.001,.05),36,4,'shirt',.003,'T',tr=.0016)
    grid('collar',lambda u,v:COL(u,v,.050-.02*(abs(u-.5)*2)**4,.013+.012*(1-v))+V((0,-.004,-.012)),40,5,'collar',.005,'TLR')
    # 外套上身：左右各一片，前面開襟成 V
    for sx in(1,-1):
        op=lambda z:lerp([(.92,.40),(1.05,.36),(1.25,.40),(1.40,.62),(1.46,.60)],z)[0]
        def tor(u,v,sx=sx):
            z=1.462-.545*v;p0=op(z);w=.004*math.sin(z*58+u*5)*sm(1.12,1.0,z);return ring(TOR,z,sx*(p0+(math.pi-p0)*u),.010+w)
        grid('torso'+str(sx),tor,30,34,'torso',.005,'L',tr=.004)
    # 袖子：沿骨頭；手肘內側有皺摺；反折袖口
    B={b.name:sc.objects[next(o.name for o in sc.objects if o.type=='ARMATURE')].matrix_world@b.head_local for b in next(o for o in sc.objects if o.type=='ARMATURE').data.bones}
    for sd,sx in(('l',-1),('r',1)):
        A,E,H=B['upperarm_'+sd],B['lowerarm_'+sd],B['hand_'+sd];A0=A+V((-sx*.045,0,.022));K=[A0,A,A.lerp(E,.5),E+V((0,-.004,0)),E.lerp(H,.5),E.lerp(H,.93)];RR=[.070,.067,.056,.049,.043,.037]
        def path(t):
            t*=len(K)-1;i=min(int(t),len(K)-2);f=t-i;p=[K[max(0,i-1)],K[i],K[i+1],K[min(len(K)-1,i+2)]];q=.5*((2*p[1])+(p[2]-p[0])*f+(2*p[0]-5*p[1]+4*p[2]-p[3])*f*f+(3*p[1]-p[0]-3*p[2]+p[3])*f**3);return q,RR[i]+(RR[i+1]-RR[i])*f
        def sl(u,v,a=0,b=1,off=0,w=1):
            t=a+(b-a)*v;q,r=path(t);d=(path(min(1,t+.02))[0]-path(max(0,t-.02))[0]).normalized();X=d.cross(V((0,1,0))).normalized();Y=X.cross(d).normalized();an=u*math.tau
            el=math.exp(-((t-.6)/.16)**2);wr=w*(.0055*el*math.sin(t*95+1.6*math.sin(an))+.0028*math.sin(t*41+2*an)*sm(.15,.4,t));return q+(X*math.cos(an)+Y*math.sin(an))*(r+off+wr)
        grid('sleeve'+sd,lambda u,v:sl(u,v),24,54,'sleeve',.004)
        grid('cuff'+sd,lambda u,v:sl(u,v,.86,1,.008+.007*(1-v),0),28,5,'cuff',.005,'TB')
        grid('scuff'+sd,lambda u,v:sl(u,v,.97,1.0,-.004,0)+(H-E).normalized()*.02*v,24,3,'shirt',.003)
    # 下襬：前片（尖角）、後片（包到側面、後面開衩）
    SK=[(.30,.330,.215,-.004),(.45,.290,.195,-.002),(.62,.235,.168,0),(.80,.185,.140,.002),(.95,.156,.118,.004)]
    def fold(ph,z,am,k,s): return am*sm(.92,.45,z)*math.sin(ph*k+s)
    for sx in(1,-1):
        def fr(u,v,sx=sx):
            hem=.470+.19*(max(0,u-.06)/.94)**.8;z=.955+(hem-.955)*v;p0=lerp([(.47,.60),(.70,.42),(.955,.17)],z)[0];ph=p0+(1.28-p0)*u;return ring(SK,z,sx*ph,.013+fold(ph,z,.010,7,sx),2.1)
        grid('front'+str(sx),fr,22,34,'front',.005,'LB',tr=.004)
        def tl(u,v,sx=sx):
            hem=.325+.115*(min(1,u/.45))**.8-.075*(max(0,u-.55)/.45)**1.2;z=.955+(hem-.955)*v;p1=math.pi-.012-.10*sm(.80,.34,z);p0=.98-.10*sm(.9,.4,z);ph=p0+(p1-p0)*u;return ring(SK,z,sx*ph,.002+fold(ph,z,.016,6.5,1.3*sx),2.1)
        grid('tail'+str(sx),tl,40,40,'tail',.005,'LRB',tr=.004)
    # 褲子、靴子
    for sd,sx in(('l',-1),('r',1)):
        T,C,F=B['thigh_'+sd],B['calf_'+sd],B['foot_'+sd]
        LG=[(.30,C.lerp(F,.36).x,-.010,.044),(.41,C.x,.0,.052),(.455,C.x,.002,.064),(.52,T.lerp(C,.80).x,.006,.068),(.70,T.lerp(C,.4).x,.0,.082),(.86,T.x-sx*.012,-.004,.094),(.95,sx*.078,.0,.088)]
        def lg(u,v):
            z=.95-.62*v;x,y,r=lerp(LG,z);an=u*math.tau;w=.005*math.exp(-((z-.42)/.07)**2)*math.sin(z*130+1.4*math.sin(an))+.003*math.sin(z*60+an*2);return V((x+(r+w)*math.cos(an),y+(r+w)*1.05*math.sin(an),z))
        grid('pants'+sd,lg,26,46,'pants',.003)
        BT=[(.045,F.x,-.012,.043,.052),(.10,F.x,-.008,.041,.050),(.20,C.lerp(F,.66).x,-.012,.050,.055),(.32,C.lerp(F,.32).x,-.010,.060,.064),(.42,C.x,.0,.066,.070)]
        def sh(u,v,a=.418,b=.05,o=0,w=1):
            z=a+(b-a)*v;x,y,rx,ry=lerp(BT,z);an=u*math.tau;q=w*(.0026*math.exp(-((z-.13)/.05)**2)*math.sin(z*120+2.6*math.sin(an+.6))+.0016*math.sin(z*38+2*an));return V((x+(rx+o+q)*math.cos(an),y+(ry+o+q)*math.sin(an),z))
        grid('shaft'+sd,sh,26,40,'boot',.003);grid('bcuff'+sd,lambda u,v:sh(u,v,.424,.362,.007+.004*(1-v),0)-V((0,0,.018*max(0,math.sin(u*math.tau))**6*v)),32,5,'boot',.005,'TB')
        # 鞋身：沿腳長方向的截面
        FT=[(-.066,.030,.050,.004),(-.03,.037,.100,.0),(.02,.038,.112,.0),(.06,.040,.090,.0),(.11,.045,.060,.0),(.155,.042,.050,.002),(.185,.026,.036,.008),(.195,.006,.022,.012)]
        def ft(u,v):
            y=-.066+.261*v;hw,top,bt=lerp(FT,y);an=u*math.tau;s,k=math.sin(an),math.cos(an);return V((F.x+sx*.10*max(0,y)*.18+hw*(abs(k)**.8)*(1 if k>0 else -1),y,.014+bt+(top-bt)*(.5+.5*(abs(s)**.75)*(1 if s>0 else -1))))
        grid('foot'+sd,ft,26,26,'boot',0)
        def so(u,v): p=ft(u,v);return V((F.x+(p.x-F.x)*1.10,p.y*1.02,.018 if math.sin(u*math.tau)>0 else (.0 if p.y>.03 or p.y<-.012 else .010)))
        grid('sole'+sd,so,26,22,'boot',0,mat=leath,sm=False)
        tube('strap'+sd,[V((F.x+.050*math.cos(a),.012+.066*math.sin(a),.082+.030*math.sin(a))) for a in[i/28*math.tau for i in range(29)]],.0055,gold)
        tube('strap2'+sd,[V((F.x+.047*math.cos(a),.05+.030*math.sin(a)*0,.062+.044*math.sin(a))) for a in[i/14*math.pi for i in range(15)]],.006,leath)
    # 腰帶：寬皮帶＋斜掛第二條＋扣環
    belt=lambda n,z0,h,o,tl:grid(n,lambda u,v:(lambda ph:ring(TOR,.985,ph,o)+V((0,0,z0-.985-h*v+tl*math.sin(ph+.5))))(u*math.tau),64,4,'boot',.006,'TB',tr=.0022)
    belt('belt1',1.008,.056,.022,0);belt('belt2',.948,.030,.034,.026)
    y=ring(TOR,.985,0,.03).y
    for x,z,w,h in((.0,.980,.030,.026),(.085,.925,.017,.017)): yy=y if x==0 else y-.012;tube('buckle%g'%x,[V((x+a*w,yy+.004,z+b*h)) for a,b in((-1,-1),(1,-1),(1,1),(-1,1),(-1,-1),(1,-1))],.0042,gold)
    # 披肩：繞肩一圈，長度隨方向變；先排好再推出身體外
    vs=[];fs=[];dg=bpy.context.evaluated_depsgraph_get()
    for o in sc.objects:
        if o.name.startswith(('N_torso','N_sleeve')): 
            me=o.evaluated_get(dg).to_mesh();k=len(vs);vs+=[v.co.copy() for v in me.vertices];fs+=[[k+i for i in p.vertices] for p in me.polygons]
    bvh=BVHTree.FromPolygons(vs,fs)
    def out(p,g):
        for _ in range(3):
            q,n,_i,d=bvh.find_nearest(p)
            if q is None:return p
            ax=V((0,0,p.z));o=(p-q);s=1 if o.dot(n)>0 else -1
            if s*d>=g:return p
            p=q+n*g
        return p
    def shoulder(ph,s):   # s＝從領口往下的布長（公尺）
        sn,k=math.sin(ph),math.cos(ph);side=abs(sn)**1.6;R0=V((.082*sn,.004+.078*k,1.462));reach=.115*side+.045*(1-side);r=min(1,s/(reach*1.25));p=R0+V((sn,k*.9,0)).normalized()*reach*math.sin(r*math.pi/2)-V((0,0,(.052*side+.05*(1-side))*(1-math.cos(r*math.pi/2))));e=max(0,s-reach*1.25);dn=V((sn*.66*side,k*.10,-1)).normalized();return p+dn*e
    def L(ph):   # 往 -X（人物左側）披得長；背後中間 V 字
        a=(ph+math.pi)%math.tau-math.pi;left=sm(.15,1.15,-a)*sm(math.pi,2.2,-a) if a<0 else 0;right=sm(.25,.9,a)*sm(math.pi,2.0,a) if a>0 else 0;bk=math.exp(-((abs(a)-math.pi)/.36)**2);return .165+.150*left+.035*right+.225*bk
    P0=.42
    def cp(u,v):
        ph=P0-u*(math.tau-.03);a=(ph+math.pi)%math.tau-math.pi;s0=.004+.108*math.exp(-((a-.30)/.50)**2);l=L(ph);q=shoulder(ph,s0+(l-s0)*v);q=out(q,.010+.004*v);w=.011*sm(.05,.8,v)*(math.sin(ph*9+.6*math.sin(ph*3))+.35*math.sin(ph*21+2))*(.35+.65*sm(.4,1.3,abs(a)));d=V((math.sin(ph),math.cos(ph),.25)).normalized();return q+d*w
    c=grid('cape',cp,110,20,'cape',.005,'B',tr=.004);x=c.modifiers.new('m','SMOOTH');x.iterations=2
    tube('capeT',[cp(i/60,0) for i in range(61)],.003,gold)
    # 兩條長尾
    for n,x0,x1,w0,w1,z1,yy,pk in(('ctL',-.165,-.165,.062,.085,.620,-.150,.62),('ctR',.165,.205,.055,.070,.765,-.145,.72)):
        def ct(u,v):
            hem=z1+.24*abs(u-pk);z=1.36+(hem-1.36)*v;k=sm(0,1,v);x=x0+(x1-x0)*k+(u-.5)*2*(w0+(w1-w0)*k)*(.75+.25*k);y=-.112+(yy-.05*k+.112)*sm(0,.5,v)-.012*math.sin(u*9+1)*sm(.05,.6,v);p=V((x,y,z));q=out(p,.018) if z>.95 else p;r=ring(SK,min(z,.95),math.atan2(x,-1e-3+min(y,-.02)),.03,2.1);return V((q.x,min(q.y,r.y-.008) if z<=1.02 else q.y,q.z))
        grid(n,ct,16,44,'ctail',.005,'LRB',tr=.004)
    # 胸針
    bp=cp(0,.5)+V((-.004,.010,0))
    for r,t in((.026,.0045),(.015,.0035)):tube('br%g'%r,[bp+V((r*math.cos(a),0,r*math.sin(a))) for a in[i/20*math.tau for i in range(21)]],t,gold)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=.010,location=bp);o=bpy.context.object;o.name='N_gem';o.data.materials.append(gold)
    # 長劍＋劍鞘（斜掛左腰）、書放大
    for n in('sword','scabbard','hair'):
        o=sc.objects.get('hero01_'+n)
        if o:o.hide_render=True;o.hide_set(True)
    steel=mk('steel',False,(.55,.60,.66),.28,1);dark=mk('dark',False,(.030,.019,.013),.45,0);a,b=V((-.128,.185,1.165)),V((-.372,-.150,.385));d=(b-a).normalized();X=d.cross(V((0,1,0))).normalized();Y=X.cross(d);Ls=(b-a).length
    def rod(n,s0,s1,prof,m,seg=14):
        grid(n,lambda u,v:(lambda w:a+d*(s0+(s1-s0)*v)+(X*math.cos(u*math.tau)*w[0]+Y*math.sin(u*math.tau)*w[1]))(prof(v)),seg,14,'boot',0,mat=m)
    rod('grip',.02,.145,lambda v:(.0105+.0012*math.sin(v*60),.0095+.001*math.sin(v*60)),dark);rod('pommel',-.022,.022,lambda v:(.019*math.sin(max(.02,v)*math.pi*.98)+.001,)*2,steel)
    for q in(-1,1):tube('guard%d'%q,[a+d*(.155+.020*t*t)+X*q*.075*t for t in[i/8 for i in range(9)]],.0085,steel);rod('gtip%d'%q,.150,.150,lambda v:(.001,.001),steel)
    rod('collarS',.150,.175,lambda v:(.024,.015),steel);rod('scab',.172,Ls-.02,lambda v:(.0225-.006*v,.0125-.003*v),dark)
    for q0,q1 in((.172,.225),(.42,.445),(Ls-.13,Ls-.015)):rod('fit%g'%q0,q0,q1,lambda v,q0=q0:(.0245-(.018*v**2.5 if q0>.6 else 0)-(.006*(q0-.17)/Ls),.0142-(.009*v**2.5 if q0>.6 else 0)),steel if q0!=.42 else gold)
    bk=sc.objects.get('hero01_book')
    if bk and 'big' not in bk:
        bk['big']=1;me=bk.data;c=sum((v.co for v in me.vertices),V())/len(me.vertices)
        for v in me.vertices:v.co=c+(v.co-c)*1.28
    # 頭髮：髮束（由髮旋往下，瀏海斜分、兩側蓋半耳、後腦層次）＋貼頭皮的底
    import random;R=random.Random(11);hm=mk('hair',False,(.006,.0055,.006),.40,0);nt=hm.node_tree;pb=next(x for x in nt.nodes if x.type=='BSDF_PRINCIPLED');pb.inputs['Specular IOR Level'].default_value=.32
    HC=V((0,.052,1.628));HR=V((.075,.099,.099));CR=V((.012,-.020,0))
    def hp(th,ph,o): # th：從頭頂往下的角度；ph：0 正前
        return HC+CR*max(0,1-th/1.2)+V((math.sin(th)*math.sin(ph)*(HR.x+o),math.sin(th)*math.cos(ph)*(HR.y+o),math.cos(th)*(HR.z+o)))
    # 舊模型把頭髮蓋住的頭頂和前額刪掉了 → 從洞口邊緣補一個平滑的頭頂（膚色）
    import bmesh
    hb=sc.objects['hero01_body'];bm=bmesh.new();bm.from_mesh(hb.data);bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-5)
    BD=sorted((math.atan2((v.co-HC).x,(v.co-HC).y),math.acos((v.co-HC).normalized().z),(v.co-HC).length) for v in bm.verts if v.is_boundary and v.co.z>1.6 and not(v.co.z<1.671 and v.co.x<-.054 and .104<v.co.y<.123));bm.free()
    def bd(ph):   # 這個方向的洞口：角度、半徑（附近平均）
        a=(ph+math.pi)%math.tau-math.pi;W=[(math.exp(-(((a-q[0]+math.pi)%math.tau-math.pi)/.09)**2)+1e-9,q) for q in BD];t=sum(w for w,_ in W);return sum(w*q[1] for w,q in W)/t,sum(w*q[2] for w,q in W)/t
    BT_=[bd(k/90*math.tau) for k in range(90)]
    def dome(th,ph):
        f=(ph%math.tau)/math.tau*90;k=int(f)%90;f-=int(f);a,b=BT_[k],BT_[(k+1)%90];tb,rb=a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f;d=V((math.sin(th)*math.sin(ph),math.sin(th)*math.cos(ph),math.cos(th)));re=1/math.sqrt((d.x/HR.x)**2+(d.y/HR.y)**2+(d.z/HR.z)**2);k=sm(.15,1,th/tb);return HC+d*(re*(1-k)+(rb-.0012)*k),tb
    skin=mk('skin',False,(.42,.215,.135),.5,0)
    grid('dome',lambda u,v:dome(v*(dome(0,u*math.tau)[1]+.03),u*math.tau)[0]-V((0,0,0)),72,20,'boot',0,mat=skin)
    hv=[v.co.copy() for v in hb.data.vertices];hf=[list(q.vertices) for q in hb.data.polygons if min(hv[i].z for i in q.vertices)>1.5];hbv=BVHTree.FromPolygons(hv,hf)
    def hp(th,ph,o):   # 頭皮（補好的頭頂或原本的頭）外 o 公尺
        q,tb=dome(th,ph)
        if th<tb:return q+(q-HC).normalized()*(o+.001)
        d=(q-HC).normalized();h=hbv.ray_cast(HC+d*.3,-d,.29);R0=(h[0]-HC).length if h[0] is not None and (h[0]-HC).length<.128 else (q-HC).length;return HC+d*(max(R0,min((q-HC).length,.112))+.001+o)
    def low(ph):  # 各方向的髮尾角度
        a=abs((ph+math.pi)%math.tau-math.pi);return lerp([(0,1.56),(.45,1.60),(.80,1.84),(1.15,2.06),(1.45,1.80),(1.8,1.90),(2.3,2.22),(3.15,2.36)],a)[0]
    grid('scalp',lambda u,v:hp(.01+v*(low(u*math.tau)-(.14+.55*math.exp(-(min(u,1-u)*math.tau/.8)**2))),u*math.tau,.0008),48,20,'boot',0,mat=hm)
    vs=[];fs=[]
    def clump(ph,t0,t1,o0,o1,w,sw,fl):
        n=11;k=len(vs)
        for i in range(n+1):
            t=i/n;th=t0+(t1-t0)*t;p=ph+sw*t*t;c=hp(th,p,o0+(o1-o0)*math.sin(min(1,t*1.35)*math.pi/2)+fl*max(0,t-.62)**1.5);q=hp(th+.03,ph+sw*(t+.03)**2,o0);T=(q-hp(th,p,o0)).normalized();N=(c-HC).normalized();S=T.cross(N).normalized();ww=w*(min(1,.35+t*2.6))*(1-max(0,(t-.45)/.55)**1.6)+.0004
            for a,h in((-1,-.0012),(-.45,.0026),(0,.0008),(.45,.0030),(1,-.0012)):vs.append(c+S*a*ww+N*h*min(1,ww/w*1.6))
        for i in range(n):
            for j in range(4):fs.append((k+i*5+j,k+i*5+j+1,k+i*5+j+6,k+i*5+j+5))
    for lay,(m,o0,o1,w) in enumerate(((95,.002,.007,.0125),(110,.005,.012,.0105),(85,.008,.017,.0085),(60,.010,.021,.0055))):
        for i in range(m):
            ph=(i+R.uniform(-.7,.7))/m*math.tau;a=(ph+math.pi)%math.tau-math.pi;fr=abs(a)<.95;e=low(ph)*R.uniform(.93-.05*lay,1.05-.03*lay);t0=R.uniform(.02,.30+.17*lay)
            sw=(R.uniform(.30,.70)*(1 if a>-.30 else -.8)*min(1,.45+abs(a+.30)*1.4)) if fr else R.uniform(-.16,.16);clump(ph,t0,e,o0,o1+R.uniform(-.002,.004),w*R.uniform(.75,1.25),sw,R.uniform(-.004,.030)*(1.2 if not fr else .6))
    for i in range(110):   # 瀏海與鬢角加密：兩層，髮尾長短不一
        a=-1.25+2.5*(i+R.random())/110;side=1 if a>-.30 else -1;e=low(a)*R.uniform(.80,1.06);clump(a,R.uniform(.12,.75),e,.003+.005*(i%3),.008+.005*(i%3),R.uniform(.005,.011),side*R.uniform(.28,.72)*min(1,.4+abs(a+.30)*1.4)*(1 if abs(a)<.85 else .25),R.uniform(-.004,.016))
    me=bpy.data.meshes.new('N_hair');me.from_pydata(vs,[],fs);me.materials.append(hm);me.polygons.foreach_set('use_smooth',[True]*len(me.polygons));sc.collection.objects.link(bpy.data.objects.new('N_hair',me))
    # 燈、鏡頭（正交，比例跟概念圖一樣）
    def L_(p,e,s,c=(1,1,1)): l=bpy.data.lights.new('L','AREA');l.energy=e;l.size=s;l.color=c;o=bpy.data.objects.new('L',l);o.location=p;o.rotation_euler=(V((0,0,1))-V(p)).to_track_quat('-Z','Y').to_euler();sc.collection.objects.link(o)
    L_((2.5,3,3.2),95,2.5,(1,.96,.9));L_((-3,2.2,2),45,2.5,(.9,.95,1));L_((-2,-3,3),90,2.5);L_((2.4,-2.6,2),50,2)
    w=sc.world or bpy.data.worlds.new('HERO');sc.world=w;w.use_nodes=True;next(x for x in w.node_tree.nodes if x.type=='BACKGROUND').inputs[0].default_value=(.42,.42,.43,1)
    try:sc.render.engine='BLENDER_EEVEE_NEXT'
    except TypeError:pass
    sc.eevee.taa_render_samples=24;sc.view_settings.view_transform='Standard';cd=bpy.data.cameras.new('C');cd.type='ORTHO';cd.ortho_scale=1.85;cam=bpy.data.objects.new('C',cd);sc.collection.objects.link(cam);sc.camera=cam;sc.render.resolution_x=640;sc.render.resolution_y=1000
    return sc,cam
def shots(sc,cam,out,views):
    for n,d,c,s in views:
        cam.data.ortho_scale=s;cam.location=V(c)+V(d)*5;cam.rotation_euler=(-V(d)).to_track_quat('-Z','Y').to_euler();sc.render.filepath=out+'/hr_'+n+'.png';bpy.ops.render.render(write_still=True,scene=sc.name)
