"""Rune Stone Golem head — deterministic procedural geometry, Blender 4.x.
Run: blender --background --python rebuild_golem.py -- --export
Or open in Blender's Text Editor and Run Script. This clears the current scene.
Geometry is authored in game coordinates (Y up, +Z front, meters), converted
into Blender coordinates (X, -Z, Y) before exporting. No add-ons required.
"""
import math, random, os, sys, struct, zlib
from math import sin, cos, pi, sqrt
SEED=19357
TAU=2*pi
# name, linear base color, roughness, metallic, linear emission, strength
MATERIALS=[
 ('Granite_01',(.064,.067,.072),.91,.03,(0,0,0),0),
 ('Granite_02',(.086,.088,.092),.89,.03,(0,0,0),0),
 ('Granite_03',(.049,.053,.057),.95,.02,(0,0,0),0),
 ('Granite_04',(.105,.102,.097),.87,.04,(0,0,0),0),
 ('Granite_05',(.074,.078,.074),.93,.02,(0,0,0),0),
 ('Granite_06',(.038,.041,.044),.96,.01,(0,0,0),0),
 ('Granite_07',(.077,.072,.065),.90,.03,(0,0,0),0),
 ('Dark_Seam',(.022,.025,.028),.99,0,(0,0,0),0),
 ('Rune_Gold',(.62,.30,.035),.32,.62,(1,.48,.065),2.15),
 ('Eye_Amber',(.8,.28,.025),.26,.15,(1,.31,.025),5.0),
 ('Eye_Hot_Core',(1,.73,.27),.22,.05,(1,.69,.21),8.0),
 ('Socket_Obsidian',(.014,.012,.009),.85,.1,(0,0,0),0),
]
PROFILE=[(0,.24,.26,.08),(.14,.43,.44,.11),(.38,.64,.60,.09),(.65,.81,.74,.03),(.94,.94,.83,.01),(1.23,1.04,.88,-.015),(1.52,1.12,.91,-.035),(1.81,1.12,.91,-.065),(2.06,1.03,.83,-.09),(2.29,.83,.67,-.12),(2.43,.57,.47,-.13),(2.50,.27,.25,-.13)]
# CCW eye opening on the visible right-hand face. A single eye is intentional.
EYE=[(.105,1.43),(.28,1.375),(.55,1.47),(.84,1.635),(.96,1.79),(.79,1.805),(.48,1.66),(.19,1.55)]
SLIT=[(.17,1.445),(.32,1.435),(.55,1.525),(.83,1.69),(.885,1.754),(.74,1.72),(.48,1.60),(.23,1.49)]
CORE=[(.255,1.472),(.34,1.465),(.53,1.55),(.74,1.67),(.80,1.715),(.66,1.657),(.47,1.568)]

def clamp(v,a,b): return min(b,max(a,v))
def lerp(a,b,t): return a+(b-a)*t
def mix(a,b,t): return tuple(lerp(x,y,t) for x,y in zip(a,b))
def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,t): return tuple(x*t for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def norm(a): return sqrt(dot(a,a))
def unit(a): return mul(a,1/max(norm(a),1e-12))
def area(poly): return .5*sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(poly,poly[1:]+poly[:1]))
def centroid(poly): return tuple(sum(p[i] for p in poly)/len(poly) for i in range(2))
def clean(poly):
 out=[]
 for p in poly:
  if not out or norm(sub(p,out[-1]))>1e-7: out.append(p)
 if len(out)>1 and norm(sub(out[0],out[-1]))<1e-7: out.pop()
 return out if len(out)>=3 and abs(area(out))>1e-7 else []
def clip(poly,n,c): # n dot p <= c
 if not poly:return []
 out=[]; a=poly[-1]; da=dot(n,a)-c
 for b in poly:
  db=dot(n,b)-c
  if (da<=1e-9)!=(db<=1e-9):out.append(mix(a,b,da/(da-db)))
  if db<=1e-9:out.append(b)
  a,da=b,db
 return clean(out)
def subtract_eye(poly):
 # sequentially partition convex polygon outside the convex opening
 remaining=poly; result=[]
 for a,b in zip(EYE,EYE[1:]+EYE[:1]):
  d=sub(b,a); n=(d[1],-d[0]); c=dot(n,a)
  outside=clip(remaining,mul(n,-1),-c)
  if outside:result.append(outside)
  remaining=clip(remaining,n,c)
  if not remaining:break
 return result

def profile(y):
 for a,b in zip(PROFILE,PROFILE[1:]):
  if y<=b[0]: return mix(a[1:],b[1:],clamp((y-a[0])/(b[0]-a[0]),0,1))
 return PROFILE[-1][1:]
