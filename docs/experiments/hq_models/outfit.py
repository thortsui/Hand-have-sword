# Blender 內執行：五人衣服（照 characters-v5 三視圖量的輪廓放樣）。go(暫存資料夾, 人物編號)。場景 P03…：已匯入舊模型（骨架、手腳皮膚用它的）
# 前＝+Y，人物左手＝-X（圖上右邊）。零件名 N_<群組>_<細項>，匯出時照群組綁骨頭
import bpy,bmesh,math,json,os,sys,numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
CELLS={'03':['dress','skirt','chemise','shawl','leather','boot','fringe'],'04':['vest','shirt','apron','pants','socks','kerchief','cap','leather'],'05':['dress','apron','blouse','sash','boot','wicker'],'06':['apron','vest','shirt','pants','boot','leather'],'13':['steel','wool','quilt','mail','glove','boot','leather']}
TAU=math.tau;S_=math.sin;C_=math.cos
def sm(a,b,x):t=max(0,min(1,(x-a)/(b-a)));return t*t*(3-2*t)
def lerp(T,x):
    if x<=T[0][0]:return T[0][1:]
    for a,b in zip(T,T[1:]):
        if x<=b[0]:k=(x-a[0])/(b[0]-a[0]);return [p+(q-p)*k for p,q in zip(a[1:],b[1:])]
    return T[-1][1:]
