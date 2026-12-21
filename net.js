// net.js — 連機模式網路層（1～8 人，房主的手機當伺服器＝權威端，其他人只跟房主連）
// 連線方式：先直連（PeerJS／WebRTC DataChannel），8 秒內連不上或中途斷了，自動改走轉傳（公用 MQTT broker，WebSocket）。
// 房主兩種都聽。開源遊戲，沒有做加密／驗證（任何知道房號的人都能進來）。
// 函式庫都從 CDN 動態載入（遊戲平常用不到網路，用到才載）。
//
// 線上格式（內部用，主程式不用管）：
//   { n: 'hello', id, name }        玩家 → 房主：我要加入（直連第一則、轉傳第一則）
//   { n: 'welcome', id, host, list } 房主 → 玩家：加入成功（list＝目前房間名單）
//   { n: 'full' }                   房主 → 玩家：房間滿了
//   { n: 'hb', ts } / { n: 'hbr', ts }  心跳／心跳回覆（玩家用來量來回延遲 state.rtt）
//   { n: 'peers', list }            房主 → 全部：名單有變
//   { n: 'bye' }                    玩家 → 房主：我要離開
//   { n: 'close' }                  房主 → 全部：房間關閉
//   { d: <主程式的訊息> }            主程式資料（建議 { t: '類型', ... }）
// 轉傳 topic：hhs/<房號>/up/<玩家id>（玩家→房主）、hhs/<房號>/down（房主→全部）、hhs/<房號>/to/<玩家id>（房主→某人）

const CDN = {
  peer: 'https://unpkg.com/peerjs@1.5.4/dist/peerjs.min.js',
  mqtt: 'https://unpkg.com/mqtt@5.10.1/dist/mqtt.min.js',
  qr: 'https://unpkg.com/qrcode-generator@1.4.4/qrcode.js',
};
// 玩家照順序試；房主兩個都聽。HiveMQ 放第一：實測 EMQX 公用 broker 每個連線大約只放行 10 則/秒（15 Hz 會掉 3～4 成），HiveMQ 15 Hz 不掉
export const BROKERS = ['wss://broker.hivemq.com:8884/mqtt', 'wss://broker.emqx.io:8084/mqtt'];
const PID = code => 'hhs-room-' + code;
// ICE 設定：STUN 用來穿 NAT（點對點）；TURN 只當最後手段（iceTransportPolicy: 'all' → 瀏覽器會優先選區網 host 候選，不會強制走 TURN）
const ICE_STUN = [{ urls: 'stun:stun.l.google.com:19302' }, { urls: 'stun:stun.cloudflare.com:3478' }];
const ICE_TURN = [{ urls: ['turn:eu-0.turn.peerjs.com:3478', 'turn:us-0.turn.peerjs.com:3478'], username: 'peerjs', credential: 'peerjsp' }];   // PeerJS 公用 TURN（PeerJS 預設也是這組）
let useTurn = true;
const peerOpts = () => ({ debug: 0, config: { iceServers: useTurn ? [...ICE_STUN, ...ICE_TURN] : ICE_STUN, iceTransportPolicy: 'all', sdpSemantics: 'unified-plan' } });

