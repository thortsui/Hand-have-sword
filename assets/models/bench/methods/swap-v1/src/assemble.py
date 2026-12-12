# -*- coding: utf-8 -*-
# swap-v1：把每隻選定的版本放到 methods/swap-v1/final/<id>.glb。
# part-axes 系列一律搬樞紐（pivot.py）；sil-deform 系列樞紐位移 ≥ PIV_MIN（% 模型高）的也搬，其餘原樣複製。
# 用法：python assemble.py   → final/<id>.glb、pivot_log.txt
import os, sys, shutil, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pivot
M = os.path.abspath(os.path.join(HERE, '..', '..')); ROOT = os.path.abspath(os.path.join(M, '..', '..', '..', '..'))
SRC = {'orig': None, 'sil': 'sil-deform', 'part': 'part-axes', 'ck': 'color-krig', 'sil+ck': 'swap-v1/stack/sil-ck', 'part+ck': 'swap-v1/stack/part-ck', 'part+ck+fix': 'swap-v1/stack/part-ck-fix', 'sil-sym': 'swap-v1/stack/sil-sym', 'sil-sym+ck': 'swap-v1/stack/sil-sym-ck'}
CHOICE = json.load(open(os.path.join(M, 'swap-v1', 'choice.json'), encoding='utf-8'))
PIV_MIN = 1.0
FLY = ('bat', 'fairy', 'crow')   # 飛在空中、沒有著地點的不做著地平移
if __name__ == '__main__':
    out = os.path.join(M, 'swap-v1', 'final'); os.makedirs(out, exist_ok=True); log = []
    for eid, k in CHOICE.items():
        orig = os.path.join(ROOT, 'old', 'V0.3.6', 'assets', 'models', eid + '.glb'); src = orig if SRC[k] is None else os.path.join(M, SRC[k], eid + '.glb'); dst = os.path.join(out, eid + '.glb')
        if k == 'orig': shutil.copyfile(src, dst); log.append(f'{eid}：原模型（不換）'); continue
        tmp = dst + '.piv.glb'; rep = pivot.run(orig, src, tmp, quiet=True, keep=('body',) if eid in ('slime', 'boss') else (), ground=eid not in FLY); mx = max((b for _, b in rep), default=0)
        txt = ', '.join(f'{a} {b:.1f}' for a, b in rep if b >= 0.05) or '（全部 < 0.05）'
        if k.startswith('part') or mx >= PIV_MIN: os.replace(tmp, dst); log.append(f'{eid}：{k}，搬樞紐（最大 {mx:.1f}% 高）：{txt}')
        else: os.remove(tmp); shutil.copyfile(src, dst); log.append(f'{eid}：{k}，樞紐不搬（最大 {mx:.1f}% 高 < {PIV_MIN}）：{txt}')
    open(os.path.join(M, 'swap-v1', 'pivot_log.txt'), 'w', encoding='utf-8').write('\n'.join(log) + '\n'); print('\n'.join(log))
