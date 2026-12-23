// fx3d/storm5/core.js — 龍捲（火、沙、風）、雷雲、引爆、雙掌砲、終焉新版（2026-12-22，使用者核可，已接進遊戲）
// 介面同 classic/storm.js：龍捲、雷雲中心在原點、高 2.5，state＝{ pos, fade }；雙掌砲沿 state.dir、長度 opts.length；引爆、終焉中心在原點
// 共用變數：uH＝淡入淡出（龍捲從底往上長）；uD＝龍捲的傾斜／光束的（長度, 粗細, 0）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { KIT as K } from '../orb5/core.js';
import { KIT2 as A } from '../area5/core.js';
import { KIT3 as F } from '../fuse5/core.js';
const V3 = THREE.Vector3, { run, R_, S_, GL, FLAME_F } = A, { PLACE, CURVE, burstS, burstR, burstF, burstB } = F, B = 'f';
export const setViewportHeight = () => {}, setCamera = () => {};
const EMB = K.LINE_F(0, 1.1, .3), BLT = K.LINE_F(2, 1.15, .75), ICE = K.ICE_F, ROCK = K.ROCK_F, sst = (a, b, x) => { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); };
const pre = (fn, c) => c.replace(/(vec3 curve|void place)/, fn + ' $1');
const uni = h => h.obj.children[0].material.uniforms;
// 雷雲的雲：真的 3D 球體（頂點用雜訊推出凹凸），一團團疊成雲；明暗照世界的上下算，轉頭、繞著走看到的是同一朵雲的不同面（2026-12-22 使用者：「都是 3D 建模放在實體空間內，並非跟著玩家畫面轉動」，原本是面向鏡頭的方片）
const PUFF_V = `${K.HEAD} attribute float aId; varying vec3 vN,vP,vV; varying float vA,vR,vY,vF; float eo(float x){ x=clamp(x,0.,1.); return 1.-(1.-x)*(1.-x)*(1.-x); }
void main(){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.),g=eo(uH*1.15-.15*r2),R=1.02*sqrt(r2)*g,q=aId*2.39996-uT*(.35+.35*(1.-r2)); vR=r*7.+aId; vA=min(1.,uH*1.3); vec3 c=vec3(cos(q)*R,.70+(r-.5)*.22+(1.-r2)*.22+.025*sin(uT*1.6+aId),sin(q)*R); float z=(.24+.20*r3)*(1.15-.35*r2)*g;
  vec3 n=normalize(position); float d=vn(n*1.8+vec3(vR,uT*.20,0.))*.62+vn(n*4.2+vec3(0.,vR,uT*.3))*.38; vec3 p=c+n*z*(.80+.62*d)*vec3(1.,.86,1.); vY=p.y; vP=n; vN=normalize(normalMatrix*n);
  vF=step(.62,h1(floor(uT*7.)+aId*.13))*step(.4,h1(floor(uT*7.)*1.3))*(1.-r2); vec4 mv=modelViewMatrix*vec4(p,1.); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=z<.004?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
const PUFF_F = `${K.HEAD} varying vec3 vN,vP,vV; varying float vA,vR,vY,vF; void main(){ float a1=vn(vP*1.9+vec3(vR,uT*.22,0.)),a2=vn(vP*4.6+vec3(0.,vR,uT*.35)),k=a1*.62+a2*.38,f=max(0.,dot(normalize(vN),normalize(vV))); float al=smoothstep(.02,.42,f+(k-.5)*.5)*vA; if(al<.12) discard;
  float l=clamp(.30+.34*vP.y+(k-.5)*1.05+(vY-.72)*.62-.16*(1.-f),0.,1.); vec3 c=mix(vec3(.105,.085,.19),vec3(.33,.27,.52),smoothstep(.10,.55,l)); c=mix(c,vec3(.66,.60,.86),smoothstep(.55,1.,l)); c+=vec3(.50,.36,.95)*vF*(.35+.65*k)*f; gl_FragColor=vec4(c*al,al); }`;
const PG = {}, puffs = (n, d) => U => K.mk(K.instG('cpuff' + d, PG[d] ??= new THREE.IcosahedronGeometry(1, d), n), PUFF_V, PUFF_F, U, { ro: 1, side: THREE.FrontSide });

// 土系光束的核心：亮沙色的急流（不是發光的橘色）
const SAND_F = `${K.HEAD} varying vec2 vU; varying float vA,vR; void main(){ float y=vU.y,n=vn(vec3(vU.x*26.-uT*9.,y*2.5,1.)),l=vn(vec3(vU.x*60.-uT*22.,y*7.,4.)); float d=1.-abs(y)-(n-.5)*.5,a=smoothstep(.0,.25,d)*vA*.95; vec3 c=mix(vec3(.44,.33,.19),vec3(.95,.84,.60),smoothstep(.25,.9,d*.75+l*.45)); gl_FragColor=vec4(c*a,a); }`;

// ───── 龍捲：frd＝半徑、fax＝中軸（會扭、會傾斜）、vis＝從底往上長出來
const TW = (R0, R1, Rp) => `float frd(float y){ return ${R0}+(${R1}-${R0})*pow(clamp(y,0.,1.3),${Rp}); } vec3 fax(float y){ return vec3(.10*sin(y*3.4+uT*1.9)*y,(y-.5)*2.5,.10*cos(y*3.1+uT*1.6)*y)+uD*y*y; } float vis(float y){ return smoothstep(y*.85-.02,y*.85+.14,uH); } vec3 tw(float q,float y,float k){ return fax(y)+vec3(cos(q),0.,sin(q))*frd(y)*k; }`;
function twister(parts, o) {
  const h = run(1e9, parts, o), U = uni(h), last = new V3(), vel = new V3(), lean = new V3(), tmp = new V3(); let has = false, fade = 0, had = false; U.uD.value = lean;
  return { obj: h.obj, update(t, dt, st = {}) {
    dt = Math.max(dt || .016, 1e-3); h.update(t);
    if (st.pos) { if (has) { tmp.subVectors(st.pos, last).divideScalar(dt); vel.lerp(tmp, 1 - Math.exp(-dt * 6)); } last.copy(st.pos); has = true; h.obj.position.copy(st.pos); }
    tmp.copy(vel).multiplyScalar(-.5 / (h.obj.scale.x || 1)); if (tmp.length() > .8) tmp.setLength(.8); lean.lerp(tmp, 1 - Math.exp(-dt * 4));
    if (st.fade !== undefined) { fade = st.fade; had = true; } else fade = Math.min(1, t / .7);
    U.uH.value = fade; return !(had && fade <= 0 && t > .2); }, dispose: h.dispose };
}
export function createFireTornado(o = {}) { const M = !!o.mobile, p = (a, b) => M ? b : a, T = TW('.10', '.56', '1.2');
  const fl = k => pre(T, CURVE(`float ph=fract(r2+uT*(.55+.25*r)),y0=pow(ph,1.25)*.95-.02,y=y0+s*(.16+.10*r); float q=aId*2.39996+floor(r2+uT*(.55+.25*r))*2.+s*(1.5+.6*r)-uT*5.; w=(.075+.17*y)*(.8+.5*r3)*(1.-.35*s); a=smoothstep(0.,.05,ph)*(1.-smoothstep(.80,1.,ph))*vis(y); vec3 v=tw(q,y,${k}); return v+vec3(cos(q),0.,sin(q))*s*s*.12*(1.+y);`));
  return twister([R_(B, p(34, 18), 12, fl('.62'), FLAME_F, 1), R_(B, p(72, 38), 12, fl('1.'), FLAME_F, 2), R_(B, p(44, 18), 6, pre(T, CURVE(`float ph=max(0.,fract(uT*(.6+.4*r)+r2)-(1.-s)*.03),q=aId*2.4-uT*6.-ph*5.; w=.013*(.5+r)*sin(3.1416*s); a=sin(3.1416*ph)*vis(ph); return tw(q,ph*1.12,1.25+.5*r3);`)), EMB, 3)], o); }
export function createTornado(o = {}) { const M = !!o.mobile, p = (a, b) => M ? b : a, T = TW('.07', '.92', '1.7');
  return twister([R_(B, p(84, 44), 26, pre(T, CURVE(`float bl=step(aId,8.5),y0=mix(fract(r3+uT*(.22+.2*r)),aId*.115,bl),y=y0+s*mix(.10+.12*r,.13,bl),q=aId*mix(2.39996,2.1,bl)+s*mix(1.8+1.8*r,3.6,bl)-uT*mix(6.+3.*r,7.5-aId*.25,bl); w=mix(.008+.016*r*r,.045+.055*y,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=vis(y)*mix(sin(3.1416*y0),1.,bl); return tw(q,y,mix(.55+.55*r2,1.,bl));`)), K.GUST_F, 2)], o); }
export function createSandstorm(o = {}) { const M = !!o.mobile, p = (a, b) => M ? b : a, T = TW('.15', '.82', '1.25');
  return twister([R_(B, p(170, 84), 20, pre(T, CURVE(`float bl=step(aId,${p('69.5', '35.5')}),yy=fract(r3+uT*(.16+.2*r)),y0=pow(yy,1.15),y=y0+s*.07,q=aId*2.39996+s*(1.0+1.3*r)-uT*(4.5+2.5*r); w=mix(.007+.014*r*r,.035+.060*y,bl)*sin(3.1416*pow(s,.8)); a=vis(y)*smoothstep(0.,.06,yy)*(1.-smoothstep(.82,1.,yy)); return tw(q,y,mix(.7+.5*r2,.55+.45*r2,bl));`)), K.GRIT_F, 2),
    S_(B, p('sto2', 'sto1'), p(16, 10), pre(T, PLACE(`float y=fract(r2+uT*(.10+.10*r)),q=aId*2.39996-uT*(2.6+1.2*r); o=tw(q,y,1.05+.2*r3); d=sdir(aId+20.); float z=(.09+.15*r*r)*(.6+.7*y)*vis(y)*sin(3.1416*y); S=vec3(z,z*.9,z*1.1); an=uT*(2.+3.*r);`)), ROCK, 1, true),
    S_(B, 'sto1', p(60, 26), pre(T, PLACE(`float y=fract(r2+uT*(.2+.25*r)),q=aId*2.39996-uT*(4.+2.*r); o=tw(q,y,1.0+.45*r3); d=sdir(aId+20.); S=vec3((.016+.034*r*r)*vis(y)*sin(3.1416*y)); an=uT*6.;`)), ROCK, 1, true)], o); }
export function createThunderCloud(o = {}) { const M = !!o.mobile, p = (a, b) => M ? b : a;   // 雷＋風：旋轉的雷雲、往下劈的雷、雲下的風
  const arc = CURVE(`float fr=floor(uT*16.+r*3.)*3.7,q=aId*2.4+fr,R=.2+.75*h1(aId+fr); a=uH*step(.45,h1(aId+floor(uT*9.)*1.7)); w=.050*(.5+.8*h1(aId+fr))*(1.-s*.5); vec3 p0=vec3(cos(q)*R,.70+.2*(h1(aId+fr+4.)-.5),sin(q)*R),p1=vec3(cos(q+1.3)*R*.9,.62+.3*(h1(aId+fr+5.)-.5),sin(q+1.3)*R*.9); return mix(p0,p1,s)+jg(s,aId,.16,fr,8.)*sin(3.1416*s);`);
  const str = CURVE(`float m=mod(aId,3.),k=floor(uT*1.7+m*.33),ph=fract(uT*1.7+m*.33),fr=floor(uT*18.)*3.7+m,q=h1(m*7.+k)*6.2832,R=.15+.6*h1(m*5.+k); vec3 tp=vec3(cos(q)*R,.55,sin(q)*R),bt=vec3(cos(q)*R*.7,-1.25,sin(q)*R*.7); a=uH*step(ph,.42)*(.5+.5*step(.3,h1(aId+floor(uT*24.)))); float g=min(1.,ph/.07);
    if(aId<3.){ w=.105*(1.-.35*s); return mix(tp,bt,s*g)+jg(s*g,m,.26,fr,9.)*sin(3.1416*min(1.,s*g*1.02)); }
    float s0=floor((.12+.75*h1(aId+fr))*9.)/9.; w=.050*(1.-s*.9); vec3 dd=normalize(vec3(cos(aId*2.4+fr),-.8,sin(aId*2.4+fr))); return mix(tp,bt,s0)+jg(s0,m,.26,fr,9.)*sin(3.1416*min(1.,s0*1.02))+(dd*(.25+.35*h1(aId+2.+fr))+jg(s,aId,.10,fr,7.))*s*step(.07,ph);`);
  const wnd = CURVE(`float q=aId*2.39996+s*(1.8+r)-uT*(3.6+1.5*r),y=mix(-.15,.5,r3),R=.45+.65*r3+.1*r; w=(.010+.026*r2*r2)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=uH*.9; return vec3(cos(q)*R,y,sin(q)*R);`);
  return twister([puffs(p(64, 34), p(6, 4)), R_(B, p(16, 10), 24, wnd, K.GUST_F, 2), R_(B, p(18, 10), 18, arc, BLT, 3), R_(B, p(15, 9), 20, str, BLT, 4)], o); }

// ───── 引爆（1.3 秒）
const KIND = { fire: 0, firetornado: 0, thunder: 1, cloud: 1, thundercloud: 1, sand: 2, sandstorm: 2, earth: 2, wind: 3, tornado: 3 };
const blade = (t0, R, w, life) => CURVE(`float t=uT-${t0.toFixed(2)},e=eo(t/.55),bl=step(aId,17.5),q=aId*2.39996+s*mix(.5+.5*r,1.1,bl)-t*4.; mat3 bs=basis(normalize(sdir(aId+5.)+uUp*.6)); float rr=(.15+${R.toFixed(2)}*(.5+.5*r2)*e); w=mix(.012+.02*r*r,${w.toFixed(3)},bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=step(0.,t)*(1.-smoothstep(${(life * .45).toFixed(2)},${life.toFixed(2)},t)); return bs*vec3(cos(q)*rr,(r3-.5)*.5*e,sin(q)*rr);`);
export function createBurst(kind = 'fire', o = {}) {
  if (typeof kind === 'object') { o = kind; kind = o.kind; } const k = typeof kind === 'number' ? kind : KIND[String(kind).toLowerCase()] ?? 0, M = !!o.mobile, p = (a, b) => M ? b : a;
  const P = k === 0 ? [R_(B, p(64, 34), 12, burstF(0, 1.6, .38, 1.1), FLAME_F, 2), R_(B, p(44, 20), 6, burstR(0, 2.3, .018, 1.1), EMB, 3)]
    : k === 1 ? [R_(B, p(60, 30), 18, burstB(0, 1.1, 2.0, .11), BLT, 3), GL(B, 2, '.8+1.1*eo(uT/.15)', '1.-smoothstep(.25,.8,uT)')]
    : k === 2 ? [S_(B, p('sto2', 'sto1'), p(30, 18), burstS(0, 1.8, .09, .30, 1.2, .8, 0), ROCK, 1, true), S_(B, 'sto1', p(70, 30), burstS(0, 2.3, .02, .08, 1.1, .9, 0), ROCK, 1, true), R_(B, p(60, 30), 8, burstR(0, 2.1, .045, .9), K.GRIT_F, 2)]
    : [R_(B, p(70, 36), 24, blade(0, 1.9, .19, 1.1), K.GUST_F, 2)];
  return run(1.3, P, o);
}

// ───── 雙掌砲：核心光束＋兩種元素繞著它轉；ph＝這一種元素繞的相位
const BM = `vec3 hx(float z,float q,float R){ float k=smoothstep(0.,1.1,z); return vec3(cos(q)*R*k*uD.y,sin(q)*R*k*uD.y,z); }`;
const arm = (el, ph, p) => { const c = x => pre(BM, CURVE(x)), pl = x => pre(BM, PLACE(x)); return {
  0: () => [R_(B, p(54, 28), 12, c(`float u=fract(r2+uT*(1.1+.5*r)),z=u*uD.x+s*(.7+.4*r),q=${ph}+(r3-.5)*1.5+z*2.0-uT*7.; w=(.15+.11*r)*(1.-.4*s)*uD.y; a=uH*step(z,uD.x+.25)*smoothstep(0.,.05,u); return hx(z,q,.24+.10*s);`), FLAME_F, 2)],
  1: () => [S_(B, 'cry', p(44, 22), pl(`float u=fract(r2+uT*(.9+.5*r)),z=u*uD.x,q=${ph}+(r3-.5)*1.4+z*2.0-uT*7.; o=hx(z,q,.30+.10*r); d=normalize(vec3(sdir(aId).xy*.35,1.)); float g0=mix(.07,.22,r*r)*uH*uD.y*smoothstep(0.,.06,u); S=vec3(g0*.36,g0*1.5,g0*.36); an=uT*6.;`), ICE, 2), R_(B, p(12, 7), 20, c(`float u=fract(r2+uT*.8),z=u*uD.x+s*1.2,q=${ph}+z*2.0-uT*7.; w=.13*sin(3.1416*s)*uD.y; a=.8*uH*step(z,uD.x); return hx(z,q,.26);`), K.CHILL_F, 1)],
  2: () => [R_(B, p(16, 9), 40, c(`float fr=floor(uT*18.+r*3.)*3.7,tk=step(aId,3.5),z0=mix(floor(h1(aId+fr)*12.)/12.*uD.x,0.,tk),L=mix(.9,uD.x,tk),z=z0+s*L,q=${ph}+z*2.0-uT*7.+(r3-.5)*1.4; w=mix(.040*(1.-s*.8),.075*(.6+.6*h1(aId+fr)),tk)*uD.y; a=uH*step(z,uD.x+.1)*(.45+.55*step(.3,h1(aId+floor(uT*24.)))); return hx(z,q,.26+.35*s*(1.-tk))+jg(s,aId,mix(.10,.17,tk),fr,mix(6.,uD.x*3.2,tk));`), BLT, 4)],
  3: () => [R_(B, p(40, 22), 30, c(`float bl=step(aId,4.5),u=fract(r2+uT*(1.0+.5*r)),z=u*uD.x+s*mix(1.2+r,2.2,bl),q=${ph}+(r3-.5)*mix(2.4,.9,bl)+z*mix(2.6,3.0,bl)-uT*9.; w=mix(.010+.018*r*r,.085,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.6))),.8)*uD.y; a=uH*step(z,uD.x+.2); return hx(z,q,mix(.24+.22*r3,.36,bl));`), K.GUST_F, 3)],
  4: () => [S_(B, 'sto1', p(56, 28), pl(`float u=fract(r2+uT*(.9+.5*r)),z=u*uD.x,q=${ph}+(r3-.5)*1.5+z*2.0-uT*7.; o=hx(z,q,.30+.12*r); d=sdir(aId+20.); S=vec3(mix(.05,.21,r*r))*uH*uD.y*smoothstep(0.,.06,u); an=uT*7.;`), ROCK, 1, true), R_(B, p(34, 18), 14, c(`float u=fract(r2+uT*(1.2+.4*r)),z=u*uD.x+s*.9,q=${ph}+(r3-.5)*1.8+z*2.0-uT*7.; w=(.018+.055*r*r)*sin(3.1416*s)*uD.y; a=uH*step(z,uD.x); return hx(z,q,.24+.16*r);`), K.GRIT_F, 2)],
}[el](); };
export function createCannonBeam(a = 0, b = 2, o = {}) {
  if (typeof a === 'object') { o = a; a = o.a ?? 0; b = o.b ?? 2; } const M = !!o.mobile, p = (x, y) => M ? y : x, LEN = o.length ?? 6, DUR = o.duration ?? 3, ce = a === 4 ? b : a, cf = ce === 4 ? SAND_F : K.LINE_F(ce, 1.15, .4, 1);
  const core = CURVE(`float z=s*uD.x; w=(ce_*(1.+.10*sin(z*7.-uT*34.)+.06*sin(uT*51.))-aId*.09)*uD.y*smoothstep(-.02,.05,s)*(1.-.5*smoothstep(.93,1.,s)); a=uH; return vec3(0.,0.,z);`.replace('ce_', ce === 4 ? '.20' : '.34'));
  const hit = CURVE(`float fr=floor(uT*20.)*3.7+aId,ph=fract(uT*2.6+r2),q=aId*2.39996+floor(uT*2.6+r2); w=.040*(1.-s*.7)*(1.-ph)*uD.y; a=uH*smoothstep(.2,.35,uT); return vec3(cos(q),sin(q),-.35-.5*r3)*(ph*.75+s*.30)*(.5+.6*r)+vec3(0.,0.,uD.x);`);
  const mz = CURVE(`float ph=fract(uT*2.2+aId*.333),q=s*6.4; w=.045*(1.-ph)*uD.y; a=uH*(1.-ph); return vec3(cos(q),sin(q),0.)*(.12+.55*eo(ph))+vec3(0.,0.,.1+.35*ph);`);
  const h = run(1e9, [R_(B, 1, 24, core, cf, 3), ...arm(Math.min(a, b), '0.', p), ...arm(Math.max(a, b), '3.1416', p) /* 相位照元素編號排：火冰、冰火共用同一組著色器，預先載入一次就夠 */, R_(B, p(18, 10), 6, hit, b === 4 ? K.GRIT_F : K.LINE_F(b, 1.1, .5), 4), R_(B, 3, 48, mz, a === 4 ? K.GRIT_F : K.LINE_F(a, 1.1, .5), 4)], { ...o, scale: 1 });
  const obj = new THREE.Group(), U = uni(h), _d = new V3(), Z = new V3(0, 0, 1); obj.scale.setScalar(o.scale ?? 1); obj.add(h.obj); U.uD.value = new V3();
  let aimed = false;
  return { obj, aim(q) { aimed = true; h.obj.quaternion.copy(q); }, update(t, dt, st = {}) { h.update(t); if (st.dir && !aimed) h.obj.quaternion.setFromUnitVectors(Z, _d.copy(st.dir).normalize()); if (st.pos) obj.position.copy(st.pos); const en = sst(DUR - .3, DUR, t);
    U.uD.value.set(LEN * sst(0, .28, t), 1.45 * (.6 + .4 * sst(0, .3, t)) * (1 - .7 * en), 0);   /* 1.45：實拍比舊版細，加粗 */ U.uH.value = sst(0, .12, t) * (1 - en); return t < DUR + .02; }, dispose: h.dispose };
}

// ───── 元素崩壞・終焉（4 秒）：五系從五個方向捲進中心，2.3 秒一起炸開
export function createUltimate(o = {}) { const M = !!o.mobile, p = (a, b) => M ? b : a, TB = 2.3;
  const DR = [[0, 1, .15], [-.95, .3, .45], [.95, .3, -.45], [-.6, -.8, -.4], [.6, -.8, .4]].map(d => { const v = new V3(...d).normalize(); return `vec3(${v.x.toFixed(3)},${v.y.toFixed(3)},${v.z.toFixed(3)})`; });
  const flow = (e, len, R) => `float gt=eo(uT/.5),en=1.-smoothstep(2.12,2.32,uT),sp=.55+.5*uT,ph=fract(r2+uT*sp*(.5+.3*r)); mat3 bs=basis(${DR[e]}); float u=clamp(1.-ph-s*${len},0.,1.),q=aId*2.39996+u*4.2-uT*3.; vec3 v=bs*vec3(cos(q)*${R}*u*(.4+.6*r3),2.15*u*u*.6+.86*u,sin(q)*${R}*u*(.4+.6*r3));`;
  const sw = 'smoothstep(0.,.12,ph)*gt*en', N = (a, b) => p(a, b);
  return run(4, [
    R_(B, N(46, 24), 12, CURVE(flow(0, '.22', '.62') + `w=(.13+.20*u)*(1.-.4*s); a=${sw}; return v;`), FLAME_F, 1),
    S_(B, 'cry', N(46, 22), PLACE(flow(1, '0.', '.60').replace(/s\*0\./, '0.') + `o=v; d=normalize(-v+sdir(aId)*.25); float z=mix(.12,.34,r*r)*(.35+.65*u)*${sw}; S=vec3(z*.38,z*1.4,z*.38); an=uT*4.;`), ICE, 2),
    R_(B, N(12, 7), 18, CURVE(`float gt=eo(uT/.5),en=1.-smoothstep(2.12,2.32,uT),fr=floor(uT*16.+r*3.)*3.7; w=.105*(.5+.7*h1(aId+fr))*(.4+.6*s); a=gt*en*(.4+.6*step(.35,h1(aId+floor(uT*22.)))); vec3 e=${DR[2]}*2.0*gt+sdir(aId+fr)*.45; return e*s+jg(s,aId,.24,fr,8.)*sin(3.1416*min(1.,s+.08));`), BLT, 4),
    R_(B, N(46, 24), 24, CURVE(flow(3, '.35', '.66') + `w=(.012+.085*step(aId,9.5)+.02*r*r)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.4))),.8); a=${sw}; return v;`), K.GUST_F, 2),
    S_(B, 'sto1', N(56, 26), PLACE(flow(4, '0.', '.60').replace(/s\*0\./, '0.') + `o=v; d=sdir(aId+20.); float z=mix(.07,.29,r*r)*(.35+.65*u)*${sw}; S=vec3(z); an=uT*5.;`), ROCK, 1, true),
    R_(B, N(44, 24), 12, burstF(TB, 1.7, .36, 1.2), FLAME_F, 2), S_(B, 'cry', N(50, 24), burstS(TB, 2.3, .10, .38, 1.5, .25, 1), ICE, 3), R_(B, N(40, 22), 18, burstB(TB, 3.7, 2.3, .11), BLT, 4), R_(B, N(50, 26), 24, blade(TB, 2.2, .17, 1.4), K.GUST_F, 3), S_(B, 'sto1', N(50, 24), burstS(TB, 2.4, .05, .24, 1.6, .5, 0), ROCK, 1, true),
    GL(B, 2, '.45+.75*smoothstep(0.,2.2,uT)+1.3*smoothstep(2.2,2.4,uT)', 'eo(uT/.6)*(1.-smoothstep(2.5,3.0,uT))')], o); }
