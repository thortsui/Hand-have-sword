# Blender 內執行：拍頭＋頭髮（H_*、Hh_*）。go(暫存資料夾, 畫質, [[名稱, 方向, 取景寬 m, 中心 z]…], 像素)
import bpy
from mathutils import Vector as V
def go(T,lv='u',views=(('f',(0,1,0),.36,1.575),('q',(-.7,1,.05),.36,1.575),('s',(-1,0,0),.36,1.575),('b',(.5,-1,.1),.36,1.575)),px=640):
    sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc
    for o in sc.objects:
        if o.type in('MESH','CURVE'):n=o.name;o.hide_render=not(n.startswith('H_') or n in('Hh_'+lv,'Hh_flower','Hh_tie','Hh_glasses')) or n=='H_eyes'
    cam=sc.camera;sc.render.resolution_x=sc.render.resolution_y=px
    for n,d,s,z in views:
        d=V(d).normalized();cam.data.ortho_scale=s;cam.location=V((0,.02,z))+d*4;cam.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler();sc.render.filepath=T+'/pp_'+n+'.png';bpy.ops.render.render(write_still=True,scene=sc.name)
