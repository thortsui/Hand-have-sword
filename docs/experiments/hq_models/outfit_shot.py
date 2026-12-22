# Blender 內執行：重建並拍五人衣服。go(暫存根, [人物…], [[名,方向,中心z,取景高]…], 寬, 高)
import bpy,os,traceback
from mathutils import Vector as V
VW=(('f',(0,1,0),.85,1.85),('s',(-1,0,0),.85,1.85),('b',(0,-1,0),.85,1.85))
def go(T,W,views=VW,w=400,h=560,build=True):
    hs=bpy.data.scenes['HERO'];f=os.path.join(os.path.dirname(os.path.abspath(__file__)),'outfit.py')
    for k in W:
        g={'__file__':f};exec(compile(open(f,encoding='utf-8').read(),f,'exec'),g)
        if build:
            try:g['go'](T+'/p'+k,k)
            except Exception:print(k,'錯誤',traceback.format_exc()[-600:]);continue
        sc=bpy.data.scenes['P'+k];sc.render.engine=hs.render.engine;sc.world=hs.world
        for a in('view_transform','look','exposure','gamma'):setattr(sc.view_settings,a,getattr(hs.view_settings,a))
        for o in list(sc.objects):
            if o.type in('LIGHT','CAMERA'):bpy.data.objects.remove(o,do_unlink=True)
        for o in hs.objects:
            if o.type=='LIGHT':sc.collection.objects.link(o.copy())
        c=bpy.data.objects.new('C'+k,bpy.data.cameras.new('C'+k));c.data.type='ORTHO';sc.collection.objects.link(c);sc.camera=c;sc.render.resolution_x=w;sc.render.resolution_y=h;sc.render.resolution_percentage=100
        for n,d,z,s in views:
            d=V(d).normalized();c.data.ortho_scale=s;c.location=V((0,0,z))+d*4;c.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler();sc.render.filepath=T+f'/of_{k}_{n}.png';bpy.ops.render.render(write_still=True,scene=sc.name)
    bpy.context.window.scene=hs
