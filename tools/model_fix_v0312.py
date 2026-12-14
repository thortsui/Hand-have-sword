# -*- coding: utf-8 -*-
"""
model_fix_v0312.py — V0.3.12「建模全部重跑檢查」的批次修正（2026-12-14）

【做什麼】對遊戲會載入的模型逐檔：
  1. 備份原檔到 old/V0.3.11/<同路徑>（已經有備份就不再蓋）
  2. coplanar_fix：重複 primitive 去重＋共面修正（使用者規則：兩個面不能在同一個座標疊起來，只能插入、相交或有明確偏移）
  3. float_fix（只有怪物）：懸空零件貼回（白名單：元素魔像環繞水晶／符文環、史萊姆體內碎塊）
  2、3 交替最多 3 次，直到共面 0、懸空 0。

【用法】
  一般 Python（開發、驗證；輸出到別的資料夾，不動正式檔）：
    python -X utf8 tools/model_fix_v0312.py --group mon --out-root <資料夾> [--only bat,golem] [--json 結果.json]
  正式產出（使用者規定建模一律用本機 Blender MCP）：在 MCP 的 execute_blender_code 裡執行
    import sys; sys.path.insert(0, r'C:/Users/ethan/Tools/blender_py311_site')   # Blender 內建 Python 沒有 scipy → 用另外解壓的 scipy 1.11.4（cp311，配 Blender 的 numpy 1.24）
    sys.argv = ['model_fix_v0312.py', '--group', 'mon', '--only', 'bat', '--json', r'<結果.json>']
    exec(open(r'<專案>/tools/model_fix_v0312.py', encoding='utf-8').read(), {'__name__': '__main__', '__file__': r'<專案>/tools/model_fix_v0312.py'})
  --out-root 沒給＝就地覆蓋正式檔（先備份）。--compare <資料夾>：寫完跟那個資料夾的同名檔逐頂點比對（最大差，公尺）。

【群組】mon＝15 種怪物 × （原檔、_l、_m、_u、_ac_l、_ac_m）；chars＝lods.json 裡遊戲會載的人物每一級＋16、20（已提交、遊戲不載）；
  street＝商店街各級（等寫實商店街 agent 做完才跑）。
"""
import os, sys, json, shutil, argparse, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
os.chdir(ROOT)
import coplanar_fix as CF  # noqa: E402
import float_fix as FF  # noqa: E402

MON = ['icehog', 'golem', 'bat', 'knight', 'crow', 'lizard', 'mole', 'mirror', 'mimic', 'fairy', 'slime', 'boss', 'eboss', 'skeleton', 'jiangshi']


def targets(group, only):
    out = []
    if group == 'mon':
        for m in MON:
            if only and m not in only:
                continue
            for s in ['', '_l', '_m', '_u', '_ac_l', '_ac_m']:
                f = 'assets/models/%s%s.glb' % (m, s)
                if os.path.exists(f):
                    out.append((f, m, True))
    elif group == 'chars':
        man = json.load(open('assets/models/lods.json', encoding='utf-8'))['models']
        ids = [k.split('/')[1] for k in man if k.startswith('chars/')] + ['16-couple-man', '20-coop-warrior']
        for cid in ids:
            if only and cid not in only:
                continue
            for s in ['_toon_l', '_toon_m', '', '_m', '_u']:
                f = 'assets/models/chars/%s%s.glb' % (cid, s)
                if os.path.exists(f) and (s != '_m' or cid in ('16-couple-man', '20-coop-warrior', '13-guard')):
                    out.append((f, cid, False))
    elif group == 'street':
        for f in sorted(os.listdir('assets/models/street')):
            if f.endswith('.glb') and (not only or f[:-4] in only):
                out.append(('assets/models/street/' + f, 'street', False))
    return out


def color8(path):
    """怪物原檔的 COLOR_0 是 float32 VEC3（每頂點 12 bytes）→ uint8 normalized VEC4（4 bytes，alpha 255；glTF 規定頂點屬性每個元素要 4 bytes 對齊，
    所以不用 VEC3 uint8）。顏色誤差 ≤ 1/510（看不出來），15 隻怪物原檔合計約省 0.5 MB。three.js：4 個分量時 vColor.a＝1，畫面不變。
    回傳 (換了幾個 accessor, 省下 bytes)"""
    import numpy as np
    sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_lod'))
    import make_lods as ML
    j, b = ML.glb_read(path)
    bvdata = [bytes(b[bv.get('byteOffset', 0): bv.get('byteOffset', 0) + bv['byteLength']]) for bv in j['bufferViews']]
    n = saved = 0; done = {}
    for m in j['meshes']:
        for p in m['primitives']:
            ai = p['attributes'].get('COLOR_0')
            if ai is None:
                continue
            if ai in done:
                p['attributes']['COLOR_0'] = done[ai]; continue
            a = j['accessors'][ai]
            if a['componentType'] != 5126:
                continue
            raw = np.frombuffer(ML.acc_bytes(j, b, ai), dtype=np.float32).reshape(a['count'], -1)
            if raw.shape[1] == 3:
                raw = np.concatenate([raw, np.ones((len(raw), 1), np.float32)], 1)
            q = np.clip(np.round(raw * 255), 0, 255).astype(np.uint8)
            bvdata.append(q.tobytes()); j['bufferViews'].append({'buffer': 0, 'byteLength': len(q.tobytes()), 'target': 34962})
            j['accessors'].append({'bufferView': len(j['bufferViews']) - 1, 'componentType': 5121, 'normalized': True, 'count': a['count'], 'type': 'VEC4'})
            done[ai] = len(j['accessors']) - 1; p['attributes']['COLOR_0'] = done[ai]
            n += 1; saved += a['count'] * (12 if a['type'] == 'VEC3' else 16) - a['count'] * 4
    if n:
        j, data = ML.compact(j, bvdata)
        ML.glb_write(path, j, data)
    return n, saved