def go(T,who):
    sc=bpy.data.scenes['P'+who];bpy.context.window.scene=sc
    for o in list(sc.objects):
        if o.name.startswith('N_') or o.type in('LIGHT','CAMERA'):bpy.data.objects.remove(o,do_unlink=True)
        elif o.type=='MESH':o.hide_render=True
    arm=next(o for o in sc.objects if o.type=='ARMATURE');arm.data.pose_position='REST';bpy.context.view_layer.update();B={b.name:arm.matrix_world@b.head_local for b in arm.data.bones}
    def im(f,cs):i=bpy.data.images.load(T+'/'+f,check_existing=False);i.colorspace_settings.name=cs;return i
    at=bpy.data.materials.new('N_atlas_'+who);at.use_nodes=True;nt=at.node_tree;b=next(x for x in nt.nodes if x.type=='BSDF_PRINCIPLED')
    def tx(f,cs):x=nt.nodes.new('ShaderNodeTexImage');x.image=im(f,cs);return x
    K=nt.links.new;K(tx('of_col.png','sRGB').outputs[0],b.inputs['Base Color']);sp=nt.nodes.new('ShaderNodeSeparateColor');K(tx('of_orm.png','Non-Color').outputs[0],sp.inputs[0]);K(sp.outputs[1],b.inputs['Roughness']);K(sp.outputs[2],b.inputs['Metallic']);nm=nt.nodes.new('ShaderNodeNormalMap');nm.inputs['Strength'].default_value=.8;K(tx('of_nrm.png','Non-Color').outputs[0],nm.inputs['Color']);K(nm.outputs[0],b.inputs['Normal'])
    def flat(n,c,r=.4,m=1):x=bpy.data.materials.new('N_'+n+who);x.use_nodes=True;q=next(y for y in x.node_tree.nodes if y.type=='BSDF_PRINCIPLED');q.inputs['Base Color'].default_value=(*c,1);q.inputs['Roughness'].default_value=r;q.inputs['Metallic'].default_value=m;return x
    brass=flat('brass',(.27,.18,.08),.42);steel=flat('steel',(.46,.47,.48),.3);dark=flat('dark',(.045,.026,.017),.5,0);sole=flat('sole',(.022,.016,.013),.7,0);wood=flat('wood',(.15,.075,.035),.6,0);gem=flat('gem',(.42,.16,.34),.15,0);lace=flat('lace',(.66,.60,.50),.9,0)
    def mesh(n,vs,fs,mat,uv=None):
        me=bpy.data.meshes.new('N_'+n);me.from_pydata(vs,[],fs);l=me.uv_layers.new(name='UVMap')
        if uv:
            for p in me.polygons:
                for li in p.loop_indices:l.data[li].uv=uv[li] if isinstance(uv,list) else (0,0)
        me.polygons.foreach_set('use_smooth',[True]*len(me.polygons));me.materials.append(mat);o=bpy.data.objects.new('N_'+n,me);sc.collection.objects.link(o);return o
    def grid(n,f,nu,nv,cell,th=.004,rep=None,mat=None,smooth=0):      # f(u,v)；rep＝(橫,直) 佔一格的比例（≤1）
        vs=[f(i/nu,j/nv) for j in range(nv+1) for i in range(nu+1)];W=nu+1;fs=[(j*W+i,j*W+i+1,(j+1)*W+i+1,(j+1)*W+i) for j in range(nv) for i in range(nu)];uv=[];ix=CELLS[who].index(cell) if cell else 0;cx,cy=ix%4,ix//4;ru,rv=rep or(1,1)
        for q in fs:
            for vi in q:i,j=vi%W,vi//W;pp=lambda x:1-abs(1-x%2);uv.append(((cx+.015+.97*pp(ru*i/nu))/4,1-(cy+.015+.97*((1-rv+rv*j/nv) if rv<=1 else pp(rv*j/nv)))/4))
        o=mesh(n,vs,fs,mat or at,uv)
        if smooth:x=o.modifiers.new('m','SMOOTH');x.iterations=smooth
        if th:x=o.modifiers.new('s','SOLIDIFY');x.thickness=th;x.offset=-1
        return o
    def tube(n,P,r,mat,seg=6,close=False,cell=None):
        P=[V(p) for p in P];N=len(P);vs=[];up=V((0,0,1))
        for i,p in enumerate(P):
            t=(P[(i+1)%N]-P[i-1] if close else P[min(i+1,N-1)]-P[max(i-1,0)]).normalized();a=t.cross(V((0,1,0)) if abs(t.y)<.8 else V((1,0,0))).normalized();b_=t.cross(a);rr=r(i/(N-1)) if callable(r) else r;rr=rr if isinstance(rr,tuple) else(rr,rr);vs+=[p+a*C_(k/seg*TAU)*rr[0]+b_*S_(k/seg*TAU)*rr[1] for k in range(seg)]
        fs=[(i*seg+k,i*seg+(k+1)%seg,((i+1)%N)*seg+(k+1)%seg,((i+1)%N)*seg+k) for i in range(N if close else N-1) for k in range(seg)]
        if not close:fs+=[tuple(range(seg))[::-1],tuple((N-1)*seg+k for k in range(seg))]
        uv=None
        if cell:
            ix=CELLS[who].index(cell);cx,cy=ix%4,ix//4;uv=[((cx+.05+.3*((vi%seg)/seg))/4,1-(cy+.05+.9*(vi//seg)/N)/4) for q in fs for vi in q]
        return mesh(n,vs,fs,at if cell else mat,uv)
    def box(n,c,ax,sz,cell=None,mat=None,r=.18):      # 圓角盒（口袋、腰包）：ax＝(右,前) 方向
        X,Y=V(ax[0]).normalized(),V(ax[1]).normalized();Z=X.cross(Y).normalized();Z=Z if Z.z>0 else -Z
        def f(u,v):
            a=u*TAU;t=v*math.pi;e=.35;sg=lambda x:math.copysign(abs(x)**e,x);return V(c)+X*sz[0]*sg(S_(t))*sg(C_(a))+Y*sz[1]*sg(S_(t))*sg(S_(a))+Z*sz[2]*sg(C_(t))
        return grid(n,f,20,12,cell or CELLS[who][0],0,(.5,.5),mat)
    def ribbon(n,P,w,cell,th=.005,nv=None,cz=.10):
        P=[V(p) for p in P];N=len(P)
        def f(u,v):
            q=v*(N-1);i=min(int(q),N-2);p=P[i].lerp(P[i+1],q-i);t=(P[min(i+2,N-1)]-P[max(i-1,0)]).normalized();n_=p-V((p.x*.45,0,p.z-(cz if abs(p.x)>.03 and p.z>B['upperarm_l'].z-.02 else 0)));n_=(n_-t*n_.dot(t)).normalized();return p+t.cross(n_).normalized()*(u-.5)*w+n_*.002*S_(u*math.pi)
        o=grid(n,f,4,nv or N*2,cell,th,(.2,.9));o.modifiers['s'].offset=0;return o
    def rivet(n,p,r=.0045,mat=None):
        def f(u,v):a=u*TAU;t=v*math.pi;return V(p)+V((S_(t)*C_(a),S_(t)*S_(a),C_(t)))*r
        return grid(n,f,8,5,None,0,None,mat or brass)
    def mkring(TB,pw=2.3):
        def ring(z,ph,off=0):a,b,c=lerp(TB,z);s,k=S_(ph),C_(ph);r=(abs(s)**pw+abs(k)**pw)**(-1/pw);return V(((a+off)*s*r,c+(b+off)*k*r,z))
        return ring
    HAND=lambda sd:(B['upperarm_'+sd],B['lowerarm_'+sd],B['hand_'+sd])
    def armpath(sd,RR,t0=0,t1=1):      # 袖子中心線：肩 → 肘 → 腕；RR＝沿長度半徑表
        sx=-1 if sd=='l' else 1;A,E,H=HAND(sd);Kp=[A+V((-sx*.045,0,.018)),A,A.lerp(E,.5),E,E.lerp(H,.5),H]
        def path(t):
            q=max(0,min(1,t))*(len(Kp)-1);i=min(int(q),len(Kp)-2);f=q-i;p=[Kp[max(0,i-1)],Kp[i],Kp[i+1],Kp[min(len(Kp)-1,i+2)]];return .5*((2*p[1])+(p[2]-p[0])*f+(2*p[0]-5*p[1]+4*p[2]-p[3])*f*f+(3*p[1]-p[0]-3*p[2]+p[3])*f**3)
        def sl(u,v,a=t0,b=t1,off=0,wr=1):
            t=a+(b-a)*v;q=path(t);d=(path(min(1,t+.02))-path(max(0,t-.02))).normalized();X=d.cross(V((0,1,0))).normalized();Y=X.cross(d).normalized();an=u*TAU;r=lerp(RR,t)[0];w=wr*(.0050*math.exp(-((t-.58)/.15)**2)*S_(t*85+1.6*S_(an))+.0024*S_(t*37+2*an)*sm(.12,.35,t));return q+(X*C_(an)+Y*S_(an))*(r+off+w)
        return sl,path
    def boots(top,rx=1,cell='boot',strap=1,cuff=.05,low=False,gname='boots'):      # 靴子：top＝筒高
        for sd,sx in(('l',-1),('r',1)):
            Cc,Ff=B['calf_'+sd],B['foot_'+sd];X=lambda z:Cc.lerp(Ff,max(0,min(1,(Cc.z-z)/(Cc.z-Ff.z))));y0=Ff.y-.012
            BT=[(.04,.043,.052),(.10,.041,.050),(.18,.047,.053),(.28,.056,.061),(.40,.062,.066)]
            def sh(u,v,a=top,b=.05,o=0,w=1):
                z=a+(b-a)*v;p=X(z);r1,r2=lerp(BT,z);an=u*TAU;q=w*(.0028*math.exp(-((z-.13)/.05)**2)*S_(z*120+2.6*S_(an+.6))+.0016*S_(z*38+2*an));return V((p.x+(r1*rx+o+q)*C_(an),p.y*.6+y0*.4-.004+(r2*rx+o+q)*S_(an),z))
            if not low:
                grid(gname+'_shaft'+sd,sh,24,26,cell,.003)
                if cuff:grid(gname+'_cuff'+sd,lambda u,v:sh(u,v,top+.004,top-cuff,.006+.003*(1-v),0),28,4,cell,.005,(1,.3))
            FT=[(-.066,.030,.050 if not low else .066,.004),(-.03,.037,.100 if not low else .082,.0),(.02,.038,.112 if not low else .076,.0),(.06,.040,.088 if not low else .070,.0),(.11,.045,.060,.0),(.155,.042,.050,.002),(.185,.026,.036,.008),(.195,.006,.022,.012)];oy=Ff.y-.004;FT=[(a,b_*1.12,c,min(d,.002)) for a,b_,c,d in FT]
            def ft(u,v):e=0 if v in(0,1) else 1;v=max(0,min(1,(v*20-1)/18));y=-.066+.261*v;hw,tp,bt=lerp(FT,y);an=u*TAU;s,k=S_(an),C_(an);return V((Ff.x+sx*.10*max(0,y)*.5+e*hw*rx*(abs(k)**.8)*(1 if k>0 else -1),y+oy,.016+bt+(tp-bt)*(.5+.5*(abs(s)**(.75 if s>0 else .42))*(1 if s>0 else -1))))
            grid(gname+'_foot'+sd,ft,24,20,cell,0,(.8,.8))
            def so(u,v):p=ft(u,v);cx=Ff.x+sx*.10*max(0,p.y-oy)*.5;y=p.y-oy;return V((cx+(p.x-cx)*1.05,oy+y*1.02,.023 if S_(u*TAU)>0 else(.0 if y>.03 or y<-.012 else .009)))
            grid(gname+'_sole'+sd,so,24,20,None,0,None,sole)
            if strap:
                tube(gname+'_strap'+sd,[V((Ff.x+.050*rx*C_(a),oy+.012+.064*S_(a),.084+.028*S_(a))) for a in np.linspace(0,TAU,26,endpoint=False)],(.0028,.008),None,6,True,cell);tube(gname+'_bk'+sd,[V((Ff.x+sx*.051*rx,oy+.012+a*.011,.084+b*.011)) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))],.002,brass,5,True)
            if low:
                for i in range(4):[tube(f'{gname}_lace{i}{j}{sd}',[V((Ff.x+sx*.006+(.019-.001*i)*a,oy+.034+.015*i+.006*a*j,.016+lerp(FT,.034+.015*i)[1]+.0028-.0045*a*a)) for a in(-1,-.6,-.2,.2,.6,1)],.0019,dark,5) for j in(1,-1)]
                for k in(1,-1):tube(f'{gname}_lacebow{k}{sd}',[V((Ff.x+sx*.006+k*(.004+.017*S_(a)),oy+.030-.012*S_(2*a),.016+lerp(FT,.03)[1]+.006-.010*S_(a)*.8)) for a in np.linspace(0,math.pi,9)],.0017,dark,5)
    def legs(z0,z1,RR,cell='pants',gname='pants',gather=0,rep=None):
        for sd,sx in(('l',-1),('r',1)):
            H,Cc,Ff=B['thigh_'+sd],B['calf_'+sd],B['foot_'+sd]
            def lg(u,v):
                z=z0+(z1-z0)*v;c=H.lerp(Cc,max(0,(H.z-z)/(H.z-Cc.z))) if z>Cc.z else Cc.lerp(Ff,(Cc.z-z)/(Cc.z-Ff.z));r,yo=lerp(RR,z);an=u*TAU;w=.0045*math.exp(-((z-Cc.z)/.08)**2)*S_(z*120+1.4*S_(an))+.003*S_(z*52+an*2)
                if gather:w+=.005*S_(an*11)*sm(z1+.07,z1,z)
                return V((c.x*(1-.12*sm(H.z-.05,z0,z))+(r+w)*C_(an),c.y*.7+yo+(r+w)*1.06*S_(an),z))
            grid(gname+'_'+sd,lg,26,40,cell,.003,rep)
        Hz=B['thigh_l'];zb=Hz.z-.085      # 臀、胯：把兩條褲管連起來
        def hp(u,v):
            z=z0+(zb-z0)*min(1,v/.85);e=sm(.45,1,v);rr,yo=lerp(RR,z);an=u*TAU;s,k=S_(an),C_(an);q=(abs(s)**2.6+abs(k)**2.6)**(-1/2.6);return V(((abs(Hz.x)*.95+rr*.90*(1-.75*e))*k*q*(1-.45*e),Hz.y*.7+yo+rr*1.045*(1-.80*e*e)*s*q,z-.012*max(0,v-.85)/.15))
        grid(gname+'_hip',hp,48,18,cell,0,(1,.5))
    def surf(names):
        vs=[];fs=[];dg=bpy.context.evaluated_depsgraph_get()
        for o in sc.objects:
            if any(o.name.startswith('N_'+n) for n in names):me=o.evaluated_get(dg).to_mesh();k=len(vs);vs+=[v.co.copy() for v in me.vertices];fs+=[[k+i for i in p.vertices] for p in me.polygons]
        bv=BVHTree.FromPolygons(vs,fs)
        def out(p,g,c=V((0,0,0))):      # 推到衣服外 g 公尺
            d=V((p.x,p.y,0));
            if d.length<1e-4:return p
            d.normalize();h=bv.ray_cast(V((0,0,p.z))+d*.9,-d,.9)
            if h[0] is not None:
                r=(h[0]-V((0,0,p.z))).length+g;l=V((p.x,p.y,0)).length
                if l<r and r<.6:p=V((d.x*r,d.y*r,p.z))
            return p
        return bv,out
    def fd(ph,v,k,fold,gath=1):return fold*(.22*gath+1.25*sm(0,.75,v))*(S_(ph*k+.7*S_(ph*3))+.40*S_(ph*(2*k+1)+1))
    def drape(n,ringf,z0,z1,ph0,ph1,cell,off=.02,fold=.012,k=8,nu=60,nv=26,th=.004,rep=None,hem=None,gath=1):      # 裙、圍裙、下襬
        def f(u,v):
            zb=z1+(hem(u) if hem else 0);z=z0+(zb-z0)*v;ph=ph0+(ph1-ph0)*u;return ringf(z+(.006*S_(ph*k+.6)*sm(.9,1,v)),ph,off+fold*(.22*gath+1.25*sm(0,.75,v))*(S_(ph*k+.7*S_(ph*3))+.40*S_(ph*(2*k+1)+1)))
        return grid(n,f,nu,nv,cell,th,rep)
    def belt(n,ringf,z,h,o,cell,tilt=0,t0=0,nu=56):return grid(n,lambda u,v:(lambda p:V((p.x,p.y,z-h*v+tilt*S_(u*TAU+t0))))(ringf(z,u*TAU,o+.003*S_(v*math.pi))),nu,4,cell,.005,(1,.25))
    def buckle(n,ringf,z,o,ph=0,w=.022,h=.022):p=ringf(z,ph,o);t=(ringf(z,ph+.05,o)-ringf(z,ph-.05,o)).normalized();return tube(n,[p+t*a*w+V((0,0,b*h)) for a,b in((-1,-1),(1,-1),(1,1),(-1,1))],.0035,brass,6,True)
    def bow(n,c,r,cell,sz=.05,tail=.2,nor=V((0,1,0))):      # 蝴蝶結
        c=V(c);X=V((0,0,1)).cross(nor).normalized()
        for s in(1,-1):
            def lp(u,v):a=u*TAU;h=sz*.44*S_(math.pi*min(1,v*.97+.03)**.62)+.004;return c+X*s*sz*1.25*v+V((0,0,h*S_(a)-.30*sz*v*v))+nor*(.012+(.013*S_(math.pi*v)**.6+.002)*C_(a)+.004*S_(v*9))
            grid(f'{n}_loop{s}',lp,14,10,cell,0,(.4,.3))
            grid(f'{n}_tail{s}',lambda u,v:c+X*(s*(.012+.045*v)+(u-.5)*.030*(1+.35*v))-V((0,0,tail*v*(1 if s>0 else .86)-.02*abs(u-.5)*v))+nor*(.010+.010*S_(v*7+s)+r*v),6,16,cell,.003,(.2,.9))
        box(n+'_knot',c+nor*.014,(X,nor),(.013,.012,.016),cell)
    G=dict(locals());G.pop('G',None);DO[who](G)
    # 手、手臂、腿的皮膚：沿用舊身體，頭頸另接
    b0=next((o for o in sc.objects if o.type=='MESH' and any(m and m.name.startswith('M_skin') for m in o.data.materials)),None)
    if b0:
        o=b0.copy();o.data=b0.data.copy();o.name='N_body';sc.collection.objects.link(o);o.hide_render=False;bm=bmesh.new();bm.from_mesh(o.data);zn=B['neck_01'].z;mi=[i for i,m in enumerate(o.data.materials) if m.name.startswith('M_skin')][0];se,nl,lz=KEEP[who]
        def hid(f):
            c=f.calc_center_median();sd='l' if c.x<0 else 'r';E,Hn=B['lowerarm_'+sd],B['hand_'+sd]
            if f.material_index!=mi:return True
            if abs(c.x)>abs(E.x)-.05 and c.z>.75:q=(c-E).dot(Hn-E)/(Hn-E).length_squared;return .6+.4*q<se-.03
            if c.z<.72:return not(lz and lz[0]<c.z<lz[1])
            return not(nl and c.z<zn-.02 and c.z>nl[0]+(.045*sm(.0,1.2,abs(math.atan2(c.x,c.y)))) and abs(c.x)<nl[1])
        de=[f for f in bm.faces if hid(f)];bmesh.ops.delete(bm,geom=de,context='FACES');bm.to_mesh(o.data);bm.free()
        k=json.load(open(T+'/skin.json')) if os.path.exists(T+'/skin.json') else None;s=o.data.materials[mi].copy();s.name='N_skin'+who;o.data.materials[mi]=s;n=s.node_tree;tn=next(x for x in n.nodes if x.type=='TEX_IMAGE' and x.outputs[0].is_linked and x.image.colorspace_settings.name=='sRGB');im_=tn.image;W,H=im_.size;px=np.array(im_.pixels[:]).reshape(H,W,4);U=np.array([l.uv[:] for l in o.data.uv_layers[0].data])%1;q=np.median(px[(U[:,1]*(H-1)).astype(int),(U[:,0]*(W-1)).astype(int),:3],0);lin=lambda c:((np.asarray(c)+.055)/1.055)**2.4
        g=lin(np.array(SKIN[who][::-1])/255)/lin(q);x=n.nodes.new('ShaderNodeVectorMath');x.operation='MULTIPLY';n.links.new(tn.outputs['Color'],x.inputs[0]);x.inputs[1].default_value=g;pb=next(y for y in n.nodes if y.type=='BSDF_PRINCIPLED');n.links.new(x.outputs[0],pb.inputs['Base Color']);print('手腳膚色倍率',np.round(g,2))
    AO={};dg=bpy.context.evaluated_depsgraph_get();vs=[];fs=[];rg=np.random.default_rng(1);D=rg.normal(size=(18,3));D/=np.linalg.norm(D,axis=1,keepdims=True);D=[V(d) for d in D];obs=[o for o in sc.objects if o.type=='MESH' and o.name.startswith('N_')]
    for o in obs:
        k=len(vs);m=o.evaluated_get(dg).data;vs+=[o.matrix_world@v.co for v in m.vertices];fs+=[[k+i for i in p.vertices] for p in m.polygons]
    bv=BVHTree.FromPolygons(vs,fs)
    for o in obs:
        me=o.data;ca=me.color_attributes.new('AO','FLOAT_COLOR','POINT');nn=o.matrix_world.to_3x3();buf=[];fl=0
        for v in me.vertices:
            n0=(nn@v.normal).normalized();H_=[]
            for n in(n0,-n0):
                p=o.matrix_world@v.co+n*.0065;h=0
                for d in D:
                    d=(d+n*1.02).normalized();x=bv.ray_cast(p,d,.12)
                    if x[0] is not None:h+=1-x[3]/.12
                H_.append(h)
            h=min(H_);fl+=H_[0]-H_[1]
            a=max(.48,1-1.0*h/len(D));buf+=[a,a,a,1]
        ca.data.foreach_set('color',buf)
        if fl>0 and o.name!='N_body':me.flip_normals()
    for m in {m for o in obs for m in o.data.materials if m and m.name.startswith('N_')}:
        n=m.node_tree;pb=next(x for x in n.nodes if x.type=='BSDF_PRINCIPLED');i=pb.inputs['Base Color'];a=n.nodes.new('ShaderNodeVertexColor');a.layer_name='AO';x=n.nodes.new('ShaderNodeVectorMath');x.operation='MULTIPLY';n.links.new(a.outputs[0],x.inputs[0])
        if i.is_linked:n.links.new(i.links[0].from_socket,x.inputs[1])
        else:x.inputs[1].default_value=i.default_value[:3]
        n.links.new(x.outputs[0],i)
    print(who,'零件',sum(o.name.startswith('N_') for o in sc.objects))
