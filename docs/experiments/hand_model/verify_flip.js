// V0.3.17 手背手心檢查（純數字，不開瀏覽器）：照 index.html 的公式重算
//   handsFromResult（前鏡頭鏡像、z＝-世界座標 z）→ 手背判定 dors（5541 行）／chiTick＋dorsNow（1292、1338 行）→ vrhPose（7607 行：深度翻面＋左右手 sx）
//   → 畫出來的手心法線（模型是右手：vrhFrame 的 Z＝(食指根−小指根)×(手腕→中指根)＝手心法線）跟「朝玩家」(0,0,1) 的點積。> 0 ＝玩家看到手心，< 0 ＝看到手背
// 用法：node docs/experiments/hand_model/verify_flip.js
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const crs = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], nz = a => { const l = Math.hypot(...a); return a.map(v => v / l); };
// tests/qpick-shots.js、tests/fx-anchor-test.js 的 TPL（註解寫「右手、手心朝鏡頭、手指朝上」）
const TPL = [[0, 0, 0], [0.025, 0.02, -0.005], [0.045, 0.045, -0.01], [0.06, 0.07, -0.015], [0.07, 0.09, -0.02],
  [0.025, 0.09, 0], [0.03, 0.13, -0.005], [0.033, 0.155, -0.008], [0.035, 0.175, -0.01],
  [0.003, 0.095, 0], [0.003, 0.14, -0.005], [0.003, 0.168, -0.008], [0.003, 0.19, -0.01],
  [-0.017, 0.09, 0], [-0.02, 0.13, -0.005], [-0.022, 0.155, -0.008], [-0.024, 0.175, -0.01],
  [-0.035, 0.08, 0], [-0.042, 0.11, -0.005], [-0.046, 0.128, -0.008], [-0.05, 0.145, -0.01]];
