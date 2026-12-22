# 手的膚色倍率、髮色烤進貼圖；手的底圖取自 V0.3.51（79846f2）的舊主角。python hero_gx.py <暫存資料夾>（在專案根目錄跑）
import sys,json,struct,io,numpy as np;from PIL import Image
S=sys.argv[1];Image.open(S+'/face_col.png').convert('RGB').save(S+'/gx_face.jpg',quality=92)
import subprocess;b=subprocess.run(['git','show','79846f2:assets/models/chars/01-hero.glb'],capture_output=True).stdout;n=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+n]);i=next(i for i in j['images'] if i['name']=='hero01_skin_c');v=j['bufferViews'][i['bufferView']];o=20+n+8+v.get('byteOffset',0);im=np.asarray(Image.open(io.BytesIO(b[o:o+v['byteLength']])).convert('RGB'))/255.
lin=im**2.2*np.array([1.89,2.05,1.92]);Image.fromarray((np.clip(lin,0,1)**(1/2.2)*255).astype('uint8')).resize((1024,1024),3).save(S+'/gx_hand.jpg',quality=92)
h=np.asarray(Image.open(S+'/hair_cards.png')).astype(float);k=h[...,0]/255;c=np.stack([13+34*k,12+30*k,13+31*k],-1);Image.fromarray(np.dstack([c,h[...,3]]).astype('uint8')).save(S+'/gx_hair.png')
for f in('hero_col','hero_orm','hero_nrm'):print(f,Image.open(f'{S}/{f}.png').size)
