# -*- coding: utf-8 -*-
"""
guard_m_fit_v0313.py — V0.3.13：守衛手機版 13-guard_m.glb 胸甲動畫穿透修正（純 Python＋numpy／scipy，跟 armor_fit.py 一樣不用 Blender）。

【原因】armor_fit audit：胸甲動畫穿透 平均 3.9%、最差 7.5%（idle、walk、talk）。穿透的 142 個頂點在胸甲左右兩側（x ±19 cm、高 100～130 cm）：
  手臂垂下時 gambeson 袖子（upperarm 權重）跟胸甲側面交疊（62／74 個在袖子裡，中位 4 mm、最深 1.9 cm），另外 12 個是彎腰時壓進軀幹 gambeson。
  → 換權重（抄內層、抄袖子）都沒用或更差（見 MODEL_FIX_V0313.md），改「形狀」：
【修法】每輪（共 4 輪）抽 5 段動畫 × 6 格：
  - audit 算穿透、而且穿的是袖子（袖子深度≈穿透量）的胸甲頂點：要往內（往軀幹）收「袖子深度＋3 mm」，但不能超過 rest 時跟軀幹 gambeson 的空間（gap_under 2 mm＋外面甲厚 1.5 mm＋1 mm）
  - audit 算穿透、但不是袖子的：往外推「穿透量＋3 mm」
  - 位移場用 armor_fit.smooth_field（高斯 σ 2 cm、滿足下限）平滑 → 甲片厚度不變；每點累計位移上限 1.5 cm
  最後 armor_fit.pull_in：被胸甲蓋住、卻穿出胸甲的內層（gambeson 2 點）往內收。
【用法】python -X utf8 tools/guard_m_fit_v0313.py <in.glb> <out.glb>
  之後：python -X utf8 assets/models/src_char/armor_fit.py audit <out.glb>；coplanar_fix.py check <out.glb>
"""
import sys, os
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'assets', 'models', 'src_char'))
import armor_fit as AF  # noqa: E402

SIG, EXTRA, ROUNDS, CAP, MARGIN = 0.02, 0.003, 4, 0.015, 0.001


def fit(src, dst, log=print):
    R = AF.load_rules(); ctx = AF.Ctx('13-guard', R, src); m = ctx.m
    pc = next(p for p in ctx.pieces if p['name'] == 'guard13_breastplate'); bp, t = pc['prims'][0]
    gam = [q for q in ctx.under if 'gambeson' in q.id][0]
    ANIMS = [(a, d * (k + 0.5) / 6) for a, (c, d) in m.anims.items() for k in range(6)]
    arm = np.array([sum(w for j, w in zip(J, W) if 'arm' in m.name[m.joints[j]]) for J, W in zip(gam.J, gam.W)])
    F = gam.F; fa = arm[F].mean(1) > 0.5                     # 袖子面＝三個頂點 arm 權重平均 > 0.5
    P0 = m.posed()[0]; tor = AF.Surface(P0[gam.id], F[~fa])   # rest 時的軀幹 gambeson
    inner = ctx.inner[bp.id]

    def needs(P):
        over = {bp.id: P}; nin = np.zeros(len(P)); nout = np.zeros(len(P))
        for an, tt in ANIMS:
            Pf = m.posed(m.sample(an, tt), P_override=over)[0]
            ds, _, _ = AF.Surface(Pf[gam.id], F[fa]).signed(Pf[bp.id])
            _, _, pn, _ = ctx.requirement(ctx.surfaces(Pf), bp, t, Pf[bp.id]); pn = np.nan_to_num(pn, neginf=-1)
            bad = pn > ctx.tol['pen']                                     # 只看 audit 真的算穿透的頂點
            insl = bad & (ds < -0.0005) & (np.abs(-ds - pn) < 0.003)      # 而且穿的就是袖子（袖子深度≈穿透量）
            nin = np.maximum(nin, np.where(insl, -ds, 0)); nout = np.maximum(nout, np.where(bad & ~insl, pn, 0))
        return nin, nout

    P = bp.P.copy()
    for r in range(ROUNDS):
        nin, nout = needs(P)
        d, q, n = tor.signed(P)
        room = d - (0.002 + np.where(inner, 0, 0.0015)) - MARGIN
        rin = np.where(nin > 0, np.minimum(nin + EXTRA, np.maximum(room, 0)), 0)
        rout = np.where((nout > 0) & (nin == 0), nout + EXTRA, 0)
        rn = np.where((rin > 0)[:, None], -n, n); rm = np.maximum(rin, rout)
        D = AF.smooth_field(P, rn, rm, SIG)
        proj = (D * -n).sum(1); sc = np.where(proj > np.maximum(room, 0), np.maximum(room, 0) / np.maximum(proj, 1e-9), 1.0); D = D * np.minimum(sc, 1)[:, None]
        tot = P + D - bp.P; nn = np.linalg.norm(tot, axis=1); P = bp.P + tot * np.minimum(1, CAP / np.maximum(nn, 1e-9))[:, None]
        log('第 %d 輪：要往內 %d 點、往外 %d 點' % (r + 1, int((rin > 0).sum()), int((rout > 0).sum())))
    mv = np.linalg.norm(P - bp.P, axis=1)
    log('胸甲位移：>0.5 mm 的 %d／%d 點、最大 %.1f mm、中位 %.1f mm' % ((mv > 0.0005).sum(), len(mv), mv.max() * 1000, np.median(mv) * 1000))
    # 內層穿出 → pull_in
    bp.P = P; over = {bp.id: P}; lg = []
    AF.pull_in(ctx, over, lg); log('；'.join(lg))
    g = AF.Glb(src)
    for p in m.prims:
        if p.id in over:
            g.set_acc(p.pos_acc, over[p.id])
    g.save(dst)


if __name__ == '__main__':
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    fit(sys.argv[1], sys.argv[2])