// 判斷直連實際走哪條路（從 getStats() 選中的 candidate pair）：
//   'lan'  ＝雙方都是 host 候選（同網域區網直連），或兩邊位址都是私有／本機位址（Chrome 用 mDNS 隱藏 IP 時，對方的 host 候選常被看成 prflx，但位址是區網 IP）
//   'turn' ＝任一邊是 relay 候選（經 TURN 伺服器）
//   'p2p'  ＝其他（srflx／prflx，經 NAT 穿透的點對點）
// 轉傳（MQTT）固定是 'relay'。
const PRIV = a => !!a && (/\.local$/i.test(a) || /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.|127\.)/.test(a) || /^(fc|fd|fe80:)/i.test(a) || a === '::1');
async function iceRoute(pc) {
  if (!pc || !pc.getStats) return null;
  let st; try { st = await pc.getStats(); } catch (e) { return null; }
  const by = new Map(); st.forEach(r => by.set(r.id, r));
  let pair = null;
  st.forEach(r => { if (!pair && r.type === 'transport' && r.selectedCandidatePairId) pair = by.get(r.selectedCandidatePairId); });
  if (!pair) st.forEach(r => { if (!pair && r.type === 'candidate-pair' && (r.selected || (r.nominated && r.state === 'succeeded'))) pair = r; });
  if (!pair) return null;
  const l = by.get(pair.localCandidateId), r = by.get(pair.remoteCandidateId); if (!l || !r) return null;
  const lt = l.candidateType, rt = r.candidateType, la = l.address || l.ip, ra = r.address || r.ip;
  const path = lt === 'relay' || rt === 'relay' ? 'turn' : ((lt === 'host' && rt === 'host') || (PRIV(la) && PRIV(ra))) ? 'lan' : 'p2p';
  return { path, local: lt, remote: rt, proto: l.protocol, rttMs: pair.currentRoundTripTime != null ? Math.round(pair.currentRoundTripTime * 1000) : null };
}
const connPc = conn => conn && (conn.peerConnection || conn._peerConnection || conn.pc);          // 房主在 PeerJS 上的固定 id
const TOP = code => 'hhs/' + code + '/';
const HB = 2000;            // 心跳間隔
const DEAD = 6000;          // 房主：玩家超過這麼久沒消息＝離開（如果其實還在，會收到 who 自動重新報到）
// 玩家這邊對房主比較有耐心（房主手機載入森林、編譯 shader 時主執行緒可能卡好幾秒，不是真的斷線）：
const LOST = 6000;          // 6 秒沒房主消息：onPeers 'reconnecting'（連線不穩），每 2 秒重新 hello
const SWITCH_AFTER = 12000; // 直連 12 秒都沒消息：改走轉傳
const GIVEUP = 30000;       // 30 秒都沒消息：真的放棄，onPeers 'closed'（reason: 'timeout'）
const DIRECT_WAIT = 8000;   // 直連最多等多久
const RELAY_WAIT = 5000;    // 轉傳：送出 hello 後等 welcome 多久（每個 broker）
const MQ_WAIT = 6000;       // 連上 broker 最多等多久

/** state.path（玩家）／peers[i].path（房主清單）：'lan' 區網直連、'p2p' NAT 穿透點對點、'turn' 經 TURN、'relay' 經 MQTT 轉傳；state.route＝{ path, local, remote, proto, rttMs } 細節 */
export const state = { role: null, code: null, id: null, name: '', via: null, peers: [], rtt: null, connected: false, link: null, path: null, route: null };

/** 統計（除錯用）：tx／rx＝主程式訊息依 t 類型計數；pub／sub＝轉傳實際送出／收到的 MQTT 則數；dc＝直連送出則數；drop＝送不出去的次數 */
export const stats = { tx: {}, rx: {}, pub: 0, sub: 0, dc: 0, drop: 0, pubBytes: 0 };
const cnt = (o, d) => { const t = (d && typeof d === 'object' && d.t) || '?'; o[t] = (o[t] || 0) + 1; };
const msgFns = new Set(), peerFns = new Set();
/** fn(fromId, msg)：房主收到的 fromId＝玩家 id；玩家收到的 fromId 一律是 'host'。回傳取消註冊的函式。 */
export function onMessage(fn) { msgFns.add(fn); return () => msgFns.delete(fn); }
/** fn(list, info)：list＝房間名單（房主在第一個，host: true），info＝{ event, peer?, reason? }。回傳取消註冊的函式。 */
export function onPeers(fn) { peerFns.add(fn); return () => peerFns.delete(fn); }
const emitMsg = (from, d) => { cnt(stats.rx, d); for (const f of msgFns) { try { f(from, d); } catch (e) { console.error('[net] onMessage 錯誤', e); } } };
const emitPeers = info => { const list = state.peers.slice(); for (const f of peerFns) { try { f(list, info); } catch (e) { console.error('[net] onPeers 錯誤', e); } } };

// ---------- 小工具 ----------
const now = () => Date.now();
const rid = () => Math.random().toString(36).slice(2, 8).padEnd(6, '0');
const randCode = () => String(1000 + Math.floor(Math.random() * 9000));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const scripts = {};
function loadScript(url) {
  if (!scripts[url]) scripts[url] = new Promise((res, rej) => {
    const s = document.createElement('script'); s.src = url; s.async = true; s.crossOrigin = 'anonymous';
    s.onload = () => res(); s.onerror = () => { delete scripts[url]; s.remove(); rej(new Error('載入失敗：' + url)); };
    document.head.appendChild(s);
  });
  return scripts[url];
}
const PeerCls = () => window.Peer || (window.peerjs && (window.peerjs.Peer || (window.peerjs.default && window.peerjs.default.Peer)));
const urlParam = k => { try { return new URLSearchParams(location.search).get(k); } catch (e) { return null; } };
const urlRelay = () => urlParam('net') === 'relay';   // 網址加 ?net=relay 可強制只用轉傳（測試用）
/** 網址上的房號（?room=1234），沒有就回 null */
export function roomFromURL() { const r = urlParam('room'); return r && /^\d{4}$/.test(r) ? r : null; }
/** 事先載入函式庫（例如進入連機選單時先載，按下開房時比較快） */
export function preload() { return Promise.allSettled([loadScript(CDN.peer), loadScript(CDN.mqtt), loadScript(CDN.qr)]); }