SKIN={'03':(148,174,214),'04':(120,150,196),'05':(150,175,215),'06':(122,150,190),'13':(112,142,186)}
KEEP={'03':(.98,(1.225,.11),None),'04':(.66,None,None),'05':(.73,(1.205,.085),(.206,.42)),'06':(.68,None,None),'13':(9,None,None)}      # 露出的皮膚：袖口 t、領口 (前中高度, 半寬)、腿 (下, 上)
DO={}
def who_(g):return g['who']
def d03(g):
    ribbon=g['ribbon']
    grid,tube,box,rivet,mkring,armpath,boots,surf,drape,belt,buckle,B,brass,dark,steel=[g[k] for k in'grid tube box rivet mkring armpath boots surf drape belt buckle B brass dark steel'.split()];gem=g['gem']
    TO=mkring([(.90,.140,.105,.012),(1.00,.112,.092,.012),(1.04,.108,.090,.014),(1.12,.116,.103,.022),(1.17,.121,.113,.026),(1.22,.128,.104,.020),(1.27,.140,.084,.008),(1.31,.120,.066,.0),(1.34,.078,.058,.0),(1.37,.056,.054,.0)])
    grid('chemise_t',lambda u,v:(lambda ph:TO(1.325-.32*v-.055*(1-v)**2*math.exp(-(ph/.75)**2),ph,.003+.003*S_(ph*22)*(1-v)))((u-.5)*TAU),72,16,'chemise',.002)
    for sd in'lr':
        sl,_=armpath(sd,[(0,.046),(.12,.058),(.2,.060),(.45,.056),(.62,.058),(.80,.066),(.90,.058),(.95,.036),(1,.034)]);grid('chemise_s'+sd,lambda u,v:sl(u,v,0,.97)+V((0,0,0)),24,44,'chemise',.003);grid('chemise_c'+sd,lambda u,v:sl(u,v,.935,1.0,.003+.004*abs(v-.5),0),24,4,'chemise',.003,(1,.2))
    # 束衣：前中央開縫交叉綁帶
    top=lambda ph:1.225-.012*C_(ph)+.045*sm(.55,1.0,abs(S_(ph)))*(1 if C_(ph)>-.2 else .8)
    for s in(1,-1):grid(f'bodice_{s}',lambda u,v:(lambda ph:TO(top(ph)+(1.015-top(ph))*v,ph,.009))(s*(.20+(math.pi-.20)*u)),34,18,'dress',.005,(.9,.5))
    for i in range(7):
        z=1.195-.025*i;a,b=TO(z,.19,.017),TO(z,-.19,.017);c,d=TO(z-.025,.19,.017),TO(z-.025,-.19,.017)
        for q in(a,b):rivet(f'bodice_e{i}{q.x:.2f}',q,.0036,dark)
        if i<6:tube(f'bodice_x{i}',[a,(a+d)/2+V((0,.003,0)),d],.0018,dark,5);tube(f'bodice_y{i}',[b,(b+c)/2+V((0,.004,0)),c],.0018,dark,5)
    for s in(1,-1):ribbon(f'bodice_st{s}',[TO(1.262,s*1.05,.010),TO(1.30,s*1.2,.012),TO(1.318,s*1.5,.012),TO(1.30,s*1.9,.012),TO(1.255,s*2.1,.010)],.034,'dress',.006,20)
    SK=mkring([(.15,.262,.205,.012),(.40,.236,.180,.012),(.65,.205,.155,.012),(.85,.170,.130,.012),(.95,.135,.108,.013),(1.03,.110,.092,.014)],2.05)
    drape('skirt',SK,1.032,.185,0,TAU,'skirt',.016,.0165,13,208,44,.004,(4,1))
    belt('belt_1',TO,1.030,.036,.022,'leather',.010,.8);buckle('belt_b',TO,1.012,.030,-.15,.021,.021);grid('belt_t',lambda u,v:SK(1.0-.27*v,-.02-.03*v+(u-.5)*.20*(.15/(.15+.08*v)),.034+.006*v),4,16,'leather',.004,(.2,.9))
    p=SK(.90,-.95,.034);X=V((C_(.95),-S_(-.95)*-1,0));n=V((p.x,p.y,0)).normalized();X=V((0,0,1)).cross(n);box('pouch_a',p,(X,n),(.055,.026,.060),'leather');grid('pouch_f',lambda u,v:p+X*(u-.5)*.116+V((0,0,.062-.075*v*(1-.35*(2*u-1)**2)))+n*(.004+.028*sm(0,.25,v)),12,8,'leather',.004,(.5,.5));rivet('pouch_r',p+n*.036-V((0,0,.008)),.007,brass)
    boots(.235,.92)
    # 披肩：後面 V 字，前面兩側垂下，露出胸前
    _,out=surf(['chemise','bodice','skirt'])
    def shl(u,v,ex=0):
        a=(u-.5)*2;s=1 if a>0 else -1;q=abs(a);ph=math.pi-q*(math.pi-.52);fr=sm(.62,1,q);L=(.40-.20*sm(0,.55,q)+.46*sm(.74,1,q))+ex;t=v*L;sn,cs=S_(ph),C_(ph);R0=V((.066*sn,.004+.062*cs,1.372-.030*fr));side=abs(sn)**1.5;re=(.150*side+.070*(1-side));r=min(1,t/(re*1.2));p=R0+V((sn,cs,0)).normalized()*re*S_(r*math.pi/2)-V((0,0,(.075*side+.045)*(1-C_(r*math.pi/2))));e=max(0,t-re*1.2);dn=V((sn*(.60*side)*(1-.9*sm(.45,.75,q)),cs*.12,-1)).normalized();p=p*1;p=V((p.x*s if s<0 else p.x,p.y,p.z))+V((dn.x*s if s<0 else dn.x,dn.y,dn.z))*e
        p=out(p,.012)if p.z<1.33 else p;w=.009*sm(.15,.8,v)*S_(q*24);return p+V((s*sn,cs,.2)).normalized()*w
    grid('shawl_m',lambda u,v:shl(u,v),112,22,'shawl',.006,(2.6,1),None,2)
    rng=np.random.default_rng(3);vs=0
    for i in range(120):
        u=(i+.5)/120;a=shl(u,1);d=(a-shl(u,.93)).normalized();d=(d*.4+V((0,0,-1))).normalized();L=.075*rng.uniform(.8,1.25);j=V(rng.normal(0,.006,3));tube(f'fringe_{i}',[a-d*.006,a+d*L*.35+j*.5,a+d*L*.7+j,a+d*L+j*1.6],lambda t:(.0038-.0016*t),None,4,False,'fringe')
    for s in(1,-1):
        for i in range(4,14):a=shl(.5+s*.5,(i+.5)/14);tube(f'fringe_s{s}{i}',[a,a+V((-s*.012,.006,-.02)),a+V((-s*.016,.008,-.055))],.003,None,4,False,'fringe')
    c=[TO(1.375-.105*S_(t*math.pi/2)**1.0,s*(1.5*(1-t)+.02*t),.006) for s in(1,) for t in np.linspace(0,1,40)];tube('necklace_a',c+[V((-p.x,p.y,p.z)) for p in c[-2::-1]],.0013,steel,5);p=TO(1.262,0,.010);grid('necklace_p',lambda u,v:p+V((S_(v*math.pi)*C_(u*TAU)*.0095,.004+S_(v*math.pi)*S_(u*TAU)*.004,-.012+.017*C_(v*math.pi)-.003*(1-S_(v*math.pi)))),12,10,None,0,None,steel);rivet('necklace_g',p+V((0,.008,-.006)),.0028,gem)
