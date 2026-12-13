# 極簡 mathutils 替身（只為了在無 Blender 下重跑 build_street.py 的幾何）
import numpy as np, math
class Vector:
    __slots__=('a',)
    def __init__(s, v=(0,0,0)):
        s.a = np.array(v.a if isinstance(v, Vector) else list(v), dtype=float)
    x=property(lambda s:s.a[0], lambda s,v:s.a.__setitem__(0,v))
    y=property(lambda s:s.a[1], lambda s,v:s.a.__setitem__(1,v))
    z=property(lambda s:s.a[2], lambda s,v:s.a.__setitem__(2,v))
    def __len__(s): return len(s.a)
    def __getitem__(s,i): return s.a[i]
    def __iter__(s): return iter(s.a.tolist())
    def __add__(s,o): return Vector(s.a+(o.a if isinstance(o,Vector) else np.array(o,float)))
    __radd__=__add__
    def __sub__(s,o): return Vector(s.a-(o.a if isinstance(o,Vector) else np.array(o,float)))
    def __rsub__(s,o): return Vector(np.array(o,float)-s.a)
    def __mul__(s,k):
        if isinstance(k,Vector): return Vector(s.a*k.a)
        return Vector(s.a*k)
    __rmul__=__mul__
    def __truediv__(s,k): return Vector(s.a/k)
    def __neg__(s): return Vector(-s.a)
    @property
    def length(s): return float(np.linalg.norm(s.a))
    def normalized(s):
        L=np.linalg.norm(s.a); return Vector(s.a/L if L>0 else s.a)
    def normalize(s):
        L=np.linalg.norm(s.a)
        if L>0: s.a=s.a/L
    def cross(s,o): return Vector(np.cross(s.a,o.a))
    def dot(s,o): return float(np.dot(s.a,(o.a if isinstance(o,Vector) else np.array(o,float))))
    def lerp(s,o,t): return Vector(s.a+(o.a-s.a)*t)
    def copy(s): return Vector(s.a)
    def __repr__(s): return 'V'+str(s.a.round(3).tolist())
class Matrix:
    def __init__(s, rows=None):
        s.m = np.array(rows.m if isinstance(rows,Matrix) else rows, dtype=float)
    @staticmethod
    def Identity(n): return Matrix(np.eye(n))
    @staticmethod
    def Translation(v):
        m=np.eye(4); m[:3,3]=list(v); return Matrix(m)
    @staticmethod
    def Rotation(a,n,ax):
        c,s_=math.cos(a),math.sin(a)
        if ax=='X': r=[[1,0,0],[0,c,-s_],[0,s_,c]]
        elif ax=='Y': r=[[c,0,s_],[0,1,0],[-s_,0,c]]
        else: r=[[c,-s_,0],[s_,c,0],[0,0,1]]
        m=np.eye(n); m[:3,:3]=r; return Matrix(m)
    def __matmul__(s,o):
        if isinstance(o,Matrix): return Matrix(s.m@o.m)
        v=o.a if isinstance(o,Vector) else np.array(o,float)
        if s.m.shape[0]==4 and len(v)==3: return Vector((s.m@np.append(v,1.0))[:3])
        return Vector(s.m@v)
    @staticmethod
    def Scale(k, n, axis=None):
        m = np.eye(n); m[:3, :3] *= k; return Matrix(m)
    def transposed(s): return Matrix(s.m.T)
    def __getitem__(s, i): return s.m[i]
    def to_4x4(s):
        m=np.eye(4); m[:3,:3]=s.m[:3,:3]; return Matrix(m)
class Euler:
    def __init__(s,r,order='XYZ'): s.r=list(r)
    def to_matrix(s):
        rx,ry,rz=s.r
        X=Matrix.Rotation(rx,3,'X').m; Y=Matrix.Rotation(ry,3,'Y').m; Z=Matrix.Rotation(rz,3,'Z').m
        return Matrix(Z@Y@X)
