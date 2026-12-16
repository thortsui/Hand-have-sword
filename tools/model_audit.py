# -*- coding: utf-8 -*-
"""
model_audit.py — 遊戲實際會載入的「所有模型 × 所有畫質」一次跑幾何稽核（V0.3.12 全部重跑檢查時建，2026-12-14）

【用途】
  使用者：「建模的部分全部重跑一次檢查 用新的工具 仔細檢查後直接修改」，又再強調：
  「兩個面只能互相插入或者相交 覆蓋 不能在同一個座標位置疊起來」→ 共面（R20）一律算錯、所有畫質都要 0。
  這支程式把 scene_realism.py 的規則（懸空 R01、收邊 R16、共面 R20…）套到：
    - 怪物 15 種 × （原檔、_l、_m、_u、_ac_l、_ac_m）
    - 商店街 street*.glb 各級
    - 人物（lods.json 裡遊戲會載的 低／中／高／極高；只跑 R20 共面＋重複面，人物懸空用 armor_fit／cloth_fit 量）
  每個檔一行摘要，全部寫進一個 JSON（給 docs/experiments/MODEL_AUDIT_V0312.md 的修前／修後表）。

【用法】（專案根目錄；純 numpy／scipy，不用 Blender）
  python -X utf8 tools/model_audit.py --out <結果.json> [--only 怪物 id,…] [--group mon,street,chars] [--rules R01,R16,R20]
  --rules 只跑哪幾條（預設 怪物／街道全部、人物只有 R20）。
  python -X utf8 tools/model_audit.py --mode mem --out <結果.json>   ← V0.3.16：lods.json 每個檔的完整性＋各畫質記憶體預算（只讀）
  python -X utf8 tools/model_audit.py --out x --fix-minmax chars/a.glb,b.glb   ← 只修 POSITION min/max（先備份）

【白名單】怪物「故意懸空」的零件（元素魔像環繞岩石、精靈光點…）寫在 assets/models/src_scene/scene_realism_rules.json 的
  R01.threshold.intended_floating：{ "<模型 id>": ["<節點名樣式>", …] }，比對 R01 報告的 leaves（網格節點名）。
  共面 R20 沒有白名單（使用者規定一律要修）。
"""
import os, sys, json, argparse, fnmatch, time, contextlib, io

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
import scene_realism as SR  # noqa: E402

MODELS = os.path.join(ROOT, 'assets', 'models')
MONSTERS = ['icehog', 'golem', 'bat', 'knight', 'crow', 'lizard', 'mole', 'mirror', 'mimic', 'fairy', 'slime', 'boss', 'eboss', 'skeleton', 'jiangshi']
MON_SUF = ['', '_l', '_m', '_u', '_ac_l', '_ac_m']


def files(groups, only):
    out = []
    if 'mon' in groups:
        for m in MONSTERS:
            if only and m not in only:
                continue
            for s in MON_SUF:
                p = os.path.join(MODELS, m + s + '.glb')
                if os.path.exists(p):
                    out.append(('mon', m, m + s, p))
    if 'street' in groups:
        for f in sorted(os.listdir(os.path.join(MODELS, 'street'))):
            if f.startswith('street') and f.endswith('.glb'):
                out.append(('street', 'street', f[:-4], os.path.join(MODELS, 'street', f)))
    if 'chars' in groups:
        man = json.load(open(os.path.join(MODELS, 'lods.json'), encoding='utf-8'))['models']
        for k, v in man.items():
            if not k.startswith('chars/'):
                continue
            cid = k.split('/')[1]
            if only and cid not in only:
                continue
            for lv in 'lmhu':
                if lv in v:
                    out.append(('chars', cid, os.path.basename(v[lv][0])[:-4], os.path.join(MODELS, v[lv][0])))
    return out


