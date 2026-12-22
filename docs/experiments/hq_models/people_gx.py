# 五人匯出貼圖：臉、手（膚色倍率烤進去）、頭髮（髮色）。python people_gx.py <暫存根> <chars 資料夾>
import sys,json,struct,io,numpy as np;from PIL import Image
S,CH=sys.argv[1:3];sys.path.insert(0,'.');N={'03':'03-fiancee','04':'04-baker','05':'05-flower-girl','06':'06-crafter','13':'13-guard'}
HC={'03':((.006,.0036,.003),(.105,.060,.042)),'04':((.0028,.0024,.0024),(.045,.038,.036)),'05':((.007,.0042,.003),(.095,.055,.036)),'06':((.42,.41,.39),(1,.985,.95)),'13':((.0025,.0022,.0025),(.036,.032,.034))}
SK={'03':(148,174,214),'04':(120,150,196),'05':(150,175,215),'06':(122,150,190),'13':(112,142,186)};lin=lambda c:((c+.055)/1.055)**2.4;srgb=lambda c:np.where(c<.0031,c*12.92,1.055*np.clip(c,1e-6,1)**(1/2.4)-.055)
for k,n in N.items():
    P=f'{S}/p{k}/';Image.open(P+'t/face_col.png').convert('RGB').save(P+'gx_face.jpg',quality=92);b=open(f'{CH}/{n}_u.glb','rb').read();q=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+q]);B=q+28
    def acc(i):a=j['accessors'][i];v=j['bufferViews'][a['bufferView']];ty={5126:'f4',5123:'u2',5125:'u4',5121:'u1'}[a['componentType']];c={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']];o=B+v.get('byteOffset',0)+a.get('byteOffset',0);return np.frombuffer(b,ty,a['count']*c,o).reshape(-1,c)
    for me in j['meshes']:
        for p in me['primitives']:
            m=j['materials'][p['material']]
            if m['name'].startswith('M_skin') and 'baseColorTexture' in m['pbrMetallicRoughness'] and k!='13':
                t=j['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']];src=t.get('source',t.get('extensions',{}).get('EXT_texture_webp',{}).get('source'));v=j['bufferViews'][j['images'][src]['bufferView']];o=B+v.get('byteOffset',0);im=lin(np.asarray(Image.open(io.BytesIO(b[o:o+v['byteLength']])).convert('RGB'))/255.);h,w=im.shape[:2]
                try:uv=acc(p['attributes']['TEXCOORD_0']).astype(float)%1;pos=acc(p['attributes']['POSITION']);uv=uv[np.abs(pos[:,0])>.36*1.0] if (np.abs(pos[:,0])>.36).sum()>50 else uv;md=np.median(im[(uv[:,1]*(h-1)).astype(int),(uv[:,0]*(w-1)).astype(int)],0)
                except Exception as e:md=np.median(im.reshape(-1,3),0);print('UV 讀不到，用整張中位數',e)
                g=lin(np.array(SK[k][::-1])/255)/md;Image.fromarray((srgb(im*g)*255).astype('uint8')).resize((1024,1024),3).save(P+'gx_hand.jpg',quality=92);print(k,'手部倍率',g.round(2))
    h=np.asarray(Image.open(f'{S}/hair_cards.png')).astype(float);f=np.clip(h[...,0:1]/255*.57/.85,0,1);c=srgb(np.array(HC[k][0])*(1-f)+np.array(HC[k][1])*f)*255;Image.fromarray(np.dstack([c,h[...,3]]).astype('uint8')).resize((1024,1024*h.shape[0]//h.shape[1]),3).save(P+'gx_hair.png')