DO['03']=d03
def vestmen(g,TO,top,hem,cellv,cells,open_,RR,roll,lapel=0,fv=0):      # 背心＋襯衫＋捲袖（麵包師、工匠共用）
    grid,armpath=g['grid'],g['armpath']
    grid('shirt_t',lambda u,v:TO(top+.030-fv*max(0,1-abs((u-.5)*TAU)/.55)*(1-v)-(top+.03-hem-.02)*v,(u-.5)*TAU,.002),84,26,cells,.002,(3,1))      # 直向只鋪一次：來回鋪的轉折點減面後會拉成直條紋

    for sd in'lr':
        sl,_=armpath(sd,RR);grid('shirt_s'+sd,lambda u,v:sl(u,v,0,roll),26,34,cells,.003,(1,.8));grid('shirt_r'+sd,lambda u,v:sl(u,min(1,v/.7) if v<.7 else 1-(v-.7)/.3*.35,roll-.075,roll+.008,(.007+.005*S_(min(1,v/.7)*math.pi)) if v<.7 else .007-.019*sm(.7,.9,v),.4),26,12,cells,0,(1,.3))
    for s in(1,-1):
        def f(u,v):
            z=top+.012-(top+.012-hem)*v;p0=lerp(open_,z)[0];ph=p0+(math.pi+.035-p0)*u;hole=sm(.55,1,S_(ph))*sm(top-.16,top-.02,z);w=.003*S_(z*46+u*7);return TO(z,s*ph,.011+w+.007*sm(top-.10,top,z)+.011*sm(hem+.11,hem,z))+V((-s*.014*hole,0,0))
        grid(f'vest_{s}',f,36,30,cellv,.006,(.9,.9))
        if lapel:grid(f'vest_l{s}',lambda u,v:(lambda z:TO(z,s*(lerp(open_,z)[0]+u*.24*S_(math.pi*(.12+.80*v))),.020+.006*S_(u*math.pi)))(top-.010-.19*v),5,14,cellv,.004,(.2,.4))