def audit(path, rules, want, model_id):
    meshes, j, binb = SR.glb_meshes(path, leaf=True)
    parts = SR.parts_from_meshes(meshes)
    images = SR.images_for(j, binb, path) if want is None else {}
    C = SR.Ctx(parts, rules, None, None, images)
    steps = [('R01', SR.r01_floating), ('R02', SR.r02_buried), ('R04', SR.r04_r05_uv), ('R06', SR.r06_to_r10_shape),
             ('R13', SR.r13_to_r15_material), ('R16', SR.r16_trim), ('R17', SR.r17_r19_r20)]
    for rid, fn in steps:
        if want and rid not in want and not (rid == 'R17' and 'R20' in want):
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            fn(C)
    # 白名單：故意懸空
    wl = rules['rules'][[r['id'] for r in rules['rules']].index('R01')]['threshold'].get('intended_floating', {}).get(model_id, [])
    fl = C.issues.get('R01', [])
    real, intended = [], []
    for x in fl:
        if x.get('kind') != '真懸空':
            continue
        lv = x.get('leaves') or []
        (intended if lv and all(any(fnmatch.fnmatchcase(l, p) for p in wl) for l in lv) else real).append(x)
    res = dict(file=os.path.relpath(path, ROOT).replace('\\', '/'), parts=len(parts), tris=int(len(C.allT)),
               R01_real=len(real), R01_intended=len(intended), R01_real_list=[dict(leaves=x.get('leaves'), gap=x.get('gap_m'), at=x.get('center')) for x in real][:40],
               R16=C.stats.get('R16', {}).get('untrimmed'), R20=C.stats.get('R20', {}).get('pairs'),
               R20_detail={k: C.stats.get('R20', {}).get(k) for k in ('tri_pairs', 'same_dir', 'opposite', 'same_part')},
               R20_list=[dict(leaves=x.get('leaves'), mats=x.get('mats'), same=x.get('tri_same_dir'), opp=x.get('tri_opposite'), at=x.get('at')) for x in C.issues.get('R20', [])][:40],
               other={rid: len(v) for rid, v in C.issues.items() if rid not in ('R01', 'R16', 'R20')})
    if model_id and group_of_file(path) == 'mon':
        # 套模型規則（白名單、地面、嵌入）的懸空群數：float_fix.py 的判斷（scene_realism R01 原始數字另外留在 R01_real）
        import float_fix as FF
        eps, wl, gy = FF.rules_for(model_id)
        g = FF.CF.G(path)
        _, _, _, parts_, seen_, groups_, intended_ = FF.analyse(g, eps, wl, gy)
        res['R01_rules'] = len(groups_)
        res['R01_rules_list'] = [sorted({parts_[i]['name'] for i in gg})[:4] for gg in groups_]
        res['R01_intended_parts'] = len(intended_)
    return res


def group_of_file(path):
    b = os.path.basename(path)
    return 'mon' if os.path.dirname(os.path.abspath(path)) == os.path.abspath(MODELS) else 'other'



# =====================================================================================================
# V0.3.16（2026-12-16）加：--mode mem ＝ 完整性＋記憶體稽核（使用者：「所有建模重新檢查，且避免閃退」）
#   1) 清單：照 fx3d/lod.js 的挑檔規則（ORDER／ORDER_K／texCap）列出遊戲每個畫質、手機／電腦實際載的檔
#   2) 每個檔：能不能解析、頂點／三角形、貼圖（PNG／JPG／KTX2 實際格式＋mip）、幾何（NaN、法線、退化三角形、包圍盒）、
#      accessor min/max、沒用到的圖／貼圖／材質、extensionsRequired 遊戲載不載得了、WebGL 限制（頂點屬性 ≤ 16、貼圖邊長 ≤ 4096）
#   3) 記憶體預算：各情境（手機／電腦 × 低中高極高；手機高／極高另算「KTX2 不能用 → 原檔＋縮圖」）同時存在的貼圖＋幾何
#   純 Python＋numpy，只讀檔（--fix-minmax 才會改 JSON 裡的 accessor min/max，先備份）
# =====================================================================================================
import struct, hashlib
import numpy as np

CT_DT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NCOMP = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT2': 4, 'MAT3': 9, 'MAT4': 16}
# fx3d/lod.js：ORDER／ORDER_K
ORDER = {'low': ['l', 'm', 'h'], 'mid': ['m', 'h'], 'high': ['h'], 'ultra': ['u', 'h']}
ORDER_K = {'high': ['hk', 'h'], 'ultra': ['uk', 'u', 'h']}
LV_NAME = {'low': '低', 'mid': '中', 'high': '高', 'ultra': '極高'}
# GLTFLoader（three r170）在這個專案能處理的擴充：沒有接 DRACOLoader／MeshoptDecoder；KTX2 只有 lod.js ktxReady 成功時才接
GLTF_OK_EXT = {'KHR_materials_unlit', 'KHR_materials_emissive_strength', 'KHR_materials_clearcoat', 'KHR_materials_ior', 'KHR_materials_specular',
               'KHR_materials_transmission', 'KHR_materials_volume', 'KHR_materials_sheen', 'KHR_materials_iridescence', 'KHR_materials_anisotropy',
               'KHR_materials_dispersion', 'KHR_texture_transform', 'KHR_mesh_quantization', 'KHR_lights_punctual', 'EXT_mesh_gpu_instancing',
               'KHR_animation_pointer', 'KHR_materials_variants', 'EXT_texture_webp', 'EXT_texture_avif'}


def read_glb(path):
    b = open(path, 'rb').read()
    if b[:4] != b'glTF':
        raise ValueError('不是 glb')
    ver, total = struct.unpack('<II', b[4:12])
    if total != len(b):
        raise ValueError('檔頭長度 %d ≠ 實際 %d' % (total, len(b)))
    jl, jt = struct.unpack('<II', b[12:20])
    if jt != 0x4E4F534A:
        raise ValueError('第一個 chunk 不是 JSON')
    j = json.loads(b[20:20 + jl].decode('utf-8'))
    o = 20 + jl; binb = b''
    if o + 8 <= len(b):
        bl, bt = struct.unpack('<II', b[o:o + 8])
        binb = b[o + 8:o + 8 + bl]
    return j, binb, b


