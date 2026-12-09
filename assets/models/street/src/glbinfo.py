# GLB 內容統計：python glbinfo.py <檔.glb>
import json, struct, sys
p = sys.argv[1]
b = open(p, 'rb').read()
n = struct.unpack('<I', b[12:16])[0]
js = json.loads(b[20:20 + n])
bv = js['bufferViews']
img = sum(bv[i['bufferView']]['byteLength'] for i in js.get('images', []))
mimes = {}
for i in js.get('images', []):
    mimes[i.get('mimeType')] = mimes.get(i.get('mimeType'), 0) + bv[i['bufferView']]['byteLength']
tot = len(b)
tris = 0
for m in js['meshes']:
    for pr in m['primitives']:
        tris += js['accessors'][pr['indices']]['count'] // 3
inst = {}
for nd in js['nodes']:
    if 'mesh' in nd:
        inst[nd['mesh']] = inst.get(nd['mesh'], 0) + 1
rt = sum(sum(js['accessors'][pr['indices']]['count'] // 3 for pr in js['meshes'][mi]['primitives']) * c for mi, c in inst.items())
verts = sum(js['accessors'][pr['attributes']['POSITION']]['count'] for m in js['meshes'] for pr in m['primitives'])
print(f'{p}: {tot/1048576:.2f} MB  images {img/1048576:.2f} MB {dict((k, round(v/1048576,2)) for k,v in mimes.items())}  '
      f'images#{len(js.get("images", []))} mats#{len(js["materials"])} meshes#{len(js["meshes"])} nodes#{len(js["nodes"])}  '
      f'tris(unique) {tris}  tris(rendered) {rt}  verts {verts}')