function parse(buf) { stats.sub++; return parse0(buf); }
function parse0(buf) { try { return JSON.parse(typeof buf === 'string' ? buf : new TextDecoder().decode(buf)); } catch (e) { return null; } }

// 連一個 MQTT broker（玩家用；連上後斷線會自動重連並重新訂閱）
function mqConnect(url, ms = MQ_WAIT) {
  return new Promise((res, rej) => {
    const c = window.mqtt.connect(url, { clientId: 'hhs_' + rid() + rid(), clean: true, connectTimeout: ms, reconnectPeriod: 2000, keepalive: 20, protocolVersion: 4 });
    const m = { url, c, ok: false };
    let done = false;
    const fin = (err) => { if (done) return; done = true; clearTimeout(to); if (err) { c.end(true); rej(err); } else res(m); };
    const to = setTimeout(() => fin(new Error('連不上 ' + url)), ms);
    c.on('connect', () => { m.ok = true; fin(); });
    c.on('close', () => { m.ok = false; });
    c.on('error', e => fin(e || new Error('MQTT 錯誤')));
  });
}
const mqPub = (m, topic, w) => { if (m && m.c && m.c.connected) { const s = JSON.stringify(w); stats.pub++; stats.pubBytes += s.length; m.c.publish(topic, s, { qos: 0 }); return true; } stats.drop++; return false; };

// ======================================================================
// 房主
// ======================================================================
let H = null;   // { code, name, max, peer, mq: [], peers: Map<id, {id,name,via,conn,mq,last,rtt}>, timer, closed }