def acc_raw(j, binb, ai):
    a = j['accessors'][ai]
    dt = np.dtype(CT_DT[a['componentType']]); n = NCOMP[a['type']]
    if 'bufferView' not in a or not a['count']:
        out = np.zeros((a['count'], n), dt)
    else:
        bv = j['bufferViews'][a['bufferView']]
        off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = bv.get('byteStride') or dt.itemsize * n
        need = off + stride * (a['count'] - 1) + dt.itemsize * n
        if need > len(binb) or need > bv.get('byteOffset', 0) + bv['byteLength']:
            raise ValueError('accessor %d 超出 bufferView／BIN 範圍' % ai)
        raw = np.frombuffer(binb, dtype=np.uint8, count=need - off, offset=off)
        out = np.ascontiguousarray(np.lib.stride_tricks.as_strided(raw, shape=(a['count'], dt.itemsize * n), strides=(stride, 1))).view(dt).reshape(a['count'], n)
    if 'sparse' in a:
        s = a['sparse']; out = out.copy()
        ib = j['bufferViews'][s['indices']['bufferView']]; vb = j['bufferViews'][s['values']['bufferView']]
        idt = np.dtype(CT_DT[s['indices']['componentType']])
        idx = np.frombuffer(binb, idt, s['count'], ib.get('byteOffset', 0) + s['indices'].get('byteOffset', 0))
        val = np.frombuffer(binb, dt, s['count'] * n, vb.get('byteOffset', 0) + s['values'].get('byteOffset', 0)).reshape(-1, n)
        out[idx] = val
    return out


def acc_float(j, binb, ai):
    a = j['accessors'][ai]; r = acc_raw(j, binb, ai).astype(np.float64)
    if a.get('normalized'):
        r /= {5122: 32767.0, 5120: 127.0, 5123: 65535.0, 5121: 255.0}[a['componentType']]
        if a['componentType'] in (5122, 5120):
            r = np.maximum(r, -1.0)
    return r


def img_info(d):
    """dict(kind, w, h, alpha, levels, codec…)；只讀檔頭，不解碼"""
    if d[:8] == b'\x89PNG\r\n\x1a\n':
        w, h = struct.unpack('>II', d[16:24]); ct = d[25]
        return dict(kind='png', w=w, h=h, alpha=ct in (4, 6) or b'tRNS' in d[:4096])
    if d[:2] == b'\xff\xd8':
        i = 2
        while i + 9 < len(d):
            if d[i] != 0xFF:
                i += 1; continue
            m = d[i + 1]; L = (d[i + 2] << 8) | d[i + 3]
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack('>HH', d[i + 5:i + 9]); return dict(kind='jpg', w=w, h=h, alpha=False)
            i += 2 + L
        return dict(kind='jpg?', w=0, h=0, alpha=False)
    if d[:12] == b'\xabKTX 20\xbb\r\n\x1a\n':
        vk, ts, w, h, dpt, layers, faces, levels, sc = struct.unpack('<9I', d[12:48])
        dfo, dfl = struct.unpack('<II', d[48:56])
        lv = [struct.unpack('<QQQ', d[80 + 24 * k:104 + 24 * k]) for k in range(max(1, levels))]
        model, alpha = None, False
        try:
            blk = d[dfo + 4:dfo + dfl]
            model = blk[8]; size = struct.unpack('<H', blk[6:8])[0]
            ns = (size - 24) // 16
            chans = [blk[24 + 16 * s + 3] & 0x0F for s in range(ns)]
            alpha = (model == 163 and 15 in chans) or (model == 166 and 3 in chans) or (model not in (163, 166) and 15 in chans)
        except Exception:
            pass
        codec = {163: 'ETC1S', 166: 'UASTC'}.get(model, 'vk%d' % vk)
        bad = [k for k, (o, L, U) in enumerate(lv) if o + L > len(d) or L == 0]
        return dict(kind='ktx2', w=w, h=h, alpha=bool(alpha), levels=max(1, levels), codec=codec, supercomp=sc, level_bad=bad)
    if d[:4] == b'RIFF' and d[8:12] == b'WEBP':
        c = d[12:16]
        if c == b'VP8X':
            return dict(kind='webp', w=1 + int.from_bytes(d[24:27], 'little'), h=1 + int.from_bytes(d[27:30], 'little'), alpha=bool(d[20] & 0x10))
        if c == b'VP8L':
            b0 = int.from_bytes(d[21:25], 'little')
            return dict(kind='webp', w=1 + (b0 & 0x3FFF), h=1 + ((b0 >> 14) & 0x3FFF), alpha=bool((b0 >> 28) & 1))
        if c == b'VP8 ':
            w, h = struct.unpack('<HH', d[26:30])
            return dict(kind='webp', w=w & 0x3FFF, h=h & 0x3FFF, alpha=False)
        return dict(kind='webp', w=0, h=0, alpha=True)
    return dict(kind='?', w=0, h=0, alpha=False)


