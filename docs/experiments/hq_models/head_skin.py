# Blender 內執行：貼臉部貼圖、做圓滑眼球。go(暫存資料夾)
import bpy,bmesh,numpy as np,math
def pr(m):return next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
def sss(b):      # 光進到裡層再散出來：紅光走最遠
    b.inputs['Subsurface Weight'].default_value=.35;b.inputs['Subsurface Radius'].default_value=(1,.22,.10);b.inputs['Subsurface Scale'].default_value=.009
def go(T):
    sc=bpy.data.scenes['HERO'];m=bpy.data.materials.get('H_skin') or bpy.data.materials.new('H_skin');m.use_nodes=True;nt=m.node_tree;b=pr(m)
    for n in list(nt.nodes):
        if n.type=='TEX_IMAGE':nt.nodes.remove(n)
    old=bpy.data.images.get('face_col.png')
    if old:bpy.data.images.remove(old)
    x=nt.nodes.new('ShaderNodeTexImage');x.image=bpy.data.images.load(T+'/face_col.png');nt.links.new(x.outputs['Color'],b.inputs['Base Color']);b.inputs['Roughness'].default_value=.5;sss(b);b.inputs['Specular IOR Level'].default_value=.35
    h=sc.objects['H_head']
    for i in range(len(h.data.materials)):h.data.materials[i]=m
    e=np.load(T+'/head1.npz')['eyes'];o=sc.objects.get('H_eye2')
    if o:bpy.data.objects.remove(o,do_unlink=True)
    bm=bmesh.new();cl=bm.loops.layers.color.new('c');R=.0163
    for s in(1,-1):
        A=e[np.sign(e[:,0])==s];q=np.linalg.lstsq(np.c_[2*A,np.ones(len(A))],(A**2).sum(1),rcond=None)[0][:3]
        # 極點朝前（+Y），環在虹膜附近加密
        ang=np.radians(np.r_[0,3,5,7,8.2,9.2,11,14,17,19.5,20.8,22,24,30,40,55,75,95]);ns=48;rings=[]
        for a in ang:rings.append([bm.verts.new((q[0]+R*math.sin(a)*math.cos(t),q[1]+R*math.cos(a),q[2]+R*math.sin(a)*math.sin(t))) for t in np.linspace(0,2*math.pi,ns,endpoint=False)])
        def col(a,i):
            d=math.degrees(a);n=.5+.5*math.sin(i*2.7)*math.sin(i*1.13+1)
            if d<8.3:return(.006,.004,.004,1)
            if d<20.9:
                u=(d-8.3)/12.6;k=(.55+.6*u)*(.75+.5*n)*(1 if u<.8 else .35);return(.040*k,.017*k,.008*k,1)
            if d<22.5:return(.12,.09,.08,1)
            f=max(0,1-(d-22)/60);s=.62+.38*min(1,max(0,(.45-math.sin(i/ns*2*math.pi)*math.sin(a)/.36)));return((.40+.10*f)*s,(.33+.10*f)*s,(.29+.10*f)*s,1)   # 眼白偏暖、上眼皮下有陰影
        for k in range(len(ang)-1):
            for i in range(ns):
                j=(i+1)%ns;v=[(k,i),(k+1,i),(k+1,j),(k,j)]
                try:f=bm.faces.new([rings[a][c] for a,c in v])
                except ValueError:continue
                f.smooth=True
                for l,(a,c) in zip(f.loops,v):l[cl]=[z**(1/2.2) if w<3 else z for w,z in enumerate(col(ang[a],c))]
    bmesh.ops.remove_doubles(bm,verts=bm.verts,dist=1e-7);bmesh.ops.recalc_face_normals(bm,faces=bm.faces);me=bpy.data.meshes.new('H_eye2');bm.to_mesh(me);bm.free();o=bpy.data.objects.new('H_eye2',me);sc.collection.objects.link(o)
    m=bpy.data.materials.get('H_eye2') or bpy.data.materials.new('H_eye2');m.use_nodes=True;b=pr(m)
    if not b.inputs['Base Color'].is_linked:
        a=m.node_tree.nodes.new('ShaderNodeVertexColor');a.layer_name='c';m.node_tree.links.new(a.outputs['Color'],b.inputs['Base Color'])
    b.inputs['Roughness'].default_value=.06;b.inputs['Specular IOR Level'].default_value=.3;me.materials.append(m)
    x=sc.objects.get('H_eyes')
    if x:bpy.data.objects.remove(x,do_unlink=True)
    # 手調成跟臉一樣的膚色
    h=sc.objects.get('H_hands')
    if h:
        me=h.data;ms=me.materials;i0=next(i for i,x in enumerate(ms) if 'skin' in x.name.lower());s=ms[i0]
        if not s.name.startswith('H_hand'):s=s.copy();s.name='H_handskin';ms[i0]=s
        n=s.node_tree;im=next(x for x in n.nodes if x.type=='TEX_IMAGE');px=np.array(im.image.pixels[:]).reshape(im.image.size[1],im.image.size[0],4);U=np.array([l.uv[:] for l in me.uv_layers[0].data])%1;q=np.median(px[(U[:,1]*(px.shape[0]-1)).astype(int),(U[:,0]*(px.shape[1]-1)).astype(int),:3],0)
        lin=lambda c:((np.asarray(c)+.055)/1.055)**2.4;gn=lin(np.array([200,156,129])/255)/lin(q);print('手 倍率',gn.round(2));x=n.nodes.get('HGAIN')
        if not x:
            x=n.nodes.new('ShaderNodeVectorMath');x.name='HGAIN';x.operation='MULTIPLY';n.links.new(im.outputs['Color'],x.inputs[0]);n.links.new(x.outputs[0],pr(s).inputs['Base Color'])
        x.inputs[1].default_value=gn;sss(pr(s))