function hostList() {
  const list = [{ id: 'host', name: H.name, via: 'host', path: 'host', host: true }];
  for (const p of H.peers.values()) list.push({ id: p.id, name: p.name, via: p.via, path: p.via === 'relay' ? 'relay' : (p.path || null), rtt: p.rtt });
  return list;
}
function hostSendTo(p, w, code = H.code) {
  if (p.via === 'direct' && p.conn && p.conn.open) { try { p.conn.send(w); stats.dc++; return true; } catch (e) { return false; } }
  if (p.mq) return mqPub(p.mq, TOP(code) + 'to/' + p.id, w);
  return false;
}
function hostBroadcast(w, always = false) {
  let n = 0; const usedMq = new Set();
  for (const p of H.peers.values()) {
    if (p.via === 'direct' && p.conn && p.conn.open) { try { p.conn.send(w); stats.dc++; n++; } catch (e) { } }
    else if (p.mq) usedMq.add(p.mq);
  }
  for (const m of (always ? H.mq : usedMq)) if (mqPub(m, TOP(H.code) + 'down', w)) n++;
  return n > 0;
}
function hostPeersChanged(info) {
  state.peers = hostList();
  hostBroadcast({ n: 'peers', list: state.peers });
  emitPeers(info);
}
function hostRemove(id, reason) {
  const p = H && H.peers.get(id); if (!p) return;
  H.peers.delete(id);
  if (p.conn && reason !== 'timeout') { try { p.conn.close(); } catch (e) { } }   // 逾時的不關直連：他如果其實還在，下一則訊息會收到 who、重新報到
  hostPeersChanged({ event: 'leave', peer: { id: p.id, name: p.name, via: p.via }, reason });
}
// src＝{ via: 'direct', conn } 或 { via: 'relay', mq, id }
function hostWire(w, src) {
  if (!H || H.closed || !w || typeof w !== 'object') return;
  const id = src.via === 'relay' ? src.id : (src.conn._hhsId || w.id);
  if (w.n === 'hello') {
    if (!w.id || typeof w.id !== 'string') return;
    const pid = src.via === 'relay' ? src.id : w.id;
    let p = H.peers.get(pid);
    if (!p && H.peers.size + 1 >= H.max) { const f = { n: 'full' }; if (src.via === 'direct') { try { src.conn.send(f); } catch (e) { } } else mqPub(src.mq, TOP(H.code) + 'to/' + pid, f); return; }
    const isNew = !p, same = p && p.via === src.via && (src.via === 'relay' ? p.mq === src.mq : p.conn === src.conn);
    if (!p) p = { id: pid, rtt: null };
    p.name = String(w.name || '玩家').slice(0, 24); p.via = src.via; p.last = now();
    if (src.via === 'direct') { if (p.conn && p.conn !== src.conn) { try { p.conn.close(); } catch (e) { } } p.conn = src.conn; src.conn._hhsId = pid; p.mq = null; }
    else { p.mq = src.mq; if (p.conn) { const c = p.conn; p.conn = null; try { c.close(); } catch (e) { } } }
    H.peers.set(pid, p);
    if (src.via === 'direct') setTimeout(() => hostCheckPath(p), 300); else p.path = 'relay';
    hostSendTo(p, { n: 'welcome', id: pid, host: H.name, list: hostList() });
    if (!same) hostPeersChanged({ event: isNew ? 'join' : 'switch', peer: { id: p.id, name: p.name, via: p.via } });   // 同一條通道重新 hello（連線不穩時會重送）就只回 welcome
    return;
  }
  const p = id && H.peers.get(id);
  if (!p) {   // 不認識的人：多半是卡太久被房主判逾時移掉、但其實還在 → 叫他重新 hello（每人 2 秒最多一次）
    if (!id || w.n === 'bye' || H.peers.size + 1 >= H.max) return;
    const k = '_who_' + id, t = now(); if (H[k] && t - H[k] < 2000) return; H[k] = t;
    if (src.via === 'relay') mqPub(src.mq, TOP(H.code) + 'to/' + id, { n: 'who' }); else { try { src.conn.send({ n: 'who' }); } catch (e) { } }
    return;
  }
  // 轉傳來的訊息，但這個人目前登記的是直連 → 不搶通道（直連還在就以直連為主）
  p.last = now();
  if (w.n === 'hb') { if (typeof w.rtt === 'number') p.rtt = w.rtt; hostSendTo(p, { n: 'hbr', ts: w.ts }); return; }
  if (w.n === 'bye') { hostRemove(id, 'bye'); return; }
  if ('d' in w) emitMsg(id, w.d);
}
async function hostCheckPath(p) {
  if (!H || H.peers.get(p.id) !== p || p.via !== 'direct' || !p.conn) return;
  const r = await iceRoute(connPc(p.conn)); if (!r || !H || H.peers.get(p.id) !== p) return;
  p.route = r; if (p.path !== r.path) { p.path = r.path; hostPeersChanged({ event: 'path', peer: { id: p.id, name: p.name, via: p.via, path: p.path } }); }
}
function hostDirectConn(conn) {
  conn.on('data', w => hostWire(w, { via: 'direct', conn }));
  conn.on('close', () => { const id = conn._hhsId, p = id && H && H.peers.get(id); if (p && p.conn === conn) p.conn = null; });   // 不馬上踢：等心跳逾時（玩家可能正在改走轉傳）
  conn.on('error', () => { });
}
function openHostPeer(h, code) {
  return new Promise(res => {
    const P = PeerCls(); if (!P) return res('fail');
    let settled = false;
    const peer = new P(PID(code), peerOpts());
    // 連機修正 #16：開房途中被取消（「開房中…」時又按了加入／離開，H 已經是 null 或換成別場）→ 不可以再寫 H.peer（以前丟例外、開房卡住、房號佔著不放），把這個 peer 收掉
    const fin = r => { if (settled) return; settled = true; clearTimeout(to); if (r === 'ok' && (h.closed || H !== h)) r = 'fail'; if (r !== 'ok') { try { peer.destroy(); } catch (e) { } } else h.peer = peer; res(r); };
    const to = setTimeout(() => fin('fail'), DIRECT_WAIT);
    peer.on('open', () => fin('ok'));
    peer.on('error', e => { if (!settled) fin(e && e.type === 'unavailable-id' ? 'taken' : 'fail'); else console.warn('[net] PeerJS 錯誤', e && e.type); });
    peer.on('connection', conn => { if (H === h && !h.closed) hostDirectConn(conn); });
    peer.on('disconnected', () => { setTimeout(() => { if (H === h && !h.closed && h.peer === peer && !peer.destroyed) { try { peer.reconnect(); } catch (e) { } } }, 1500); });   // 跟配對伺服器斷了（例如手機切背景）→ 重連；已經連上的玩家不受影響
  });
}
// 轉傳模式下檢查房號有沒有人用（聽 2.5 秒 down 頻道，房主每 2 秒會送心跳）
async function relayCodeBusy(h, code) {   // 連機修正 #16：用這次開房自己的 h（H 可能已經被取消）
  const ms = h.mq.filter(m => m.ok); if (!ms.length) return false;
  let busy = false; const t = TOP(code) + 'down';
  const fns = ms.map(m => { const f = (topic) => { if (topic === t) busy = true; }; m.c.on('message', f); m.c.subscribe(t); return f; });
  await sleep(2500);
  ms.forEach((m, i) => { m.c.removeListener('message', fns[i]); m.c.unsubscribe(t); });
  return busy;
}
function hostMqSetup(m) {
  const sub = () => { if (H && H.code && m.c.connected) m.c.subscribe(TOP(H.code) + 'up/+'); };
  m.sub = sub;
  m.c.on('connect', sub);
  m.c.on('message', (topic, buf) => {
    if (!H || !H.code) return;
    const pre = TOP(H.code) + 'up/'; if (!topic.startsWith(pre)) return;
    const id = topic.slice(pre.length); if (!id || id.includes('/')) return;
    hostWire(parse(buf), { via: 'relay', mq: m, id });
  });
}