def mip_chain(w, h, levels=None):
    out, k = [], 0
    while True:
        out.append((w, h)); k += 1
        if (levels and k >= levels) or (not levels and w == 1 and h == 1):
            break
        w, h = max(1, w // 2), max(1, h // 2)
    return out


def tex_bytes(info, cap=0, target='astc'):
    """(顯示卡位元組, 瀏覽器留著的解碼後副本位元組)
       一般圖（PNG／JPG）：RGBA8＋完整 mipmap（×4/3）；GLTFLoader 用 ImageBitmapLoader，ImageBitmap 留在 texture.image（three 不會自己放）＝ W×H×4
       KTX2：照檔內 mip 層數；手機（ASTC＋ETC2）：UASTC→ASTC 4x4（16 B／4×4 塊）；ETC1S→ETC1（8 B／塊，無透明）或 ETC2 RGBA（16 B／塊）
             電腦 ?ktx=1（BPTC）一律 BC7（16 B／塊）。上傳後 lod.js 把 JS 那份 mipmaps 放掉 → 副本 0"""
    w, h = info['w'], info['h']
    if info['kind'] == 'ktx2':
        bpb = 16 if (info['codec'] == 'UASTC' or info['alpha'] or target == 'bptc') else 8
        return sum(((a + 3) // 4) * ((b + 3) // 4) * bpb for a, b in mip_chain(w, h, info['levels'])), 0
    if cap and not info['alpha'] and max(w, h) > cap:   # lod.js texCap（手機高／極高 KTX2 不能用時）；有透明的 PNG 不縮
        s = cap / max(w, h); w, h = max(1, round(w * s)), max(1, round(h * s))
    return sum(a * b * 4 for a, b in mip_chain(w, h)), w * h * 4


def tex_refs(obj, out, key=''):
    if isinstance(obj, dict):
        if key.endswith('Texture') and 'index' in obj:
            out.append(obj['index'])
        for k, v in obj.items():
            tex_refs(v, out, k)
    elif isinstance(obj, list):
        for v in obj:
            tex_refs(v, out, key)


def world_mats(j, reach):
    nodes = j.get('nodes', []); parent = {}
    for i, n in enumerate(nodes):
        for c in n.get('children', []):
            parent[c] = i
    out = {}

    def local(n):
        if 'matrix' in n:
            return np.array(n['matrix'], float).reshape(4, 4).T
        t = n.get('translation', [0, 0, 0]); x, y, z, w = n.get('rotation', [0, 0, 0, 1]); s = n.get('scale', [1, 1, 1])
        R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        M = np.eye(4); M[:3, :3] = R * np.array(s); M[:3, 3] = t; return M

    def get(i):
        if i not in out:
            M = local(nodes[i]); out[i] = get(parent[i]) @ M if i in parent else M
        return out[i]
    for i in reach:
        get(i)
    return out


def inspect(path):
    """一個 glb 的完整性＋記憶體資料"""
    r = dict(file=os.path.relpath(path, MODELS).replace('\\', '/'), bytes=os.path.getsize(path), problems=[])
    P = r['problems']
    try:
        j, binb, whole = read_glb(path)
    except Exception as e:
        r['parse'] = 'FAIL: %r' % e; P.append(('嚴重', '無法解析：%r' % e)); return r
    r['parse'] = 'ok'
    r["sha10"] = hashlib.sha1(whole).hexdigest()[:10]   # 跟 make_lods.py stats 一樣用 sha1
    req = set(j.get('extensionsRequired', []))
    r['ext_required'] = sorted(req)
    for e in req:
        if e != 'KHR_texture_basisu' and e not in GLTF_OK_EXT:
            P.append(('嚴重', 'extensionsRequired 有 %s，遊戲的 GLTFLoader 沒接這個解碼器 → 載入失敗' % e))
    for k, bv in enumerate(j.get('bufferViews', [])):
        if bv.get('byteOffset', 0) + bv['byteLength'] > len(binb):
            P.append(('嚴重', 'bufferView %d 超出 BIN 範圍' % k))
    meshes = j.get('meshes', []); mats = j.get('materials', []); texs = j.get('textures', []); imgs = j.get('images', [])
    nodes = j.get('nodes', [])
    reach = set(); stack = []
    for s in j.get('scenes', []):
        stack += s.get('nodes', [])
    while stack:
        n = stack.pop()
        if n not in reach:
            reach.add(n); stack += nodes[n].get('children', [])
    used_mesh = set(nodes[n]['mesh'] for n in reach if 'mesh' in nodes[n])
    used_mat = set()
    for mi in used_mesh:
        for p in meshes[mi]['primitives']:
            if 'material' in p:
                used_mat.add(p['material'])
            for v in p.get('extensions', {}).get('KHR_materials_variants', {}).get('mappings', []):
                used_mat.add(v['material'])
    ut = []
    for mi in used_mat:
        tex_refs(mats[mi], ut)
    used_tex = set(ut)
    src_of = {}
    for ti, t in enumerate(texs):
        s = t.get('source')
        for e in t.get('extensions', {}).values():
            if isinstance(e, dict) and 'source' in e:
                s = e['source']   # KTX2（KHR_texture_basisu）優先
        src_of[ti] = s
    used_img = set(src_of[t] for t in used_tex if src_of.get(t) is not None)
    r['unused'] = dict(meshes=sorted(set(range(len(meshes))) - used_mesh), materials=sorted(set(range(len(mats))) - used_mat),
                       textures=sorted(set(range(len(texs))) - used_tex), images=sorted(set(range(len(imgs))) - used_img))
    # 同一張圖被幾個 texture 物件用：three 每個 Texture 各上傳一次（GLTFLoader 依 source＋sampler 快取，同 sampler 會共用）
    up = {}
    for ti in used_tex:
        key = (src_of[ti], json.dumps(j['samplers'][texs[ti]['sampler']], sort_keys=True) if 'sampler' in texs[ti] else '')
        up[key] = 1
    uploads = {}
    for (s, _), _1 in up.items():
        uploads[s] = uploads.get(s, 0) + 1
    tl = []
    for ii, im in enumerate(imgs):
        d = b''
        if 'bufferView' in im:
            bv = j['bufferViews'][im['bufferView']]
            d = binb[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
        else:
            P.append(('中', '圖 %d 是外部檔／data URI，未計入' % ii))
        info = img_info(d); info.update(i=ii, name=im.get('name', ''), mime=im.get('mimeType', ''), nbytes=len(d), used=ii in used_img, uploads=uploads.get(ii, 0))
        if info['kind'] in ('?', 'jpg?'):
            P.append(('嚴重', '圖 %d（%s）格式認不得' % (ii, info['name'])))
        if max(info['w'], info['h']) > 4096:
            P.append(('高', '圖 %d %dx%d 超過手機常見上限 4096' % (ii, info['w'], info['h'])))
        if info['kind'] == 'ktx2':
            if info.get('level_bad'):
                P.append(('嚴重', 'KTX2 圖 %d mip 層 %s 超出範圍／空的' % (ii, info['level_bad'])))
            if info['w'] % 4 or info['h'] % 4:
                P.append(('中', 'KTX2 圖 %d %dx%d 不是 4 的倍數' % (ii, info['w'], info['h'])))
            if info['levels'] == 1 and max(info['w'], info['h']) > 256:
                P.append(('低', 'KTX2 圖 %d（%s %dx%d）只有 1 層 mip（遠處會閃爍；顯示卡記憶體比有 mip 少 25%%）' % (ii, info['codec'], info['w'], info['h'])))
        if info['mime'] and info['kind'] in ('png', 'jpg', 'ktx2') and {'png': 'image/png', 'jpg': 'image/jpeg', 'ktx2': 'image/ktx2'}[info['kind']] != info['mime']:
            P.append(('中', '圖 %d mimeType %s 跟實際 %s 不符' % (ii, info['mime'], info['kind'])))
        tl.append(info)
    r['images'] = tl
    u_tl = [t for t in tl if t['used']]
    r['tex_n'] = len(u_tl)
    r['tex_kinds'] = sorted(set(t['kind'] + ('/' + t['codec'] if t['kind'] == 'ktx2' else '') for t in u_tl))
    r['tex_max'] = max([max(t['w'], t['h']) for t in u_tl] or [0])
    r['tex_mpix'] = round(sum(t['w'] * t['h'] for t in u_tl) / 1e6, 2)
    r['tex_alpha_n'] = sum(1 for t in u_tl if t['alpha'])
    # ---------- 幾何 ----------
    seen = set(); geo = 0; morph = 0; vtx = tris = deg = nan = no_n = bad_n = maxattr = 0; mm_bad = []
    lo = np.full(3, np.inf); hi = np.full(3, -np.inf); ph = hashlib.sha256()
    skinned = any('skin' in nodes[n] for n in reach)
    W = world_mats(j, reach)
    prim_seen = set()
    for ni in sorted(reach):
        n = nodes[ni]
        if 'mesh' not in n:
            continue
        M = W[ni]
        for pi, p in enumerate(meshes[n['mesh']]['primitives']):
            at = p['attributes']; maxattr = max(maxattr, len(at)); mode = p.get('mode', 4)
            for ai in list(at.values()) + ([p['indices']] if 'indices' in p else []):
                if ai not in seen:
                    seen.add(ai); a = j['accessors'][ai]
                    geo += a['count'] * NCOMP[a['type']] * np.dtype(CT_DT[a['componentType']]).itemsize
            for t in p.get('targets', []):
                for ai in t.values():
                    if ai not in seen:
                        seen.add(ai); a = j['accessors'][ai]; morph += a['count'] * NCOMP[a['type']] * 4
            if 'POSITION' not in at:
                P.append(('嚴重', 'mesh %d prim %d 沒有 POSITION' % (n['mesh'], pi))); continue
            key = (n['mesh'], pi)
            pa = j['accessors'][at['POSITION']]
            raw = acc_raw(j, binb, at['POSITION']); pos = acc_float(j, binb, at['POSITION'])
            if key not in prim_seen:   # 同一個 mesh 被好幾個節點用：幾何只算一次
                prim_seen.add(key)
                ph.update(raw.tobytes()); vtx += len(pos)
                fin_mask = np.isfinite(pos).all(1)
                nan += int((~fin_mask).sum())
                if 'min' not in pa or 'max' not in pa:
                    mm_bad.append((at['POSITION'], '缺 min/max'))
                elif len(raw):
                    amin = raw.min(0).astype(np.float64); amax = raw.max(0).astype(np.float64)
                    tol = 1e-4 * max(1.0, float(np.abs(amax).max()), float(np.abs(amin).max()))
                    dmin = np.array(pa['min'], float) - amin; dmax = np.array(pa['max'], float) - amax
                    if np.abs(dmin).max() > tol or np.abs(dmax).max() > tol:
                        small = (dmin > tol).any() or (dmax < -tol).any()
                        mm_bad.append((at['POSITION'], '比實際範圍小（three 算的包圍盒太小 → 視錐剔除會讓東西提早消失）' if small else '比實際範圍大（包圍盒偏大，只影響剔除效率）'))
                if 'NORMAL' not in at:
                    no_n += 1
                else:
                    L = np.linalg.norm(acc_float(j, binb, at['NORMAL']), axis=1)
                    bad_n += int(((L < 0.5) | (L > 1.5) | ~np.isfinite(L)).sum())
                if mode == 4:
                    idx = acc_raw(j, binb, p['indices']).reshape(-1).astype(np.int64) if 'indices' in p else np.arange(len(pos))
                    if len(idx) % 3:
                        P.append(('高', 'mesh %d prim %d 索引數 %d 不是 3 的倍數' % (n['mesh'], pi, len(idx))))
                    idx = idx[:len(idx) // 3 * 3].reshape(-1, 3)
                    if len(idx) and idx.max() >= len(pos):
                        P.append(('嚴重', 'mesh %d prim %d 索引超出頂點數' % (n['mesh'], pi))); continue
                    tris += len(idx)
                    T = pos[idx]
                    same = (idx[:, 0] == idx[:, 1]) | (idx[:, 1] == idx[:, 2]) | (idx[:, 0] == idx[:, 2])
                    ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) * 0.5
                    deg += int((same | ~(ar >= 1e-12)).sum())
                elif mode in (5, 6):
                    tris += max(0, len(pos) - 2)
            wp = pos if skinned else (np.c_[pos, np.ones(len(pos))] @ M.T)[:, :3]
            fm = np.isfinite(wp).all(1)
            if fm.any():
                lo = np.minimum(lo, wp[fm].min(0)); hi = np.maximum(hi, wp[fm].max(0))
    anim = sum(j['accessors'][ai]['count'] * NCOMP[j['accessors'][ai]['type']] * 4 for an in j.get('animations', []) for s in an['samplers'] for ai in (s['input'], s['output']))
    r.update(vtx=vtx, tris=tris, degenerate=deg, nan_vtx=nan, prim_no_normal=no_n, bad_normals=bad_n, minmax_bad=mm_bad,
             geo_mb=round(geo / 2**20, 3), morph_mb=round(morph / 2**20, 3), max_attrs=maxattr, skinned=skinned,
             anim_mb=round(anim / 2**20, 3), anim_n=len(j.get('animations', [])), joints=max([len(s['joints']) for s in j.get('skins', [])] or [0]),
             bbox=[round(float(x), 3) for x in np.r_[lo, hi]] if np.isfinite(lo).all() else None, pos_hash=ph.hexdigest()[:10],
             n_mesh=len(used_mesh), n_mat=len(used_mat))
    if nan:
        P.append(('嚴重', '%d 個頂點座標是 NaN／無限大' % nan))
    if bad_n:
        P.append(('中', '%d 個法線長度不是 1（0 或壞掉）' % bad_n))
    if no_n:
        P.append(('低', '%d 個 primitive 沒有法線（three 用平面著色，不會壞）' % no_n))
    if deg:
        P.append(('低' if deg < 0.01 * max(tris, 1) else '中', '退化三角形 %d／%d（%.2f%%；面積 < 1e-12 m² 或索引重複，看不見、只浪費頂點）' % (deg, tris, 100.0 * deg / max(tris, 1))))
    for ai, why in mm_bad:
        P.append(('高' if '小' in why else '低', 'POSITION accessor %d 的 min/max %s' % (ai, why)))
    if r['bbox']:
        ext = np.array(r['bbox'][3:]) - np.array(r['bbox'][:3]); r['bbox_size'] = [round(float(x), 2) for x in ext]
        if ext.max() > 500:
            P.append(('高', '包圍盒 %.0f m 太大（單位錯？）' % ext.max()))
    if maxattr > 16:
        P.append(('嚴重', '一個 primitive 有 %d 個頂點屬性，超過 WebGL 上限 16' % maxattr))
    un = r['unused']
    if un['images'] or un['textures'] or un['materials']:
        wasted = sum(t['nbytes'] for t in tl if not t['used'])
        P.append(('中' if wasted > 1e5 else '低', '沒用到：圖 %s、貼圖 %s、材質 %s（檔案多 %.0f KB；GLTFLoader 不載沒被引用的圖，不吃顯示卡）' % (un['images'], un['textures'], un['materials'], wasted / 1024)))
    if un['meshes']:
        P.append(('低', '場景沒掛的 mesh %s（GLTFLoader 不建，只多下載）' % un['meshes']))
    dup = {s: c for s, c in uploads.items() if c > 1}
    if dup:
        P.append(('低', '同一張圖因 sampler 不同被上傳多次：%s' % dup))
    return r


# ---------- 清單：每個情境載哪些檔 ----------
def manifest():
    return json.load(open(os.path.join(MODELS, 'lods.json'), encoding='utf-8'))['models']


def pick_file(ent, lv, ktx):
    for k in ((ORDER_K.get(lv) if ktx else None) or ORDER[lv]):
        if k in ent:
            return k, ent[k][0]
    return None, None


def scenarios(man):
    """[(情境名, 平台, 畫質, [(key, 檔, texcap)…])]
       遊戲流程（index.html／glbmon.js／town.js／title.js／chars.js）：開頁就 preload 15 種怪物；開場 buildTown 載商店街＋主角（title.js）；
       城鎮 NPC（03～06）由 charSwapper 依距離一個一個載、城門守衛（13）到城門才載；chars.js 快取不釋放、glbmon 快取不釋放
       → 劇情走到城門以後，15 種怪物＋商店街＋6 個人物全部同時在記憶體（最壞情況＝全部加總）"""
    out = []
    for plat in ('phone', 'pc'):
        for lv in ('low', 'mid', 'high', 'ultra'):
            vs = [('', True), ('（KTX2 不能用→原檔＋縮圖）', False)] if plat == 'phone' and lv in ('high', 'ultra') else [('', False)]
            for tag, ktx in vs:
                items = []
                for k in man:
                    _, f = pick_file(man[k], lv, ktx)
                    cap = (1024 if k == 'chars/01-hero' else 512) if (plat == 'phone' and lv in ('high', 'ultra') and not ktx) else 0
                    items.append((k, f, cap))
                out.append(('%s %s%s' % ('手機' if plat == 'phone' else '電腦', LV_NAME[lv], tag), plat, lv, items))
    return out


def model_mem(r, cap=0):
    g = c = 0
    for t in r['images']:
        if t['used']:
            gg, cc = tex_bytes(t, cap)
            g += gg * max(1, t['uploads']); c += cc
    geo = (r['geo_mb'] + r['morph_mb']) * 2**20
    return g, c, geo, r['anim_mb'] * 2**20


def budget(byf, man):
    rows = []
    for name, plat, lv, items in scenarios(man):
        tot = dict(gpu_tex=0, cpu_img=0, geo=0, anim=0); per = []; fb = 0
        for k, f, cap in items:
            r = byf.get(f)
            if not r or r.get('parse') != 'ok':
                continue
            g, c, geo, an = model_mem(r, cap)
            tot['gpu_tex'] += g; tot['cpu_img'] += c; tot['geo'] += geo; tot['anim'] += an
            fb = max(fb, r['bytes']); per.append((k, f, g, c, geo))
        # 載入尖峰：最大的 glb 同時有 ① fetch 的 ArrayBuffer ② lod.js 存快取的 slice 副本 ③ GLTFLoader 每張圖的 Blob（≈檔案大小）
        tot['peak_extra'] = fb * 3
        # 幾何：顯示卡一份＋JS BufferAttribute 一份（three 不丟）
        tot['model_total'] = tot['gpu_tex'] + tot['cpu_img'] + 2 * tot['geo'] + tot['anim']
        rows.append(dict(name=name, plat=plat, lv=lv, **tot, files=[f for _, f, _ in items],
                         top=[(f, round((g + c) / 2**20, 1)) for _, f, g, c, _ in sorted(per, key=lambda x: -(x[2] + x[3]))[:4]]))
    return rows


def mode_mem(a):
    man = manifest()
    files = {}
    for k, ent in man.items():
        for lvk, e in ent.items():
            files.setdefault(e[0], []).append((k, lvk, e[1], e[2]))
    res = []
    for f in sorted(files):
        p = os.path.join(MODELS, f); t0 = time.time()
        if not os.path.exists(p):
            r = dict(file=f, parse='FAIL: 檔案不存在', problems=[('嚴重', 'lods.json 列了但檔案不存在')])
        else:
            try:
                r = inspect(p)
            except Exception as e:
                r = dict(file=f, parse='FAIL: %r' % e, problems=[('嚴重', '檢查時出錯 %r' % e)])
        r['used_as'] = files[f]
        for k, lvk, sz, h in files[f][:1]:
            if r.get('bytes') is not None and r['bytes'] != sz:
                r['problems'].append(('中', 'lods.json 記的大小 %d ≠ 實際 %d' % (sz, r['bytes'])))
            if r.get('sha10') and r['sha10'] != h:
                r['problems'].append(('中', 'lods.json 雜湊 %s ≠ 實際 %s（玩家的快取不會換新檔）' % (h, r['sha10'])))
        r['sec'] = round(time.time() - t0, 2); res.append(r)
        print('%-34s %-4s v%7s t%7s tex%3s %-22s max%5s geo%6.2fMB 問題%2d' % (f, r.get('parse', '')[:4], r.get('vtx'), r.get('tris'), r.get('tex_n'),
              ','.join(r.get('tex_kinds', [])), r.get('tex_max'), r.get('geo_mb', 0), len(r['problems'])), flush=True)
    byf = {r['file']: r for r in res}
    rows = budget(byf, man)
    same = []
    for k, ent in man.items():
        for x, y in (('h', 'hk'), ('u', 'uk')):
            if x in ent and y in ent:
                rx, ry = byf.get(ent[x][0], {}), byf.get(ent[y][0], {})
                same.append((k, x, y, rx.get('pos_hash') == ry.get('pos_hash'), rx.get('tris'), ry.get('tris')))
    json.dump(dict(files=res, budget=rows, same_geo=same), open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1,
              default=lambda o: o.tolist() if hasattr(o, 'tolist') else (int(o) if isinstance(o, np.integer) else str(o)))
    MB = 2**20
    print('\n%-32s %8s %8s %7s %6s %8s %8s' % ('情境', '貼圖GPU', '解碼副本', '幾何×2', '動畫', '模型合計', '載入尖峰'))
    for r in rows:
        print('%-30s %8.0f %8.0f %7.0f %6.0f %8.0f %8.0f' % (r['name'], r['gpu_tex'] / MB, r['cpu_img'] / MB, 2 * r['geo'] / MB, r['anim'] / MB, r['model_total'] / MB, r['peak_extra'] / MB))
    for s in same:
        if not s[3]:
            print('高↔KTX2 版幾何不同：', s)


def fix_minmax(path, backup_dir):
    """只把 JSON 裡 POSITION accessor 的 min/max 改成實際值（不動 BIN、不動外觀）；先備份"""
    j, binb, whole = read_glb(path)
    n = 0
    for m in j.get('meshes', []):
        for p in m['primitives']:
            ai = p['attributes'].get('POSITION')
            if ai is None:
                continue
            raw = acc_raw(j, binb, ai); a = j['accessors'][ai]
            mn = [float(x) if a['componentType'] == 5126 else int(x) for x in raw.min(0)]
            mx = [float(x) if a['componentType'] == 5126 else int(x) for x in raw.max(0)]
            if a.get('min') != mn or a.get('max') != mx:
                a['min'], a['max'] = mn, mx; n += 1
    if n:
        bp = os.path.join(backup_dir, os.path.relpath(path, ROOT))
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        if not os.path.exists(bp):
            open(bp, 'wb').write(whole)
        js = json.dumps(j, separators=(',', ':'), ensure_ascii=False).encode('utf-8'); js += b' ' * ((4 - len(js) % 4) % 4)
        bb = binb + b'\x00' * ((4 - len(binb) % 4) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sII', b'glTF', 2, 12 + 8 + len(js) + 8 + len(bb)))
            f.write(struct.pack('<I4s', len(js), b'JSON')); f.write(js)
            f.write(struct.pack('<I4s', len(bb), b'BIN\x00')); f.write(bb)
    return n



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--only')
    ap.add_argument('--group', default='mon,street,chars')
    ap.add_argument('--rules')
    ap.add_argument('--skip-file', default='', help='逗號分隔，檔名（不含 .glb）含這些字的跳過')
    ap.add_argument('--names', default='', help='逗號分隔，只跑這些檔名（不含 .glb，完全相同）')
    ap.add_argument('--mode', default='geo', choices=['geo', 'mem'], help='geo＝scene_realism 共面／懸空（V0.3.12）；mem＝完整性＋記憶體預算（V0.3.16）')
    ap.add_argument('--fix-minmax', default='', help='逗號分隔的 glb（相對 assets/models）：只改 POSITION accessor min/max，先備份到 docs/experiments/model_audit/backup/')
    a = ap.parse_args()
    if a.fix_minmax:
        for f in a.fix_minmax.split(','):
            print(f, '改了', fix_minmax(os.path.join(MODELS, f), os.path.join(ROOT, 'docs', 'experiments', 'model_audit', 'backup')), '個 accessor')
        return
    if a.mode == 'mem':
        return mode_mem(a)
    rules = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    only = set(a.only.split(',')) if a.only else None
    skipf = [x for x in a.skip_file.split(',') if x]
    names = set(a.names.split(',')) if a.names else None
    res = []
    for grp, mid, name, p in files(a.group.split(','), only):
        if any(x in name for x in skipf) or (names and name not in names):
            continue
        want = set(a.rules.split(',')) if a.rules else ({'R20'} if grp == 'chars' else None)
        t0 = time.time()
        try:
            r = audit(p, rules, want, mid)
        except Exception as e:  # 一個檔壞掉不要整批停
            r = dict(file=p, error=repr(e))
        r.update(group=grp, model=mid, name=name, sec=round(time.time() - t0, 1))
        res.append(r)
        print('%-8s %-26s 真懸空 %s（套規則 %s） 收邊 %s 共面 %s %s  %.1fs' % (grp, name, r.get('R01_real'), r.get('R01_rules', '-'), r.get('R16'), r.get('R20'),
                                                                     r.get('R20_detail', r.get('error', '')), r['sec']), flush=True)
        json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)   # 每個檔寫一次（中途被 local_run 砍掉也留得住）
    json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)


if __name__ == '__main__':
    main()
