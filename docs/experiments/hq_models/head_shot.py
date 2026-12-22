# Blender 內執行：讀 head1.npz 更新 H_head／H_eyes／H_lash，拍正面／側面／斜面。go(暫存資料夾)
import bpy,numpy as np
from mathutils import Vector as V
def go(T,views=(('front',(0,1,0)),('side',(-1,0,0)),('q',(-.7,1,0))),scale=.32,clay=True):
    sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc
    d=np.load(T+'/head1.npz');h=sc.objects['H_head'];h.data.vertices.foreach_set('co',d['V'].ravel());h.data.update()
    if clay:
        if not h.data.materials:h.data.materials.append(None)
        for i in range(len(h.data.materials)):h.data.materials[i]=bpy.data.materials['CLAY']
    for p in h.data.polygons:p.use_smooth=True
    for n,k,g in(*((('H_eyes','eyes','G_eyes'),) if clay else ()),('H_lash','lash','G_eyelashes')):
        o=sc.objects.get(n)
        if not o:o=bpy.data.objects.new(n,sc.objects[g].data.copy());sc.collection.objects.link(o)
        o.data.vertices.foreach_set('co',d[k].ravel());o.data.update()
    for x in sc.objects:
        if x.type in('MESH','CURVE'):x.hide_render=not x.name.startswith('H_')
    cam=sc.camera;sc.render.resolution_x=sc.render.resolution_y=1024
    for n,dr in views:
        cam.data.ortho_scale=scale;dr=V(dr).normalized();cam.location=V((0,.05,1.588))+dr*3;cam.rotation_euler=(-dr).to_track_quat('-Z','Y').to_euler();sc.render.filepath=T+'/hh_'+n+'.png';bpy.ops.render.render(write_still=True,scene=sc.name)
