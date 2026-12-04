// 連機網路層（net.js）測試：1 房主＋2 玩家（3 個分頁）
// 用法：node tests/net-test.js [port] [nomdns]（在 DGX 的 Docker 裡跑，不要在筆電跑）
//   nomdns：關掉 Chromium 的 mDNS 隱藏本機 IP（容器裡直連失敗時用來對照）
// 測的東西（直連、轉傳各一遍）：開房 → 實際路徑（直連在同一台機器應該是 'lan'） → 兩人用房號加入 → 房主廣播、玩家上傳 → 來回延遲 → 15 Hz × 2 KB 狀態流
//   → 一個玩家正常離開（房主要收到）→ 一個玩家當掉（送出全被擋，房主靠心跳逾時發現）→（直連）中途斷掉自動改走轉傳 → 房主關房（玩家要收到）
// 另外測 QR 圖片網址不是空的。結果印成 JSON（也寫到 tests/net-test-results.json）
let pw; try { pw = require('playwright'); } catch (e) { pw = require(require('path').join(process.env.APPDATA || '', 'npm/node_modules/playwright')); }
const http = require('http'), fs = require('fs'), path = require('path');
const root = path.join(__dirname, '..'), port = +(process.argv[2] || 8940), noMdns = process.argv.includes('nomdns');
const mime = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png' };
const srv = http.createServer((q, r) => { let u = q.url.split('?')[0]; if (u === '/') u = '/index.html'; fs.readFile(path.join(root, decodeURIComponent(u)), (e, d) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'content-type': mime[path.extname(u)] || 'application/octet-stream' }); r.end(d); } }); }).listen(port);
const med = a => { if (!a.length) return null; const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return +(s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2).toFixed(1); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

let browser, ctx;
const errs = [];
async function newPage(tag) {
  const pg = await ctx.newPage();
  pg.on('pageerror', e => errs.push(tag + ': ' + e.message));
  pg.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(tag + ' [' + m.type() + '] ' + m.text().slice(0, 200)); });
  await pg.goto(`http://localhost:${port}/tests/net-test.html?t=${Date.now()}`);
  await pg.waitForFunction(() => window.ready, null, { timeout: 30000 });
  return pg;
}
// 在頁面裡輪詢條件，回傳等了幾毫秒（逾時回 null）
async function waitMs(pg, fn, arg, ms = 10000) {
  const t0 = Date.now();
  try { await pg.waitForFunction(fn, arg, { timeout: ms, polling: 50 }); return Date.now() - t0; } catch (e) { return null; }
}
async function step(R, key, f) { try { R[key] = await f(); } catch (e) { R[key] = { pass: false, error: String(e.message || e).slice(0, 300) }; } }