def surface(p,offset=0):
 u,y=p; w,d,zc=profile(y); s,c=sin(u),cos(u)
 x=w*math.copysign(abs(s)**.89,s)
 z=zc+d*math.copysign(abs(c)**.84,c)
 # angular central ridge, heavy supraorbital brow and lower cheek volume
 front=max(0,c)**4
 z+=front*(.10*math.exp(-(u/.24)**2)*math.exp(-((y-1.19)/.78)**2)
      +.115*math.exp(-((abs(u)-.47)/.47)**2-((y-1.84)/.19)**2)
      -.06*math.exp(-((abs(u)-.50)/.40)**2-((y-1.51)/.22)**2)
      +.075*math.exp(-((abs(u)-.67)/.45)**2-((y-1.12)/.27)**2))
 # low-amplitude asymmetric stone silhouette
 t=sin(u*3+y*3.7)*.018+sin(u*5-y*5.2)*.012
 x+=(t+offset)*s; z+=(t+offset)*c
 return (x,y,z)
def uv(p):return (p[0]/TAU+.5,p[1]/2.5)

class Mesh:
 def __init__(self): self.tris=[]
 def tri(self,a,b,c,mat,uvs=None,face_out=None):
  if norm(cross(sub(b,a),sub(c,a)))<1e-10:return
  if uvs is None:uvs=[(0,0),(0,0),(0,0)]
  if face_out is not None and dot(cross(sub(b,a),sub(c,a)),face_out)<0:
   b,c=c,b;uvs=[uvs[0],uvs[2],uvs[1]]
  self.tris.append((mat,(a,b,c),tuple(uvs)))
 def surftri(self,ps,offsets,mat):
  verts=[surface(p,o) for p,o in zip(ps,offsets)]; u=sum(p[0] for p in ps)/3
  self.tri(*verts,mat,[uv(p) for p in ps],(sin(u),0,cos(u)))
 def quad(self,a,b,c,d,mat,uvs=None,face_out=None):
  if uvs is None:uvs=[(0,0)]*4
  self.tri(a,b,c,mat,uvs[:3],face_out);self.tri(a,c,d,mat,[uvs[0],uvs[2],uvs[3]],face_out)

def subdiv_edge(a,b,step=.15):
 n=max(1,math.ceil(norm(sub(b,a))/step));return [mix(a,b,i/n) for i in range(n)]
def dense(poly,step=.17):return [p for a,b in zip(poly,poly[1:]+poly[:1]) for p in subdiv_edge(a,b,step)]

def cells():
 r=random.Random(SEED); seeds=[]
 # Sparse lower jaw, broad crown stones, irregular staggered spacing.
 for j,y in enumerate([.13,.43,.76,1.10,1.46,1.83,2.17,2.41]):
  count=[10,12,14,15,15,15,13,10][j]
  for i in range(count):
   u=-pi+TAU*(i+.5*(j%2)+r.uniform(-.27,.27))/count
   u=(u+pi)%TAU-pi
   seeds.append((u,clamp(y+r.uniform(-.105,.105),.035,2.465)))
 allseeds=[(u+k*TAU,y) for u,y in seeds for k in (-1,0,1)]
 result=[]
 # produce the full cells around the original seed, including those crossing seam
 for p in seeds:
  poly=[(p[0]-1.4,0),(p[0]+1.4,0),(p[0]+1.4,2.5),(p[0]-1.4,2.5)]
  for q in allseeds:
   d=sub(q,p)
   if norm(d)<1e-8 or norm(d)>2.9:continue
   poly=clip(poly,d,(dot(q,q)-dot(p,p))/2)
   if not poly:break
  if poly:result.append((p,poly))
 return result

def jagged_edge(a,b):
 # Shared edge jitter: identical geometry from either adjacent cell.
 ka,kb=(round((a[0]+pi)%TAU-pi,5),round(a[1],5)),(round((b[0]+pi)%TAU-pi,5),round(b[1],5))
 if ka>kb:return list(reversed(jagged_edge(b,a)))
 length=norm(sub(b,a));n=max(1,math.ceil(length/.13));d=unit(sub(b,a));perp=(-d[1],d[0]);rr=random.Random(str((ka,kb)))
 points=[a]
 for i in range(1,n):
  t=i/n;off=rr.uniform(-.018,.018)*min(1,length/.24)
  p=add(mix(a,b,t),mul(perp,off));points.append((p[0],clamp(p[1],0,2.5)))
 return points+[b]