def d04(g):
    grid,tube,box,rivet,mkring,boots,surf,drape,belt,legs,bow,B,brass,dark=[g[k] for k in'grid tube box rivet mkring boots surf drape belt legs bow B brass dark'.split()];lace=g['lace']
    TO=mkring([(.80,.195,.165,.012),(.92,.200,.172,.022),(1.02,.200,.172,.028),(1.12,.194,.160,.022),(1.22,.188,.144,.010),(1.30,.188,.128,.0),(1.36,.172,.108,-.006),(1.40,.140,.088,-.004),(1.43,.095,.074,.004),(1.47,.066,.066,.010)])
    vestmen(g,TO,1.415,.905,'vest','shirt',[(.90,.62),(1.05,.56),(1.25,.50),(1.36,.46),(1.42,.62)],[(0,.052),(.12,.070),(.24,.074),(.45,.068),(.6,.062),(.8,.052),(1,.046)],.66,1)
    for i in range(5):z=1.20-.058*i;rivet(f'vest_b{i}',TO(z,-.60,.020),.0075,dark)
    legs(.94,.375,[(.37,.074,.0),(.42,.098,.002),(.50,.094,.0),(.70,.106,-.006),(.86,.118,-.006),(.94,.116,.0)],gather=1)
    for sd,sx in(('l',-1),('r',1)):
        Cc,Ff=B['calf_'+sd],B['foot_'+sd]
        def so(u,v,a=.40,b=.07,o=0):z=a+(b-a)*v;c=Cc.lerp(Ff,(Cc.z-z)/(Cc.z-Ff.z));r=lerp([(.06,.040),(.12,.040),(.22,.050),(.31,.060),(.40,.058)],z)[0]+o;an=u*TAU;return V((c.x+r*C_(an),c.y*.7-.004+r*1.08*S_(an),z))
        grid('socks_'+sd,so,30,26,'socks',.003);grid('socks_c'+sd,lambda u,v:so(u,v,.372,.330,.006),30,4,'socks',.005,(1,.2));q=so(.03 if sx>0 else .47,0,.372,.3,.012);[tube(f'socks_t{sd}{k}',[q,q+V((sx*.012,.012*k,-.012)),q+V((sx*.012,.018*k,-.045))],.003,dark,5) for k in(1,-1)]
    boots(.1,1.12,'leather',0,0,True,'shoes')
    AP=mkring([(.40,.245,.215,.030),(.60,.232,.200,.026),(.80,.214,.184,.024),(.90,.206,.177,.024),(.96,.192,.164,.026),(1.0,.190,.162,.028)],2.2)
    drape('apron_m',AP,.955,.445,-1.42,1.42,'apron',.013,.006,5,60,30,.004,(2,1));grid('apron_b',lambda u,v:TO(.985-.036*v,(u-.5)*1.5,.009),20,3,'apron',.004,(1,.2));grid('apron_c',lambda u,v:TO(.965-.020*v,1.45+(TAU-2.9)*u,.030),40,2,'apron',.003,(1,.15));p=TO(.955,math.pi,.032);bow('apron_bow',p,.0,'apron',.075,.15,V((0,-1,0)))
    _,out=surf(['shirt_t','vest'])      # 領巾
    def kc(u,v):ph=(u-.5)*TAU+math.pi;fr=C_(ph);r=.076+.030*v;return V((r*1.02*S_(ph),.008+r*.98*fr,1.475-.052*v-.030*(1+fr)*.5*(1-.2*v)+.004*S_(ph*7+v*5)))+V((0,0,0))
    grid('kerchief_a',kc,48,8,'kerchief',.010);k0=V((0,.112,1.388));box('kerchief_k',k0,((1,0,0),(0,1,0)),(.017,.014,.017),'kerchief')
    for s in(1,-1):grid(f'kerchief_t{s}',lambda u,v:k0+V((s*(.008+.030*v)+(u-.5)*(.020+.055*S_(min(1,v*1.25)*math.pi*.62))*(1-.85*sm(.62,1,v)),.012+.022*v+.006*C_((u-.5)*5),-.010-.125*v)),8,14,'kerchief',.004,(.4,.7))
    e=B['head'];ze=1.564;c=V((0,.026,ze+.088))      # 報童帽
    def cap(u,v):
        a=u*TAU;t=v*math.pi*.60;r=S_(t);pl=1+.018*S_(a*8)*S_(t);R=V((.122,.142,.066));d=V((S_(a)*r*R.x*pl,C_(a)*r*R.y*pl-.012,C_(t)*R.z));return c+d+V((0,-.022*C_(t)*0,.014*(-S_(0))+.012*C_(a)*r*-1))
    grid('cap_t',cap,64,18,'cap',.004);grid('cap_b',lambda u,v:c+V((S_(u*TAU)*(.098+.012*(1-v)),C_(u*TAU)*(.128+.010*(1-v))-.004,-.020-.030*v-.012*C_(u*TAU))),48,4,'cap',.004,(1,.2))
    grid('cap_v',lambda u,v:(lambda a:c+V((S_(a)*(.098+.012*v),C_(a)*(.112+.050*v*C_(a*.9))-.004,-.044-.022*v+.010*(1-C_(a)))))((u-.5)*1.75),20,6,'cap',.007,(.6,.3));rivet('cap_n',c+V((0,-.012,.066)),.009,lace)
