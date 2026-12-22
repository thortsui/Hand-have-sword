# Blender 內執行：新主角綁骨架、減面、匯出 GLB。go(暫存資料夾, 'h'|'u', 輸出路徑)
# 權重：每個新部位從「舊衣服同部位」最近的表面內插，再沿網格平滑；剛性配件整個跟一根骨頭
import bpy,bmesh,re,json,struct,numpy as np,os
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
HQ=os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else ''
GR=[('hero01_tails',r'^N_ct[LR]',['cape'],None),('hero01_cape',r'^N_cape',['cape'],None),('hero01_brooch',r'^N_(br0|gem)',None,'spine_03'),('hero01_book',r'book',None,'pelvis'),
 ('hero01_scabbard',r'^N_(scab|fit|collarS)',None,'pelvis'),('hero01_sword',r'^N_(grip|pommel|guard|gtip)',None,'pelvis'),('hero01_belt',r'^N_(belt|buckle)',None,'pelvis'),
 ('hero01_shirt',r'^N_(shirt|scollar)',['shirt'],None),('hero01_scuff',r'^N_scuff',['cuffs','robe'],None),('hero01_cuffs',r'^N_cuff',['cuffs','robe'],None),
 ('hero01_robe',r'^N_(torso|front|tail|collar|sleeve)',['robe'],None),('hero01_boots',r'^N_(shaft|bcuff|foot|sole|strap)',['boots'],None),('hero01_pants',r'^N_pants',['pants'],None)]
