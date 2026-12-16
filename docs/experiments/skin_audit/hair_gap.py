# 長髮：頭髮片（hair_cards，全部掛 head）跟底下的頭髮底層／披肩（掛 spine／neck／clavicle）在動畫中相對位移多少
# 用法：python -X utf8 docs/experiments/skin_audit/hair_gap.py <glb>
import sys, numpy as np
sys.path.insert(0, 'tools'); import skin_audit as SA
from glb_skin import skin_points
from scipy.spatial import cKDTree
_, c = SA.audit_file(sys.argv[1], 1); g, rig, P = c['g'], c['rig'], c['prims']; X0, h, PR = c['X0'], c['h'], c['PR']
card = np.array(['hair_cards' in P[p]['mat'] for p in PR]); other = ~card & np.array(['hair' in P[p]['nname'] or 'shawl' in P[p]['nname'] or 'cloak' in P[p]['nname'] for p in PR])
neck_y = rig.jpos(rig.W0)[rig.names.index('neck_01')][1]
low = card & (X0[:, 1] < neck_y)
print('長髮在脖子以下的頭髮片點數', int(low.sum()), '／', int(card.sum()))
if low.any() and other.any():
    oi = np.where(other)[0]; d, nn = cKDTree(X0[oi]).query(X0[low]); pair = oi[nn]; close = d < 0.03
    for cl in c['clips']:
        worst = 0
        for t in np.linspace(0, cl['dur'], 9):
            W = g.world(g.pose_local(cl, float(t))); X = np.concatenate([skin_points(p['pos'], p['J'], p['W'], rig.mats(W)) for p in P])
            rel = np.linalg.norm((X[low] - X0[low]) - (X[pair] - X0[pair]), axis=1)[close]
            worst = max(worst, float(rel.max()) if len(rel) else 0)
        print(cl['name'], '頭髮片相對底層最大錯開', round(worst * 100, 1), 'cm')