def poly_panel(mesh,poly,r):
 if abs(area(poly))<.002:return
 center=centroid(poly); poly=[p for a,b in zip(poly,poly[1:]+poly[:1]) for p in jagged_edge(a,b)[:-1]]; n=len(poly)
 # shrink perimeter into the cell, then bevel to a raised chipped face.
 # Use distance-based shrink so narrow cells stay intact.
 def inset(p,dist):
  v=sub(center,p); l=norm(v); return mix(p,center,min(.25,dist/max(l,1e-8)))
 outer=[inset(p,.009) for p in poly]; inner=[inset(p,.036+r.uniform(-.008,.008)) for p in poly]
 base=r.choice([0,0,1,2,4,4,6]); lift=r.uniform(.026,.067)
 if center[1]>2.38 or center[1]<.12:lift*=.65
 # perimeter and inset ring share the same vertex positions at adjacent facets
 offsets=[lift+r.uniform(-.010,.010) for p in inner]
 hub=(center[0]+r.uniform(-.018,.018),center[1]+r.uniform(-.014,.014)); huboff=lift+r.uniform(.004,.023)
 for i in range(n):
  j=(i+1)%n; a,b=outer[i],outer[j]; c,d=inner[j],inner[i]
  # dense boundary edges conform to head shape; matched bevel rings
  seg=max(1,math.ceil(norm(sub(b,a))/.16))
  for k in range(seg):
   t0=k/seg;t1=(k+1)/seg
   aa,bb=mix(a,b,t0),mix(a,b,t1); dd,cc=mix(d,c,t0),mix(d,c,t1)
   oo,pp=lerp(offsets[i],offsets[j],t0),lerp(offsets[i],offsets[j],t1)
   bevel=r.choice([2,5,5,0,base])
   mesh.surftri([aa,bb,cc],[-.011,-.011,pp],bevel)
   mesh.surftri([aa,cc,dd],[-.011,pp,oo],bevel)
   mesh.surftri([dd,cc,hub],[oo,pp,huboff],r.choice([base,base,base,base,1,2,4,6]))

def fill_poly(mesh,poly,offset,mat):
 center=centroid(poly); points=dense(poly,.09)
 for a,b in zip(points,points[1:]+points[:1]): mesh.surftri([a,b,center],[offset]*3,mat)

def ribbon(mesh,points,r,width=.011,offset=.006,mat=8,jitter=True):
 # narrow, non-flat ribbon with a central ridge (inlay geometry, not texture)
 if len(points)<2:return
 expanded=[]
 for a,b in zip(points,points[1:]):
  n=max(1,math.ceil(norm(sub(b,a))/.065));d=unit(sub(b,a));perp=(-d[1],d[0])
  for j in range(n):
   t=j/n;p=mix(a,b,t)
   if j and jitter:p=add(p,mul(perp,r.uniform(-.004,.004)))
   expanded.append(p)
 expanded.append(points[-1]); rows=[]
 for i,p in enumerate(expanded):
  d=unit(sub(expanded[min(i+1,len(expanded)-1)],expanded[max(0,i-1)]));v=(-d[1],d[0]);w=width*r.uniform(.72,1.23)
  rows.append([add(p,mul(v,-w/2)),p,add(p,mul(v,w/2))])
 for a,b in zip(rows,rows[1:]):
  for k in (0,1):
   o0=offset+(.004 if k==1 else 0);o1=offset+(.004 if k==0 else 0)
   mesh.surftri([a[k],b[k],b[k+1]],[o0,o0,o1],mat)
   mesh.surftri([a[k],b[k+1],a[k+1]],[o0,o1,o1],mat)

def edgekey(a,b):
 def q(p):return (round((p[0]+pi)%TAU-pi,5),round(p[1],5))
 return tuple(sorted((q(a),q(b))))