/**
 * 開房。回傳 { code, link, direct, relay }（direct／relay＝該通道是否可用）
 * 選項：name 房主名字、maxPlayers 含房主最多幾人（預設 8）、forceRelay 只用轉傳、brokers 換 broker 清單、baseUrl 分享連結的網址（預設目前頁面）
 */
export async function hostRoom({ name = '房主', maxPlayers = 8, forceRelay = urlRelay(), brokers = BROKERS, baseUrl, turn = true } = {}) {
  useTurn = turn !== false;
  if (state.role) leave();
  const h = H = { code: null, name: String(name).slice(0, 24), max: Math.max(2, Math.min(8, maxPlayers | 0 || 8)), peer: null, mq: [], peers: new Map(), timer: null, closed: false };
  Object.assign(state, { role: 'host', code: null, id: 'host', name: h.name, via: 'host', peers: [], rtt: null, connected: false, link: null, path: null, route: null });
  // 1. 轉傳：所有 broker 一起連（連不上的在背景繼續重試，之後連上了也會開始聽）
  const mqP = loadScript(CDN.mqtt).then(() => h.closed ? null /* 連機修正 #16：已取消就不再連 broker（不然連線沒人收） */ : Promise.all(brokers.map(u => {
    const m = { url: u, ok: false, c: window.mqtt.connect(u, { clientId: 'hhs_' + rid() + rid(), clean: true, connectTimeout: MQ_WAIT, reconnectPeriod: 3000, keepalive: 20, protocolVersion: 4 }) };
    m.c.on('close', () => { m.ok = false; }); m.c.on('error', () => { });
    h.mq.push(m); hostMqSetup(m);
    return new Promise(r => { const to = setTimeout(r, MQ_WAIT); m.c.on('connect', () => { m.ok = true; clearTimeout(to); r(); }); });
  }))).catch(e => console.warn('[net] 轉傳不能用：', e.message));
  // 2. 直連：在 PeerJS 配對伺服器註冊 hhs-room-<房號>，撞號就換
  let code = null;
  if (!forceRelay) {
    try {
      await loadScript(CDN.peer);
      for (let i = 0; i < 10 && !code && !h.closed; i++) { const c = randCode(), r = await openHostPeer(h, c); if (r === 'ok') code = c; else if (r === 'fail') break; }
    } catch (e) { console.warn('[net] 直連不能用：', e.message); }
  }
  await mqP;
  if (h.closed) throw new Error('已取消');
  const relayOk = h.mq.some(m => m.ok);
  if (!code) {
    if (!relayOk) { if (H === h) leave(); throw new Error('連不上配對伺服器，也連不上轉傳伺服器（請檢查網路）'); }
    for (let i = 0; i < 6 && !code && !h.closed; i++) { const c = randCode(); if (!(await relayCodeBusy(h, c))) code = c; }
    if (!code && !h.closed) { if (H === h) leave(); throw new Error('找不到空的房號'); }
  }
  if (h.closed || H !== h) throw new Error('已取消');   // 連機修正 #16：找房號的途中被取消 → 不可以再改 state（那已經是別場的狀態）
  h.code = code; state.code = code; state.connected = true;
  h.mq.forEach(m => m.sub());
  state.peers = hostList();
  let tick = now();
  h.timer = setInterval(() => {
    if (!H || H !== h) return;
    hostBroadcast({ n: 'hb', ts: now() }, true);   // 轉傳的 down 頻道一律送（別的房主用來檢查撞號）
    const t = now(), stalled = t - tick > HB * 2; tick = t;
    // 自己的主執行緒剛卡住（計時器晚到）：排隊中的訊息還沒處理，這一輪不判斷逾時，給大家重新算一次時間
    if (stalled) { for (const p of h.peers.values()) p.last = Math.max(p.last, t - HB); return; }
    if ((h.nTick = (h.nTick || 0) + 1) % 5 === 0) for (const p of h.peers.values()) if (p.via === 'direct') hostCheckPath(p);   // 每 10 秒重新確認路徑（可能換 candidate pair）
    for (const p of [...h.peers.values()]) if (t - p.last > DEAD) hostRemove(p.id, 'timeout');
  }, HB);
  let base = baseUrl;
  if (!base) { try { base = (globalThis.DESKTOP_APP && globalThis.DESKTOP_APP.webUrl) || (location.origin + location.pathname); } catch (e) { base = ''; } }   // 電腦下載版（desktop/）：連結給網頁版的網址
  state.link = base + '?room=' + code;
  emitPeers({ event: 'open' });
  return { code, link: state.link, direct: !!h.peer, relay: relayOk };
}

