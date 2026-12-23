// fx3d/aura5/core.js — 法印、疊陣、結界、護罩、劍氣、飛劍拖尾、組合技附屬元素的新版（2026-12-23，使用者：「不要吵我直接接上」）
// 做法：符文圖樣、範圍圈、飛劍模型都留原本的（使用者以前選定），元素的部分換成跟 orb5／area5／storm5 同一套立體材質；每系只用自己的顏色
// wrap(名稱, 原模組) → 換掉該換的 create*，其他照舊；介面、尺寸、時間都跟原模組一樣
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { KIT as K } from '../orb5/core.js';
import { KIT2 as A } from '../area5/core.js';
import { KIT3 as F } from '../fuse5/core.js';
const V3 = THREE.Vector3, { run, R_, S_, FLAME_F } = A, { PLACE, CURVE, INST_V } = F, B = 'f', f2 = x => (+x).toFixed(3);
const LN = [0, 1, 2, 3, 4].map(e => K.LINE_F(e, 1.1, .5)), BLT = K.LINE_F(2, 1.15, .75);
const uni = h => h.obj.children[0].material.uniforms, sst = (a, b, x) => { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
const order = (h, o) => h.obj.traverse(m => { if (m.isMesh) m.renderOrder += o; });

// ───── 圍一圈的元素（法印、結界共用）：XY 平面、半徑 R、+Z 朝外；span＝圍多少（π＝只有遠半圈的矮牆）、up＝往 +Z 長多高、out＝往外張多少、k＝粗細
function rim(el, n, { R = .485, span = 6.2832, up = .14, out = .08, k = 1, ph = 0 }) {
  const q = `(aId+${f2(ph)}+(r-.5)*.5)/${n}.*${f2(span)}`, P = `vec3 u=vec3(cos(q),sin(q),0.),Z=vec3(0.,0.,1.);`, full = span > 6;
  if (el === 0) return [R_(B, n, 12, CURVE(`float q=${q}+s*.25*sin(aId*5.+uT*4.); ${P} float H=(.65+.6*r2)*(.85+.15*sin(uT*7.+aId*3.)); w=${f2(.066 * k)}*(.8+.5*r3)*(1.-.4*s); a=uH; return u*(${f2(R - .02)}+s*${f2(out)}*H)+Z*s*${f2(up)}*H*uH;`), FLAME_F, 2)];
  if (el === 1) return [S_(B, 'cry', n, PLACE(`float q=${q}; ${P} float b=step(.6,r2),L=${f2(up * .62)}*(.55+.45*r3+.45*b)*uH; o=u*${f2(R)}; d=normalize(u*${f2(out + .001)}*(.4+1.2*r)+Z*${f2(up)}+vec3(-u.y,u.x,0.)*(r3-.5)*${f2(up * .5)}); S=vec3(L*.30,L,L*.30); an=r*6.;`), K.ICE_F, 2)];
  if (el === 2) return [R_(B, n, 16, CURVE(`float fr=floor(uT*16.+r*4.)*3.7,rs=step(aId,${f2(n * .6)}); float q0=${q},q=q0+s*rs*${f2(full ? 1.1 : .6)}; ${full ? '' : `q=min(q,${f2(span)});`} ${P} a=uH*(.45+.55*step(.3,h1(aId+floor(uT*22.)))); w=${f2(.020 * k)}*(.7+.6*h1(aId+fr))*(1.-.6*s*(1.-rs)); float h=mix(s*${f2(up)}*(.6+.6*r2),${f2(up)}*(.15+.7*r3),rs); return u*(${f2(R)}+${f2(out)}*s*(1.-rs))+Z*h+jg(s,aId,${f2(.055 * k)},fr,6.)*sin(3.1416*min(1.,s+.05));`), BLT, 4)];
  if (el === 3) return [R_(B, n, 24, CURVE(`float bl=step(aId,2.5),L=mix(.7+.7*r,1.6,bl); float q=${full ? 'aId*2.39996+s*L-uT*(2.2+1.4*r)' : `fract(r2+uT*(.10+.08*r))*${f2(span + .8)}-.8+s*L`}; ${full ? '' : `float en=smoothstep(-.02,.15,q)*(1.-smoothstep(${f2(span - .15)},${f2(span + .02)},q)); q=clamp(q,0.,${f2(span)});`} ${P} w=${full ? '' : 'en*'}${f2(.012 * k)}*(.5+r2+1.6*bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.6))),.8); a=uH; return u*(${f2(R)}+${f2(out)}*(r3-.2))+Z*${f2(up)}*(.08+.85*r3);`), K.GUST_F, 3)];
  return [S_(B, 'sto1', n, PLACE(`float q=${q}${full ? '+uT*.35' : ''}; ${P} float b=step(.45,r2),z=${f2(up * .34)}*(.35+.30*r3+.45*b)*uH; o=u*(${f2(R)}+${f2(out)}*(r-.3))+Z*(${full ? `${f2(up * .25)}*(1.+.5*sin(uT*2.+aId))` : `z*.6+${f2(up * .42)}*(1.-b)*(.8+.2*sin(uT*2.+aId*2.))`}); d=normalize(Z+sdir(aId)*.35); S=vec3(z,z*${full ? '1.' : '(1.+.9*b)'},z); an=r*6.${full ? '+uT*1.5' : ''};`), K.ROCK_F, 1, true)];
}
const RN = [[44, 24], [20, 12], [12, 8], [14, 9], [16, 10]];

// ───── 掌心法印：符文三層照舊，外圈原本的細絲、光點換成立體元素
const palm = base => (o = {}) => {
  const b = base(o), e = typeof o.el === 'number' ? o.el : 5, e2 = typeof o.el2 === 'number' ? o.el2 : e; if (!b || e > 4 || e < 0) return b;
  const mix = e2 !== e && e2 >= 0 && e2 < 5, n = x => { const c = RN[x][o.mobile ? 1 : 0]; return mix ? Math.ceil(c * .6) : c; }, opt = { up: .17, out: .09 };
  const h = run(1e9, [...rim(e, n(e), opt), ...(mix ? rim(e2, n(e2), { ...opt, R: .40, up: .13, out: .03, ph: .5 }) : [])], { ...o, scale: 1 }), U = uni(h), obj = new THREE.Group(), old = b.obj.children.slice(3); for (const m of h.obj.children) m.userData.cfR = .6; obj.add(b.obj, h.obj); order(h, 3);
  return { obj, update(t, dt, s = {}) { const r = b.update(t, dt, s); for (const m of old) m.visible = false; h.update(t); U.uH.value = sst(.05, .35, t) * (s.fade ?? 1); return r; }, dispose() { for (const m of old) m.visible = true; b.dispose(); h.dispose(); obj.removeFromParent(); } };
};
// ───── 連印疊陣的一圈：同一張符文圖，從一片平面改成有厚度的圓環（前後兩面＋內外側壁），一個 draw call
let BAND = null;
const band = () => BAND || (BAND = (() => { const N = 72, r0 = .408, r1 = .494, z = .016, p = [], uv = [], ix = [], add = (r, zz, a, ur) => { const c = Math.cos(a), s = Math.sin(a); p.push(c * r, s * r, zz); uv.push(.5 + c * ur, .5 + s * ur); return p.length / 3 - 1; };
  const ring = (ra, za, ua, rb, zb, ub) => { for (let i = 0; i < N; i++) { const a = i / N * 6.28318, b = (i + 1) / N * 6.28318, q = [add(ra, za, a, ua), add(rb, zb, a, ub), add(rb, zb, b, ub), add(ra, za, b, ua)]; ix.push(q[0], q[1], q[2], q[0], q[2], q[3]); } };
  ring(r0, -z, r0, r1, -z, r1); ring(r1, -z, .484, r1, z, .484); ring(r0, -z, .42, r0, z, .42); ring(r0, z, r0, r1, z, r1);
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute('normal', new THREE.Float32BufferAttribute(p.map((_, i) => i % 3 === 2 ? 1 : 0), 3)); g.setIndex(ix); return g; })());
const stack = base => o => { const r = base(o); r.obj.geometry = band(); r.obj.material.side = THREE.DoubleSide; return r; };
// ───── 結界：符文三層照舊；外圈的圍欄換成新版（森林＝遠半圈的矮牆，不擋近處視線）
const ward = base => (o = {}) => {
  const b = base(o), el = o.el ?? 5; if (!b || el > 4 || el < 0) return b;
  const g = !!o.ground, arc = g && !!o.arc, c = RN[el][o.mobile ? 1 : 0], n = Math.round(c * (arc ? 1.15 : 1.5));
  const h = run(1e9, rim(el, n, g ? { R: .5, span: arc ? 3.1416 : 6.2832, up: .36, out: .05, k: 1.9 } : { R: .49, up: .14, out: .14, k: 1.3 }), { ...o, scale: 1 }), U = uni(h), obj = new THREE.Group(), old = b.obj.children.slice(3); for (const m of h.obj.children) m.userData.cfR = .6; obj.add(b.obj, h.obj); order(h, (o.order ?? 33) + 1);
  return { obj, ring: b.ring, star: b.star, inner: b.inner, update(t, age, fade, dt) { b.update(t, age, fade, dt); for (const m of old) m.visible = false; h.update(t); U.uH.value = sst(.25, .6, age) * fade; h.obj.visible = U.uH.value > .004; }, dispose() { for (const m of old) m.visible = true; b.dispose(); h.dispose(); obj.removeFromParent(); } };
};
// ───── 落地半球：地面的範圍環、痕跡照舊（標出打到的範圍）；罩子從一片薄殼換成元素自己的立體骨架
const HS = 'vec3 hs(float q,float e){ return vec3(cos(q)*cos(e),sin(e),sin(q)*cos(e)); }', hc = c => CURVE(c).replace('vec3 curve', HS + ' vec3 curve'), hp = c => PLACE(c).replace('void place', HS + ' void place');
const DOME = [
  p => [R_(B, p(84, 44), 12, hc(`float ph=pow(fract(r2+uT*(.7+.4*r)),1.5),q=aId*2.39996+s*.5+uT*.8,e=ph*1.05-.06+s*(.36+.2*r); w=(.10+.08*r3)*(1.-.4*s)*(1.-.35*ph); a=uH*(1.-smoothstep(.70,1.,ph)); return hs(q,min(e,1.5));`), FLAME_F, 2)],
  p => [S_(B, 'cry', p(30, 18), hp(`float q=(aId+.5*r)/${p(30, 18)}.*6.2832,L=(.22+.22*r2)*uH; o=hs(q,.02); d=normalize(vec3(-cos(q)*.25,1.,-sin(q)*.25)+sdir(aId)*.25); S=vec3(L*.30,L,L*.30); an=r*6.;`), K.ICE_F, 2), S_(B, 'cry', p(44, 22), hp(`float k=(aId+.5)/${p(44, 22)}.,e=asin(.12+.86*k),q=aId*2.39996; vec3 c=hs(q,e); o=c; d=normalize(c+sdir(aId)*.5); float L=(.08+.10*r2)*uH; S=vec3(L*.34,L,L*.34); an=r*6.;`), K.ICE_F, 2), R_(B, p(12, 7), 20, hc(`float q=aId*2.39996+s*1.8+uT*.4,e=.15+1.1*r2; w=.06*sin(3.1416*s); a=.8*uH; return hs(q,e);`), K.CHILL_F, 1)],
  p => [R_(B, p(30, 16), 22, hc(`float fr=floor(uT*15.+r*4.)*3.7,m=step(aId,${p('13.5', '7.5')}),q=aId*mix(2.39996,.4488,m)+(h1(aId+fr)-.5)*.3; float e=mix(1.3*h1(aId+fr+2.)+s*.05,s*1.5,m); q+=s*.7*(1.-m); w=mix(.030,.052,m)*(.6+.7*h1(aId+fr))*(1.-.5*s); a=uH*(.4+.6*step(.35,h1(aId+floor(uT*20.)))); return hs(q,min(e,1.55))+jg(s,aId,.10,fr,7.)*sin(3.1416*min(1.,s+.03));`), BLT, 4)],
  p => [R_(B, p(46, 26), 26, hc(`float bl=step(aId,5.5),e=asin(clamp(mix(r2*.96,.06+.17*aId,bl),0.,.97)),q=aId*2.39996+s*mix(1.+1.1*r,2.1,bl)-uT*mix(3.+2.*r,4.,bl); w=mix(.008+.014*r*r,.060,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=uH; return hs(q,e+.10*s);`), K.GUST_F, 3)],
  p => [S_(B, 'sto1', p(26, 14), hp(`float q=(aId+.5*r)/${p(26, 14)}.*6.2832,z=(.075+.095*r2)*uH; o=hs(q,.03+.05*r3); d=normalize(vec3(0.,1.,0.)+sdir(aId)*.4); S=vec3(z,z*1.3,z); an=r*6.;`), K.ROCK_F, 1, true), S_(B, 'sto1', p(44, 22), hp(`float k=(aId+.5)/${p(44, 22)}.,e=asin(.10+.86*k),q=aId*2.39996+uT*.5; o=hs(q,e); d=sdir(aId+20.); S=vec3((.030+.065*r2*r2)*uH); an=uT*(1.+2.*r);`), K.ROCK_F, 1, true), R_(B, p(26, 14), 14, hc(`float e=asin(r2*.95),q=aId*2.39996+s*(.6+.6*r)+uT*(1.+r); w=(.010+.034*r3*r3)*sin(3.1416*s); a=uH*.9; return hs(q,e);`), K.GRIT_F, 2)],
];
const dome = base => (o = {}) => {
  const b = base(o), el = Math.round(o.el ?? 5); if (!b || !(el >= 0 && el < 5)) return b;
  const L = Math.min(1, Math.max(.5, o.linger ?? .8)), h = run(1e9, DOME[el]((a, c) => o.mobile ? c : a), { ...o, scale: 1 }), U = uni(h), obj = new THREE.Group(), sh = b.obj.children.slice(1, 3); obj.add(b.obj, h.obj); let age = 0;
  return { obj, update(t, dt) { age += Math.max(0, dt || 0); const r = b.update(t, dt); for (const m of sh) m.visible = false; b.obj.renderOrder = h.obj.renderOrder = obj.renderOrder; h.obj.scale.copy(b.obj.scale); h.update(t); U.uH.value = sst(0, .14, age) * (1 - sst(.12 + L, .37 + L, age)); return r; }, dispose() { b.dispose(); h.dispose(); obj.removeFromParent(); } };
};
// ───── 劍氣：立體的新月（刃＋元素往後拖），沿 dir 飛；突刺＝紡錘。尺寸同原模組（弧半徑 0.66、張角 ±1.12、原點＝刃緣中點、+Z＝前進）
const CR = 'vec3 cr(float x,float b){ float A=x*1.12,W=.21*pow(max(0.,1.-x*x),.6),R=.66-W*b; return vec3(sin(A)*R,.12*(1.-cos(A))/.5644,cos(A)*R-.66); }', cc = c => CURVE(c).replace('vec3 curve', CR + ' vec3 curve'), cp = c => PLACE(c).replace('void place', CR + ' void place');
const EDGE = (el, w) => R_(B, 3, 30, cc(`float x=s*2.-1.; w=${f2(w)}*pow(max(0.,1.-x*x),.7)*(1.-.28*aId); a=uH*(1.-.22*aId); return cr(x,.12+.42*aId);`), el === 3 ? K.GUST_F : el === 4 ? K.GRIT_F : K.LINE_F(el, 1.15, .6), 3);
const SLASH = [
  p => [EDGE(0, .105), R_(B, p(44, 24), 12, cc(`float x=(aId+.5)/${p(44, 24)}.*2.-1.,k=1.-abs(x)*.55; w=(.12+.08*r)*k*(1.-.4*s); a=uH; return cr(x*.97,.2)+vec3(sin(uT*9.+aId)*.05*s,(r3-.25)*.34*s,-s*(.30+.42*r2)*k);`), FLAME_F, 2)],
  p => [EDGE(1, .085), S_(B, 'cry', p(30, 18), cp(`float x=(aId+.5)/${p(30, 18)}.*2.-1.,k=1.-abs(x)*.5; o=cr(x*.95,.45); d=normalize(vec3(sin(x*1.12)*.8,(r-.4)*1.5,.75)); float L=(.15+.17*r2)*k*uH; S=vec3(L*.32,L,L*.32); an=r*6.;`), K.ICE_F, 2), S_(B, 'cry', p(26, 12), cp(`float ph=fract(r2+uT*2.2); o=cr(r*2.-1.,.6)+vec3(0.,(r3-.5)*.2*ph,-ph*.7); d=sdir(aId+9.); float z=.045*(.4+r3)*(1.-ph)*uH; S=vec3(z*.4,z,z*.4); an=uT*8.;`), K.ICE_F, 2), R_(B, p(8, 5), 14, cc(`float x=r*1.6-.8; w=.07*sin(3.1416*s); a=.8*uH; return cr(x+.12*s,.5)+vec3(0.,(r3-.5)*.1,-s*.6);`), K.CHILL_F, 1)],
  p => [R_(B, 4, 34, cc(`float fr=floor(uT*20.)*3.7,x=s*2.-1.; w=(.110-.018*aId)*pow(max(0.,1.-x*x),.45); a=uH*(.6+.4*step(.3,h1(aId+floor(uT*24.)))); return cr(x,.12*aId)+jg(s,aId,.09+.03*aId,fr,11.)*sin(3.1416*s);`), BLT, 4), R_(B, p(18, 10), 14, cc(`float fr=floor(uT*18.+r*3.)*3.7,x=h1(aId+fr)*1.8-.9; w=.045*(1.-s*.85); a=uH*(.4+.6*step(.4,h1(aId+floor(uT*22.)))); vec3 v=normalize(vec3((h1(aId+fr+3.)-.5)*1.2,(h1(aId+fr+5.)-.5)*.9,aId<4.?.8:-1.)); return cr(x,.2)+v*s*(.22+.4*r)+jg(s,aId,.09,fr,6.)*s;`), BLT, 4)],
  p => [EDGE(3, .150), R_(B, p(34, 20), 24, cc(`float x0=r*1.5-1.05,x=clamp(x0+s*(.5+.5*r3),-1.,1.),bk=r2*1.1; w=(.007+.016*r3*r3)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.6))),.8); a=uH; return cr(x,.1+bk)+vec3(0.,(r3-.5)*.22,-bk*.40*(.8+.2*sin(uT*14.+aId)));`), K.GUST_F, 3)],
  p => [EDGE(4, .080), S_(B, 'sto1', p(30, 18), cp(`float x=(aId+.5)/${p(30, 18)}.*2.-1.,k=1.-abs(x)*.55; o=cr(x*.95,.30+.35*r); d=sdir(aId+20.); o.y+=(r3-.5)*.14; float z=(.065+.085*r2)*k*uH; S=vec3(z,z*.9,z*1.15); an=uT*(3.+3.*r);`), K.ROCK_F, 1, true), S_(B, 'sto1', p(26, 12), cp(`float ph=fract(r2+uT*2.); o=cr(r*2.-1.,.5)+vec3(0.,(r3-.5)*.2*ph-.15*ph*ph,-ph*.65); d=sdir(aId+9.); float z=.045*(.4+r3)*(1.-ph)*uH; S=vec3(z); an=uT*8.;`), K.ROCK_F, 1, true), R_(B, p(28, 16), 10, cc(`float x=r*1.8-.9; w=(.010+.034*r2*r2)*sin(3.1416*s); a=uH*.9; return cr(x,.3)+vec3(0.,(r3-.5)*.12,-s*(.3+.4*r2));`), K.GRIT_F, 2)],
];
const STAB = [
  p => [R_(B, p(26, 16), 12, CURVE(`float q=aId*2.39996-uT*6.; w=(.07+.05*r)*(1.-.35*s); a=uH; return vec3(cos(q),sin(q),0.)*(.02+.16*s)+vec3(0.,0.,.32-r2*.45-s*(.45+.3*r));`), FLAME_F, 2)],
  p => [S_(B, 'cry', 1, PLACE(`o=vec3(0.,0.,-.12); d=vec3(0.,0.,1.); S=vec3(.075,.44,.075)*uH; an=uT*5.;`), K.ICE_F, 2), S_(B, 'cry', p(16, 9), PLACE(`float q=aId*2.39996+uT*3.; o=vec3(cos(q)*.09,sin(q)*.09,.05-r2*.55); d=normalize(vec3(cos(q)*.9,sin(q)*.9,1.)); float L=(.13+.13*r)*uH; S=vec3(L*.3,L,L*.3); an=0.;`), K.ICE_F, 2)],
  p => [R_(B, p(12, 8), 26, CURVE(`float fr=floor(uT*20.+r)*3.7,m=step(aId,3.5); w=mix(.028,.060,m)*(1.-.6*s); a=uH*(.5+.5*step(.3,h1(aId+floor(uT*24.)))); return vec3(0.,0.,.32-s*mix(.5,1.1,m)-r2*.3*(1.-m))+sdir(aId+fr)*.28*s*(1.-m)*vec3(1.,1.,.3)+jg(s,aId,.09,fr,9.)*min(1.,s*4.);`), BLT, 4)],
  p => [R_(B, p(22, 14), 26, CURVE(`float bl=step(aId,2.5),q=aId*mix(2.39996,2.0944,bl)+s*7.-uT*14.,z=s*1.1; w=mix(.008+.012*r,.045,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),.8))),.8); a=uH; return vec3(cos(q),sin(q),0.)*(.01+.15*s*mix(.6+.8*r2,1.,bl))+vec3(0.,0.,.32-z);`), K.GUST_F, 3)],
  p => [S_(B, 'sto1', p(18, 11), PLACE(`float k=(aId+.5)/${p(18, 11)}.,q=aId*2.39996+uT*6.; o=vec3(cos(q),sin(q),0.)*(.02+.17*k)+vec3(0.,0.,.26-k*.75); d=normalize(vec3(cos(q)*.4,sin(q)*.4,1.)); float z=(.075-.045*k)*(.7+.5*r)*uH; S=vec3(z*.8,z*1.5,z*.8); an=r*6.;`), K.ROCK_F, 1, true), R_(B, p(16, 10), 12, CURVE(`float q=aId*2.39996-uT*5.+s*2.; w=.012*(.5+r)*sin(3.1416*s); a=uH*.9; return vec3(cos(q),sin(q),0.)*(.05+.10*s)+vec3(0.,0.,.15-s*.8);`), K.GRIT_F, 2)],
];
export function createSwordWave(el = 0, thrust = false, o = {}) {
  if (typeof el === 'object') { o = el; el = o.el ?? 0; thrust = !!o.thrust; } el = Math.min(4, Math.max(0, el | 0));
  const LIFE = o.life ?? (thrust ? .5 : .65), sp = o.speed ?? (thrust ? 9 : 6.5), self = o.selfMove ?? true, dir = (o.dir ? o.dir.clone() : new V3(0, 0, -1)).normalize();
  const h = run(1e9, (thrust ? STAB : SLASH)[el]((a, c) => o.mobile ? c : a), { ...o, scale: 1 }), U = uni(h), obj = new THREE.Group(), loc = new THREE.Group(); obj.scale.setScalar(o.scale ?? 1); obj.add(loc); loc.add(h.obj);
  const X = new V3(0, 1, 0).cross(dir); if (X.lengthSq() < 1e-4) X.set(1, 0, 0); X.normalize(); loc.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(X, new V3().crossVectors(dir, X), dir)); if (thrust) h.obj.scale.setScalar(1.5); h.obj.rotation.z = o.roll ?? (thrust ? 0 : .32);
  return { obj, head: loc, hit() {}, update(t) { h.update(t); loc.position.copy(dir).multiplyScalar(self ? t * sp : 0); const u = Math.min(1, t / .14), g = (.55 + .45 * (1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2)) * (1 + .25 * sst(0, LIFE, t)); loc.scale.setScalar(g); U.uH.value = sst(0, .06, t) * (1 - sst(LIFE * .8, LIFE, t)); return t < LIFE + .05; }, dispose() { h.dispose(); obj.removeFromParent(); } };
}
// ───── 飛劍：劍跟軌跡照舊，劍身多一層立體元素；劍沿 +Y（長 L）、飛行時往 -Y 拖
const FLY = [
  p => [R_(B, p(20, 12), 10, CURVE(`float y=.08+.5*fract(aId*.618),q=aId*2.4+uT*3.; w=(.026+.016*r)*(1.-.4*s)*mix(.7,1.2,uF); a=uH; return vec3(cos(q)*(.012+.03*s),y+s*mix(.09,-.42-.2*r,uF),sin(q)*(.012+.03*s));`), FLAME_F, 2)],
  p => [S_(B, 'cry', p(16, 10), PLACE(`float q=aId*2.39996+uT*1.5,y=.06+.48*fract(aId*.618),ph=fract(r2+uT*1.6); o=vec3(cos(q)*.035,mix(y,y-.55*ph,uF*step(.4,r3)),sin(q)*.035); d=normalize(vec3(cos(q)*.6,1.,sin(q)*.6)); float L=(.030+.035*r)*uH; S=vec3(L*.3,L,L*.3); an=0.;`), K.ICE_F, 2), R_(B, p(6, 4), 14, CURVE(`float q=aId*2.4+s*2.-uT; w=.022*sin(3.1416*s); a=.7*uH; return vec3(cos(q)*.04,.45-s*mix(.4,1.,uF),sin(q)*.04);`), K.CHILL_F, 1)],
  p => [R_(B, p(10, 6), 18, CURVE(`float fr=floor(uT*18.+r*3.)*3.7,y=.1+.45*h1(aId+fr); w=.012*(.6+.7*h1(aId+fr+1.))*(1.-.6*s); a=uH*(.35+.65*step(.4,h1(aId+floor(uT*22.)))); return vec3(0.,y-s*mix(.22,.65,uF),0.)+sdir(aId+fr)*.05*s+jg(s,aId,.045,fr,7.)*min(1.,s*5.);`), BLT, 4)],
  p => [R_(B, p(14, 9), 22, CURVE(`float bl=step(aId,2.5),q=aId*2.1+s*5.-uT*9.,y=mix(.55*s,.5-s*(.7+.5*r),uF); w=mix(.003+.005*r,.013,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.4))),.8); a=uH; return vec3(cos(q),0.,sin(q))*(.035+.025*r2+.03*s*uF)+vec3(0.,y,0.);`), K.GUST_F, 3)],
  p => [S_(B, 'sto1', p(16, 10), PLACE(`float q=aId*2.39996+uT*(2.+r),y=.05+.5*fract(aId*.618),ph=fract(r2+uT*1.5); o=vec3(cos(q)*.055,mix(y,y-.6*ph,uF*step(.3,r3)),sin(q)*.055); d=sdir(aId+20.); S=vec3((.007+.013*r2)*uH); an=uT*4.;`), K.ROCK_F, 1, true), R_(B, p(10, 6), 12, CURVE(`float q=aId*2.4+s*2.-uT*2.; w=.004*(.5+r)*sin(3.1416*s); a=.9*uH; return vec3(cos(q),0.,sin(q))*.045+vec3(0.,.4*r2+.1-s*mix(.15,.6,uF),0.);`), K.GRIT_F, 2)],
];
export function createFlyAura(el, o = {}) { const h = run(1e9, FLY[el]((a, c) => o.mobile ? c : a), { ...o, scale: (o.length || .62) / .62 }), U = uni(h); let f = 0; return { obj: h.obj, update(t, dt, st = {}) { f += ((st.flying ? 1 : 0) - f) * (1 - Math.exp(-(dt || .016) * 9)); h.update(t); U.uF.value = f; U.uH.value = .55 + .45 * f; return true; }, dispose: h.dispose }; }
const fly = base => (o = {}) => {
  const b = base(o), upd = b.update.bind(b), se = b.setElement.bind(b), dis = b.dispose.bind(b); let cur = -1, h = null;
  const set = el => { el = typeof el === 'number' && el >= 0 && el < 5 ? el : -1; if (el === cur) return; if (h) { h.obj.removeFromParent(); h.dispose(); h = null; } cur = el; if (el >= 0) { h = createFlyAura(el, o); b.obj.add(h.obj); } };
  b.setElement = el => { se(el); set(el); }; b.update = (t, dt, st) => { if (h) h.update(t, dt, st); return upd(t, dt, st); }; b.dispose = () => { set(-1); dis(); }; set(o.el); return b;
};
// ───── 組合技的附屬：繞著主體的岩塊、冰刺換成新版的模型與材質（位置、時間、電弧照舊）
const adj = base => (o = {}) => { const b = base(o), kinds = [...(o.rocks > 0 ? [4] : []), ...(o.ice > 0 ? [1] : [])], U = { uT: { value: 0 }, uF: { value: 0 }, uH: { value: 1 }, uSeed: { value: 1.7 }, uD: { value: new V3(0, 1, 0) }, uUp: { value: new V3(0, 1, 0) } };
  b.obj.children.filter(m => m.isInstancedMesh).forEach((m, i) => { const el = kinds[i], g = (el === 1 ? K.crystal() : K.stone(1)).clone(); if (el === 4) g.scale(1.45, 1.45, 1.45); g.setAttribute('iS', new THREE.InstancedBufferAttribute(Float32Array.from({ length: m.count }, (_, j) => j), 1)); m.material.dispose(); m.geometry = g; m.material = K.mk(g, INST_V, el === 1 ? K.ICE_F : K.ROCK_F, U, { solid: el === 4 }).material; });
  const upd = b.update; b.update = (t, dt, st) => { U.uT.value = t; return upd(t, dt, st); }; return b; };

export const wrap = (n, m) => n === 'seal' ? { ...m, createPalmSeal: palm(m.createPalmSeal), createStackRing: stack(m.createStackRing), createWardSeal: ward(m.createWardSeal) } : n === 'dome' ? { ...m, createDome: dome(m.createDome) } : n === 'stance' ? { ...m, createSwordWave } : n === 'storm' ? { ...m, createAdjuncts: adj(m.createAdjuncts) } : n === 'fly' ? { ...m, createFlySword: fly(m.createFlySword), createFlyAura } : m;