def build():
 r=random.Random(SEED+1); mesh=Mesh(); tiles=cells(); edges={}
 # backing core: tessellated in UV, recessed below the raised rock panels.
 # Eye recess is genuine; the backing shell lies behind its luminous floor.
 for i in range(64):
  for j in range(30):
   a=(-pi+TAU*i/64,2.5*j/30); b=(a[0]+TAU/64,a[1]);c=(b[0],a[1]+2.5/30);d=(a[0],c[1]);
   mesh.surftri([a,b,c],[-.075]*3,7);mesh.surftri([a,c,d],[-.075]*3,7)
 for y,sign in [(0,-1),(2.5,1)]:
  center=(0,y,profile(y)[2]);
  for i in range(64):
   a=(-pi+TAU*i/64,y);b=(-pi+TAU*(i+1)/64,y)
   mesh.tri(surface(a,-.008),surface(b,-.008),center,2,[uv(a),uv(b),(.5,y/2.5)],(0,sign,0))
 for seed,poly in tiles:
  # periodic copies of eye are unnecessary for cells near the back seam
  if seed[0]>.0-0.6 and seed[0]<1.5 and 1.0<seed[1]<2.2:
   # Avoid gratuitously splitting polygons that do not intersect the eye.
   inter=poly
   for a,b in zip(EYE,EYE[1:]+EYE[:1]):
    d=sub(b,a);n=(d[1],-d[0]);inter=clip(inter,n,dot(n,a))
    if not inter:break
   parts=subtract_eye(poly) if inter else [poly]
  else:parts=[poly]
  for p in parts:poly_panel(mesh,p,r)
  for a,b in zip(poly,poly[1:]+poly[:1]):
   if (a[1]<1e-6 and b[1]<1e-6) or (a[1]>2.49999 and b[1]>2.49999):continue
   edges.setdefault(edgekey(a,b),(a,b))
 # Gold mineral veins in selected shared seams. Trim any segment inside eye.
 for a,b in edges.values():
  mid=mix(a,b,.5);front=cos(mid[0]);chance=.83 if front>.12 else .50
  if r.random()>chance:continue
  if norm(sub(a,b))<.055:continue
  # clip segment into the outside of the convex eye polygon
  intervals=[(0.,1.)];lo=0.;hi=1.
  for e,f in zip(EYE,EYE[1:]+EYE[:1]):
   d=sub(f,e);n=(d[1],-d[0]);da=dot(n,a)-dot(n,e);db=dot(n,b)-dot(n,e)
   if abs(db-da)<1e-10:
    if da>0:lo=2;break
   else:
    t=-da/(db-da)
    if db>da:hi=min(hi,t)
    else:lo=max(lo,t)
  if lo<=hi and lo<1 and hi>0:intervals=[(0,max(0,lo)),(min(1,hi),1)]
  for t0,t1 in intervals:
   if (t1-t0)*norm(sub(b,a))<.045:continue
   aa,bb=mix(a,b,t0),mix(a,b,t1)
   ribbon(mesh,jagged_edge(aa,bb),r,r.uniform(.008,.018),.004)
 # eye cavity: recessed wall, amber bezel, glowing slit and hot internal core
 fill_poly(mesh,EYE,-.046,11)
 for a,b in zip(EYE,EYE[1:]+EYE[:1]):
  pp=subdiv_edge(a,b,.08)+[b]
  for p,q in zip(pp,pp[1:]):
   mesh.surftri([p,q,q],[-.046,-.046,.014],11)
   mesh.surftri([p,q,p],[-.046,.014,.014],11)
 fill_poly(mesh,SLIT,-.027,9);fill_poly(mesh,CORE,-.021,10)
 # A few engraved, geometric rune strokes cut across raised stone faces.
 # Conform to surface at upper panel level; intentionally asymmetrical.
 glyphs=[
  [(-.30,2.02),(-.37,2.15),(-.31,2.29),(-.19,2.34),(-.09,2.24),(-.14,2.11),(-.30,2.02)],
  [(-.31,2.29),(-.14,2.11)], [(-.37,2.15),(-.09,2.24)],
  [(1.20,1.02),(1.29,1.17),(1.39,1.05),(1.31,.91),(1.20,1.02)],
  [(1.29,1.17),(1.31,.91)], [(1.20,1.02),(1.39,1.05)],
  [(-.70,.91),(-.58,1.03),(-.48,.94),(-.58,.80),(-.70,.91)], [(-.58,.80),(-.58,1.03)],
 ]
 # Snap rune strokes to the actual outermost granite triangle in UV, so no floating decals.
 granite=[t for t in mesh.tris if t[0]<7];
 def snap(p):
  u,v=uv(p); best=None; maxrad=-1e9; radial=(sin(p[0]),0,cos(p[0]))
  for _,vs,ts in granite:
   ax,ay=ts[0];bx,by=ts[1];cx,cy=ts[2]; den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
   if abs(den)<1e-12:continue
   l=((by-cy)*(u-cx)+(cx-bx)*(v-cy))/den;m=((cy-ay)*(u-cx)+(ax-cx)*(v-cy))/den;n=1-l-m
   if min(l,m,n)<-1e-6:continue
   pos=add(add(mul(vs[0],l),mul(vs[1],m)),mul(vs[2],n));rad=dot(pos,radial)
   if rad>maxrad:best=pos;maxrad=rad
  return add(best,mul(radial,.0035)) if best else surface(p,-.005)
 for path in glyphs:
  pts=[p for a,b in zip(path,path[1:]) for p in subdiv_edge(a,b,.025)]+[path[-1]]
  rows=[]
  for i,p in enumerate(pts):
   d=unit(sub(pts[min(i+1,len(pts)-1)],pts[max(0,i-1)]));perp=(-d[1],d[0]);w=.0065
   rows.append([snap(add(p,mul(perp,-w))),snap(add(p,mul(perp,w)))])
  for a,b in zip(rows,rows[1:]):
   mesh.quad(a[0],b[0],b[1],a[1],8,face_out=(0,0,1) if path[0][0]<.5 else (1,0,0))
 return mesh