// ======================================================================
// 玩家
// ======================================================================
let C = null;   // { code, id, name, via, peer, conn, mq, last, timer, wait, closed, switching, forceRelay, brokers }

function clientWire(c, w) {
  if (C !== c || c.closed || !w || typeof w !== 'object') return;
  c.last = now();
  if (c.unstable && !c.switching) { c.unstable = false; state.connected = true; emitPeers({ event: 'recovered' }); }
  switch (w.n) {
    case 'welcome': state.peers = Array.isArray(w.list) ? w.list : []; if (c.wait) { const r = c.wait.res; c.wait = null; r(); } return;
    case 'full': if (c.wait) { const r = c.wait.rej; c.wait = null; c.full = true; r(new Error('房間已滿')); } return;
    case 'hb': return;
    case 'hbr': if (typeof w.ts === 'number') state.rtt = now() - w.ts; return;
    case 'peers': if (Array.isArray(w.list)) { state.peers = w.list; emitPeers({ event: 'update' }); } return;
    case 'close': clientClose(c, 'host-left'); return;
    case 'who': if (!c.wait) clientRaw(c, { n: 'hello', id: c.id, name: c.name }); return;   // 房主不認得我了（我卡太久被判離開）→ 重新報到，id 不變
  }
  if ('d' in w) emitMsg('host', w.d);
}
function clientRaw(c, w) {
  if (c.via === 'direct' && c.conn && c.conn.open) { try { c.conn.send(w); stats.dc++; return true; } catch (e) { return false; } }
  if (c.via === 'relay' && c.mq) return mqPub(c.mq, TOP(c.code) + 'up/' + c.id, w);
  return false;
}
function waitWelcome(c, ms) {
  return new Promise((res, rej) => {
    const to = setTimeout(() => { if (c.wait && c.wait.res === ok) c.wait = null; rej(new Error('房主沒回應')); }, ms);
    const ok = () => { clearTimeout(to); res(); };
    c.wait = { res: ok, rej: e => { clearTimeout(to); rej(e); } };
  });
}
function dropDirect(c) {
  const { conn, peer } = c; c.conn = null; c.peer = null;
  if (conn) { try { conn.close(); } catch (e) { } }
  if (peer) { try { peer.destroy(); } catch (e) { } }
}
function dropRelay(c) { const m = c.mq; c.mq = null; if (m) { try { m.c.end(true); } catch (e) { } } }