def go(T,lv,out):
    sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc;R=sc.objects['hero01_rig'];hi=lv=='h'
    for o in list(sc.objects):
        if o.name.startswith('X_'):bpy.data.objects.remove(o,do_unlink=True)
    dg=bpy.context.evaluated_depsgraph_get
    def bake(o,solid=False):
        st=[(m,m.show_viewport) for m in o.modifiers]
        for m in o.modifiers:
            if m.type=='ARMATURE' or (m.type=='SOLIDIFY' and not solid):m.show_viewport=False
        bpy.context.view_layer.update();g=dg();me=bpy.data.meshes.new_from_object(o.evaluated_get(g),preserve_all_data_layers=True,depsgraph=g);me.transform(o.matrix_world)
        for m,s in st:m.show_viewport=s
        return me
    def deci(me,ratio):
        me.calc_loop_triangles()
        if ratio>=1 or len(me.loop_triangles)<260:return me
        o=bpy.data.objects.new('X_t',me);sc.collection.objects.link(o);m=o.modifiers.new('d','DECIMATE');m.ratio=ratio;m.use_collapse_triangulate=True;bpy.context.view_layer.update();g=dg();r=bpy.data.meshes.new_from_object(o.evaluated_get(g),preserve_all_data_layers=True,depsgraph=g);bpy.data.objects.remove(o,do_unlink=True);return r
    B=[b.name for b in R.data.bones];BI={n:i for i,n in enumerate(B)}
    SRC={}
    def src(ks):
        k='+'.join(ks)
        if k not in SRC:
            vs=[];fs=[];W=[]
            for n in ks:
                o=sc.objects['hero01_'+n];b0=len(vs);vs+=[o.matrix_world@v.co for v in o.data.vertices];fs+=[[b0+i for i in p.vertices] for p in o.data.polygons]
                for v in o.data.vertices:
                    w=np.zeros(len(B))
                    for g in v.groups:
                        q=o.vertex_groups[g.group].name
                        if q in BI:w[BI[q]]=g.weight
                    W.append(w/max(w.sum(),1e-9))
            sg={}
            for s in(0,1,-1):
                f=[p for p in fs if s==0 or all(vs[i].x*s>-.012 for i in p)];sg[s]=(BVHTree.FromPolygons(vs,f),f)
            SRC[k]=(vs,np.array(W),sg)
        return SRC[k]
    def transfer(me,ks,side):
        vs,W,sg=src(ks);bv,fs=sg[side];w=np.zeros((len(me.vertices),len(B)))
        for v in me.vertices:
            q,_,i,_=bv.find_nearest(v.co);f=fs[i];w[v.index]=np.array(poly_3d_calc([vs[a] for a in f],q))@W[f]
        E=np.array([e.vertices[:] for e in me.edges]);dgc=np.bincount(E.ravel(),minlength=len(w))[:,None].clip(1)
        for _ in range(12 if not hi else 4):
            a=np.zeros_like(w);np.add.at(a,E[:,0],w[E[:,1]]);np.add.at(a,E[:,1],w[E[:,0]]);w=.5*w+.5*a/dgc
        return w
    def rig(o,w):
        w=np.where(w<.004,0,w);t=np.sort(w,1)[:,-4][:,None];w=np.where(w>=t,w,0);w/=w.sum(1,keepdims=True).clip(1e-9)
        for i,n in enumerate(B):
            ix=np.nonzero(w[:,i]>0)[0]
            if len(ix):
                g=o.vertex_groups.new(name=n)
                for a in ix:g.add([int(a)],float(w[a,i]),'REPLACE')
        o.parent=R;m=o.modifiers.new('rig','ARMATURE');m.object=R
    def join(name,parts,mats=None):
        bm=bmesh.new();ml=[];W=[]
        for me,w in parts:
            for i in range(max(1,len(me.materials))):
                m=me.materials[i] if len(me.materials) else None
                if m not in ml:ml.append(m)
            mp=[ml.index(m) for m in me.materials] or [ml.index(None)]
            n0=len(bm.faces);
            if not me.uv_layers:me.uv_layers.new(name='UVMap')
            else:me.uv_layers[0].name='UVMap'
            bm.from_mesh(me);bm.faces.ensure_lookup_table()
            for f in bm.faces[n0:]:f.material_index=mp[min(f.material_index,len(mp)-1)];f.smooth=True
            W.append(w)
        while bm.verts.layers.deform:bm.verts.layers.deform.remove(bm.verts.layers.deform[0])      # 舊權重編號不清掉會跟新的疊在一起（左手被右手骨頭拉走）
        me=bpy.data.meshes.new('X_'+name);bm.to_mesh(me);bm.free()
        for m in ml:me.materials.append(m)
        o=bpy.data.objects.new('X_'+name,me);sc.collection.objects.link(o);rig(o,np.vstack(W));return o
    one=lambda me,b:np.eye(len(B))[[BI[b]]*len(me.vertices)]
    info={};X=[];used=set()
    for name,rx,ks,bone in GR:
        P=[]
        for o in sc.objects:
            if o.name in used or not re.search(rx,o.name) or o.type not in('MESH','CURVE') or o.name.startswith(('F_','G_','H_','X_')):continue
            used.add(o.name);me=bake(o);k=(.26 if o.type=='MESH' else .22) if hi else (1 if o.type=='MESH' else .6)
            if not hi and ks and len(me.polygons)>1500:k=.8
            if o.name.startswith('N_ct'):      # 背後布帶上半收進披肩底下
                for v in me.vertices:s=min(1,max(0,(v.co.z-1.08)/.20));v.co.x*=1-.24*s;v.co.y*=1-.26*s
            if re.match(r'N_(foot|sole)',o.name) and hi:k=.6
            if o.type=='MESH' and me.uv_layers and any(m and m.name=='N_cloth' for m in me.materials):      # 貼圖格子往內縮，遠看（縮小的貼圖層）才不會吃到隔壁格的顏色
                uv=np.zeros(len(me.loops)*2);me.uv_layers[0].data.foreach_get('uv',uv);uv=uv.reshape(-1,2);lo,hi_=uv.min(0),uv.max(0);c=(lo+hi_)/2;q=np.minimum((hi_-lo)*.5,(.045 if 'foot' in o.name else .012)*(hi_-lo)+.0015);uv=np.clip(uv,lo+q,hi_-q);me.uv_layers[0].data.foreach_set('uv',uv.ravel())
            me=deci(me,k);sd=0;q=re.match(r'N_(sleeve|cuff|scuff|pants|shaft|bcuff|foot|sole|strap2?)([lr])',o.name)
            if q:sd=-1 if q.group(2)=='l' else 1
            P.append((me,transfer(me,ks,sd) if ks else one(me,bone)))
        if P:X.append(join(name,P))
    sm=lambda x,a,b:(lambda t:t*t*(3-2*t))(min(1,max(0,(x-a)/(b-a))))
    def headw(me,rigid=False):
        w=np.zeros((len(me.vertices),len(B)))
        for v in me.vertices:
            z=v.co.z;h=1 if rigid else sm(z-.35*max(0,.03-v.co.y)*(1 if v.co.y>-.2 else 0),1.475,1.535);n=(1-h)*sm(z,1.43,1.475);w[v.index,BI['head']]=h;w[v.index,BI['neck_01']]=n;w[v.index,BI['spine_03']]=1-h-n
        return w
    # 頭、眼、睫毛、手、頭髮
    hd=bake(sc.objects['H_head']);bm=bmesh.new();bm.from_mesh(hd);bmesh.ops.delete(bm,geom=[v for v in bm.verts if v.co.z<1.445],context='VERTS');bm.to_mesh(hd);bm.free();hd=deci(hd,.30 if hi else .75)
    for i in range(len(hd.materials)):hd.materials[i]=hd.materials[0]
    for p in hd.polygons:p.material_index=0
    while len(hd.materials)>1:hd.materials.pop()
    X.append(join('hero01_head',[(hd,headw(hd))]))
    me=deci(bake(sc.objects['H_eye2']),.4 if hi else 1);X.append(join('hero01_eyes',[(me,headw(me,1))]))
    me=bake(sc.objects['H_lash']);X.append(join('hero01_eyelashes',[(me,headw(me,1))]))
    o=sc.objects['H_hands'];me=bake(o);w=np.zeros((len(me.vertices),len(B)))
    for v in me.vertices:
        for g in v.groups:
            n=o.vertex_groups[g.group].name
            if n in BI:w[v.index,BI[n]]=g.weight
    X.append(join('hero01_hands',[(me,w/w.sum(1,keepdims=True).clip(1e-9))]))
    hr=sc.objects['X_hair_'+lv] if sc.objects.get('X_hair_'+lv) else sc.objects['Hh_'+lv];me=hr.data.copy();me.transform(hr.matrix_world);o=bpy.data.objects.new('X_hero01_hair',me);sc.collection.objects.link(o);rig(o,headw(me,1));X.append(o)
    tot=0
    for o in X:
        o.data.calc_loop_triangles();n=len(o.data.loop_triangles);tot+=n;info[o.name[2:]]=n;o.hide_set(False)
    print('三角形',tot,info)
    bpy.ops.object.select_all(action='DESELECT')
    for o in X:o.select_set(True)
    R.hide_set(False);R.select_set(True);bpy.context.view_layer.objects.active=R;R.data.pose_position='POSE'
    old={}
    for o in X:   # 匯出名稱不帶 X_
        n=o.name[2:];e=bpy.data.objects.get(n)
        if e:e.name='OLD_'+n;old[n]=e
        o.name=n
    try:bpy.ops.export_scene.gltf(filepath=out,export_format='GLB',use_selection=True,use_active_scene=True,export_animations=True,export_animation_mode='ACTIONS',export_yup=True,export_apply=False,export_skins=True,export_image_format='AUTO',export_vertex_color='MATERIAL',export_def_bones=False,export_optimize_animation_size=True)
    finally:
        for o in X:o.name='X_'+o.name
        for n,e in old.items():e.name=n
        R.data.pose_position='REST'
        for o in list(X):bpy.data.objects.remove(o,do_unlink=True)
    b=open(out,'rb').read();n=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+n])
    for a in j['animations']:a['name']=a['name'].replace('_hero01_rig','')
    s=json.dumps(j,ensure_ascii=False,separators=(',',':')).encode();s+=b' '*(-len(s)%4);r=b[20+n:];open(out,'wb').write(b[:8]+struct.pack('<I',20+len(s)+len(r))+struct.pack('<I',len(s))+b'JSON'+s+r)
    print(round(os.path.getsize(out)/1e6,2),'MB',[a['name'] for a in j['animations']],len(j['skins'][0]['joints']),[(i.get('name'),i.get('mimeType')) for i in j['images']])
