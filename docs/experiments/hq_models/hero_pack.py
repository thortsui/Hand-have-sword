# 壓 GLB 貼圖：不透明的 PNG → JPEG、縮到上限。python hero_pack.py 輸入 輸出 [最大邊]
import sys,json,struct,io;from PIL import Image
a,o,mx=sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 2048
b=open(a,'rb').read();n=struct.unpack('<I',b[12:16])[0];j=json.loads(b[20:20+n]);B=b[20+n+8:];V=j['bufferViews'];im={i['bufferView']:i for i in j['images']};out=bytearray()
for k,v in enumerate(V):
    d=B[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']]
    if k in im:
        p=Image.open(io.BytesIO(d));al=p.mode in('RGBA','LA') and p.getchannel('A').getextrema()[0]<250;cap=min(mx,1024) if any(q in im[k]['name'] for q in('leather','orm','book','hand')) else mx
        if max(p.size)>cap:p=p.resize([round(q*cap/max(p.size)) for q in p.size],3)
        f=io.BytesIO();(p if al else p.convert('RGB')).save(f,'PNG' if al else 'JPEG',**({'optimize':True} if al else {'quality':88,'subsampling':0 if 'nrm' in im[k]['name'] or im[k]['name'].endswith('_n') else 2}));d=f.getvalue();im[k]['mimeType']='image/png' if al else 'image/jpeg'
    while len(out)%4:out.append(0)
    v['byteOffset']=len(out);v['byteLength']=len(d);out+=d
while len(out)%4:out.append(0)
j['buffers'][0]['byteLength']=len(out);s=json.dumps(j,ensure_ascii=False,separators=(',',':')).encode();s+=b' '*(-len(s)%4)
open(o,'wb').write(b[:8]+struct.pack('<I',28+len(s)+len(out))+struct.pack('<I',len(s))+b'JSON'+s+struct.pack('<I',len(out))+b'BIN\0'+out);print(o.split('/')[-1],round((28+len(s)+len(out))/1e6,2),'MB')
