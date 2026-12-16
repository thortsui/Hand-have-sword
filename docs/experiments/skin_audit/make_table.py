# before_*.json／after_*.json → Markdown 表（SKIN_AUDIT_V0316.md 用）
import json, glob, sys
LV = {'l': '低 toon_l', 'm': '中 toon_m', 'h': '高', 'u': '極高 _u', 'hk': '手機高 _k', 'uk': '手機極高 _uk', 'fb_m': '備援 _m'}
CH = ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']
def ld(t, c): return json.load(open(f'docs/experiments/skin_audit/{t}_{c}.json', encoding='utf8'))[c]
out = []
out.append('### A／B 權重基本與牽動錯位（修正前 → 修正後）\n')
out.append('| 角色 | 畫質 | 頂點 | 權重和≠1 | NaN／負／零 | 索引超界 | neutral_bone | 遠骨（far） | 左右錯置 | 孤立點 |')
out.append('|---|---|---|---|---|---|---|---|---|---|')
for c in CH:
    a, b = ld('before', c), ld('after', c)
    for lv, ra in a['files'].items():
        rb = b['files'][lv]; A1, A2, B1, B2 = ra['A'], rb['A'], ra['B'], rb['B']
        f = lambda x, y: f'{x}' if x == y else f'**{x} → {y}**'
        out.append(f"| {c} | {LV[lv]} | {ra['nV']} | {f(A1['sum_bad'], A2['sum_bad'])} | {A1['nan']}/{A1['neg']}/{A1['zero']} → {A2['nan']}/{A2['neg']}/{A2['zero']} | {f(A1['oor'], A2['oor'])} | {f(A1['neutral'], A2['neutral'])} | {f(B1['far'], B2['far'])} | {f(B1['side'], B2['side'])} | {f(B1['iso'], B2['iso'])} |")
out.append('\n### C 動畫中變形（每片段 13 個時間點；壞邊＝長度比 >2 或 <0.4 且長度變化 >0.4% 身高；最差＝壞邊裡 max(比, 1/比)；剛體＝金屬／武器件邊長最大偏差）\n')
out.append('| 角色 | 畫質 | 片段 | 壞邊 前→後 | 最差 前→後 | 99.9% 分位 前→後 | 飛出點 | 手插進軀幹 | 剛體偏差 前→後 | 修正後壞邊最多的 prim |')
out.append('|---|---|---|---|---|---|---|---|---|---|')
for c in CH:
    a, b = ld('before', c), ld('after', c)
    for lv, ra in a['files'].items():
        rb = b['files'][lv]
        for x, y in zip(ra['C'], rb['C']):
            bp = ', '.join(f'{p.split("/")[0].split("_", 1)[-1]}/{p.split("/")[1].replace(".001", "")} {n}' for p, n in y['bad_prims'][:2])
            out.append(f"| {c} | {LV[lv]} | {x['name']} | {x['n_bad_e']}→{y['n_bad_e']} | {x.get('bad_worst', '-')}→{y.get('bad_worst', '-')} | {x['p999']}→{y['p999']} | {x['fly']}→{y['fly']} | {x['torso']}→{y['torso']} | {x['rigid_max']}→{y['rigid_max']} | {bp} |")
out.append('\n### D 各畫質跟「高」比（修正後；括號內為修正前）\n')
out.append('| 角色 | 畫質 | 骨頭名同 | IBM 差 | 片段同 | 最近點<1%身高 | 主骨頭一致率 | 權重 L1 平均／95% | 骨頭動畫最大差 | 位移差 99%／最大（÷身高，最差片段） |')
out.append('|---|---|---|---|---|---|---|---|---|---|')
for c in CH:
    a, b = ld('before', c), ld('after', c)
    for lv, D in b['lod'].items():
        D0 = a['lod'][lv]
        w = max(D['clips'], key=lambda q: q['disp_max']); w0 = max(D0['clips'], key=lambda q: q['disp_max'])
        jd = max(q['joint_maxdiff'] for q in D['clips'])
        out.append(f"| {c} | {LV[lv]} | {'是' if D['joint_names_same'] else '否'} | {D['ibm_maxdiff']} | {'是' if D['clips_same'] else '否'} | {D['nn_within_1pct']} | {D['dom_agree']} ({D0['dom_agree']}) | {D['w_l1_mean']}／{D['w_l1_p95']} ({D0['w_l1_mean']}／{D0['w_l1_p95']}) | {jd} | {w['disp_p99']}／{w['disp_max']} {w['clip']} ({w0['disp_p99']}／{w0['disp_max']} {w0['clip']}) |")
open('docs/experiments/skin_audit/TABLES.md', 'w', encoding='utf8').write('\n'.join(out) + '\n')
print('\n'.join(out))
