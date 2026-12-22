# Blender 內執行：新頭接上 hero_rebuild 的衣服，拍頭部近照與全身。go(暫存資料夾)
import bpy,bmesh
from mathutils import Vector as V
DZ=.0238      # 舊骨架眼高 1.5975 再高 12 mm，露出脖子（概念圖下巴離領口有距離）
def go(T,views):
    sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc
    for x in sc.objects:
        if x.type not in('MESH','CURVE'):continue
        n=x.name
        if n.startswith('H_'):x.location.z=DZ;x.hide_render=False
        elif n.startswith(('F_','G_')):x.hide_render=True
        elif n.startswith('N_'):x.hide_render=any(k in n.lower() for k in('hair','dome','scalp','clump','strand'))
        elif 'book' in n:x.hide_render=False
        else:x.hide_render=True
    o=sc.objects.get('H_hands')
    if not o:
        o=sc.objects['hero01_body'].copy();o.data=o.data.copy();o.modifiers.clear();o.name='H_hands';sc.collection.objects.link(o);bm=bmesh.new();bm.from_mesh(o.data);bmesh.ops.delete(bm,geom=[v for v in bm.verts if v.co.z>1.35],context='VERTS');bm.to_mesh(o.data);bm.free()
    o.location.z=0;o.hide_render=False;cam=sc.camera
    print([x.name for x in sc.objects if x.name.startswith('N_')])
    for n,d,c,s,w,h in views:
        sc.render.resolution_x,sc.render.resolution_y=w,h;d=V(d).normalized();cam.data.ortho_scale=s;cam.location=V(c)+d*4;cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler();sc.render.filepath=T+'/hj_'+n+'.png';bpy.ops.render.render(write_still=True,scene=sc.name)
