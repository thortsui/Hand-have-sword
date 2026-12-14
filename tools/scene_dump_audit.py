# -*- coding: utf-8 -*-
"""
scene_dump_audit.py — 程式產生場景（森林 forest2.js、城門 town.js buildGate）的共面／懸空檢查（V0.3.12 稽核，2026-12-14）

  1. node tests/scene-dump-v0312.js <資料夾>          → <資料夾>/forest_d0..3.parts.json、gate_d0..3.parts.json（瀏覽器建場景、匯出世界座標三角形）
  2. python -X utf8 tools/scene_dump_audit.py <資料夾>/*.parts.json [--rules R20,R01] [--json 結果.json]
  每個網格（InstancedMesh 每個實例）＝一個零件；跑 scene_realism 的 R20（共面，使用者規則：不能疊在同一個座標）、R01（懸空）。
  透明＋不寫深度（:transparent:nodepth）的貼地面片（陰影、光暈）也照算：使用者規定陰影片、貼花也要有偏移。
"""
import os, sys, json, base64, argparse, contextlib, io
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_scene'))
import scene_realism as SR  # noqa: E402


def load(path):
    d = json.load(open(path, encoding='utf-8'))
    parts = []
    for p in d['parts']:
        T = np.frombuffer(base64.b64decode(p['b64']), dtype=np.float32).astype(np.float64).reshape(-1, 3, 3)
        if not len(T):
            continue
        parts.append(dict(node=p['node'], leaf=p['node'], mat=p['mat'], rawmat=np.array([p['mat']] * len(T)), tris=T, uv=None,
                          lo=T.reshape(-1, 3).min(0), hi=T.reshape(-1, 3).max(0)))
    return parts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+'); ap.add_argument('--rules', default='R20'); ap.add_argument('--json')
    a = ap.parse_args()
    R = json.load(open(SR.RULES_PATH, encoding='utf-8'))
    out = {}
    for f in a.files:
        parts = load(f)
        C = SR.Ctx(parts, R)
        want = set(a.rules.split(','))
        with contextlib.redirect_stdout(io.StringIO()):
            if 'R01' in want:
                SR.r01_floating(C)
            if 'R20' in want:
                SR.r20_coplanar(C, C.th('R20'))
        r = dict(parts=len(parts), tris=int(len(C.allT)), R20=C.stats.get('R20'), R01=C.stats.get('R01'),
                 R20_top=[dict(leaves=x['leaves'], mats=x['mats'], same=x['tri_same_dir'], opp=x['tri_opposite'], at=x['at']) for x in C.issues.get('R20', [])][:25],
                 R01_top=[dict(leaves=x.get('leaves'), gap=x.get('gap_m'), at=x.get('center'), kind=x.get('kind')) for x in C.issues.get('R01', []) if x.get('kind') == '真懸空'][:25])
        out[os.path.basename(f)] = r
        print(os.path.basename(f), '零件', r['parts'], '三角形', r['tris'], '共面', json.dumps(r['R20'], ensure_ascii=False), '懸空', json.dumps(r['R01'], ensure_ascii=False) if r['R01'] else '')
    if a.json:
        json.dump(out, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
