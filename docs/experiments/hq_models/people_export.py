# Blender 內執行：五位人物綁骨架、減面、匯出 GLB。go(暫存根, 人物編號, 'h'|'u', 輸出路徑)；要先跑 outfit.py、outfit_join.py
# 權重：各部位從「舊模型同名部位」最近的表面內插再平滑；剛性配件整個跟一根骨頭；頭髮上半跟頭、下半跟身體
import bpy,bmesh,re,json,struct,os,numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
# (新部位名, N_ 後面的規則, 舊部位（轉權重）或 None, 骨頭)
GR={'03':[('shawl','shawl|fringe',['shawl'],0),('belt','belt',['belt'],0),('pouch','pouch',0,'pelvis'),('necklace','necklace',0,'spine_03'),('boots','boots',['boots'],0),('dress','bodice|skirt',['dress'],0),('chemise','chemise',['chemise'],0)],
'04':[('cap','cap',0,'head'),('kerchief','kerchief',['kerchief'],0),('apron_tie','apron_(c|bow)',['apron_tie'],0),('apron','apron',['apron'],0),('vest','vest',['vest'],0),('shirt','shirt',['shirt'],0),('pants','pants',['pants'],0),('socks','socks',['socks'],0),('shoes','shoes',['shoes'],0)],
'05':[('basket','basket',0,'hand_l'),('necklace','necklace',0,'spine_03'),('sash','sash',['sash'],0),('apron','apron',['apron'],0),('dress','dress|skirt',['dress'],0),('blouse','blouse',['blouse'],0),('boots','boots',['boots'],0)],
'06':[('toolbelt','toolbelt',0,'pelvis'),('straps','straps',['straps','vest'],0),('apron','apron',['apron'],0),('vest','vest',['vest'],0),('shirt','shirt',['shirt'],0),('pants','pants',['pants'],0),('boots','boots',['boots'],0)],
'13':[('spear','spear',0,'spine_03'),('sword','sword|scabbard',0,'pelvis'),('cloak','cloak|clasps',['cloak'],0),('pauldron_l','pauldron_[a-z]*l',['pauldron_l'],0),('pauldron_r','pauldron_[a-z]*r',['pauldron_r'],0),('knee_l','knee_[a-z]*l',['knee_l'],0),('knee_r','knee_[a-z]*r',['knee_r'],0),('vambrace_l','vambrace_[a-z]*l',['vambrace_l'],0),('vambrace_r','vambrace_[a-z]*r',['vambrace_r'],0),('baldric','baldric',['baldric'],0),('belt','belt|pouch',0,'pelvis'),('breastplate','breastplate',['breastplate'],0),('gloves','glove',['gloves'],0),('gambeson','gambeson|tasset|mail',['gambeson'],0),('trousers','pants',['trousers'],0),('boots','boots',['boots'],0)]}
KEEP_=dict(h=.27,u=.62)
pr=lambda m:next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
def simple(name,**k):
    m=bpy.data.materials.get(name)
    if m:m.name=name+'_old'
    m=bpy.data.materials.new(name);m.use_nodes=True;b=pr(m)
    for a,v in k.items():b.inputs[a.replace('_',' ')].default_value=v
    return m
def tex(m,path,sock,cs='sRGB'):
    n=m.node_tree.nodes.new('ShaderNodeTexImage');n.image=bpy.data.images.load(path);n.image.colorspace_settings.name=cs
    if sock:m.node_tree.links.new(n.outputs[0],pr(m).inputs[sock])
    return n
