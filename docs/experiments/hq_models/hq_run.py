# 無頭執行（DGX）：blender-run -b <場景.blend> --python hq_run.py -- <暫存資料夾> <步驟…>
# 步驟寫成 檔名:參數JSON，例如 hair_cards2:{"M":1150,"seg":6,"name":"Hh_h","wk":1.25}；特殊步驟 up＝頭與頭髮上移到身體、down＝移回原點、save:"路徑"
import bpy,sys,json,os,time
A=sys.argv[sys.argv.index('--')+1:];T=A[0];D=os.path.dirname(os.path.abspath(__file__))
sc=bpy.data.scenes['HERO'];bpy.context.window.scene=sc
for s in A[1:]:
    n,_,j=s.partition(':');a=json.loads(j) if j else {};t=time.time()
    if n in('up','down'):
        for o in sc.objects:
            if o.name.startswith(('H_','Hh_')) and (n=='down' or o.name!='H_hands'):o.location.z=.0238 if n=='up' else 0
        bpy.context.view_layer.update()
    elif n=='bare':      # 只留素頭：頭回原點、刪主角的頭髮、眼球、手
        for o in list(sc.objects):
            if o.name.startswith(('H_hair','Hh_','H_eye2','H_hands')):bpy.data.objects.remove(o,do_unlink=True)
            elif o.name.startswith('H_'):o.location.z=0
        bpy.context.view_layer.update()
    elif n=='heads':      # 只存頭和頭髮（貼圖打包），給 outfit_join.py 接身體
        import numpy as np
        for i in bpy.data.images:
            if not i.packed_file and i.source in('FILE','GENERATED') and i.has_data:
                try:i.pack()
                except Exception as e:print('打包失敗',i.name,e)
        ob={o for o in sc.objects if o.name.startswith(('H_','Hh_')) and o.type in('MESH','CURVE')};bpy.data.libraries.write(a,ob,fake_user=True,compress=True);print('頭部物件',sorted(o.name for o in ob))
    elif n=='save':bpy.ops.wm.save_as_mainfile(filepath=a,copy=True)
    else:
        f=f'{D}/{n}.py';g={'__file__':f};exec(compile(open(f,encoding='utf-8').read(),f,'exec'),g);g['go'](T,*a) if isinstance(a,list) else g['go'](T,**a)
    print(f'[步驟] {n} {time.time()-t:.1f} 秒',flush=True)
