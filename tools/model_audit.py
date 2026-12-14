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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--only')
    ap.add_argument('--group', default='mon,street,chars')
    ap.add_argument('--rules')
    ap.add_argument('--skip-file', default='', help='逗號分隔，檔名（不含 .glb）含這些字的跳過')
    a = ap.parse_args()
    rules = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    only = set(a.only.split(',')) if a.only else None
    skipf = [x for x in a.skip_file.split(',') if x]
    res = []
    for grp, mid, name, p in files(a.group.split(','), only):
        if any(x in name for x in skipf):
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
    json.dump(res, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)


if __name__ == '__main__':
    main()
