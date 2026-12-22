# 史萊姆王高畫質樣圖：STYLE='dark'（寫實暗黑）或 'poly'（精緻低多邊形）。在 Blender 4.3.2（MCP）執行，另開新場景，不動原本的場景
import bpy, math, random
from mathutils import Vector, noise
def build(STYLE):
    R=random.Random(7); D=STYLE=='dark'; name='SK_'+STYLE
    old=bpy.data.scenes.get(name)
    if old:
        for o in list(old.objects): bpy.data.objects.remove(o,do_unlink=True)
        bpy.data.scenes.remove(old)
    sc=bpy.data.scenes.new(name); bpy.context.window.scene=sc
    def add(o): sc.collection.objects.link(o); return o
    def mat(n,col,rough=.5,metal=0,**k):
        m=bpy.data.materials.new(name+n); m.use_nodes=True; b=next(x for x in m.node_tree.nodes if x.type=='BSDF_PRINCIPLED')
        b.inputs['Base Color'].default_value=(*col,1); b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal
        for a,v in k.items(): b.inputs[a.replace('_',' ')].default_value=v
        return m,b
    def ob(n,vs,fs,m,smooth=False):
        me=bpy.data.meshes.new(n); me.from_pydata(vs,[],fs); me.materials.append(m); me.validate()
        for p in me.polygons: p.use_smooth=smooth
        o=add(bpy.data.objects.new(n,me)); bpy.context.view_layer.objects.active=o; return o
    def mod(o,t,**k):
        x=o.modifiers.new(t,t)
        for a,v in k.items(): setattr(x,a,v)
        return o
    def bake(o):
        me=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear(); o.data=me; return o
    # --- 果凍身體：球團融合（重心低、底部攤開、側面垂流）
    mb=bpy.data.metaballs.new(name); mb.resolution=.07; mb.render_resolution=.07; mb.threshold=.35; mo=add(bpy.data.objects.new(name+'mb',mb))
    def ball(x,y,z,r,s=(1,1,1)):
        e=mb.elements.new(type='ELLIPSOID'); e.co=(x,y,z); e.radius=r; e.size_x,e.size_y,e.size_z=s; e.stiffness=2
    ball(0,0,.95,1.75,(1,.95,.86)); ball(0,.05,1.75,1.15,(1,.95,.8)); ball(0,0,.28,2.1,(1,1,.27))
    for i in range(13):
        a=i/13*math.tau+R.uniform(-.15,.15); d=R.uniform(1.35,1.75); ball(math.cos(a)*d,math.sin(a)*d,.13,R.uniform(.42,.72),(1,1,.45))
    for i in range(9):
        a=i/9*math.tau+.3; z=R.uniform(.65,1.2); d=1.28-.2*z; ball(math.cos(a)*d,math.sin(a)*d,z,R.uniform(.3,.42),(.7,.7,1.5))
    bpy.context.view_layer.update()
    me=bpy.data.meshes.new_from_object(mo.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(mo,do_unlink=True)
    body=add(bpy.data.objects.new(name+'body',me))
    for v in me.vertices:
        c=v.co; n=noise.noise(c*1.3+Vector((3,1,7)))*.09+(noise.noise(c*3.1)*.03 if D else 0); c+=v.normal*n; c.z=max(c.z,0)
    if D: mod(body,'SUBSURF',levels=1,render_levels=1)
    else: mod(body,'SMOOTH',iterations=4,factor=.5); mod(body,'DECIMATE',ratio=min(1,1500/max(1,len(me.polygons)*2)))
    bake(body); body.data.polygons.foreach_set('use_smooth',[D]*len(body.data.polygons))
    g,b=mat('gel',(.10,.42,.13) if D else (.16,.62,.30),.09 if D else .28,0,Coat_Weight=.7 if D else .25,Coat_Roughness=.05,Transmission_Weight=0,IOR=1.18)
    nt=g.node_tree; g.use_raytrace_refraction=True; g.thickness_mode='SPHERE'
    geo=nt.nodes.new('ShaderNodeNewGeometry'); sep=nt.nodes.new('ShaderNodeSeparateXYZ'); rp=nt.nodes.new('ShaderNodeValToRGB'); mp=nt.nodes.new('ShaderNodeMapRange')
    mp.inputs['From Min'].default_value=0; mp.inputs['From Max'].default_value=2.6; nt.links.new(geo.outputs['Position'],sep.inputs[0]); nt.links.new(sep.outputs['Z'],mp.inputs['Value']); nt.links.new(mp.outputs[0],rp.inputs[0])
    cs=[(0,(.004,.018,.010)),(.4,(.018,.085,.028)),(1,(.085,.20,.05))] if D else [(0,(.008,.12,.12)),(.45,(.03,.36,.16)),(1,(.32,.74,.14))]
    el=rp.color_ramp.elements; el[0].position,el[0].color=0,(*cs[0][1],1); el[1].position,el[1].color=1,(*cs[2][1],1); e=el.new(cs[1][0]); e.color=(*cs[1][1],1)
    nt.links.new(rp.outputs[0],b.inputs['Base Color'])
    lw=nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs[0].default_value=.35; mul=nt.nodes.new('ShaderNodeMath'); mul.operation='MULTIPLY'; mul.inputs[1].default_value=.35 if D else .15
    nt.links.new(lw.outputs['Facing'],mul.inputs[0])
    # 透光：視線離體內核心越近越亮（exp(-(距離/半徑)^2)），three.js 可以照抄同一條公式
    def nd(t,**k):
        x=nt.nodes.new(t)
        for a,v in k.items(): setattr(x,a,v)
        return x
    su=nd('ShaderNodeVectorMath',operation='SUBTRACT'); su.inputs[0].default_value=(0,.1,.72); nt.links.new(geo.outputs['Position'],su.inputs[1]); cr=nd('ShaderNodeVectorMath',operation='CROSS_PRODUCT'); nt.links.new(su.outputs[0],cr.inputs[0]); nt.links.new(geo.outputs['Incoming'],cr.inputs[1])
    ln=nd('ShaderNodeVectorMath',operation='LENGTH'); nt.links.new(cr.outputs[0],ln.inputs[0]); dv=nd('ShaderNodeMath',operation='DIVIDE'); nt.links.new(ln.outputs['Value'],dv.inputs[0]); dv.inputs[1].default_value=.95; pw=nd('ShaderNodeMath',operation='POWER'); nt.links.new(dv.outputs[0],pw.inputs[0]); pw.inputs[1].default_value=2
    ng=nd('ShaderNodeMath',operation='MULTIPLY'); nt.links.new(pw.outputs[0],ng.inputs[0]); ng.inputs[1].default_value=-1; ex=nd('ShaderNodeMath',operation='EXPONENT'); nt.links.new(ng.outputs[0],ex.inputs[0]); cl=nd('ShaderNodeMix',data_type='RGBA'); nt.links.new(ex.outputs[0],cl.inputs[0])
    ci=[x for x in cl.inputs if x.type=='RGBA']; nt.links.new(rp.outputs[0],ci[0]); ci[1].default_value=(.30,.80,.03,1); ad=nd('ShaderNodeMath',operation='MULTIPLY_ADD'); nt.links.new(ex.outputs[0],ad.inputs[0]); ad.inputs[1].default_value=.30 if D else .30; nt.links.new(mul.outputs[0],ad.inputs[2])
    nt.links.new(ad.outputs[0],b.inputs['Emission Strength']); nt.links.new([x for x in cl.outputs if x.type=='RGBA'][0],b.inputs['Emission Color'])
    body.data.materials.clear(); body.data.materials.append(g)
    # --- 表面取點：把五官貼在真正的表面上
    def surf(ax,z):
        d=Vector((math.sin(ax),-math.cos(ax),0)); ok,p,n,_=body.ray_cast(Vector((0,0,z))+d*4,-d); return p,n
    def ico(n,p,r,m,sub=2,s=(1,1,1),smooth=True,rot=None):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=sub,radius=r,location=p); o=bpy.context.object; o.name=n; o.scale=s
        if rot: o.rotation_mode='QUATERNION'; o.rotation_quaternion=rot
        o.data.materials.append(m); o.data.polygons.foreach_set('use_smooth',[smooth]*len(o.data.polygons)); return o
    sock,_=mat('sock',(.004,.012,.006),.35); eye,_=mat('eye',(.25,.04,0),.15,0,Emission_Color=(1,.17,0,1),Emission_Strength=1.6 if D else 1.1); pup,_=mat('pup',(.01,.005,0),.2)
    QS=.5
    for sx in(-1,1):
        p,n=surf(.36*sx,1.62); q=n.to_track_quat('Z','Y')
        ico('socket',p-n*.05,.25,sock,3 if D else 1,(1.15,.72,.45),D,q); ico('eye',p+n*.045,.125,eye,3 if D else 1,(1.1,.8,.5),D,q); ico('pupil',p+n*.105,.05,pup,2 if D else 1,(.45,1.5,.35),D,q)
        # 壓低的眉肉（兇）：同一種果凍
        bp=p+Vector((-.03*sx,0,.15))+n*.09; o=ico('brow',bp,.27,g,3 if D else 1,(1.35,.42,.42),D,q); o.rotation_quaternion=q@__import__('mathutils').Quaternion((0,0,1),QS*sx)
    # 嘴：從身體真的挖進去（布林相減），嘴角往下、上下利牙長在嘴緣
    N=24; top=[];bot=[]; mth,_=mat('mouth',(.05,.006,.012) if D else (.10,.012,.03),.3,0,Coat_Weight=.6)
    shp=lambda u:(1.06-.20*u*u+.17*(1-abs(u)**2.6), 1.06-.20*u*u-.20*(1-abs(u)**2.6)-.012)
    for k in range(N+1):
        u=k/N*2-1; z1,z0=shp(u)
        for L,z in((top,z1),(bot,z0)): p,n=surf(u*.68,z); L.append(p)
    ring=top+bot[::-1]; M=len(ring); fr=[Vector((v.x*1.02,v.y-.5,v.z)) for v in ring]; bk=[Vector((v.x*.72,v.y*.45,(v.z-1)*.75+1)) for v in ring]
    cut=ob('cut',fr+bk,[tuple(range(M))[::-1],tuple(range(M,2*M))]+[(k,(k+1)%M,M+(k+1)%M,M+k) for k in range(M)],mth)
    bpy.ops.object.select_all(action='DESELECT'); cut.select_set(True); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.normals_make_consistent(inside=False); bpy.ops.object.mode_set(mode='OBJECT')
    mod(body,'BOOLEAN',operation='DIFFERENCE',object=cut,solver='EXACT',material_mode='TRANSFER'); bpy.context.view_layer.update(); bake(body); bpy.data.objects.remove(cut,do_unlink=True)
    tm,_=mat('tooth',(.40,.32,.18) if D else (.93,.88,.72),.35)
    def cone(p,d,r,h,m,seg,bend=0):
        q=d.to_track_quat('Z','Y'); vs=[]; K=5
        for k in range(K):
            t=k/K; vs+=[p+q@Vector((math.cos(j/seg*math.tau)*r*(1-t)**.75,math.sin(j/seg*math.tau)*r*(1-t)**.75+bend*t*t,h*t)) for j in range(seg)]
        vs.append(p+q@Vector((0,bend,h))); fs=[(k*seg+j,k*seg+(j+1)%seg,(k+1)*seg+(j+1)%seg,(k+1)*seg+j) for k in range(K-1) for j in range(seg)]+[((K-1)*seg+j,(K-1)*seg+(j+1)%seg,K*seg) for j in range(seg)]
        return ob('cone',vs,fs,m,D)
    for L,sg,ks in((top,-1,range(3,N-2,2)),(bot,1,range(4,N-3,2))):
        for k in ks:
            f=1-abs(k/N*2-1)**2; big=1.5 if (sg<0 and k in(7,17)) or (sg>0 and k in(8,16)) else .95; inn=Vector((-L[k].x,-L[k].y,0)).normalized()
            cone(L[k]+inn*.06-Vector((0,0,sg*.03)),Vector((R.uniform(-.12,.12),0,sg)).normalized(),.052*big,(.09+.09*f)*big,tm,10 if D else 5)
    # 斷劍：以前的挑戰者留下的，斜插在背上
    sm,_=mat('steel',(.32,.33,.35) if D else (.62,.68,.74),.38,1); lm,_=mat('grip',(.06,.03,.015),.7); em=add(bpy.data.objects.new('sword',None)); em.location=(-.72,.35,1.45); em.rotation_euler=(.25,-.75,.5)
    w=.075; pr=[(-w,0),(0,-.022),(w,0),(0,.022)]; L=[ob('blade',[Vector((x,y,z)) for z in(-.7,.95) for x,y in pr],[(k,(k+1)%4,4+(k+1)%4,4+k) for k in range(4)]+[(3,2,1,0),(4,5,6,7)],sm)]
    for sz,z,m in(((.56,.09,.075),.98,gmat:=mat('guard',(.42,.27,.09),.4,1)[0]),((.075,.075,.40),1.2,lm),((.13,.10,.13),1.43,gmat)):
        bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,z)); o=bpy.context.object; o.scale=sz; o.data.materials.append(m); mod(o,'BEVEL',width=.2 if m is not lm else .1,segments=3 if D else 1); L.append(o)
    for o in L: o.parent=em
    # --- 王冠：有厚度的環、上下滾邊、七支尖、紅寶石、鉚釘；斜戴
    gm,_=mat('gold',(.52,.31,.085) if D else (.95,.58,.13),.34 if D else .3,1); rm,_=mat('ruby',(.5,.004,.012),.05,0,Coat_Weight=1,Emission_Color=(.9,.01,.02,1),Emission_Strength=.5)
    if D:
        nn=gm.node_tree; pb=next(x for x in nn.nodes if x.type=='BSDF_PRINCIPLED'); tx=nn.nodes.new('ShaderNodeTexNoise'); tx.inputs['Scale'].default_value=5; tx.inputs['Detail'].default_value=8; rr=nn.nodes.new('ShaderNodeValToRGB')
        rr.color_ramp.elements[0].position=.36; rr.color_ramp.elements[0].color=(.05,.032,.015,1); rr.color_ramp.elements[1].position=.6; rr.color_ramp.elements[1].color=(.62,.37,.10,1); nn.links.new(tx.outputs[0],rr.inputs[0]); nn.links.new(rr.outputs[0],pb.inputs['Base Color'])
        bu=nn.nodes.new('ShaderNodeBump'); bu.inputs['Strength'].default_value=.35; bu.inputs['Distance'].default_value=.03; nn.links.new(tx.outputs[0],bu.inputs['Height']); nn.links.new(bu.outputs[0],pb.inputs['Normal'])
    zt=max(v.co.z for v in body.data.vertices); emp=add(bpy.data.objects.new('crown',None)); emp.location=(.05,0,zt-.30); emp.rotation_euler=(.10,-.13,.1); parts=[]
    S=98 if D else 42; P=7; rad=.70; vs=[]
    def prof(a):
        t=(a/math.tau*P)%1; return .2+.52*max(0,1-abs(t-.5)*2)**1.25
    for z0 in(0,1):
        for j in range(S): a=j/S*math.tau; h=prof(a)*z0; r=rad+.16*h; vs.append(Vector((math.sin(a)*r,-math.cos(a)*r,h)))
    o=ob('band',vs,[(j,(j+1)%S,S+(j+1)%S,S+j) for j in range(S)],gm); mod(o,'SOLIDIFY',thickness=.055); mod(o,'BEVEL',width=.012,segments=2 if D else 1); parts.append(o)
    for z in(.03,.19):
        bpy.ops.mesh.primitive_torus_add(major_radius=rad+.03+z*.12,minor_radius=.036,major_segments=48 if D else 28,minor_segments=10 if D else 5,location=(0,0,z)); o=bpy.context.object; o.data.materials.append(gm); o.data.polygons.foreach_set('use_smooth',[D]*len(o.data.polygons)); parts.append(o)
    for i in range(P):
        a=(round((i+.5)/P*S)/S)*math.tau; d=Vector((math.sin(a),-math.cos(a),0)); parts.append(ico('tip',d*(rad+.16*.72)+Vector((0,0,.735)),.052,gm,2 if D else 1,smooth=D))
        parts.append(ico('gem',d*(rad+.075)+Vector((0,0,.33)),.085,rm,1,(1,1,.6),False,d.to_track_quat('Z','Y'))); a2=i/P*math.tau; parts.append(ico('stud',Vector((math.sin(a2),-math.cos(a2),0))*(rad+.055)+Vector((0,0,.11)),.032,gm,2 if D else 1,smooth=D))
    for o in parts: o.parent=emp
    # --- 身上氣泡（核心的光已寫在果凍材質）
    bm,_=mat('bub',(.35,.75,.25),.05,0,Coat_Weight=1)
    for i in range(26 if D else 14):
        a=R.uniform(-math.pi,math.pi); z=R.uniform(.12,1.0) if abs(a)<.95 else R.uniform(.12,1.9); p,n=surf(a,z if abs(a)>.95 else z*.62)
        if p: r=R.uniform(.022,.065); ico('bubble',p-n*r*.3,r,g if D else bm,2 if D else 1,smooth=D)
    # --- 場景與燈
    fm,fb=mat('floor',(.10,.105,.115),.8); ob('floor',[(-30,-30,0),(30,-30,0),(30,30,0),(-30,30,0)],[(0,1,2,3)],fm)
    def light(t,p,e,c,s=2,to=(0,0,1.1)):
        l=bpy.data.lights.new(name+'L',t); l.energy=e*(.34 if D else .55); l.color=c; l.size=s; o=add(bpy.data.objects.new('L',l)); o.location=p; o.rotation_euler=(Vector(to)-Vector(p)).to_track_quat('-Z','Y').to_euler()
    light('AREA',(-4,-5,6),620,(1,.93,.82),2.5); light('AREA',(5,3.5,4),900,(.55,.72,1),2); light('AREA',(-4.5,4,2.5),500,(.6,1,.65),2); light('AREA',(2,-6,1.5),110,(1,.8,.65),3)
    w=bpy.data.worlds.new(name); w.use_nodes=True; next(x for x in w.node_tree.nodes if x.type=='BACKGROUND').inputs[0].default_value=(.02,.023,.032,1) if D else (.045,.05,.065,1); sc.world=w
    cd=bpy.data.cameras.new(name); cd.lens=58; c=add(bpy.data.objects.new('cam',cd)); c.location=(2.0,-8.2,2.2); c.rotation_euler=(Vector((0,0,1.3))-c.location).to_track_quat('-Z','Y').to_euler(); sc.camera=c
    try: sc.render.engine='BLENDER_EEVEE_NEXT'
    except TypeError as e: print(e)
    sc.eevee.use_raytracing=True; sc.eevee.taa_render_samples=48; sc.render.resolution_x=900; sc.render.resolution_y=800; sc.view_settings.look='AgX - Medium High Contrast'
    dg=bpy.context.evaluated_depsgraph_get(); tri=0
    for o in sc.objects:
        if o.type=='MESH' and o.name[:5]!='floor': m=o.evaluated_get(dg).to_mesh(); m.calc_loop_triangles(); tri+=len(m.loop_triangles)
    print(STYLE,'三角形',tri,'身體',len(body.data.polygons)); return sc