DO['04']=d04
def d05(g):
    ribbon=g['ribbon']
    grid,tube,box,rivet,mkring,armpath,boots,surf,drape,belt,bow,B,brass,dark=[g[k] for k in'grid tube box rivet mkring armpath boots surf drape belt bow B brass dark'.split()];lace,gem=g['lace'],g['gem']
    TO=mkring([(.86,.130,.104,.014),(.96,.108,.090,.012),(1.00,.106,.088,.014),(1.08,.114,.102,.020),(1.13,.120,.110,.022),(1.17,.128,.100,.016),(1.21,.142,.088,.008),(1.245,.124,.074,.002),(1.275,.080,.062,.0),(1.30,.054,.052,.0)])
    nk=lambda ph:-.050*math.exp(-(ph/.85)**2)-.020*math.exp(-((abs(ph)-math.pi)/.8)**2)
    grid('blouse_t',lambda u,v:(lambda ph:TO(1.262+nk(ph)*(1-v)-.27*v,ph,.003+.003*S_(ph*24)*(1-v)))((u-.5)*TAU),72,16,'blouse',.002)
    grid('blouse_l',lambda u,v:(lambda ph:TO(1.264+nk(ph)+.008-.020*v,ph,.007+.004*v+.0035*S_(ph*44)))((u-.5)*TAU),180,3,None,.002,None,lace)
    for sd in'lr':
        sl,_=armpath(sd,[(0,.042),(.10,.058),(.2,.068),(.35,.066),(.52,.070),(.64,.070),(.70,.050),(.72,.044),(1,.04)]);grid('blouse_s'+sd,lambda u,v:sl(u,v,0,.71)+V((0,0,.010*S_(v*math.pi*.5)*S_(u*TAU)*0)),30,40,'blouse',.003);grid('blouse_r'+sd,lambda u,v:sl(u,v,.70,.775,.001+.020*v+.006*S_(u*TAU*12)*v,0),96,4,None,.002,None,lace)
    top=lambda ph:1.172+.010*S_(ph)**2*0-(.0 if C_(ph)>0 else .0)
    grid('dress_b',lambda u,v:(lambda ph:TO(1.168-.040*sm(.75,1,abs(S_(ph)))-(.178-.040*sm(.75,1,abs(S_(ph))))*v,ph,.009+.002*S_(ph*16)*v))((u-.5)*TAU),72,16,'dress',.005,(1,.55))
    for s in(1,-1):
        P=[TO(1.135,s*.80,.014),TO(1.165,s*.81,.014),TO(1.20,s*.88,.012),TO(1.232,s*1.15,.012),TO(1.243,s*1.55,.012),TO(1.228,s*2.0,.012),TO(1.20,s*2.20,.012),TO(1.165,s*2.28,.014),TO(1.135,s*2.29,.014)];ribbon(f'dress_s{s}',[p+V((0,0,.004)) for p in P],.040,'dress',.006,28)
    SK=mkring([(.30,.262,.200,.012),(.50,.232,.176,.012),(.70,.196,.150,.012),(.86,.150,.116,.012),(.95,.116,.095,.012),(1.0,.106,.088,.014)],2.05);drape('skirt',SK,.998,.345,0,TAU,'dress',.016,.0155,12,192,38,.004,(3,1))
    an=lambda z:lerp([(.50,.80),(.75,.86),(.99,1.02)],z)[0]
    def ap(u,v,e=0):zb=.548+.05*(2*u-1)**6;z=.992+(zb-.992)*v;ph=(u-.5)*2*(an(z)+e);return SK(z,ph,.026+g['fd'](ph,(.998-z)/.653,12,.0155))
    grid('apron_m',ap,54,28,'apron',.003);edge=[ap(0,t) for t in np.linspace(.03,1,34)]+[ap(t,1) for t in np.linspace(0,1,40)][1:]+[ap(1,t) for t in np.linspace(1,.03,34)][1:];n=len(edge);cen=SK(.75,0,.03)
    grid('apron_l',lambda u,v:(lambda q,o:q+(o*(.026+.0045*S_(u*TAU*27))+V((0,.003,0)))*v)(edge[min(n-1,int(u*(n-1)+.5))],(lambda q:V((q.x,(q.y-cen.y)*.0,q.z-.80)).normalized() if q.z<.60 else V((math.copysign(1,q.x),-.5,-.1)).normalized())(edge[min(n-1,int(u*(n-1)+.5))])),n-1,3,None,.002,None,lace)
    belt('sash_b',TO,1.012,.040,.031,'sash');bow('sash_f',TO(.992,-.62,.030),.050,'sash',.050,.28,TO(.99,-.62,1).normalized()*1+V((0,0,-.99)) if 0 else V((-.42,.9,0)).normalized());bow('sash_k',TO(.992,math.pi,.030),.055,'sash',.060,.26,V((0,-1,0)))
    boots(.222,1.0,'boot',1,.0)
    # 花籃（左手提）：編織籃身、提把、滿滿的小花
    H=B['hand_l'];c=V((-.545,.315,.660));tube('basket_rim',[c+V((.118*C_(a),.098*S_(a),.128)) for a in np.linspace(0,TAU,28,endpoint=False)],lambda t:.0085+.0015*S_(t*88),None,8,True,'wicker');tube('basket_base',[c+V((.080*C_(a),.067*S_(a),.004)) for a in np.linspace(0,TAU,24,endpoint=False)],.007,None,8,True,'wicker')
    grid('basket_b',lambda u,v:c+V(((.116-.036*v)*C_(u*TAU)*(1+.022*S_(u*TAU*18)*(1 if int(v*11)%2 else -1)),(.096-.029*v)*S_(u*TAU)*(1+.022*S_(u*TAU*18)*(1 if int(v*11)%2 else -1)),.128*(1-v))),108,11,'wicker',0,(2,1));grid('basket_f',lambda u,v:c+V((.078*v*C_(u*TAU),.065*v*S_(u*TAU),.004)),16,2,'wicker',0)
    grid('basket_e',lambda u,v:c+V((.108*v*C_(u*TAU),.089*v*S_(u*TAU),.118+.025*(1-v*v))),16,3,None,0,None,g['flat']('leafy',(.045,.085,.03),.85,0))
    tube('basket_h',[c+V((.112*C_(a),0,.125+.120*S_(a))) for a in np.linspace(0,math.pi,24)],lambda t:.0065+.0012*S_(t*70),None,8,False,'wicker')
    rg=np.random.default_rng(5);PC=[g['flat'](n,q,.75,0) for n,q in(('pinkf',(.52,.20,.34)),('purf',(.27,.17,.46)),('whtf',(.72,.66,.62)),('roz',(.45,.11,.22)))];LF=bpy.data.materials['N_leafy'+who_(g)];VS=[[] for _ in range(6)];FS=[[] for _ in range(6)];YL=g['flat']('yolk',(.60,.38,.06),.7,0)
    def fl(ci,p,n,R,k):
        X=n.cross(V((.3,.2,1))).normalized();Y=n.cross(X)
        for q in range(k):
            a=q/k*TAU+rg.uniform(-.1,.1);d=X*C_(a)+Y*S_(a);e=n.cross(d);i=len(VS[ci]);VS[ci]+=[p,p+d*R*.55+e*R*.34+n*R*.22,p+d*R+n*R*.10,p+d*R*.55-e*R*.34+n*R*.22];FS[ci]+=[(i,i+1,i+2,i+3)]
        i=len(VS[5]);VS[5]+=[p+n*R*.16+(X*C_(a)+Y*S_(a))*R*.17 for a in np.linspace(0,TAU,6,endpoint=False)];FS[5].append(tuple(range(i,i+6)))
    for i in range(150):
        a=rg.uniform(0,TAU);q=math.sqrt(rg.uniform(0,1));b=c+V((.112*q*C_(a),.093*q*S_(a),.120));n=V((C_(a)*q*.8,S_(a)*q*.8,1)).normalized();L=rg.uniform(.022,.085)*(1.15-.4*q);p=b+n*L+V(rg.normal(0,.006,3))
        X=n.cross(V((0,1,.2))).normalized();j=len(VS[4]);VS[4]+=[b-X*.0012,b+X*.0012,p+X*.0010,p-X*.0010];FS[4].append((j,j+1,j+2,j+3))
        for s in(1,-1):m=b.lerp(p,.55);d=(X*s+n*.6).normalized();e=n.cross(X)*.005;j=len(VS[4]);VS[4]+=[m,m+d*.012+e,m+d*.026,m+d*.012-e];FS[4].append((j,j+1,j+2,j+3))
        if i%4==1:
            for w in range(6):fl(1,p+n*(.007*w-.012)+V(rg.normal(0,.0035,3)),(n+V(rg.normal(0,.8,3))).normalized(),.0065,5)
        elif i%9==0:
            for w,(R,k) in enumerate(((.020,7),(.015,6),(.010,5))):fl(3,p+n*.003*w,n,R,k)
        else:fl(int(rg.integers(0,3)),p,(n+V(rg.normal(0,.3,3))).normalized(),rg.uniform(.010,.016),int(rg.integers(5,9)))
    for ci in range(6):g['mesh'](f'basket_flower{ci}',VS[ci],FS[ci],(PC+[LF,YL])[ci])
    c=[TO(1.300-.075*S_(t*math.pi/2),1.5*(1-t)+.02*t,.005) for t in np.linspace(0,1,40)];tube('necklace_a',c+[V((-p.x,p.y,p.z)) for p in c[-2::-1]],.0012,brass,5);p=c[-1]+V((0,.004,-.010));[rivet(f'necklace_h{s}',p+V((s*.0035,0,.002)),.0052,gem) for s in(1,-1)];rivet('necklace_h0',p+V((0,0,-.004)),.0045,gem)