# Small seamless grayscale granite texture. It is deliberately a base-color map,
# not a lighting bake. Standard-library generator for repeatable Blender rebuilds.
def granite_png(path,size=512):
 r=random.Random(SEED+6)
 grids={n:[[r.random() for _ in range(n)] for _ in range(n)] for n in (8,32,96)}
 def sample(n,x,y):
  gx=x*n/size;gy=y*n/size;i=int(gx);j=int(gy);a=gx-i;b=gy-j;a=a*a*(3-2*a);b=b*b*(3-2*b);g=grids[n]
  return lerp(lerp(g[j%n][i%n],g[j%n][(i+1)%n],a),lerp(g[(j+1)%n][i%n],g[(j+1)%n][(i+1)%n],a),b)
 data=bytearray()
 for y in range(size):
  data.append(0)
  for x in range(size):
   g=.47+.23*sample(8,x,y)+.14*sample(32,x,y)+.13*sample(96,x,y)+r.uniform(-.095,.095)
   if r.random()<.022:g+=r.uniform(.09,.25)
   if r.random()<.017:g-=r.uniform(.1,.23)
   v=int(clamp(g,0,1)*255);data.extend((v,v,v))
 def chunk(t,d):return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
 with open(path,'wb') as f:f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(data,9))+chunk(b'IEND',b''))


def blender_main():
 import bpy
 from mathutils import Vector
 out=os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else bpy.path.abspath('//')
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
 scene=bpy.context.scene;scene.unit_settings.system='METRIC';scene.unit_settings.scale_length=1
 texture=os.path.join(out,'granite_basecolor.png')
 if not os.path.exists(texture):granite_png(texture)
 image=bpy.data.images.load(texture,check_existing=True);image.pack()
 mats=[]
 for i,(name,color,rough,metal,em,strength) in enumerate(MATERIALS):
  m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
  nodes=m.node_tree.nodes;links=m.node_tree.links;p=nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal;p.inputs['Emission Color'].default_value=(*em,1);p.inputs['Emission Strength'].default_value=strength
  if i<7:
   tex=nodes.new('ShaderNodeTexImage');tex.image=image;mixnode=nodes.new('ShaderNodeMixRGB');mixnode.blend_type='MULTIPLY';mixnode.inputs[0].default_value=1;mixnode.inputs[1].default_value=(*color,1);links.new(tex.outputs['Color'],mixnode.inputs[2]);links.new(mixnode.outputs[0],p.inputs['Base Color'])
  mats.append(m)
 model=build(); verts=[];faces=[];indices=[];uvs=[]
 for mat,vs,ts in model.tris:
  i=len(verts);verts.extend((x,-z,y) for x,y,z in vs);faces.append((i,i+1,i+2));indices.append(mat);uvs.extend(ts)
 mesh=bpy.data.meshes.new('Rune_Golem_Head_Mesh');mesh.from_pydata(verts,[],faces);mesh.update();layer=mesh.uv_layers.new(name='UVMap')
 for i,p in enumerate(mesh.polygons):
  p.material_index=indices[i];p.use_smooth=False
  for j,k in enumerate(p.loop_indices):layer.data[k].uv=(uvs[i*3+j][0]*4,uvs[i*3+j][1]*2)
 obj=bpy.data.objects.new('Rune_Golem_Head',mesh);bpy.context.collection.objects.link(obj)
 for m in mats:obj.data.materials.append(m)
 bpy.context.view_layer.objects.active=obj;obj.select_set(True)
 if '--export' in sys.argv:
  bpy.ops.export_scene.gltf(filepath=os.path.join(out,'blender_rebuilt.glb'),export_format='GLB',export_yup=True,use_selection=True)
  bpy.ops.wm.obj_export(filepath=os.path.join(out,'blender_rebuilt.obj'),export_selected_objects=True,forward_axis='Z',up_axis='Y',export_triangulated_mesh=True)
 print('Triangle count:',len(model.tris))
 return obj
if __name__=='__main__':blender_main()
