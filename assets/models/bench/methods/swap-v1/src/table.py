# -*- coding: utf-8 -*-
# 收集 6 種候選的 DGX bench 總分（baseline、sil-deform、part-axes、color-krig、swap-sil-ck、swap-part-ck），標出各方法 NOTES 退回的。
import os, json
HERE = os.path.dirname(os.path.abspath(__file__)); R = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'results'))
IDS = ['bat', 'boss', 'crow', 'eboss', 'fairy', 'golem', 'icehog', 'jiangshi', 'knight', 'lizard', 'mimic', 'mirror', 'mole', 'skeleton', 'slime']
# part+ck+fix：part+ck 再修頭上配件（只有 bat，見 fix_headparts.py）；sil-sym：sil-deform 位移場左右對稱化（symmetry.py）
TAGS = [('orig', 'baseline'), ('sil', 'sil-deform'), ('part', 'part-axes'), ('ck', 'color-krig'), ('sil+ck', 'swap-sil-ck'), ('part+ck', 'swap-part-ck'), ('part+ck+fix', 'swap-part-ck-fix'), ('sil-sym', 'swap-sil-sym'), ('sil-sym+ck', 'swap-sil-sym-ck')]
BAN = {('golem', 'sil'), ('golem', 'ck'), ('golem', 'sil+ck'), ('golem', 'part+ck'), ('slime', 'ck'), ('boss', 'ck'), ('slime', 'sil+ck'), ('slime', 'part+ck'), ('boss', 'sil+ck'), ('boss', 'part+ck'), ('golem', 'sil-sym'), ('golem', 'sil-sym+ck'), ('slime', 'sil-sym+ck'), ('boss', 'sil-sym+ck')}


def score(tag, i):
    f = os.path.join(R, tag, 'entries', i + '.json')
    if not os.path.exists(f): return None
    d = json.load(open(f, encoding='utf-8'))
    return d['scores']['total'], d['scores']['sub']


if __name__ == '__main__':
    out = {}; rows = ['| id | ' + ' | '.join(k for k, _ in TAGS) + ' | 最高 |', '|' + '---|' * (len(TAGS) + 2)]
    for i in IDS:
        s = {k: (None if (i, k) in BAN else score(t, i)) for k, t in TAGS}
        best = max((k for k in s if s[k]), key=lambda k: s[k][0])
        out[i] = {k: (v[0] if v else None) for k, v in s.items()}; out[i]['best'] = best
        rows.append(f'| {i} | ' + ' | '.join('—' if v is None else f'{v[0]:.1f}' for v in s.values()) + f' | {best} |')
    print('\n'.join(rows))
    json.dump(out, open(os.path.join(HERE, '..', 'scores.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
