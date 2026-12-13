# 懸空結果摘要：分成「street.glb 本身」（另一位實作者負責）和「程式物件」（town.js／forest2.js，本次修正範圍）
# python -X utf8 summ.py out/fl_xxx.json
import json, sys, collections
for f in sys.argv[1:]:
    d = json.load(open(f, encoding='utf8'))
    glb, prog = [], []
    for g in d['floating']:
        (glb if any('streetGLB' in n for n in g['nodes']) else prog).append(g)
    def cat(g):
        n = g['nodes'][0]
        for k in ['bunting/flags', 'ropes', 'streetWeeds', 'grassBlades', 'grassCards']:
            if k in n: return k
        return n.split('#')[0][:40]
    c = collections.Counter(cat(g) for g in prog)
    print(f, d['stats'])
    print('  glb 懸空群', len(glb), ' 程式懸空群', len(prog), dict(c))
    for g in prog[:25]:
        print('   ', g['gap_m'], g['drop_below_m'], g['n_parts'], g['nodes'][:2], g['mats'][:2], g['center'], g['size'])
