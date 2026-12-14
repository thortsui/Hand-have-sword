// 快速版特效（fx3d/fxq/）對照測試用的「招式清單」：每一項＝遊戲裡實際會呼叫的一個特效工廠＋遊戲傳的參數
// 給 tests/fxq-bench.html 用（精美版 classic 跟快速版 fxq 跑同一份清單，比較壽命、draw call、三角形、每格耗時、第一次施放卡頓）
// up：update 的呼叫方式 —— std＝update(t, dt, state)；orb＝手上／飛行的球（state {flying, dir, heat}）；
//     seal＝手心法印 update(t, dt, {fade})；ward＝結界法陣 update(t, age, fade, dt)；dome＝update(t, dt)；ring＝疊陣 set(el, op, t)
const V = (x, y, z) => ({ v3: [x, y, z] });
const EL_NAME = ['火', '冰', '雷', '風', '土'];
const MODS = ['fire', 'ice', 'thunder', 'wind', 'earth'];
export const CASES = [];
for (let el = 0; el < 5; el++) {
  const m = MODS[el], n = EL_NAME[el];
  CASES.push(
    { id: `${m}.orb`, name: `${n}球（手上）`, mod: m, fn: 'createOrb', args: [{ el }], up: 'orb', cap: 2 },
    { id: `${m}.bolt`, name: `${n}彈（射擊）`, mod: m, fn: 'createBolt', args: [{ el, dir: V(1, 0, 0) }], up: 'orb', fly: true, cap: 2 },
    { id: `${m}.explosion`, name: `${n}爆炸`, mod: m, fn: 'createExplosion', args: [{ el, seed: 7, dir: V(0, 0, 1), normal: V(0, 0, 1) }], cap: 3 },
    { id: `${m}.nova`, name: `${n}衝擊環`, mod: m, fn: 'createNova', args: [{ el, seed: 7, normal: V(0, 1, 0) }], cap: 3 },
    { id: `${m}.pillar`, name: `${n}光柱`, mod: m, fn: 'createPillar', args: [{ el, seed: 7, height: 3 }], cap: 3.5 },
    { id: `${m}.vortex`, name: `${n}漩渦`, mod: m, fn: 'createVortex', args: [{ el, seed: 7, dir: V(0, 0, 1), normal: V(0, 0, 1), radius: 1 }], cap: 3.4 },
    { id: `${m}.meteor`, name: `${n}隕石`, mod: m, fn: 'createMeteor', args: [{ el, seed: 7, from: V(2, 6, -2), to: V(0, 0, 0), dur: 1.2, fallTime: 1.2, land: 1.2, branchK: 1 }], cap: 2.4 },
  );
}
const FUS = [['createSteamBurst', '蒸氣爆炸', 2.8], ['createPlasmaBurst', '電漿爆', 2.4], ['createIceStorm', '冰晶雷暴', 3], ['createLavaBurst', '熔岩爆', 4],
  ['createGlacier', '冰岩崩', 3], ['createMagnetRocks', '磁暴岩', 3], ['createQuake', '巨岩爆', 2.5], ['createBlizzard', '暴風雪', 8]];
for (const [fn, name, cap] of FUS) CASES.push({ id: 'fusion.' + fn.slice(6), name, mod: 'fusion', fn, args: [{ radius: 2.5, ...(fn === 'createBlizzard' ? { dur: 3 } : {}) }], cap: (fn === 'createBlizzard' ? 3 : cap) + 1 });
for (const [a, b] of [[0, 1], [2, 4], [3, 0], [1, 2], [4, 3]]) CASES.push({ id: `fusion.orb${a}${b}`, name: `融合球 ${EL_NAME[a]}${EL_NAME[b]}`, mod: 'fusion', fn: 'createFusedOrb', args: [a, b, {}], up: 'orb', cap: 2 });
for (const [fn, name] of [['createFireTornado', '火龍捲'], ['createThunderCloud', '雷雲'], ['createSandstorm', '沙暴'], ['createTornado', '龍捲風']])
  CASES.push({ id: 'storm.' + fn.slice(6), name, mod: 'storm', fn, args: [{}], state: { fade: 1, pos: V(0, 0, 0) }, cap: 3 });