const BK = { emqx: 'wss://broker.emqx.io:8084/mqtt', hivemq: 'wss://broker.hivemq.com:8884/mqtt' };
async function runMode(name) {
  const mode = name.startsWith('relay') ? 'relay' : 'direct', forceRelay = mode === 'relay', R = { mode: name };
  const bk = name.split('-')[1], brokers = bk ? [BK[bk]] : undefined;   // relay-emqx／relay-hivemq：只用那一個 broker
  const host = await newPage(mode + '/房主'), a = await newPage(mode + '/A'), b = await newPage(mode + '/B');
  let code = null, ids = {};
  await step(R, 'host', async () => {
    const t0 = Date.now(); const r = await host.evaluate(o => NET.hostRoom(o), { name: '房主', forceRelay, brokers });
    code = r.code; return { pass: /^\d{4}$/.test(r.code) && r.link.endsWith('?room=' + r.code), ms: Date.now() - t0, ...r };
  });
  if (!code) return R;
  if (mode === 'direct') await step(R, 'qr', async () => { const u = await host.evaluate(l => NET.qrDataURL(l, 256), R.host.link); return { pass: typeof u === 'string' && u.startsWith('data:image/') && u.length > 200, len: u.length, head: u.slice(0, 22) }; });
  await step(R, 'join', async () => {
    const j = async (pg, nm) => { const t0 = Date.now(); const r = await pg.evaluate(([c, o]) => NET.joinRoom(c, o), [code, { name: nm, forceRelay, brokers }]); return { ...r, ms: Date.now() - t0 }; };
    const [ja, jb] = await Promise.all([j(a, 'A'), j(b, 'B')]); ids = { a: ja.id, b: jb.id };
    const seen = await waitMs(host, () => NET.state.peers.length === 3, null, 10000);
    const hostVias = await host.evaluate(() => NET.state.peers.map(p => p.via));
    return { pass: seen != null && ja.via === mode && jb.via === mode, a: ja, b: jb, hostSeesBoth: seen != null, hostVias };
  });
  if (!ids.a) return R;
  await step(R, 'path', async () => {   // 實際路徑：同一台 DGX 兩分頁直連 → 'lan'；轉傳 → 'relay'
    const want = mode === 'direct' ? 'lan' : 'relay';
    await waitMs(host, () => NET.state.peers.filter(p => !p.host).every(p => p.path), null, 6000);
    const cl = await Promise.all([a, b].map(p => p.evaluate(() => ({ path: NET.state.path, route: NET.state.route }))));
    const hp = await host.evaluate(() => NET.state.peers.filter(p => !p.host).map(p => p.path));
    const hostEv = await host.evaluate(() => LOG.peers.filter(p => p.event === 'path').length);
    return { pass: cl.every(x => x.path === want) && hp.length === 2 && hp.every(x => x === want), want, client: cl, hostPeersPath: hp, hostPathEvents: hostEv };
  });
  await step(R, 'broadcast', async () => {
    await host.evaluate(() => NET.send({ t: 'bc', v: 42 }));
    const fn = () => LOG.msgs.some(x => x.from === 'host' && x.m.t === 'bc' && x.m.v === 42);
    const [ta, tb] = await Promise.all([waitMs(a, fn), waitMs(b, fn)]);
    return { pass: ta != null && tb != null, aMs: ta, bMs: tb };
  });
  await step(R, 'upload', async () => {
    await a.evaluate(() => NET.send({ t: 'up', who: 'A' })); await b.evaluate(() => NET.send({ t: 'up', who: 'B' }));
    const t = await waitMs(host, ids => LOG.msgs.some(x => x.from === ids.a && x.m.who === 'A') && LOG.msgs.some(x => x.from === ids.b && x.m.who === 'B'), ids);
    const targeted = await host.evaluate(id => NET.send({ t: 'only', v: 1 }, id), ids.a);
    const ta = await waitMs(a, () => LOG.msgs.some(x => x.m.t === 'only'), null, 5000);
    await sleep(500); const leakB = await b.evaluate(() => LOG.msgs.some(x => x.m.t === 'only'));
    return { pass: t != null && targeted && ta != null && !leakB, ms: t, targetedToA: ta != null, leakedToB: leakB };
  });
  await step(R, 'latency', async () => {
    const [ra, rb] = await Promise.all([a.evaluate(() => pingTest(20, 100)), b.evaluate(() => pingTest(20, 100))]);
    const all = [...ra, ...rb];
    return { pass: all.length >= 36, n: all.length, medianMs: med(all), minMs: all.length ? +Math.min(...all).toFixed(1) : null, maxMs: all.length ? +Math.max(...all).toFixed(1) : null, heartbeatRttA: await a.evaluate(() => NET.state.rtt) };
  });
  const floodAt = async (hz, ms = 3000) => {   // 房主 hz 次/秒 × 2 KB 廣播、同時 A hz 次/秒 × 1 KB 上傳
    const cnt = p => p.evaluate(() => LOG.msgs.filter(x => x.m.t === 'st').length);
    const before = await Promise.all([a, b, host].map(cnt));
    const [sentDown, sentUp] = await Promise.all([host.evaluate(([h, ms]) => flood(h, 2000, ms), [hz, ms]), a.evaluate(([h, ms]) => flood(h, 1000, ms), [hz, ms])]);
    await sleep(1500);
    const after = await Promise.all([a, b, host].map(cnt));
    const gotA = after[0] - before[0], gotB = after[1] - before[1], gotUp = after[2] - before[2];
    return { pass: gotA >= sentDown * 0.9 && gotB >= sentDown * 0.9 && gotUp >= sentUp * 0.9, hz, sentDown, gotA, gotB, sentUp, gotUp };
  };
  // 長時間廣播：房主 hz 次/秒 × bytes，持續 ms；clients 各自數收到幾則。busy＝玩家主執行緒很忙＋同時上傳
  const longFlood = async (hz, bytes, ms, clients, busyOn = false) => {
    const tag = 'lf' + Date.now();
    if (busyOn) await Promise.all(clients.map(c => c.evaluate(() => busy(60, 100))));
    const upP = busyOn ? Promise.all(clients.map(c => c.evaluate(([ms]) => flood(8, 800, ms), [ms]))) : null;
    const sent = await host.evaluate(([hz, bytes, ms, tag]) => (async () => { const pad = 'x'.repeat(bytes); let n = 0; const t0 = performance.now(); while (performance.now() - t0 < ms) { if (NET.send({ t: tag, i: n, pad })) n++; await new Promise(r => setTimeout(r, 1000 / hz)); } return n; })(), [hz, bytes, ms, tag]);
    const upSent = upP ? await upP : null;
    await sleep(2000);
    if (busyOn) await Promise.all(clients.map(c => c.evaluate(() => busy(0))));
    const got = await Promise.all(clients.map(c => c.evaluate(t => countT(t), tag)));
    const vias = await Promise.all(clients.map(c => c.evaluate(() => NET.state.via)));
    const brokers = await Promise.all(clients.map(c => c.evaluate(() => NET.state.broker)));
    const upGot = upSent ? await host.evaluate(() => countT('st')) : null;
    return { pass: got.every(g => g >= sent * 0.9), hz, bytes, sec: ms / 1000, sent, got, vias, brokers, upSent, upGotTotal: upGot };
  };
  await step(R, 'stateFlood15', () => floodAt(15));
  await sleep(1500);
  await step(R, 'stateFlood10', () => floodAt(10));
  await sleep(1500);
  await step(R, 'stateFlood5', () => floodAt(5));
  await step(R, 'stall', async () => {   // 玩家主執行緒整個卡住 8 秒（超過 6 秒逾時）→ 不能被當成斷線；就算房主先把他移掉，也要自動重新報到
    const n0 = await a.evaluate(() => LOG.peers.length);
    await a.evaluate(() => { const t = performance.now(); while (performance.now() - t < 8000); });
    await sleep(5000);
    const ev = await a.evaluate(n0 => LOG.peers.slice(n0).map(p => p.event + (p.reason ? ':' + p.reason : '')), n0);
    const stillIn = await waitMs(host, id => NET.state.peers.some(p => p.id === id), ids.a, 8000);
    const hostEv = await host.evaluate(id => LOG.peers.filter(p => p.peer === id).map(p => p.event + (p.reason ? ':' + p.reason : '')).slice(-4), ids.a);
    const tag = 'stl' + Date.now();
    for (let i = 0; i < 5; i++) { await host.evaluate(t => NET.send({ t }), tag); await sleep(150); }
    const got = await waitMs(a, t => countT(t) >= 5, tag, 5000);
    const role = await a.evaluate(() => [NET.state.role, NET.state.via]);
    return { pass: role[0] === 'client' && !ev.includes('closed:timeout') && stillIn != null && got != null, clientEvents: ev, hostEvents: hostEv, clientState: role, recvAfter: got != null };
  });
  await step(R, 'hostStall', async () => {   // 房主主執行緒卡住 10 秒（例如載入森林）→ 玩家只能顯示「連線不穩」，不能斷線、不能換 id；房主回來後廣播照常
    const n0 = await Promise.all([a, b].map(p => p.evaluate(() => LOG.peers.length)));
    await host.evaluate(() => { const t = performance.now(); while (performance.now() - t < 10000); });
    await sleep(4000);
    const ev = await Promise.all([a, b].map((p, i) => p.evaluate(n => LOG.peers.slice(n).map(x => x.event + (x.reason ? ':' + x.reason : '')), n0[i])));
    const tag = 'hst' + Date.now();
    for (let i = 0; i < 5; i++) { await host.evaluate(t => NET.send({ t }), tag); await sleep(150); }
    const got = await Promise.all([a, b].map(p => waitMs(p, t => countT(t) >= 5, tag, 5000)));
    const st = await Promise.all([a, b].map(p => p.evaluate(() => [NET.state.role, NET.state.via, NET.state.id, NET.state.connected])));
    const hostIds = await host.evaluate(() => NET.state.peers.map(p => p.id));
    return { pass: ev.every(e => !e.some(x => x.startsWith('closed'))) && got.every(g => g != null) && st.every(x => x[0] === 'client' && x[3]) && hostIds.includes(ids.a) && hostIds.includes(ids.b), clientEvents: ev, clientState: st };
  });
  if (mode === 'relay') {
    await step(R, 'relayLong6', () => longFlood(6, 1500, 20000, [a, b]));   // 一開始就轉傳：房主每秒 6 次 × 1.5 KB 廣播 20 秒
    await step(R, 'relayLong6Busy', () => longFlood(6, 1500, 20000, [a, b], true));   // 同上，但玩家主執行緒很忙（每 100 ms 卡 60 ms），同時玩家每秒 8 次上傳
  }
  await step(R, 'leaveGraceful', async () => {
    await b.evaluate(() => NET.leave());
    const t = await waitMs(host, id => LOG.peers.some(p => p.event === 'leave' && p.peer === id), ids.b, 10000);
    const reason = await host.evaluate(id => (LOG.peers.find(p => p.event === 'leave' && p.peer === id) || {}).reason, ids.b);
    return { pass: t != null, ms: t, reason };
  });
  await step(R, 'leaveCrash', async () => {   // 第 3 個玩家加入後「當掉」（所有送出都被擋掉，沒機會送 bye）→ 房主要靠心跳逾時發現
    const c = await newPage(mode + '/C');
    const jc = await c.evaluate(([cd, o]) => NET.joinRoom(cd, o), [code, { name: 'C', forceRelay, brokers }]);
    await waitMs(host, id => NET.state.peers.some(p => p.id === id), jc.id, 8000);
    const t0 = Date.now();
    await c.evaluate(() => { window.__dead = true; });   // 不送 bye、心跳也停（像手機當掉或被切到背景）
    const t = await waitMs(host, id => LOG.peers.some(p => p.event === 'leave' && p.peer === id), jc.id, 15000);
    const reason = await host.evaluate(id => (LOG.peers.find(p => p.event === 'leave' && p.peer === id) || {}).reason, jc.id);
    try { await c.close(); } catch (e) { }
    return { pass: t != null, ms: t == null ? null : Date.now() - t0, reason, via: jc.via };
  });
  if (mode === 'direct') await step(R, 'switchToRelay', async () => {   // 直連中途斷掉（房主的 DataChannel 送不出去）→ A 心跳逾時後自動改走轉傳
    await host.evaluate(() => { window.__dcDead = true; });
    const t = await waitMs(a, () => NET.state.via === 'relay' && LOG.peers.some(p => p.event === 'switched'), null, 45000);   // 區網（lan）不因心跳延遲切換，要等 30 秒放棄門檻；非區網 12 秒
    const hostSees = await waitMs(host, id => NET.state.peers.some(p => p.id === id && p.via === 'relay'), ids.a, 5000);
    await a.evaluate(() => NET.send({ t: 'up2' }));
    const up = await waitMs(host, id => LOG.msgs.some(x => x.from === id && x.m.t === 'up2'), ids.a, 5000);
    await host.evaluate(() => { window.__dcDead = false; });
    return { pass: t != null && hostSees != null && up != null, ms: t, hostSeesRelay: hostSees != null, uploadAfter: up != null, broker: await a.evaluate(() => NET.state.broker) };
  });
  if (mode === 'direct' && R.switchToRelay && R.switchToRelay.pass) await step(R, 'afterSwitchBroadcast', () => longFlood(8, 1500, 10000, [a]));   // 切到轉傳後：房主每秒 8 次 × 1.5 KB 廣播 10 秒
  await step(R, 'hostClose', async () => {
    await host.evaluate(() => NET.leave());
    const t = await waitMs(a, () => LOG.peers.some(p => p.event === 'closed'), null, 15000);
    const reason = await a.evaluate(() => (LOG.peers.find(p => p.event === 'closed') || {}).reason);
    return { pass: t != null && reason === 'host-left', ms: t, reason };
  });
  for (const p of [host, a, b]) { try { await p.close(); } catch (e) { } }
  R.pass = Object.values(R).every(v => typeof v !== 'object' || v.pass !== false);
  return R;
}

(async () => {
  const out = { when: new Date().toISOString(), noMdns };
  try {
    browser = await pw.chromium.launch({ args: noMdns ? ['--disable-features=WebRtcHideLocalIpsWithMdns'] : [] });
    ctx = await browser.newContext();
    const modes = (process.argv.find(x => x.startsWith('modes=')) || 'modes=direct,relay,relay-emqx,relay-hivemq').slice(6).split(',');
    for (const m of modes) out[m] = await runMode(m);
  } catch (e) { out.fatal = String(e.stack || e); }
  out.pass = !!(out.direct && out.direct.pass && out.relay && out.relay.pass && out.direct.qr && out.direct.qr.pass);
  out.summary = Object.fromEntries(Object.entries(out).filter(([k, v]) => v && v.mode).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).filter(([kk, vv]) => vv && typeof vv === 'object').map(([kk, vv]) => [kk, vv.pass]))]));
  out.errors = errs.slice(0, 40);
  const s = JSON.stringify(out, null, 2);
  console.log(s);
  try { fs.writeFileSync(path.join(__dirname, 'net-test-results.json'), s); } catch (e) { }
  try { await browser.close(); } catch (e) { }
  srv.close(); process.exit(out.pass ? 0 : 1);
})();