DO['05']=d05
def d06(g):
    ribbon=g['ribbon']
    grid,tube,box,rivet,mkring,boots,surf,drape,belt,buckle,legs,B,brass,dark,steel=[g[k] for k in'grid tube box rivet mkring boots surf drape belt buckle legs B brass dark steel'.split()]
    TO=mkring([(.78,.168,.128,.006),(.90,.172,.132,.012),(1.00,.170,.130,.016),(1.10,.172,.130,.012),(1.20,.176,.124,.004),(1.27,.178,.112,-.004),(1.33,.160,.096,-.008),(1.37,.125,.078,-.004),(1.40,.085,.068,.004),(1.43,.060,.060,.010)])
    vestmen(g,TO,1.375,.895,'vest','shirt',[(.89,.04),(1.10,.04),(1.18,.10),(1.30,.42),(1.38,.66)],[(0,.050),(.12,.067),(.24,.070),(.45,.064),(.6,.057),(.8,.05),(1,.044)],.68,0,.07)
    grid('shirt_p',lambda u,v:TO(1.333-.09*v,(u-.5)*.26,.006),4,8,'shirt',.003,(.1,.3));[rivet(f'shirt_b{i}',TO(1.322-.034*i,0,.012),.0045,dark) for i in range(3)]
    for s in(1,-1):grid(f'shirt_c{s}',lambda u,v:(lambda ph:V((s*(.062+.018*v)*S_(ph),.008+(.064+.020*v)*C_(ph),1.432-.040*v-.052*((1+C_(ph))*.5)**2-.040*v*sm(.5,1,C_(ph)))))(.40-.06*v+(math.pi-.40+.06*v)*u),24,5,'shirt',.004,(.5,.2))
    legs(.92,.20,[(.18,.050,-.004),(.27,.050,-.008),(.32,.066,-.007),(.36,.072,-.004),(.50,.080,.004),(.68,.090,-.004),(.84,.104,-.008),(.92,.106,-.002)]);boots(.292,1.10,'boot',0,.060)
    AP=mkring([(.40,.232,.172,.024),(.60,.220,.160,.020),(.80,.200,.146,.016),(.93,.184,.138,.014),(1.05,.176,.134,.014),(1.20,.178,.128,.006),(1.26,.180,.118,.0)],2.3)
    hw=lambda z:lerp([(.42,1.48),(.96,1.42),(1.04,1.20),(1.12,.88),(1.20,.70),(1.25,.62)],z)[0]
    grid('apron_m',lambda u,v:(lambda z:AP(z,(u-.5)*2*hw(z),.020+.005*sm(.9,.5,z)*S_(u*21)))(1.248-.808*v),52,46,'apron',.005)
    P=lambda z,s,o=.028:AP(z,s*hw(z)*.86,o)
    for s in(1,-1):
        Q=[P(1.225,s),P(1.248,s,.030),TO(1.30,s*.60,.026),TO(1.345,s*.80,.024),TO(1.378,s*1.35,.022),TO(1.345,s*2.25,.024),TO(1.26,s*2.72,.022),TO(1.15,s*3.10,.024),TO(1.06,-s*2.86,.022),TO(.985,-s*2.45,.022)];F=[]
        for a,b in zip(Q,Q[1:]):F+=[a.lerp(b,t) for t in(0,.34,.67)]
        F.append(Q[-1])
        for _ in range(3):F=[F[0]]+[(a+b*2+c)/4 for a,b,c in zip(F,F[1:],F[2:])]+[F[-1]]
        _,ou=surf(['vest','shirt_t','apron_m']);F=[ou(p,.007) for p in F];ribbon(f'straps_{s}',F,.030,'leather');rivet(f'straps_r{s}',P(1.232,s,.037),.0062);rivet(f'straps_q{s}',P(1.208,s,.036),.0055)
    rivet('straps_x',TO(1.15,math.pi,.032),.006);grid('straps_w',lambda u,v:TO(.985-.028*v,1.35+(TAU-2.7)*u,.021),36,3,'leather',.004,(1,.2))
    belt('toolbelt_b',AP,.945,.048,.031,'leather');buckle('toolbelt_k',AP,.921,.042,.05,.027,.024)
    for i,(ph,w,h) in enumerate(((.86,.040,.062),(1.30,.036,.058),(-.90,.034,.062),(-1.30,.038,.060),(2.2,.050,.045),(-2.2,.050,.045))):
        q=AP(.858,ph,.055 if abs(ph)<2 else .044);n=V((q.x*.75,q.y,0)).normalized();X=V((0,0,1)).cross(n);box(f'toolbelt_p{i}',q,(X,n),(w,.021,h),'leather');grid(f'toolbelt_f{i}',lambda u,v:q+X*(u-.5)*2.08*w+V((0,0,h*.98-.026*v))+n*(.012+.012*v),8,3,'leather',.005,(.3,.2));rivet(f'toolbelt_r{i}',q+n*.026+V((0,0,h-.018)),.0045)
        if i<4:
            for j in range(3 if i!=1 else 2):
                a=q+X*(j-1)*w*.55+V((0,0,h*.6));mt=(brass,steel,g['wood'])[(i+j)%3];tube(f'toolbelt_t{i}{j}',[a,a+V((0,0,.030)),a+V((0,0,.034)),a+V((0,0,.085+.012*((i*3+j)%4)))],lambda t:.0036 if t<.4 else .0068-.002*(t>.95),mt,8)
    k=AP(.905,-.62,.052);tube('toolbelt_kr',[k+V((.013*C_(a),0,.013*S_(a))) for a in np.linspace(0,TAU,16,endpoint=False)],.0016,brass,5,True)
    for j,(dx,L) in enumerate(((-.008,.055),(.004,.066),(.014,.048))):a=k+V((dx,.002*j,-.014));tube(f'toolbelt_ky{j}',[a,a-V((0,0,L))],.0021,brass,6);tube(f'toolbelt_kh{j}',[a+V((.008*C_(t),0,.004+.008*S_(t)-.006)) for t in np.linspace(0,TAU,12,endpoint=False)],.0021,brass,5,True);box(f'toolbelt_kb{j}',a+V((.006,0,-L+.006)),((1,0,0),(0,1,0)),(.006,.0016,.006),None,brass)