for (const k of ['fire', 'thunder', 'sand', 'wind']) CASES.push({ id: 'storm.burst_' + k, name: '風暴引爆・' + k, mod: 'storm', fn: 'createBurst', args: [k, {}], cap: 3 });
CASES.push({ id: 'storm.cannon', name: '雙手砲（火雷）', mod: 'storm', fn: 'createCannonBeam', args: [0, 2, { length: 6 }], state: { dir: V(1, 0, 0), pos: V(0, 0, 0) }, cap: 3.2 });
CASES.push({ id: 'storm.cannon2', name: '雙手砲（冰土）', mod: 'storm', fn: 'createCannonBeam', args: [1, 4, { length: 6 }], state: { dir: V(1, 0, 0), pos: V(0, 0, 0) }, cap: 3.2 });
CASES.push({ id: 'storm.ultimate', name: '元素崩壞・終焉', mod: 'storm', fn: 'createUltimate', args: [{}], cap: 4.5 });
CASES.push({ id: 'storm.adj_sphere', name: '附屬（石＋冰＋電）球形', mod: 'storm', fn: 'createAdjuncts', args: [{ rocks: 6, ice: 8, arcs: 3, hot: true, shape: 'sphere', R: 1, peak: 1.2, gather: 1.3, gatherT: 0.8, end: 2.6, seed: 5 }], cap: 2.8 });
CASES.push({ id: 'storm.adj_funnel', name: '附屬（石＋電）漏斗', mod: 'storm', fn: 'createAdjuncts', args: [{ rocks: 6, arcs: 3, shape: 'funnel', H: 2.5, peak: 1.2, gather: 1, gatherT: 0.5, end: 2.6, seed: 6 }], cap: 2.8 });
CASES.push({ id: 'stance.sixseven', name: '六七衝鋒', mod: 'stance', fn: 'createSixSeven', args: [{}], cap: 3.2 });
for (let el = 0; el < 5; el++) for (const th of [false, true]) CASES.push({ id: `stance.wave${el}${th ? 't' : ''}`, name: `劍氣・${EL_NAME[el]}${th ? '突刺' : '橫劈'}`, mod: 'stance', fn: 'createSwordWave', args: [el, th, { dir: V(0, 0, -1), speed: 6, life: th ? 0.5 : 0.65, selfMove: true }], cap: 1.3 });
for (let el = 0; el < 6; el++) CASES.push({ id: `seal.palm${el}`, name: `手心法印・${el < 5 ? EL_NAME[el] : '金'}`, mod: 'seal', fn: 'createPalmSeal', args: [{ el, kind: 'orb' }], up: 'seal', cap: 1.5 });
CASES.push({ id: 'seal.palmFuse', name: '手心法印・融合', mod: 'seal', fn: 'createPalmSeal', args: [{ el: 0, el2: 1, kind: 'fuse' }], up: 'seal', cap: 1.5 });
for (let el = 0; el < 6; el++) CASES.push({ id: `seal.ward${el}`, name: `結界法陣・${el < 5 ? EL_NAME[el] : '金'}`, mod: 'seal', fn: 'createWardSeal', args: [{ el, order: 33 }], up: 'ward', cap: 1.5 });
CASES.push({ id: 'seal.stack', name: '連印疊陣（一圈）', mod: 'seal', fn: 'createStackRing', args: [{ el: 1 }], up: 'ring', cap: 1 });
for (let el = 0; el < 6; el++) CASES.push({ id: `dome.${el}`, name: `落地半球・${el < 5 ? EL_NAME[el] : '金'}`, mod: 'dome', fn: 'createDome', args: [{ el, radius: 2.5, linger: 0.8 }], up: 'dome', cap: 2 });