async function clientDirect(c) {
  await loadScript(CDN.peer);
  const P = PeerCls(); if (!P) throw new Error('PeerJS 沒載入');
  const welcome = waitWelcome(c, DIRECT_WAIT);
  welcome.catch(() => { });
  const opened = new Promise((res, rej) => {
    const peer = c.peer = new P(peerOpts());
    peer.on('error', e => { const err = new Error('直連錯誤：' + (e && e.type || e)); if (c.wait) c.wait.rej(err); rej(err); });
    peer.on('open', () => {
      const conn = c.conn = peer.connect(PID(c.code), { serialization: 'json', reliable: true });
      conn.on('open', () => { try { conn.send({ n: 'hello', id: c.id, name: c.name }); } catch (e) { } res(); });
      conn.on('data', w => { if (c.conn === conn) clientWire(c, w); });
      conn.on('close', () => { if (c.conn === conn && c.via === 'direct') clientLost(c, 'direct-close'); });
      conn.on('error', () => { });
    });
  });
  opened.catch(() => { });
  await Promise.race([opened, welcome]);   // 配對伺服器連不上時 opened 會一直不回，靠 welcome 的 8 秒逾時
  await welcome;
  c.via = 'direct';
  await clientCheckPath(c, true);
  setTimeout(() => clientCheckPath(c), 2000);   // 剛連上時選中的 pair 可能還會換，2 秒後再確認一次
}
async function clientCheckPath(c, quiet = false) {
  if (C !== c || c.closed || c.via !== 'direct' || !c.conn) return;
  const r = await iceRoute(connPc(c.conn)); if (!r || C !== c || c.via !== 'direct') return;
  state.route = r; if (state.path !== r.path) { state.path = r.path; if (!quiet) emitPeers({ event: 'path' }); }
}
async function clientRelay(c) {
  await loadScript(CDN.mqtt);
  let last = null;
  for (const url of c.brokers) {
    if (c.closed) throw new Error('已取消');
    let m;
    try { m = await mqConnect(url); } catch (e) { last = e; continue; }
    const t = TOP(c.code);
    m.c.on('message', (topic, buf) => { if (c.mq === m && (topic === t + 'down' || topic === t + 'to/' + c.id)) clientWire(c, parse(buf)); });
    c.mq = m;
    const welcome = waitWelcome(c, RELAY_WAIT);
    welcome.catch(() => { });
    m.c.subscribe([t + 'down', t + 'to/' + c.id], { qos: 0 }, () => mqPub(m, t + 'up/' + c.id, { n: 'hello', id: c.id, name: c.name }));
    try { await welcome; c.via = 'relay'; state.broker = url; state.path = 'relay'; state.route = null; return; }
    catch (e) { last = e; dropRelay(c); if (c.full) throw e; }
  }
  throw last || new Error('轉傳失敗');
}
async function clientLost(c, reason) {
  if (C !== c || c.closed || c.switching) return;
  if (c.via === 'direct') {   // 直連斷了 → 改走轉傳；轉傳一時連不上就一直重試，直到 30 秒都沒房主消息
    c.switching = true; c.via = null; dropDirect(c); state.connected = false; state.via = null;
    if (!c.unstable) emitPeers({ event: 'reconnecting', reason });
    c.unstable = false;
    while (C === c && !c.closed) {
      try { await clientRelay(c); c.switching = false; c.last = now(); state.via = 'relay'; state.connected = true; emitPeers({ event: 'switched', reason }); return; }
      catch (e) { if (c.full || now() - c.last > GIVEUP) break; await sleep(2000); }
    }
    c.switching = false; clientClose(c, reason);
    return;
  }
  clientClose(c, reason);
}
function clientClose(c, reason) {
  if (c.closed) return;
  c.closed = true; clearInterval(c.timer);
  dropDirect(c); dropRelay(c);
  if (C === c) { C = null; Object.assign(state, { role: null, code: null, id: null, via: null, peers: [], rtt: null, connected: false, link: null, path: null, route: null }); emitPeers({ event: 'closed', reason }); }
}

/**
 * 加入房間。回傳 { id, via: 'direct' | 'relay' }；失敗會 throw（房號格式錯、房間已滿、找不到房主）
 * 選項：name 名字、forceRelay 只用轉傳、brokers 換 broker 清單、id 重連時沿用原本的玩家 id
 */
export async function joinRoom(code, { name = '玩家', forceRelay = urlRelay(), brokers = BROKERS, turn = true, id = null } = {}) {
  useTurn = turn !== false;
  code = String(code || '').trim();
  if (!/^\d{4}$/.test(code)) throw new Error('房號要是 4 位數字');
  if (state.role) leave();
  const c = C = { code, id: typeof id === 'string' && /^[a-z0-9]{6}$/.test(id) ? id : rid() /* 連機修正：重連可以帶原本的 id（房主那邊還是同一個人，不會多一個舊人形） */, name: String(name).slice(0, 24), via: null, peer: null, conn: null, mq: null, last: now(), timer: null, wait: null, closed: false, switching: false, forceRelay, brokers, full: false };
  Object.assign(state, { role: 'client', code, id: c.id, name: c.name, via: null, peers: [], rtt: null, connected: false, link: null, path: null, route: null });
  const why = [];
  let ok = false;
  if (!forceRelay) {
    try { await clientDirect(c); ok = true; }
    catch (e) { why.push(e.message); dropDirect(c); }
  }
  if (!ok && !c.full && !c.closed) {
    try { await clientRelay(c); ok = true; }
    catch (e) { why.push('轉傳：' + e.message); }
  }
  if (!ok || c.closed) {
    const full = c.full; if (c.closed) { dropDirect(c); dropRelay(c); }   // 連機修正：加入途中被取消（c 已關）→ 途中才建好的連線也要收掉
    clientClose(c, 'join-failed');
    throw new Error(full ? '房間已滿' : '加入失敗（' + why.join('；') + '）');
  }
  c.last = now(); state.via = c.via; state.connected = true;
  let tick = now();
  c.timer = setInterval(() => {
    if (C !== c || c.closed) return;
    const t = now(), stalled = t - tick > HB * 2; tick = t;
    if (c.switching) return;
    // 自己的主執行緒剛卡住（例如載入森林、編譯 shader）：先送心跳、不判斷逾時（收到的訊息還在排隊，不是房主不見了）
    if (stalled) c.last = Math.max(c.last, t - HB);
    const quiet = t - c.last;
    if (quiet > GIVEUP) { if (c.via === 'direct' && state.path === 'lan') clientLost(c, 'timeout'); else clientClose(c, 'timeout'); return; }   // 區網：最後還是試一次轉傳
    if (quiet > LOST) {   // 房主沒消息：先標成連線不穩、重新報到；直連太久沒回就改走轉傳
      if (!c.unstable) { c.unstable = true; state.connected = false; emitPeers({ event: 'reconnecting', reason: 'timeout' }); }
      // 區網直連（lan）不因為心跳延遲切轉傳（區網比外面快很多；真的斷了 DataChannel 會 close，那時才切）
      if (c.via === 'direct' && quiet > SWITCH_AFTER && state.path !== 'lan') { clientLost(c, 'timeout'); return; }
      clientRaw(c, { n: 'hello', id: c.id, name: c.name });
      return;
    }
    clientRaw(c, { n: 'hb', ts: now(), rtt: state.rtt });
    if ((c.nTick = (c.nTick || 0) + 1) % 5 === 0) clientCheckPath(c);   // 每 10 秒重新確認路徑
  }, HB);
  emitPeers({ event: 'connected' });
  return { id: c.id, via: c.via };
}

