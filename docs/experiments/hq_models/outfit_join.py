# Blender 內執行：把各人的新頭（DGX 存的 pXX/head.blend）接到 outfit.py 的身體。go(暫存根, [人物…])；眼睛中心對位
import bpy,json,math,numpy as np
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree
def bvh(obs):
    vs=[];fs=[]
    for o in obs:n=len(vs);vs+=[o.matrix_world@v.co for v in o.data.vertices];fs+=[[n+i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(vs,fs)
def fit(sc,k,ob,b):      # 頭髮推到衣服外面、帽子裡的頭髮刪掉、項鍊貼皮膚
    import bmesh
    bpy.context.view_layer.update();hr=next(o for o in ob if o.name.startswith('Hh_u'));M=hr.matrix_world;Mi=M.inverted();nz=b['bones']['neck_01'][2]
    if k in('03','05'):      # 辮子縮短到腰帶上方；長髮拉長到背中段
        for o in ob:
            if o.name.startswith(('Hh_u','Hh_tie')):
                for v in o.data.vertices:
                    p=o.matrix_world@v.co
                    if p.z<nz-.02:p.z=nz-.02+(p.z-nz+.02)*(.86 if k=='05' else 1.55);v.co=o.matrix_world.inverted()@p
    if k=='03':      # 整束一起的大波浪＋往外蓬；法線跟著轉，明暗才看得出捲度
        me=hr.data;ez=b['eye'][2];sm=lambda x,a,c:(lambda t:t*t*(3-2*t))(max(0,min(1,(x-a)/(c-a))));nr=[V(c.vector) for c in me.corner_normals];new=[None]*len(me.vertices);tl=[0]*len(me.vertices)
        for v in me.vertices:
            p=M@v.co;r=V((p.x,p.y-.012,0));a=math.atan2(r.x,r.y);A=sm(ez-.01-p.z,0,.09);ph=p.z*82+2.4*math.sin(4*a)+1.3*math.sin(9*a+1);r.normalize();sd=V((r.y,-r.x,0));p+=r*(A*(.012+.0085*math.cos(ph)))+sd*(A*.0085*math.sin(ph));new[v.index]=Mi@p;tl[v.index]=A*.38*math.sin(ph)
        for v in me.vertices:v.co=new[v.index]
        me.normals_split_custom_set([(n+V((0,0,tl[l.vertex_index]))).normalized() for n,l in zip(nr,me.loops)])
    if k in('03','05'):
        names={'03':('N_shawl_m','N_bodice_1','N_bodice_-1','N_chemise_t'),'05':('N_dress_b','N_blouse_t','N_dress_s','N_blouse_s')}[k];bv=bvh([o for o in sc.objects if o.name.startswith(names)]);mv={};rg=np.random.default_rng(2)
        P=[M@v.co for v in hr.data.vertices]
        LY=[bv] if k=='05' else [bvh([o for o in sc.objects if o.name.startswith(names[1:])]),bvh([next(o for o in sc.objects if o.name.startswith('N_shawl_m'))])]
        for i,p0 in enumerate(P):
            p=p0
            if p.z>nz+.03:continue
            for bv in LY:      # 一層一層往外推；只處理正上方有布的點，領口開口處不硬拉
                l,n,_,d=bv.find_nearest(p,.16)
                if l is None:continue
                if n.dot(V((l.x,l.y,.35*abs(l.x)+.02)))<0:n=-n
                s=(p-l).dot(n);g=(.010 if p.y>0 else .017)+.10*min(d,.08)
                if s<g and ((p-l)-n*s).length<.018:p=l+n*g
            if p is not p0:mv[i]=p-p0
        if k=='03':
            me=hr.data;nb=[[] for _ in P]      # 平滑位移，髮絲不折斷
            for e in me.edges:a,c=e.vertices;nb[a].append(c);nb[c].append(a)
            D=[mv.get(i,V((0,0,0))) for i in range(len(P))]
            for _ in range(3):D=[D[i] if not nb[i] else (D[i]+sum((D[j] for j in nb[i]),V((0,0,0)))/len(nb[i]))/2 for i in range(len(P))]
            for i,d in enumerate(D):
                if d.length>1e-5:me.vertices[i].co=Mi@(P[i]+d)
        else:      # 辮子整段一起移，不壓扁
            bins={}
            for i,d in mv.items():bins.setdefault(int(P[i].z/.012),[]).append(d)
            zs=sorted(bins);sh={z:max(bins[z],key=lambda d:d.length) for z in zs};al=range(min(zs)-1,max(zs)+4) if zs else [];cur=[sum((sh.get(z+j,V((0,0,0))) for j in range(-3,4)),V((0,0,0)))/7 for z in al];q=dict(zip(al,cur));low=q[min(al)] if zs else V((0,0,0))
            for o in [o for o in ob if o.name.startswith(('Hh_u','Hh_tie'))]:
                for v in o.data.vertices:
                    p=o.matrix_world@v.co;z=int(p.z/.012)
                    if p.z<nz+.03 and zs:v.co=o.matrix_world.inverted()@(p+(q.get(z,low if z<min(al) else V((0,0,0)))))
        print(k,'推出頭髮頂點',len(mv))
    if k=='04':
        ez=b['eye'][2]
        for v in hr.data.vertices:
            p=M@v.co
            if p.z>ez+.014:f=1-.13*min(1,(p.z-ez-.014)/.025);v.co=Mi@V((p.x*f,.02+(p.y-.02)*f,p.z))
        bm=bmesh.new();bm.from_mesh(hr.data);ez=b['eye'][2];de=[f for f in bm.faces if (M@f.calc_center_median()).z>ez+.046+.10*max(0,-(M@f.calc_center_median()).y-.02)*0];bmesh.ops.delete(bm,geom=de,context='FACES');bm.to_mesh(hr.data);bm.free()
    bd=next((o for o in sc.objects if o.name.startswith('N_body')),None)      # 身體皮膚跟頭部重疊的那圈往內縮，不互穿
    if bd:
        hz=min((o.matrix_world@v.co).z for o in ob if o.name.startswith('H_head') for v in o.data.vertices)
        for v,n in [(v,v.normal.copy()) for v in bd.data.vertices]:
            if v.co.z>hz+.002 and abs(v.co.x)<.12:v.co-=n*.0035*min(1,(v.co.z-hz)/.008)
    nk=next((o for o in sc.objects if o.name.startswith('N_necklace_a')),None)
    if nk:
        bv=bvh([o for o in sc.objects if o.name.startswith(('H_head','N_body','N_chemise_t'))]);
        vv=nk.data.vertices
        for i in range(0,len(vv)-4,5):      # 一圈 5 點一起移，鍊子才保持圓的；中心浮在皮膚外 2 mm
            c=sum((vv[i+j].co for j in range(5)),V())/5;l,n,_,d=bv.find_nearest(c,.10)
            if l is not None:
                n=n if n.dot(V((l.x,l.y,0)))>0 else -n
                for j in range(5):vv[i+j].co+=l+n*.0020-c
def go(T,W):
    B=json.load(open(T+'/bones5.json'))
    for k in W:
        sc=bpy.data.scenes['P'+k]
        for o in list(sc.objects):
            if o.name.startswith(('H_','Hh_')):bpy.data.objects.remove(o,do_unlink=True)
        with bpy.data.libraries.load(f'{T}/p{k}/head.blend') as(a,b):b.objects=list(a.objects)
        ob=[o for o in b.objects if o];[sc.collection.objects.link(o) for o in ob]
        for o in ob:o.location=(0,0,0)
        bpy.context.window.scene=sc;bpy.context.view_layer.update()
        e=next((o for o in ob if o.name.startswith('H_eye2')),None) or next(o for o in ob if o.name.startswith('H_eyes'));q=np.array([e.matrix_world@v.co for v in e.data.vertices]);h=[(q[:,1].max()),(q[:,2].min()+q[:,2].max())/2];t=B[k]['eye'];d=(0,t[1]-h[0],t[2]-h[1])
        for o in ob:
            if o.parent is None:o.location=d
            o.hide_render=o.name.startswith(('H_eyes','Hh_h')) and not o.name.startswith('H_eye2') or 'hands' in o.name
        fit(sc,k,ob,B[k])
        s=next(o for o in ob if o.name.startswith('H_skin') or o.name.startswith('H_head'));z=np.array([v.co[2] for v in s.data.vertices])+d[2];print(k,'位移',np.round(d,4),'頭網格下緣',round(float(z.min()),3),'脖子骨',B[k]['bones']['neck_01'][2],[o.name for o in ob])