def max_vdiff(a, b):
    import numpy as np
    ga, gb = CF.G(a), CF.G(b)
    d = 0.0
    for k in ga.pos:
        if k in gb.pos and ga.pos[k].shape == gb.pos[k].shape:
            d = max(d, float(np.abs(ga.pos[k] - gb.pos[k]).max()))
        else:
            return float('inf')
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--group', required=True, choices=['mon', 'chars', 'street'])
    ap.add_argument('--only'); ap.add_argument('--out-root'); ap.add_argument('--json'); ap.add_argument('--compare')
    ap.add_argument('--suf', help='只做這些檔名結尾（逗號分隔，原檔寫 h；例 h,_l,_ac_l）：Blender MCP 單次呼叫要控制在 60 秒內')
    ap.add_argument('--off', type=float, default=None, help='共面推開距離（預設 人物／怪物 2 mm、街道 3 mm）')
    a = ap.parse_args()
    only = set(a.only.split(',')) if a.only else None
    off = a.off or (0.003 if a.group == 'street' else 0.002)
    th = CF.rule_th(); res = {}
    sufs = set(a.suf.split(',')) if a.suf else None
    for f, mid, is_mon in targets(a.group, only):
        if sufs is not None:
            sf = os.path.basename(f)[:-4][len(mid):] or 'h'
            if sf not in sufs:
                continue
        t0 = time.time()
        dst = os.path.join(a.out_root, f) if a.out_root else f
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not a.out_root:
            bk = os.path.join('old', 'V0.3.11', f)
            if not os.path.exists(bk):
                os.makedirs(os.path.dirname(bk), exist_ok=True); shutil.copyfile(f, bk)
        src = os.path.join('old', 'V0.3.11', f) if os.path.exists(os.path.join('old', 'V0.3.11', f)) else f   # 一律從修前備份重做（可重跑、結果一致）
        c0 = CF.check(src, th)
        f0 = FF.run(src, None, mid, dry=True)[0] if is_mon else None
        shutil.copyfile(src, dst)
        log = []
        for it in range(3):
            lg, c1 = CF.fix(dst, dst, off, 4, th); log += lg
            n1 = 0
            if is_mon:
                _, n1, lg2 = FF.run(dst, dst, mid); log += lg2
            c2 = CF.check(dst, th)
            if c2['tri_pairs'] == 0 and n1 == 0:
                break
        armor = None
        if is_mon and mid == 'knight':
            # 暗影騎士：盔甲配件穿進身體（armor_fit audit 靜止穿透 34%、動畫平均 28%）→ armor_fit.fix（甲片往外推、被蓋住的身體往內收），
            #   再補一次共面／懸空（推出去的甲片可能又貼到別的面）
            sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_char'))
            import armor_fit as AF
            RA = AF.load_rules()
            b = AF.summarize(AF.audit(AF.Ctx('knight', RA, os.path.abspath(dst)), n_anim=4))
            AF.fix(AF.Ctx('knight', RA, os.path.abspath(dst)), os.path.abspath(dst), 4, [])
            aft = AF.summarize(AF.audit(AF.Ctx('knight', RA, os.path.abspath(dst)), n_anim=4))
            armor = dict(before=b, after=aft)
            for it in range(3):
                lg, _ = CF.fix(dst, dst, off, 4, th); log += lg
                _, n1, lg2 = FF.run(dst, dst, mid); log += lg2
                c2 = CF.check(dst, th)
                if c2['tri_pairs'] == 0 and n1 == 0:
                    break
        f1 = FF.run(dst, None, mid, dry=True)[0] if is_mon else None
        if is_mon and os.path.basename(f) == mid + '.glb':
            nc, sv = color8(dst); log.append('  COLOR_0 → uint8：%d 個 accessor、省 %d bytes' % (nc, sv))
        r = dict(coplanar_before=c0, coplanar_after=c2, float_before=f0, float_after=f1, armor=armor, log=log, sec=round(time.time() - t0, 1))
        if a.compare:
            r['max_vertex_diff_m'] = max_vdiff(dst, os.path.join(a.compare, f))
        res[f] = r
        print('%-44s 共面 %d→%d  懸空 %s→%s  %s %.0fs' % (f, c0['tri_pairs'], c2['tri_pairs'], f0, f1,
                                                     ('逐頂點差 %.2e m' % r['max_vertex_diff_m']) if a.compare else '', r['sec']), flush=True)
    if a.json:
        json.dump(res, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
