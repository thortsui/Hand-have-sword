# 比較兩個 GLB：節點名稱／位置旋轉是否相同、每個零件頂點數值最大差（body-preset 用來檢查重跑輸出）。用法：python glbdiff.py a.glb b.glb
import json,struct,sys,numpy as np
def L(p):
    b=open(p,'rb').read(); n=struct.unpack('<I',b[12:16])[0]; j=json.loads(b[20:20+n]); return j, b[20+n+8:]
def arrs(p):
    j,b=L(p); out={}
    C={5126:np.float32,5123:np.uint16,5125:np.uint32,5121:np.uint8}; N={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}
    for mi,m in enumerate(j['meshes']):
        for k,ai in m['primitives'][0]['attributes'].items():
            a=j['accessors'][ai]; bv=j['bufferViews'][a['bufferView']]; o=bv.get('byteOffset',0)+a.get('byteOffset',0)
            out[(j['nodes'][[i for i,n in enumerate(j['nodes']) if n.get('mesh')==mi][0]]['name'],k)]=np.frombuffer(b,C[a['componentType']],a['count']*N[a['type']],o).astype(float)
    return j,out
ja,a=arrs(sys.argv[1]); jb,b=arrs(sys.argv[2])
print('nodes same', [n.get('name') for n in ja['nodes']]==[n.get('name') for n in jb['nodes']], 'TRS same', [ (n.get('translation'),n.get('rotation')) for n in ja['nodes']]==[(n.get('translation'),n.get('rotation')) for n in jb['nodes']])
mx={}
for k in a:
    if k in b and a[k].shape==b[k].shape: mx[k[1]]=max(mx.get(k[1],0),np.abs(a[k]-b[k]).max())
    else: print('shape diff',k)
print('max diff', mx)