// ======================================================================
// 共用
// ======================================================================
/**
 * 送訊息。msg 要可以 JSON 化，建議 { t: '類型', ... }，越小越好（建議 < 4 KB）。
 * 房主：to＝'all'（預設，送給所有玩家）或某個玩家 id。玩家：一律送給房主（to 忽略）。
 * 回傳 true＝有送出去（不保證對方收到；轉傳是 QoS 0）。
 */
export function send(msg, to = 'all') {
  const w = { d: msg }; cnt(stats.tx, msg);
  if (state.role === 'host' && H && H.code) {
    if (to === 'all' || to == null) return hostBroadcast(w);
    const p = H.peers.get(to); return p ? hostSendTo(p, w) : false;
  }
  if (state.role === 'client' && C && !C.switching) return clientRaw(C, w);
  return false;
}

/** 離開。房主離開＝關房間（玩家會收到 onPeers 的 event: 'closed', reason: 'host-left'） */
export function leave() {
  if (H) {
    const h = H; H = null; h.closed = true; clearInterval(h.timer);
    if (h.code) { const w = { n: 'close' }; for (const p of h.peers.values()) hostSendTo(p, w, h.code); for (const m of h.mq) mqPub(m, TOP(h.code) + 'down', w); }
    setTimeout(() => {   // 等一下讓 close 訊息送出去再斷
      for (const p of h.peers.values()) if (p.conn) { try { p.conn.close(); } catch (e) { } }
      if (h.peer) { try { h.peer.destroy(); } catch (e) { } }
      for (const m of h.mq) { try { m.c.end(); } catch (e) { } }
    }, 300);
    Object.assign(state, { role: null, code: null, id: null, via: null, peers: [], rtt: null, connected: false, link: null, path: null, route: null });
    emitPeers({ event: 'closed', reason: 'left' });
  }
  if (C) {
    const c = C;
    if (c.via) clientRaw(c, { n: 'bye' });
    const conn = c.conn, peer = c.peer, mq = c.mq; c.conn = c.peer = c.mq = null;   // 晚一點才真的斷，bye 才送得出去
    c.closed = true; clearInterval(c.timer); C = null;
    setTimeout(() => { if (conn) { try { conn.close(); } catch (e) { } } if (peer) { try { peer.destroy(); } catch (e) { } } if (mq) { try { mq.c.end(); } catch (e) { } } }, 300);
    Object.assign(state, { role: null, code: null, id: null, via: null, peers: [], rtt: null, connected: false, link: null, path: null, route: null });
    emitPeers({ event: 'closed', reason: 'left' });
  }
}

/** 產生 QR code 圖片網址（data:image/gif），size＝大約的邊長像素。要先載入函式庫，所以是 async。 */
export async function qrDataURL(text, size = 256) {
  await loadScript(CDN.qr);
  const q = window.qrcode(0, 'M');
  q.addData(String(text)); q.make();
  const n = q.getModuleCount(), margin = 2, cell = Math.max(1, Math.floor(size / (n + margin * 2)));
  return q.createDataURL(cell, cell * margin);
}

// 關掉分頁／離開頁面時盡量通知對方
try { window.addEventListener('pagehide', () => { if (state.role) leave(); }); } catch (e) { }