def go(T,k,lv,out):
    P_=f'{T}/p{k}';sc=bpy.data.scenes['P'+k];bpy.context.window.scene=sc;hi=lv=='h';R=next(o for o in sc.objects if o.type=='ARMATURE');pre=R.name.replace('_rig','').split('.')[0];R.data.pose_position='REST'
    for o in list(sc.objects):
        if o.name.startswith('X_'):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get
    BN=json.load(open(T+'/bones5.json'))[k];B=[b.name for b in R.data.bones];BI={n:i for i,n in enumerate(B)};nz=BN['bones']['neck_01'][2]
    old=lambda n:next(o for o in sc.objects if o.type=='MESH' and not o.name.startswith(('N_','H','X_')) and o.name.split('.')[0]==f'{pre}_{n}')
    def bake(o):
        me=bpy.data.meshes.new_from_object(o.evaluated_get(dg()),preserve_all_data_layers=True,depsgraph=dg());me.transform(o.matrix_world);return me
    def deci(me,r):
        me.calc_loop_triangles()
        if r>=1 or len(me.loop_triangles)<200:return me
        o=bpy.data.objects.new('X_t',me);sc.collection.objects.link(o);m=o.modifiers.new('d','DECIMATE');m.ratio=r;bpy.context.view_layer.update();q=bpy.data.meshes.new_from_object(o.evaluated_get(dg()),preserve_all_data_layers=True,depsgraph=dg());bpy.data.objects.remove(o,do_unlink=True);return q
    def raww(o):
        W=np.zeros((len(o.data.vertices),len(B)));nm=[BI.get(g.name,-1) for g in o.vertex_groups]
        for v in o.data.vertices:
            for g in v.groups:
                if nm[g.group]>=0:W[v.index,nm[g.group]]=g.weight
        return W/W.sum(1,keepdims=True).clip(1e-9)
    SRC={}
    def src(ks):
        q='+'.join(ks)
        if q not in SRC:
            vs=[];fs=[];W=[]
            for n in ks:
                o=old(n) if not n.startswith('=') else next(o for o in sc.objects if o.type=='MESH' and o.name.split('.')[0]==n[1:]);b=len(vs);vs+=[o.matrix_world@v.co for v in o.data.vertices];fs+=[[b+i for i in p.vertices] for p in o.data.polygons];W.append(raww(o))
            SRC[q]=(vs,np.vstack(W),{s:(BVHTree.FromPolygons(vs,f),f) for s in(0,1,-1) for f in[[p for p in fs if s==0 or all(vs[i].x*s>-.012 for i in p)] or fs]})
        return SRC[q]
    def transfer(me,ks,side=0,it=5):
        vs,W,sg=src(ks);bv,fs=sg[side];w=np.zeros((len(me.vertices),len(B)))
        for v in me.vertices:q,_,i,_=bv.find_nearest(v.co);f=fs[i];w[v.index]=np.array(poly_3d_calc([vs[a] for a in f],q))@W[f]
        E=np.array([e.vertices[:] for e in me.edges]);dc=np.bincount(E.ravel(),minlength=len(w))[:,None].clip(1)
        for _ in range(it if hi else it*2):a=np.zeros_like(w);np.add.at(a,E[:,0],w[E[:,1]]);np.add.at(a,E[:,1],w[E[:,0]]);w=.5*w+.5*a/dc
        return w
    def rig(o,w):
        w=np.where(w<.004,0,w);t=np.sort(w,1)[:,-4][:,None];w=np.where(w>=t,w,0);w/=w.sum(1,keepdims=True).clip(1e-9)
        for i,n in enumerate(B):
            ix=np.nonzero(w[:,i]>0)[0]
            if len(ix):
                g=o.vertex_groups.new(name=n)
                for a in ix:g.add([int(a)],float(w[a,i]),'REPLACE')
        o.parent=R;m=o.modifiers.new('rig','ARMATURE');m.object=R
    one=lambda me,b:np.eye(len(B))[[BI[b]]*len(me.vertices)]
    # ---- 只留 glTF 看得懂的材質：貼圖 × 頂點色
    MM={}
    def cloth(m):
        if m.name in MM:return MM[m.name]
        n0=m.name;b0=pr(m)
        if n0.startswith('N_atlas'):
            x=simple(f'M_cloth2_{k}');n=x.node_tree;t=tex(x,P_+'/of_col.png',None);o=tex(x,P_+'/of_orm.png',None,'Non-Color');s=n.nodes.new('ShaderNodeSeparateColor');n.links.new(o.outputs[0],s.inputs[0]);n.links.new(s.outputs[1],pr(x).inputs['Roughness']);n.links.new(s.outputs[2],pr(x).inputs['Metallic']);nn=tex(x,P_+'/of_nrm.png',None,'Non-Color');nm=n.nodes.new('ShaderNodeNormalMap');n.links.new(nn.outputs[0],nm.inputs['Color']);n.links.new(nm.outputs[0],pr(x).inputs['Normal']);A=t.outputs[0];cv=None
        else:
            x=simple(n0.replace('N_','M_p2_'),Roughness=b0.inputs['Roughness'].default_value,Metallic=b0.inputs['Metallic'].default_value*.45)      # 遊戲裡沒有環境反射，全金屬會變黑
            n=x.node_tree;A=None;l=b0.inputs['Base Color'];l=l.links[0].from_node if l.is_linked else None;cv=(*l.inputs[1].default_value,1) if l and l.type=='VECT_MATH' else tuple(b0.inputs['Base Color'].default_value)
        mx=n.nodes.new('ShaderNodeMix');mx.data_type='RGBA';mx.blend_type='MULTIPLY';mx.inputs[0].default_value=1;c=n.nodes.new('ShaderNodeVertexColor');c.layer_name='AO';ia,ib=[i for i in mx.inputs if i.type=='RGBA'][:2];n.links.new(c.outputs[0],ib)
        if A:n.links.new(A,ia)
        else:ia.default_value=cv
        n.links.new([o for o in mx.outputs if o.type=='RGBA'][0],pr(x).inputs['Base Color']);MM[n0]=x;return x
    def join(name,parts,ao=True):
        bm=bmesh.new();ml=[];W=[]
        for me,w in parts:
            mp=[]
            for m in me.materials:
                if m not in ml:ml.append(m)
                mp.append(ml.index(m))
            n0=len(bm.faces);u=me.uv_layers
            if not u:u.new(name='UVMap')
            u[0].name='UVMap'
            while len(u)>1:u.remove(u[-1])
            bm.from_mesh(me);bm.faces.ensure_lookup_table()
            for f in bm.faces[n0:]:f.material_index=mp[min(f.material_index,len(mp)-1)] if mp else 0
            W.append(w)
        while bm.verts.layers.deform:bm.verts.layers.deform.remove(bm.verts.layers.deform[0])
        me=bpy.data.meshes.new('X_'+name);bm.to_mesh(me);bm.free();[me.materials.append(m) for m in ml];o=bpy.data.objects.new('X_'+name,me);sc.collection.objects.link(o);rig(o,np.vstack(W));return o
    sm=lambda x,a,b:(lambda t:t*t*(3-2*t))(min(1,max(0,(x-a)/(b-a))))
    ARM=[i for i,n in enumerate(B) if re.match('(upperarm|lowerarm|hand|thumb|index|middle|ring|pinky)',n)]
    def offarm(me,w,a,b):      # 靠近身體的布和頭髮不跟手臂走（離中線 a 以內全跟脊椎、b 以外照舊），舉手才不會整片被拉開
        x=np.array([abs(v.co.x) for v in me.vertices]);f=np.clip((x-a)/(b-a),0,1);f=f*f*(3-2*f);mv=w[:,ARM]*(1-f[:,None]);w=w.copy();w[:,ARM]-=mv;w[:,BI['spine_03']]+=mv.sum(1);return w
    X=[];used=set();info={}
    for name,rx,ks,bone in GR[k]:
        PT=[]
        for o in sc.objects:
            if o.type!='MESH' or not o.name.startswith('N_') or o.name in used or o.name.startswith('N_body') or not re.match('N_('+rx+')',o.name):continue
            on=re.sub(r'\.\d+$','',o.name)      # 不同人物場景的同名零件會被加上 .001
            used.add(o.name);sv=[(m,m.show_viewport) for m in o.modifiers];thin=not hi or not re.search('chemise|blouse|shirt|pants|socks|gambeson|boots|skirt|shawl_m|cloak_m|bodice|mail|vest|dress',o.name)
            for m in o.modifiers:
                if m.type=='ARMATURE' or m.type=='SOLIDIFY' and not(thin and not re.search('chemise|blouse|shirt|pants|socks|skirt|mail',o.name)):m.show_viewport=False
            bpy.context.view_layer.update();me=bake(o);[setattr(m,'show_viewport',s) for m,s in sv]
            r=KEEP_[lv]
            if re.search('cloak_h|gambeson_c|clasps',o.name):r=max(r,.75)
            if 'fringe' in o.name or 'flower' in o.name:r=.45 if hi else 1
            if 'flower' in o.name and hi or 'necklace_a' in o.name:r=1
            me=deci(me,r)
            if on!='N_gloveshand':
                for i,m in enumerate(me.materials):me.materials[i]=cloth(m)
            if me.materials and me.materials[0].name.startswith('M_cloth2') and me.uv_layers:      # 每格往內縮一點，遠看不吃到隔壁格
                uv=np.zeros(len(me.loops)*2);me.uv_layers[0].data.foreach_get('uv',uv);uv=uv.reshape(-1,2)*4;c=np.floor(uv.mean(0));uv=(np.clip(uv-c,.022,.978)+c)/4;me.uv_layers[0].data.foreach_set('uv',uv.ravel())
            q=re.match(r'N_(?:(?:chemise|blouse|shirt|gambeson)_[scrq]([lr])\d*|(?:pants|glovecuff|socks)_[a-z]*([lr])\d*|(?:boots|shoes)_.*([lr]))$',on);sd=0 if not q else (-1 if next(x for x in q.groups() if x)=='l' else 1)
            PT.append((me,raww(o) if on=='N_gloveshand' and len(me.vertices)==len(o.data.vertices) else transfer(me,ks,sd) if ks else one(me,bone)))
            if k=='06' and name=='apron':      # 舊圍裙沒有上半身，胸前那片跟背心走
                a=PT[-1][1];b_=transfer(me,['vest'])
                for v in me.vertices:f=sm(v.co.z,.98,1.06);a[v.index]=a[v.index]*(1-f)+b_[v.index]*f
            if k=='03' and name=='shawl':PT[-1]=(me,offarm(me,PT[-1][1],.13,.20))
        if PT:X.append(join(f'{pre}_{name}',PT))
    left=[o.name for o in sc.objects if o.name.startswith('N_') and o.type=='MESH' and o.name not in used and not o.name.startswith('N_body')]
    if left:print('沒分到部位',left)
    dz=BN['eye'][2]-1.6213
    def headw(me,rigid=False):
        w=np.zeros((len(me.vertices),len(B)))
        for v in me.vertices:z=v.co.z-dz;h=1 if rigid else sm(z-.35*max(0,.03-v.co.y)*(1 if v.co.y>-.2 else 0),1.475,1.535);n=(1-h)*sm(z,1.40,1.475);w[v.index,BI['head']]=h;w[v.index,BI['neck_01']]=n;w[v.index,BI['spine_03']]=1-h-n
        return w
    fx=lambda s:next(o for o in sc.objects if o.name.startswith(s))
    hd=deci(bake(fx('H_head')),.30 if hi else .75);m=simple(f'M_skin2_face_{k}',Roughness=.5);tex(m,P_+'/gx_face.jpg','Base Color')
    hd.materials.clear();hd.materials.append(m)
    for p in hd.polygons:p.material_index=0
    X.append(join(pre+'_head',[(hd,headw(hd))]));me=deci(bake(fx('H_eye2')),.4 if hi else 1);X.append(join(pre+'_eyes',[(me,headw(me,1))]));me=bake(fx('H_lash'));X.append(join(pre+'_eyelashes',[(me,headw(me,1))]))
    bd=next((o for o in sc.objects if o.name.startswith('N_body')),None)
    if bd and len(bd.data.polygons):
        me=bake(bd);m=simple(f'M_skin2_hand_{k}',Roughness=.5);tex(m,P_+'/gx_hand.jpg','Base Color');me.materials.clear();me.materials.append(m)
        for p in me.polygons:p.material_index=0
        if hi:me=deci(me,.5)
        nm=[BI.get(g.name,-1) for g in bd.vertex_groups];w=np.zeros((len(me.vertices),len(B)))
        for v in me.vertices:
            for g in v.groups:
                if nm[g.group]>=0:w[v.index,nm[g.group]]=g.weight
        X.append(join(pre+'_hands',[(me,w/w.sum(1,keepdims=True).clip(1e-9))]))
    hr=fx('Hh_u');me=hr.data.copy();me.transform(hr.matrix_world)
    if hi:      # 高畫質：每兩根髮片留一根，加寬
        bm=bmesh.new();bm.from_mesh(me);seen=set();isl=[]
        for v in bm.verts:
            if v in seen:continue
            st=[v];seen.add(v);c=[]
            while st:
                a=st.pop();c.append(a)
                for e in a.link_edges:
                    q=e.other_vert(a)
                    if q not in seen:seen.add(q);st.append(q)
            isl.append(c)
        kill=[];WD=1.32 if k!='03' else 1.6
        for i,c in enumerate(isl):
            if len(c)>200:continue
            if i%5 in((1,3) if k!='03' else (0,1,3)):kill+=c;continue
            if len(c)%3==0:
                c.sort(key=lambda v:v.index)
                for a in range(0,len(c),3):
                    l,mi,r=c[a:a+3];ce=(l.co+r.co)/2;l.co=ce+(l.co-ce)*WD;r.co=ce+(r.co-ce)*WD
        n0=[]
        bmesh.ops.delete(bm,geom=kill,context='VERTS');bm.to_mesh(me);bm.free()
    m=simple('M_hair2',Roughness=.55);n=tex(m,P_+'/gx_hair.png','Base Color');g=m.node_tree.nodes.new('ShaderNodeMath');g.operation='GREATER_THAN';g.inputs[1].default_value=.5;m.node_tree.links.new(n.outputs[1],g.inputs[0]);m.node_tree.links.new(g.outputs[0],pr(m).inputs['Alpha']);pr(m).inputs['Specular IOR Level'].default_value=.3;me.materials.clear();me.materials.append(m)
    for a in list(me.color_attributes):me.color_attributes.remove(a)
    w=headw(me,1)
    if k in('03','05'):
        wt=transfer(me,['hair','shawl'] if k=='03' else ['hair'],0,6)
        if k=='03':wt=offarm(me,wt,.16,.23)
        for v in me.vertices:f=sm(v.co.z,nz-.05,nz+.05);w[v.index]=w[v.index]*f+wt[v.index]*(1-f)
    o=bpy.data.objects.new(f'X_{pre}_hair',me);sc.collection.objects.link(o);rig(o,w);X.append(o)
    for s,b in(('Hh_flower','head'),('Hh_glasses','head'),('Hh_tie',None)):
        q=next((o for o in sc.objects if o.name.startswith(s)),None)
        if q:me=bake(q);X.append(join(f'{pre}_{s[3:]}',[(me,one(me,b) if b else transfer(me,['hair'],0,2))]))
    tot=0
    for o in X:o.data.calc_loop_triangles();n=len(o.data.loop_triangles);tot+=n;info[o.name[len(pre)+3:]]=n;o.hide_set(False)
    print(k,lv,'三角形',tot,info);bpy.ops.object.select_all(action='DESELECT');[o.select_set(True) for o in X];R.hide_set(False);R.select_set(True);bpy.context.view_layer.objects.active=R;R.data.pose_position='POSE';ren=[];rn=R.name
    for o in X:
        n=o.name[2:];e=bpy.data.objects.get(n)
        if e:e.name='OLD_'+n;ren.append((e,n))
        o.name=n
    # 只帶這個人的動作（每個場景匯入時各有一套，名稱後面會有 .001）
    keep=[];oth=[]
    ad=R.animation_data
    if ad:keep=[s.action for t in ad.nla_tracks for s in t.strips if s.action]+([ad.action] if ad.action else [])
    try:bpy.ops.export_scene.gltf(filepath=out,export_format='GLB',use_selection=True,use_active_scene=True,export_animations=True,export_animation_mode='NLA_TRACKS',export_yup=True,export_apply=False,export_skins=True,export_image_format='AUTO',export_vertex_color='MATERIAL',export_def_bones=False,export_optimize_animation_size=True)
    finally:
        R.data.pose_position='REST'
        for o in list(X):bpy.data.objects.remove(o,do_unlink=True)
        for e,n in ren:e.name=n
    b=open(out,'rb').read();n=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+n]);print(round(len(b)/1e6,2),'MB',[a['name'] for a in j.get('animations',[])],'骨頭',len(j['skins'][0]['joints']),[m['name'] for m in j['materials']],[i.get('name') for i in j['images']],'頂點色',sum('COLOR_0' in p['attributes'] for m in j['meshes'] for p in m['primitives']))
