# -*- coding: utf-8 -*-
"""
toon_m_shrink_v0316.py — 中畫質動漫人物 <id>_toon_m.glb 的貼圖 2048² → 1024²（V0.3.16 資產修正，2026-12-16）
  原因：手機「中」記憶體比「高（KTX2）」還高（238 vs 201 MB），因為每個人物 _toon_m 一張 2048² WebP。
  做法：直接改 GLB：只換圖片的 bufferView（Lanczos 縮半、重新存 WebP），其他 bufferView 位元組原樣照抄（幾何、蒙皮權重、動畫不動）。
        不從人物管線重新匯出（會蓋掉 V0.3.16 蒙皮修正）。
  不做 KTX2：lod.js 只有 hk／uk 會走 KTX2 並在解碼器不能用時退回；_toon_m 沒有退路，電腦也不接 KTX2 → 用 WebP 最穩。
用法：python -X utf8 tools/toon_m_shrink_v0316.py [--check] 01-hero 03-fiancee ...
  --check：只比對「圖片以外的 bufferView」跟備份是否逐位元組相同
"""
import sys, os, json, struct, io, hashlib
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CH = os.path.join(ROOT, 'assets', 'models', 'chars')
BK = os.path.join(ROOT, 'docs', 'experiments', 'model_audit', 'backup', 'chars')
TARGET = 1024

def read(p):
    b = open(p, 'rb').read(); jl = struct.unpack('<I', b[12:16])[0]
    J = json.loads(b[20:20 + jl]); bo = 20 + jl; bl = struct.unpack('<I', b[bo:bo + 4])[0]
    return J, b[bo + 8:bo + 8 + bl]

def views(J, bin_):
    return [bin_[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']] for v in J['bufferViews']]

def write(p, J, vs):
    parts = bytearray(); 
    for v, d in zip(J['bufferViews'], vs):
        while len(parts) % 4: parts.append(0)
        v['byteOffset'] = len(parts); v['byteLength'] = len(d); parts += d
    while len(parts) % 4: parts.append(0)
    J['buffers'][0]['byteLength'] = len(parts)
    js = json.dumps(J, ensure_ascii=False, separators=(',', ':')).encode('utf8')
    js += b' ' * ((4 - len(js) % 4) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(parts)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(parts), 0x004E4942) + bytes(parts)
    open(p, 'wb').write(out)

def shrink(cid):
    src = os.path.join(BK, cid + '_toon_m.glb'); dst = os.path.join(CH, cid + '_toon_m.glb')
    J, bin_ = read(src); vs = views(J, bin_)
    for im in J['images']:
        i = im['bufferView']; img = Image.open(io.BytesIO(vs[i])); img.load()
        if max(img.size) <= TARGET: print(cid, '已經 ≤', TARGET); continue
        w, h = img.size; s = TARGET / max(w, h); small = img.resize((round(w * s), round(h * s)), Image.LANCZOS)
        if small.mode == 'RGBA' and small.getextrema()[3] == (255, 255): small = small.convert('RGB')   # 沒有透明就存 RGB
        bio = io.BytesIO(); small.save(bio, 'WEBP', quality=92, method=6); nb = bio.getvalue()
        print('%s 圖 %d：%dx%d %s %d B → %dx%d %s %d B' % (cid, i, w, h, img.mode, len(vs[i]), small.size[0], small.size[1], small.mode, len(nb)))
        vs[i] = nb
    write(dst, J, vs)
    print(cid, '檔案 %d → %d B' % (os.path.getsize(src), os.path.getsize(dst)))

def check(cid):
    Ja, ba = read(os.path.join(BK, cid + '_toon_m.glb')); Jb, bb = read(os.path.join(CH, cid + '_toon_m.glb'))
    va, vb = views(Ja, ba), views(Jb, bb); img = {im['bufferView'] for im in Ja['images']}
    diff = [i for i in range(len(va)) if i not in img and va[i] != vb[i]]
    strip = lambda J: {k: v for k, v in J.items() if k not in ('bufferViews', 'buffers')}
    same_json = strip(Ja) == strip(Jb)
    print(cid, '非圖片 bufferView 不同：%d／%d；JSON（不含 bufferViews/buffers）相同：%s' % (len(diff), len(va) - len(img), same_json))
    return not diff and same_json

if __name__ == '__main__':
    a = sys.argv[1:]; chk = '--check' in a; ids = [x for x in a if not x.startswith('--')] or ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']
    ok = all([check(c) for c in ids]) if chk else [shrink(c) for c in ids]
    if chk: print('全部一致' if ok else '有不一致！')
