# 在無 Blender 下重跑 build_street.build_all()，把每次 add() 記成一個「零件」（世界座標點＋面＋材質＋呼叫來源行號）
import sys, os, pickle, traceback, inspect
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE,'stub'))
SRC=r'D:/Documents/ThorWorkSpace/MR Sword game/assets/models/street/src'
sys.path.insert(0, SRC)
import build_street as B
import lib
from mathutils import Vector
PARTS=[]
orig_add=lib.add
def rec_add(pts, faces, mat, smooth=False, convex=True, world=False):
    M=lib.XF[-1]
    P=[(Vector(p) if world else M@Vector(p)) for p in pts]
    # 呼叫鏈：找 build_street.py 裡最近的兩層行號
    st=[f for f in inspect.stack()[1:] if f.filename.endswith('build_street.py')]
    where=[(f.function,f.lineno) for f in st[:3]]
    a0=lib._acc_for(sum(P,Vector()).x/len(P)) if P else None
    nb=len(a0.f) if a0 else 0
    orig_add(pts,faces,mat,smooth,convex,world)
    fs=[f for f,_,_ in a0.f[nb:]] if a0 else []
    base=len(a0.v)-len(P) if a0 else 0
    PARTS.append(dict(mat=mat, tgt=lib.TARGET[-1], P=[tuple(p) for p in P], F=[tuple(i-base for i in f) for f in fs], where=where))
lib.add=rec_add
B.build_all()
pickle.dump(dict(parts=PARTS, tile={k:v['tile'] for k,v in lib.MATS.items()}, lib={k:v['lib'] for k,v in lib.MATS.items()}, tint={k:v['tint'] for k,v in lib.MATS.items()}, origin=B.ORIGIN), open(os.path.join(HERE,'parts.pkl'),'wb'))
print('parts',len(PARTS))
from collections import Counter
print(Counter(p['mat'] for p in PARTS).most_common(60))