// 真實的手（鏡頭看到的原始畫面座標系：x＝鏡頭畫面往右、y＝往上、z＝離鏡頭越遠越大＝MediaPipe 世界座標 z 的方向）
// 右手手心朝鏡頭、手指朝上：拇指在玩家左邊＝鏡頭畫面右邊（+x）；手指往手心彎＝往鏡頭（z 變小）
function realHand(right, palmToCam) {
  return TPL.map(([x, y, z]) => {
    let X = -x, Z = -z;                  // 先做「右手、手背朝鏡頭」：拇指在原始畫面左邊（＝玩家右邊）、指尖往手心彎＝離鏡頭遠（z 變大）
    if (palmToCam) { X = -X; Z = -Z; }   // 繞 y 軸轉 180°：手心朝鏡頭
    if (!right) X = -X;                  // 左手＝右手的鏡像
    return [X, y, Z]; });
}
// MediaPipe 結果 → handsFromResult（front＝true）：原始畫面 lm.x＝0.5＋x、畫面 y 往下；pts.x＝0.5−lm.x（鏡像）；P＝(pts.x, pts.y, -wl.z)
function game(world, label) {
  const lm = world.map(([x, y]) => ({ x: 0.5 + x, y: 0.5 - y })), P = world.map(([x, y, z], j) => [0.5 - lm[j].x, 0.5 - lm[j].y, -z]);
  const cs = (lm[5].x - lm[0].x) * (lm[17].y - lm[0].y) - (lm[5].y - lm[0].y) * (lm[17].x - lm[0].x), dorsFormula = (label === 'Right') === (cs > 0);
  // chiTick：palmFrame（lat＝食指根−小指根、fwd＝手腕→中指根、nrm＝lat×fwd）
  const lat = nz(sub(P[5], P[17])); let fwd = sub(P[9], P[0]); fwd = nz(sub(fwd, lat.map(v => v * dot(fwd, lat)))); const nrm = crs(lat, fwd);
  const o = [0, 5, 9, 17].reduce((a, j) => a.map((v, c) => v + P[j][c] / 4), [0, 0, 0]), hs = Math.hypot(...sub(P[0], P[9]));
  const curl = [8, 12, 16, 20].reduce((a, j) => a + dot(sub(P[j], o), nrm), 0) / 4 / hs, lab = label === 'Right' ? 1 : -1, cv = Math.max(-1, Math.min(1, -curl / 0.2)) * (Math.abs(nrm[2]) > 0.7 ? 1 : 0.3);
  const chiE = Math.max(-1, Math.min(1, 0.65 * lab + 0.35 * cv)), back = -Math.sign(chiE) * nrm[2] < 0;
  // vrhPose：T＝深度以手腕為準翻面（zs＝-1）；right＝(食指根×小指根).z>0 === back；sx；模型空間點＝T(p)·(sx,1,1)
  const T = p => [p[0] - P[0][0], p[1] - P[0][1], -(p[2] - P[0][2])], vA = T(P[5]), vB = T(P[17]);
  const right = ((vA[0] * vB[1] - vA[1] * vB[0]) > 0) === back, sx = right ? 1 : -1, M = p => { const t = T(p); return [t[0] * sx, t[1], t[2]]; };
  const X = sub(M(P[5]), M(P[17])), Y = sub(M(P[9]), M(P[0])), Zm = nz(crs(X, nz(Y)));   // 模型空間的手心法線（右手模型：vrhFrame 的 Z）
  const Zw = nz([Zm[0] * sx, Zm[1], Zm[2]]);   // root.scale.x＝sx（鏡射）之後的世界方向
  // 對照：不翻深度（zs＝+1）時
  const T2 = p => [p[0] - P[0][0], p[1] - P[0][1], p[2] - P[0][2]], wA = T2(P[5]), wB = T2(P[17]), right2 = ((wA[0] * wB[1] - wA[1] * wB[0]) > 0) === back, sx2 = right2 ? 1 : -1;
  const M2 = p => { const t = T2(p); return [t[0] * sx2, t[1], t[2]]; }, Z2 = nz(crs(sub(M2(P[5]), M2(P[17])), nz(sub(M2(P[9]), M2(P[0])))));
  // 手指往哪一面彎：指尖（相對手掌中心）在畫出來的手心法線上的分量；> 0＝往手心彎（正確），< 0＝往手背彎（反關節）
  const ctr = [0, 5, 9, 17].reduce((a, j) => a.map((v, c) => v + T(P[j])[c] / 4), [0, 0, 0]);
  const curlR = [8, 12, 16, 20].reduce((a, j) => a + dot(sub(T(P[j]), ctr), Zw), 0) / 4;
  const ctr2 = [0, 5, 9, 17].reduce((a, j) => a.map((v, c) => v + T2(P[j])[c] / 4), [0, 0, 0]), Zw2 = nz([Z2[0] * sx2, Z2[1], Z2[2]]);
  const curl2 = [8, 12, 16, 20].reduce((a, j) => a + dot(sub(T2(P[j]), ctr2), Zw2), 0) / 4;
  return { dorsFormula, chiE: +chiE.toFixed(2), back, sx, palmDotViewer: +dot(Zw, [0, 0, 1]).toFixed(3), curlToPalm_mm: +(curlR * 1000).toFixed(1), noFlip_palmDotViewer: +dot(Zw2, [0, 0, 1]).toFixed(3), noFlip_curlToPalm_mm: +(curl2 * 1000).toFixed(1) };
}
// tests/qpick-shots.js 的 mpResult：原始畫面 lm.x＝cx − x（拇指在畫面左）、世界 z＝−TPL.z → 換到原始畫面座標系＝[−x, y, −z]
const cases = [
  ['圖 2 的模擬手（qpick-shots TPL、標籤 Right）', TPL.map(([x, y, z]) => [-x, y, -z]), 'Right'],
  ['建議修正後的模擬手（lm.x＝cx＋x、世界 z＝TPL.z）', TPL.map(([x, y, z]) => [x, y, z]), 'Right'],
  ['真右手・手心朝鏡頭（標籤 Right）', realHand(true, true), 'Right'],
  ['真右手・手背朝鏡頭（標籤 Right）', realHand(true, false), 'Right'],
  ['真左手・手心朝鏡頭（標籤 Left）', realHand(false, true), 'Left'],
  ['真左手・手背朝鏡頭（標籤 Left）', realHand(false, false), 'Left'],
];
for (const [name, w, lab] of cases) console.log(name.padEnd(30), JSON.stringify(game(w, lab)));