DO['06']=d06
def d13(g):
    ribbon=g['ribbon']
    grid,tube,box,rivet,mkring,armpath,boots,surf,drape,belt,buckle,legs,B,brass,dark,steel=[g[k] for k in'grid tube box rivet mkring armpath boots surf drape belt buckle legs B brass dark steel'.split()]
    TO=mkring([(.90,.176,.130,.006),(1.00,.164,.124,.008),(1.06,.166,.128,.010),(1.16,.180,.142,.014),(1.26,.194,.148,.014),(1.34,.196,.136,.006),(1.40,.178,.114,-.002),(1.45,.130,.090,-.002),(1.49,.085,.076,.006),(1.53,.062,.064,.012)])
    grid('gambeson_t',lambda u,v:TO(1.51-.55*v,(u-.5)*TAU,.002),64,24,'quilt',.003);grid('gambeson_c',lambda u,v:(lambda ph:V((.069*S_(ph),.010+.070*C_(ph),1.545-.060*v-.012*C_(ph))))(.05+(TAU-.1)*u),44,5,'quilt',.007,(1,.3))
    for sd in'lr':
        sl,_=armpath(sd,[(0,.056),(.12,.074),(.24,.077),(.45,.070),(.6,.062),(.8,.054),(1,.046)]);grid('gambeson_s'+sd,lambda u,v:sl(u,v)+V((0,0,.0)),28,54,'quilt',.004);[grid(f'gambeson_q{sd}{i}',lambda u,v:sl(u,v,.22+.055*i,.275+.055*i,.001+.006*S_(v*math.pi),0),28,4,'quilt',0,(1,.12)) for i in range(7)]
        def vb(u,v):t=.70+.22*v;return sl(u,0,t,t,.013+.012*(1-v)+.003*math.exp(-((v-.03)/.05)**2),0)
        grid(f'vambrace_{sd}',vb,30,14,'steel',.004,(1,.7));[tube(f'vambrace_e{sd}{i}',[vb(a,k) for a in np.linspace(0,1,30,endpoint=False)],.0034,steel,6,True) for i,k in enumerate((0,1))];grid(f'glovecuff_{sd}',lambda u,v:sl(u,v,.90,.985,.006+.010*(1-v),0),26,6,'glove',.004,(1,.3))
        for i in range(4):rivet(f'vambrace_r{sd}{i}',vb(.25*i+.1,.08),.004,steel)
    # 胸甲：前後兩片，中線微凸
    for nm,c0 in(('f',0),('b',math.pi)):
        def br(u,v):
            a=(u-.5)*2;top=1.425-.055*math.exp(-(a/.42)**2)-.09*sm(.72,1,abs(a));z=top+(1.050-top)*v;ph=c0+a*(1.40 if c0==0 else 1.42);bul=.020*math.exp(-((z-1.24)/.12)**2)*math.exp(-(a/.55)**2)+.006*math.exp(-(a/.05)**2)*(c0==0);return TO(z,ph,.022+bul)
        grid('breastplate_'+nm,br,48,26,'steel',.006);E=[br(t,0) for t in np.linspace(0,1,40)]+[br(1,t) for t in np.linspace(0,1,20)][1:]+[br(t,1) for t in np.linspace(1,0,40)][1:]+[br(0,t) for t in np.linspace(1,0,20)][1:-1];tube('breastplate_e'+nm,E,.0050,steel,6,True)
        for i in range(8):rivet(f'breastplate_r{nm}{i}',br(.06+.88*i/7,.955)+V((0,.003*C_(c0),0)),.0042,steel)
    belt('belt_1',TO,1.052,.046,.034,'leather');buckle('belt_b',TO,1.029,.044,0,.028,.025);belt('belt_2',TO,1.005,.026,.040,'leather',.020,2.2)
    SK=mkring([(.55,.262,.196,.004),(.75,.222,.166,.006),(.90,.192,.146,.008),(1.02,.172,.134,.010)],2.2)
    for lay,(z1,o,gap) in enumerate(((.810,.036,.05),(.600,.018,.20))):
        for i,(a0,a1) in enumerate(((gap,1.32),(-1.32,-gap),(1.38,math.pi-.06),(-math.pi+.06,-1.38))):
            def tf(u,v):z=1.010+(z1-1.010)*v;ph=a0+(a1-a0)*u;puff=.008*(S_(u*math.pi)**.4)*(S_(min(1,v+.05)*math.pi)**.4);return SK(z,ph,o+puff+.012*v*lay*S_(ph*4))
            grid(f'tasset_{lay}{i}',tf,22,20,'quilt',.012,(.62,.62))
    grid('mail_s',lambda u,v:SK(1.0-.19*v,(u-.5)*TAU,.006),60,16,'mail',.003)
    legs(1.0,.36,[(.36,.056,.0),(.41,.064,.0),(.48,.080,.004),(.70,.094,-.004),(.88,.108,-.006),(1.0,.108,.0)],'wool')
    for sd,sx in(('l',-1),('r',1)):
        Cc=B['calf_'+sd];c=V((Cc.x,Cc.y*.7+.004,Cc.z+.005))
        def kn(u,v):t=(v-.5)*2;a=(u-.5)*2.5*(1-.30*t*t);bul=.022*math.exp(-(t/.55)**2);r=.084-.006*t*t+bul*C_(a*.8);return c+V((S_(a)*r,C_(a)*r*1.06,-t*.075-.010*math.exp(-(a/.4)**2)*(t>0)*t))
        grid('knee_'+sd,kn,26,18,'steel',.005,(.6,.6));E=[kn(t,0) for t in np.linspace(0,1,20)]+[kn(1,t) for t in np.linspace(0,1,14)][1:]+[kn(t,1) for t in np.linspace(1,0,20)][1:]+[kn(0,t) for t in np.linspace(1,0,14)][1:-1];tube('knee_e'+sd,E,.0040,steel,6,True);[grid(f'knee_s{sd}{k}',lambda u,v:(lambda a:c+V((.090*S_(a),.090*C_(a),k*.032+(v-.5)*.020)))(1.10+(TAU-2.2)*u),24,2,'leather',.004,(1,.2)) for k in(1,-1)];[rivet(f'knee_r{sd}{i}',kn(.06+.88*(i%2),.12+.76*(i//2)),.0045,steel) for i in range(4)]
    boots(.405,1.10,'boot',1,.055)
    og=next(o for o in g['sc'].objects if o.type=='MESH' and 'gloves' in o.name and not o.name.startswith('N_'));o=og.copy();o.data=og.data.copy();o.name='N_gloveshand';g['sc'].collection.objects.link(o);o.hide_render=False
    for sd,sx in(('l',-1),('r',1)):      # 肩甲：四片往外下層疊
        A,E_,_h=B['upperarm_'+sd],B['lowerarm_'+sd],0;d=(E_-A).normalized();Y=V((0,1,0));Zn=d.cross(Y).normalized();Zn=Zn if Zn.z>0 else -Zn
        for i in range(4):
            r=.116-.005*i;s0=-.052+.036*i;cc=A+d*s0
            def pl(u,v):a=(u-.5)*2.9;f=(S_((v*.75+.25)*math.pi/2) if i==0 else 1);return cc+d*(.050*v-(.012 if i==0 else 0))+(Zn*C_(a)+Y*S_(a))*(r*f+.006*v)
            grid(f'pauldron_{sd}{i}',pl,26,8,'steel',.004,(.8,.3));tube(f'pauldron_e{sd}{i}',[pl(t,1) for t in np.linspace(0,1,22)],.0032,steel,6);[rivet(f'pauldron_r{sd}{i}{k}',pl(.08+.84*k,.6),.0042,steel) for k in(0,1)]
    Q=[TO(1.435,.62,.032),TO(1.40,.50,.040),TO(1.31,.22,.050),TO(1.20,-.18,.050),TO(1.10,-.62,.042),TO(1.045,-.95,.046)];F=[]
    for a,b in zip(Q,Q[1:]):F+=[a.lerp(b,t) for t in(0,.25,.5,.75)]
    F.append(Q[-1])
    for _ in range(3):F=[F[0]]+[(a+b*2+c)/4 for a,b,c in zip(F,F[1:],F[2:])]+[F[-1]]
    _,ou=surf(['breastplate','gambeson_t']);F=[ou(p,.008) for p in F];ribbon('baldric_a',F,.034,'leather');p=F[9]+V((0,.010,0));tube('baldric_b',[p+V((a*.022,0,b*.022)) for a,b in((-1,-.4),(.4,-1),(1,.4),(-.4,1))],.0036,brass,6,True)
    q=SK(.905,-.98,.070);n=V((q.x*.8,q.y,0)).normalized();X=V((0,0,1)).cross(n);box('pouch_a',q,(X,n),(.055,.030,.058),'leather');grid('pouch_f',lambda u,v:q+X*(u-.5)*.118+V((0,0,.060-.078*v*(1-.3*(2*u-1)**2)))+n*(.005+.031*sm(0,.25,v)),12,8,'leather',.004,(.5,.5));rivet('pouch_r',q+n*.040-V((0,0,.010)),.007)
    # 斗篷：雙肩圓扣固定，背後一大片垂到小腿
    _,out=surf(['gambeson_t','breastplate','tasset'])
    def ck(u,v):
        a=(u-.5)*2;s=1 if a>0 else -1;q_=abs(a);ph=math.pi-q_*(math.pi-.62-1.5*sm(.11,.36,v));fr=sm(.70,1,q_);sn,cs=S_(ph),C_(ph);t=v*(1.06-.03*fr);R0=V((.088*sn,.004+.082*cs,1.500-.045*fr));side=abs(sn)**1.5;re=.142*side+.122*(1-side);r=min(1,t/(re*1.15));p=R0+V((sn,cs,0)).normalized()*re*S_(r*math.pi/2)-V((0,0,(.055*side+.040)*(1-C_(r*math.pi/2))));e=max(0,t-re*1.15);back=sm(.0,.12,e);dn=V((sn*.23,-.15-.02*fr,-1)).normalized();p=p+dn*e;p=V((p.x*s if s<0 else p.x,p.y,p.z))
        p=out(p,.036) if p.z<1.46 and p.z>.60 else p;w=(.020*S_(a*17)+.007*S_(a*39+1))*sm(.10,.6,v);return p+V((s*sn,cs,.1)).normalized()*w
    grid('cloak_m',ck,120,46,'wool',.006,(4,2),None,3);grid('cloak_h',lambda u,v:(lambda ph:V(((.100+.030*S_(v*math.pi))*S_(ph)*1.12,-.010+(.092+.034*S_(v*math.pi))*C_(ph),1.505-.022*v+.026*C_(v*math.pi)-.028*(1+C_(ph))*.5+.006*S_(ph*9))))(.72+(TAU-1.44)*u),52,10,'wool',.006,(1,.3))
    for s in(1,-1):
        for w,pt in((0,ck(.5+s*.485,.10)+V((0,.014,.004))),(1,V((s*.115,-.118,1.44)))):nv=V((0,1 if w==0 else -1,.35)).normalized();X=nv.cross(V((0,0,1))).normalized();Y=X.cross(nv);[grid(f'clasps_{s}{w}{j}',lambda u,v:pt+(X*C_(u*TAU)+Y*S_(u*TAU))*rr*v+nv*(hh*(1-v*v)),20,4,None,.003,None,brass) for j,(rr,hh) in enumerate(((.024,.006),(.010,.011)))]
    # 長劍（右腰斜掛）
    a,b=V((.150,.165,1.105)),V((.262,.020,.480));d=(b-a).normalized();X=d.cross(V((0,1,0))).normalized();L=(b-a).length
    tube('sword_g',[a+d*t for t in np.linspace(.018,.125,12)],lambda t:.0115+.0012*S_(t*50),dark,10);rivet('sword_p',a,.020,steel);tube('sword_x',[a+d*(.135+.012*t*t)+X*.075*t for t in np.linspace(-1,1,13)],lambda t:.0075+.002*abs(2*t-1),steel,8);tube('scabbard_a',[a+d*t for t in np.linspace(.145,L-.05,14)],lambda t:(.0225-.005*t,.0125),None,12,False,'leather');tube('scabbard_t',[a+d*t for t in np.linspace(L-.055,L+.01,8)],lambda t:(.0195*(1-t**2.5)+.002,.014*(1-t**2.5)+.002),steel,12);tube('scabbard_m',[a+d*t for t in(.145,.19)],(.025,.0155),steel,12)
    # 長矛：斜背在斗篷外
    a,b=V((.235,-.262,2.02)),V((-.235,-.372,.36));d=(a-b).normalized();X=d.cross(V((0,1,0))).normalized();Y=X.cross(d);tube('spear_a',[b.lerp(a,t) for t in np.linspace(0,.86,20)],.0135,g['wood'],10);tube('spear_c',[b.lerp(a,t) for t in np.linspace(.84,.89,6)],lambda t:.0185-.004*t,steel,10);tube('spear_e',[b.lerp(a,t) for t in(-.004,.03)],.0165,steel,10)
    grid('spear_h',lambda u,v:b.lerp(a,.88+.13*v)+(X*C_(u*TAU)*.030+Y*S_(u*TAU)*.0075)*(sm(0,.22,v)*(1-v)**.75*1.25+.10*(1-v)),12,16,None,0,None,steel);[tube(f'spear_w{i}',[b.lerp(a,q)+(X*C_(w)+Y*S_(w))*.0150 for w in np.linspace(0,TAU*7,90) for q in(z0+.0035*w/TAU,)],.0024,dark,5) for i,z0 in enumerate((.42,.62))]
DO['13']=d13
