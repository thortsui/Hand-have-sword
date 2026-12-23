// fx3d/fuse5/core.js — 雙屬性新版：融合技 8 招、合球 10 種、雙掌技（2026-12-22，使用者核可，已接進遊戲）
// 做法：兩種元素各用自己的材質（orb5／area5 那一套）編在一起，不用煙團；雙掌技的編排照舊（dual2plan.js），只換畫法。
// 介面同 classic/fusion.js、dual2.js：create*(opts) → { obj, update(t, dt, state) → false＝播完, dispose() }；熔岩、冰岩、暴風雪原點＝地面，其他＝中心
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { KIT as K, createOrb } from '../orb5/core.js';
import { KIT2 as A } from '../area5/core.js';
import { RUNE_KIT as RK } from '../dual2.js';
import { dual2Plan } from '../dual2plan.js';
const V3 = THREE.Vector3, { run, R_, S_, GL, FN, FLAME_F } = A, B = 'f';
export const setViewportHeight = () => {}, setCamera = () => {};
const EMB = K.LINE_F(0, 1.1, .3), BLT = K.LINE_F(2, 1.15, .75), ICE = K.ICE_F, ROCK = K.ROCK_F, f1 = x => (+x).toFixed(3);
const PLACE = b => `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),r3=h1(aId+29.); sm=1.; g=0.; ${b} }`;
const CURVE = b => `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.); ${b} }`;
// 往四面八方炸開的碎塊（t0 開始、最遠 R、重力 gr、活到 life）
const burstS = (t0, R, lo, hi, life, gr, ice) => PLACE(`float t=max(0.,uT-${f1(t0)}); vec3 u=normalize(sdir(aId+2.)+uUp*.25); o=u*(.12+${f1(R)}*(.4+.7*r)*eo(t/.7))-uUp*${f1(gr)}*t*t; d=${ice ? 'normalize(u+sdir(aId)*.3)' : 'sdir(aId+20.)'}; float z=mix(${f1(lo)},${f1(hi)},r2*r2)*step(.001,t)*(1.-smoothstep(${f1(life * .6)},${f1(life)},t)); S=${ice ? 'vec3(z*.42,z*1.4,z*.42)' : 'vec3(z)'}; an=t*(4.+6.*r3);`);
const burstR = (t0, R, w, life) => CURVE(`float t=uT-${f1(t0)}; vec3 u=sdir(aId+2.); float e=eo((t-(1.-s)*.10)/.6); w=${f1(w)}*(.5+r2)*sin(3.1416*pow(s,1.3)); a=step(0.,t)*(1.-smoothstep(${f1(life * .5)},${f1(life)},t*(.8+.4*r3))); return u*(.1+${f1(R)}*(.5+.6*r)*e);`);
const burstF = (t0, R, w, life) => CURVE(`float t=uT-${f1(t0)}; vec3 u=normalize(sdir(aId+2.)+uUp*.2); float e=eo(t/.32); w=${f1(w)}*(.6+.7*r2)*(1.-.35*s); a=step(0.,t)*(1.-smoothstep(${f1(life * .35)},${f1(life)},t*(.8+.35*r3))); return u*(.12*s+.45*e*(1.-exp(-t*4.))+s*${f1(R)}*(.45+.6*r)*e)+uUp*(.35*t*s+.5*t*t)+jg(s,aId,.10,0.,3.)*s;`);
const burstB = (t0, t1, R, w) => CURVE(`float fr=floor(uT*18.+r*3.)*3.7,t=uT-${f1(t0)}; vec3 u=normalize(fib(mod(aId,24.),24.)+sdir(aId+fr)*.7); a=step(0.,t)*(.5+.5*step(.3,h1(aId+floor(uT*24.)*1.7)))*(1.-smoothstep(${f1(t1 - t0 - .3)},${f1(t1 - t0)},t)); w=${f1(w)}*(1.-s*.85)*(.5+.8*h1(aId+fr)); return u*s*${f1(R)}*(.5+.7*h1(aId+fr+2.))*eo(t/.12)+jg(s,aId,.16,fr,8.)*(.2+s);`);
// 白蒸氣：寬帶往上捲
const steam = (t0, t1, R, up) => CURVE(`float t=max(0.,uT-${f1(t0)}),q=aId*2.39996+s*(1.6+r)+t*.7; w=(.20+.24*r)*sin(3.1416*s)*(.5+.5*eo(t)); a=.95*smoothstep(0.,.25,t)*(1.-smoothstep(${f1(t1 - t0 - .9)},${f1(t1 - t0)},t)); float rr=(.25+${f1(R)}*sqrt(r2))*eo(t/.5)+.12*t; mat3 bs=basis(normalize(sdir(aId+5.)+uUp*.15)); return bs*vec3(cos(q)*rr*.8,(r3-.5)*.7*eo(t/.5),sin(q)*rr*.8)+uUp*${f1(up)}*t*(.5+.6*r3);`);
const part = (n, m, M) => M ? m : n;

export function createSteamBurst(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);
  return run(2.8, [R_(B, p(44, 24), 16, steam(.18, 2.8, .95, .42), K.CHILL_F, 1), R_(B, p(44, 24), 12, burstF(0, 1.15, .34, .95), FLAME_F, 2), S_(B, 'cry', p(54, 24), burstS(.04, 1.75, .09, .34, 1.9, .16, 1), ICE, 3), R_(B, p(34, 14), 6, burstR(0, 1.9, .016, 1.1), EMB, 4)], o); }
export function createPlasmaBurst(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 0.55 秒漲大 → 收縮 → 0.7 秒炸開
  const swirl = CURVE(`float q=aId*2.39996+s*2.2+uT*7.,k=eo(uT/.4)*(1.-.65*smoothstep(.52,.70,uT)),lat=(r3-.5)*1.7; w=.17*(.5+r2)*sin(3.1416*pow(s,.8))*k; a=1.-smoothstep(.66,.74,uT); float R=.62*sqrt(max(.05,1.-lat*lat))*k; return vec3(cos(q)*R,lat*.62*k,sin(q)*R);`);
  return run(1.8, [R_(B, p(34, 20), 14, swirl, FLAME_F, 1), R_(B, p(30, 18), 18, burstB(0, .74, .95, .07), BLT, 3), R_(B, p(44, 24), 12, burstF(.7, 1.25, .30, .75), FLAME_F, 2), R_(B, p(48, 26), 18, burstB(.7, 1.6, 1.75, .10), BLT, 4), GL(B, 2, '.55+.9*smoothstep(.68,.8,uT)', '1.-smoothstep(.95,1.4,uT)')], o); }
export function createIceStorm(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 六顆大冰晶圍成一圈、閃電把它們連起來，2.25 秒碎開
  const RING = 'float br=smoothstep(2.2,2.34,uT),spn=uT*.9;';
  const cry = PLACE(`${RING} float n=aId<6.?aId:mod(aId,6.),k=n*1.0472+spn,sub=step(6.,aId),gr=pop((uT-.07*n-sub*.35)/.28); vec3 u=vec3(cos(k),sin(k),0.); float q=(r-.5)*1.3*sub; d=normalize(vec3(cos(k+q),sin(k+q),(r2-.5)*sub*1.4)); o=u*(.50+.03*sin(uT*3.+n)); float L=mix(.95,.32+.3*r2,sub)*(1.+.12*uT*(1.-sub)); S=vec3(mix(.20,.085,sub),L,mix(.20,.085,sub))*vec3(1.,gr,1.)*step(.001,gr)*(1.-br); an=uT*.8+r*6.; sm=0.;`);
  const link = CURVE(`${RING} float fr=floor(uT*16.+r*3.)*3.7,n=mod(aId,6.),k0=n*1.0472+spn,k1=k0+(aId<18.?1.0472:2.0944),R0=aId<12.?1.18:.62; float on=step(.55+.09*n,uT); a=on*(.35+.65*step(.35,h1(aId+floor(uT*20.))))*(1.-br); w=.062*(.5+.8*h1(aId+fr)); vec3 p0=vec3(cos(k0),sin(k0),0.)*R0,p1=vec3(cos(k1),sin(k1),0.)*R0; if(aId>23.){ p0=vec3(0.); w*=1.2; } return mix(p0,p1,s)+jg(s,aId,.17,fr,8.)*sin(3.1416*s);`);
  return run(3, [S_(B, 'cry', p(30, 18), cry, ICE, 2), R_(B, p(30, 27), 18, link, BLT, 3), S_(B, 'cry', p(80, 34), burstS(2.22, 1.9, .07, .30, .78, .2, 1), ICE, 2), R_(B, p(44, 22), 18, burstB(2.2, 2.95, 1.6, .09), BLT, 4), GL(B, 2, '.5+.5*smoothstep(2.1,2.3,uT)', '(.35+.25*step(.5,h1(floor(uT*18.)))+.4*smoothstep(2.1,2.25,uT))*smoothstep(0.,.5,uT)*(1.-smoothstep(2.45,2.8,uT))')], o); }
export function createBlizzard(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M), Rd = o.radius ?? 2.5, dur = o.dur ?? 8;   // 冰＋風：貼地的雪環，中間空出來不擋視線
  const wind = CURVE(`float gr=eo(uT/.6),bl=step(aId,5.5),q=aId*mix(2.39996,1.0472,bl)+s*mix(1.1+r,1.5,bl)-uT*mix(2.6+2.*r,3.2,bl),R=mix(.62+.42*sqrt(r2),.92,bl)*gr; w=mix(.007+.014*r*r,.050,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=gr*uH; return vec3(cos(q)*R,.04+mix(r3*r3*.55,.10+.07*aId*.5,bl)+.04*sin(q*3.+uT),sin(q)*R);`);
  const snow = CURVE(`float gr=eo(uT/.8),q=aId*2.39996+s*(1.0+.8*r)-uT*(1.6+r),R=(.60+.48*r2)*gr; w=(.07+.09*r)*sin(3.1416*s); a=.9*gr*uH; return vec3(cos(q)*R,.05+.40*r3*r3,sin(q)*R);`);
  const ice = PLACE(`float gr=eo((uT-.3*r)/.5),q=aId*2.39996-uT*(1.8+1.6*r),R=(.58+.50*r2)*gr; o=vec3(cos(q)*R,.05+.62*r3*r3+.03*sin(uT*5.+aId),sin(q)*R); d=normalize(vec3(sin(q),.3*(r-.5),-cos(q))+sdir(aId)*.35); float z=mix(.022,.105,r2*r2*r2)*gr*uH; S=vec3(z*.42,z*1.4,z*.42); an=uT*5.;`);
  return run(dur, [R_(B, p(30, 16), 18, snow, K.CHILL_F, 1), R_(B, p(84, 42), 26, wind, K.GUST_F, 2), S_(B, 'cry', p(130, 54), ice, ICE, 3)], { ...o, scale: (o.scale ?? 1) * Rd }); }
export function createLavaBurst(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 火＋土：岩石圍成的噴口、火柱、帶火尾巴的岩塊拋物線
  const crown = PLACE(`float n=aId/${p(18, 12)}.*6.2832+r*.3,t=uT-.02*aId,up=pop(t/.18),sink=smoothstep(3.4,4.,uT); vec3 u=vec3(cos(n),0.,sin(n)); d=normalize(uUp+u*(.35+.45*r)); float L=.30+.42*r2; S=vec3(.17+.09*r,L,.15+.07*r2)*step(0.,t); o=u*(.40+.22*r2)+vec3(0.,-L+up*L*1.05-sink*1.1,0.); an=r*6.; sm=0.; g=(.35+.25*sin(uT*9.+aId))*(1.-smoothstep(3.,3.6,uT))*(1.-r2);`);
  const T = `float lf=1.15+.35*r2,t0=.12+r*1.1,n=uT-t0,cy=floor(n/1.45),t=n-cy*1.45,q=h1(aId+cy*7.)*6.2832,sp=.55+.75*h1(aId+cy*3.+1.);`;
  const P0 = `vec3 pp(float t,float q,float sp){ return vec3(cos(q)*sp*t,.35+3.6*t-(2.6)*t*t,sin(q)*sp*t); }`;
  const rock = `${P0} ` + PLACE(`${T} o=pp(t,q,sp); d=sdir(aId+20.); float z=mix(.07,.19,r2*r2)*step(0.,n)*step(uT-t,2.75)*step(0.,o.y+.1); S=vec3(z); an=uT*6.; g=.7;`);
  const tail = CURVE('').replace('vec3 curve', P0 + ' vec3 curve').replace(/\{ float r=.*$/s, `{ float r=h1(aId+3.),r2=h1(aId+11.); ${T} float u=max(0.,t-(1.-s)*0.-s*.30); w=.20*(.6+.7*r2)*(1.-.5*s); a=step(0.,n)*step(uT-t,2.75)*(1.-smoothstep(1.1,1.4,t)); return pp(u,q,sp); }`);
  const jet = A.PIL.fire.replace('1.-smoothstep(1.55,2.,uT)', '(.65+.35*sin(uT*8.))*(1.-smoothstep(3.1,3.8,uT))');
  return run(4, [S_(B, p('sto2', 'sto1'), p(18, 12), crown, ROCK, 1, true), R_(B, p(54, 30), 12, jet, FLAME_F, 2), R_(B, p(16, 10), 12, tail, FLAME_F, 3), S_(B, 'sto1', p(16, 10), rock, ROCK, 1, true), R_(B, p(40, 16), 6, A.PIL.emb.replace('1.-smoothstep(1.6,2.,uT)', '1.-smoothstep(3.2,3.8,uT)'), EMB, 4)], o); }
export function createGlacier(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 冰＋土：岩石頂開地面、冰柱從岩縫刺出，2.3 秒碎開
  const body = (off, rock) => PLACE(`float n=${p(40, 26)}.,k=(aId+.5)/n,q=aId*2.39996+${off},R=1.40*sqrt(k)*(aId<.5?0.:1.),t0=.04+.42*k,t=uT-t0,up=pop(t/.16),br=smoothstep(2.25+.1*r,2.42+.1*r,uT); vec3 u=vec3(cos(q),0.,sin(q)); d=normalize(uUp+u*(.18+.65*k+.25*(r-.5))); float L=${rock ? '(.26+.30*r2)*(1.15-.4*k)' : '(aId<.5?1.55:(.45+.65*r2)*(1.25-.75*k))'}*(1.+.05*uT); S=vec3(${rock ? '.21+.10*r,L,.17+.09*r2' : '.095+.075*r+(aId<.5?.10:0.),L*up,.095+.075*r+(aId<.5?.10:0.)'})*step(0.,t)*(1.-br); o=u*R+vec3(0.,${rock ? '-L+up*L*1.15' : '-.05'},0.); an=r*6.; sm=0.;`);
  return run(3, [S_(B, p('sto2', 'sto1'), p(40, 26), body('.4', 1), ROCK, 1, true), S_(B, 'cry', p(40, 26), body('1.6', 0), ICE, 2), R_(B, p(14, 8), 14, A.PIL.chill.replace('1.-smoothstep(1.5,2.,uT)', '1.-smoothstep(2.4,2.95,uT)'), K.CHILL_F, 3), S_(B, 'cry', p(60, 26), burstS(2.3, 1.7, .07, .26, .7, .9, 1), ICE, 3), S_(B, 'sto1', p(36, 16), burstS(2.3, 1.6, .04, .15, .7, 1.4, 0), ROCK, 1, true)], o); }
export function createMagnetRocks(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 雷＋土：岩石繞著電弧核心轉，2.2 秒吸到中心、2.45 秒撞碎
  const PS = `vec3 mp(float n){ float r=h1(n+3.),q=n*.8976+uT*(1.5+.9*smoothstep(1.4,2.3,uT)),c=1.-.80*smoothstep(2.15,2.42,uT),R=(.86+.16*sin(n*2.+uT*1.3))*c*eo(uT/.5); return vec3(cos(q)*R,(r-.5)*1.25*c+.07*sin(uT*2.+n)-.9*(1.-eo(uT/.55)),sin(q)*R*.9); }`;
  const big = PS + ' ' + PLACE(`o=mp(aId); d=normalize(sdir(aId+7.)); float z=(.33+.13*r)*eo(uT/.35)*(1.-step(2.45,uT)); S=vec3(z,z*.9,z*1.1); an=uT*(1.+r); sm=0.; g=0.;`);
  const peb = PLACE(`float q=aId*2.39996+uT*(2.2+r),c=1.-.85*smoothstep(2.15,2.42,uT),R=(.6+.75*r2)*c*eo(uT/.6); o=vec3(cos(q)*R,(r3-.5)*1.1*c,sin(q)*R); d=sdir(aId+20.); S=vec3(mix(.025,.075,r*r))*eo(uT/.5)*(1.-step(2.45,uT)); an=uT*4.;`);
  const arc = CURVE(`float fr=floor(uT*16.+r*3.)*3.7,n=mod(aId,7.); vec3 p0=mp(n),p1=aId<14.?mp(mod(n+(aId<7.?1.:2.),7.)):vec3(0.); a=smoothstep(.35,.6,uT)*(.3+.7*step(.35,h1(aId+floor(uT*20.))))*(1.-step(2.45,uT)); w=.062*(.5+.9*h1(aId+fr)); return mix(p0,p1,s)+jg(s,aId,.17,fr,8.)*sin(3.1416*s);`).replace('vec3 curve', PS + ' vec3 curve');
  return run(3, [S_(B, p('sto2', 'sto1'), 7, big, ROCK, 1, true), S_(B, 'sto1', p(34, 16), peb, ROCK, 1, true), R_(B, 21, 18, arc, BLT, 3), S_(B, 'sto1', p(64, 30), burstS(2.45, 1.9, .05, .24, .55, .5, 0), ROCK, 1, true), R_(B, p(44, 22), 18, burstB(2.43, 2.97, 1.7, .10), BLT, 4), GL(B, 2, '.55+.8*smoothstep(2.4,2.55,uT)', 'smoothstep(.2,.5,uT)*(.65+.35*step(.5,h1(floor(uT*18.))))*(1.-smoothstep(2.6,2.9,uT))')], o); }
export function createQuake(o = {}) { const M = !!o.mobile, p = (a, b) => part(a, b, M);   // 土＋土：巨岩脹大發抖，1 秒炸成滿天岩塊＋沙環
  const N = p(22, 14), rock = PLACE(`float gr=eo(uT/.7),sh=smoothstep(.45,1.,uT); vec3 u=fib(aId,${N}.); o=u*(aId<.5?0.:.52)*(.45+.62*gr)*(1.+.16*sh)+sdir(aId+floor(uT*40.))*.022*sh; float z=(aId<.5?.58:.25+.13*r)*(.4+.65*gr)*(1.-step(1.,uT)); d=normalize(u+sdir(aId)*.4); S=vec3(z,z*.92,z); an=r*6.; sm=0.; g=.75*sh*(.6+.4*sin(uT*34.));`);
  const orbit = PLACE(`float q=aId*2.39996+uT*(1.+2.*uT),R=(1.25-.35*smoothstep(0.,1.,uT))+.3*r2; o=vec3(cos(q)*R,(r3-.5)*1.2,sin(q)*R); d=sdir(aId+20.); S=vec3(mix(.03,.10,r*r))*eo(uT/.3)*(1.-step(1.,uT)); an=uT*4.;`);
  const ring = CURVE(`float t=uT-1.,e=eo((t-(1.-s)*.05)/.7),q=aId*2.39996+s*(.22+.25*r),R=.3+(1.1+1.0*r2)*e; w=(.03+.05*r)*sin(3.1416*pow(s,.8)); a=step(0.,t)*(1.-smoothstep(.45,1.1,t)); return basis(normalize(uUp+sdir(aId+7.)*.35))*vec3(cos(q)*R,(r3-.5)*.4*(1.+e),sin(q)*R);`);
  return run(2.5, [S_(B, p('sto2', 'sto1'), N, rock, ROCK, 1, true), S_(B, 'sto1', p(30, 14), orbit, ROCK, 1, true), S_(B, p('sto2', 'sto1'), p(44, 24), burstS(1, 2.0, .10, .40, 1.45, .62, 0), ROCK, 1, true), S_(B, 'sto1', p(90, 36), burstS(1, 2.6, .025, .10, 1.4, .8, 0), ROCK, 1, true), R_(B, p(54, 26), 14, ring, K.GRIT_F, 2), R_(B, p(44, 20), 8, burstR(1, 2.3, .040, .9), K.GRIT_F, 3)], o); }

// ───── 合球：核心元素的新版球＋另一種元素繞在外面（核心優先順序同舊版）
const PRIO = [1, 3, 2, 0, 4], AX = `mat3 bs=basis(normalize(uUp+vec3(.38,0.,.16)));`;
const HALO = {
  0: p => [R_(B, p(26, 16), 12, CURVE(`${AX} float q=aId*2.39996+uT*2.6+s*1.1,R=mix(.30+.20*r3,.46,s)*(1.-.35*s*s); w=(.085+.06*r2)*(1.-.45*s); a=.75+.2*sin(uT*7.+aId*3.); return vec3(cos(q)*R,-.42+.16*r3,sin(q)*R)+uUp*s*(.55+.55*r)*(.8+.2*sin(uT*6.+aId));`), FLAME_F, 3), R_(B, p(16, 8), 6, CURVE(`float ph=max(0.,fract(uT*(1.1+.5*r)+r2)-(1.-s)*.06),q=aId*2.4+uT*2.; w=.013*sin(3.1416*s); a=sin(3.1416*ph); return vec3(cos(q)*.55,-.2+ph*1.3,sin(q)*.55);`), EMB, 4)],
  1: p => [S_(B, 'cry', p(20, 12), PLACE(`${AX} float q=aId/${p(20, 12)}.*6.2832+uT*1.2,big=step(aId,${p(6.5, 4.5)}); q=mix(q,aId*${p('.8976', '1.2566')}+uT*1.2,big); float R=mix(.62+.12*r,.60,big); o=bs*vec3(cos(q)*R,(r-.5)*.14,sin(q)*R); d=normalize(bs*vec3(cos(q),.5+.4*r,sin(q))); float z=mix(.055+.04*r2,.21,big); S=vec3(z*.36,z*1.35,z*.36); an=uT; sm=0.;`), ICE, 3), R_(B, p(8, 5), 16, CURVE(`${AX} float q=aId*2.39996+s*2.+uT*.9; w=(.06+.05*r)*sin(3.1416*s); a=.8; return bs*vec3(cos(q)*.62,(r-.5)*.2-.10,sin(q)*.62);`), K.CHILL_F, 2)],
  2: p => [R_(B, p(24, 14), 18, CURVE(`${AX} float fr=floor(uT*18.+r*3.)*3.7,q=aId*2.39996+fr; a=.5+.5*step(.3,h1(aId+floor(uT*24.)*1.7)); w=.045*(.5+.8*h1(aId+fr)); vec3 c=bs*vec3(cos(q+s*1.5)*.58,.08*sin(q*3.),sin(q+s*1.5)*.58); if(aId>${p('11.5', '6.5')}){ vec3 b0=bs*vec3(cos(q),0.,sin(q))*.55; w*=1.-s*.8; c=b0+normalize(b0+sdir(aId+fr)*.5)*s*(.22+.30*h1(aId+fr+1.)); } return c+jg(s,aId,.09,fr,6.)*sin(3.1416*min(1.,s+.1));`), BLT, 3)],
  3: p => [R_(B, p(34, 20), 24, CURVE(`${AX} float bl=step(aId,2.5),q=aId*mix(2.39996,2.0944,bl)+s*mix(1.6+1.2*r,2.,bl)-uT*mix(5.+2.*r,6.,bl),R=mix(.52+.24*r2,.62,bl)*(.88+.2*s); w=mix(.007+.013*r*r,.070,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=1.; return bs*vec3(cos(q)*R,(r3-.5)*mix(.34,.12,bl),sin(q)*R);`), K.GUST_F, 3)],
  4: p => [S_(B, 'sto1', p(22, 12), PLACE(`${AX} float q=aId*2.39996+uT*(1.3+.3*r),R=.60+.12*r2; o=bs*vec3(cos(q)*R,(r3-.5)*.24,sin(q)*R); d=sdir(aId+20.); S=vec3(mix(.035,.135,r*r)); an=uT*(1.+2.*r);`), ROCK, 1, true), R_(B, p(12, 7), 14, CURVE(`${AX} float q=aId*2.39996+s*1.5+uT*2.; w=.014*(.5+r)*sin(3.1416*s); a=.8; return bs*vec3(cos(q)*(.58+.12*r2),(r3-.5)*.26,sin(q)*(.58+.12*r2));`), K.GRIT_F, 2)],
};
export const FUSED_K = 1.25;
export function createFusedOrb(a, b, o = {}) {
  const M = !!o.mobile; a = Math.max(0, Math.min(4, a | 0)); b = Math.max(0, Math.min(4, b | 0)); const [co, au] = PRIO[a] >= PRIO[b] ? [a, b] : [b, a];
  const obj = new THREE.Group(); obj.scale.setScalar(o.scale ?? 1); const core = createOrb(co, { mobile: M, seed: o.seed }); core.obj.scale.setScalar(co === 4 ? .82 : co === 3 ? .8 : .9); obj.add(core.obj);
  const halo = run(1e9, HALO[au]((x, y) => M ? y : x), { seed: 7 }); obj.add(halo.obj);
  const U = halo.obj.children[0].material.uniforms, q = new THREE.Quaternion(); let age = 20;
  return { obj, update(t, dt = 1 / 60, st = {}) { age += dt; core.update(t, dt, st); halo.update(age); U.uUp.value.set(0, 1, 0).applyQuaternion(obj.getWorldQuaternion(q).invert()); return true; }, dispose() { core.dispose(); halo.dispose(); } };
}

// ───── 雙掌技：編排照舊（dual2plan.js），每一格把圖元填進實例緩衝
const DYN = `attribute vec3 iA; attribute vec3 iB; attribute vec2 iW; attribute float iS;\n`;
const dynV = curve => K.RIB_V(curve).replace('attribute float aId;', `${DYN}`).replace('vR=h1(aId+5.)', 'vR=h1(iS+5.)');
const LINE_C = `${FN} vec3 curve(float s,out float w,out float a){ w=iW.x*sin(3.1416*clamp(.06+s*.88,0.,1.)); a=iW.y; return iA+iB*s; }`;
const JAG_C = `${FN} vec3 curve(float s,out float w,out float a){ float fr=floor(uT*18.)*3.7,L=length(iB); w=iW.x*1.5*(1.-.4*s); a=iW.y*(.55+.45*step(.3,h1(iS+floor(uT*24.)))); return iA+iB*s+jg(s,iS,.13*L,fr,8.)*sin(3.1416*s); }`;
const FLAME_C = `${FN} vec3 curve(float s,out float w,out float a){ float L=length(iB); w=max(iW.x*1.5,L*.20)*(1.-.4*s); a=iW.y; return iA+iB*s*1.35+jg(s,iS,.10*L,floor(0.),3.)*s*sin(uT*6.+iS); }`;
const GUST_C = `${FN} vec3 curve(float s,out float w,out float a){ float L=length(iB); mat3 bs=basis(normalize(iB+1e-5)); float q=s*5.5-uT*11.+iS; w=max(iW.x*.8,L*.07)*pow(max(0.,sin(3.1416*s)),.7); a=iW.y; return iA+iB*s*1.2+bs*vec3(cos(q),0.,sin(q))*L*.14*sin(3.1416*min(1.,s+.12)); }`;
const RING_C = `${FN} vec3 curve(float s,out float w,out float a){ float q=s*6.2832*1.02; w=iW.x*.9; a=iW.y; return iA+vec3(cos(q)*iB.x,0.,sin(q)*iB.x); }`;
const INST_V = `${K.HEAD}${FN} attribute float iS; varying vec3 vN,vV,vL,vP; varying float vR,vS,vG;
void main(){ mat3 m=mat3(instanceMatrix); vec3 s2=vec3(dot(m[0],m[0]),dot(m[1],m[1]),dot(m[2],m[2])); vN=normalize(normalMatrix*(m*(normal/max(s2,vec3(1e-6))))); vL=position; vP=position*1.6+iS*3.; vR=h1(iS+3.); vS=0.; vG=0.; vec4 mv=modelViewMatrix*instanceMatrix*vec4(position,1.); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=projectionMatrix*mv; }`;
export function createDual2(o = {}) {
  const M = !!o.mobile, plan = dual2Plan(o), els = plan.els, N = els.length, obj = new THREE.Group(), inner = new THREE.Group(); obj.add(inner); obj.scale.setScalar(o.scale ?? 1);
  const U = { uT: { value: 0 }, uF: { value: 0 }, uH: { value: 1 }, uSeed: { value: ((o.seed ?? 1) * .618) % 9 }, uD: { value: new V3(0, 1, 0) }, uUp: { value: new V3(0, 1, 0) } };
  const rune = new THREE.Mesh(RK.RUNE_GEO, new THREE.ShaderMaterial({ vertexShader: RK.RUNE_VS, fragmentShader: RK.RUNE_FS, transparent: true, depthWrite: false, side: THREE.DoubleSide, ...RK.PREMUL, uniforms: { uA: { value: 0 }, uSpin: { value: 0 }, uRv: { value: 1 }, uN: { value: N }, uC: { value: [0, 1, 2, 3].map(j => RK.SC[els[j % N]].c1.clone()) }, uK: { value: RK.SC[els[0]].c2.clone() } } })); rune.position.y = .01; rune.frustumCulled = false; inner.add(rune);
  const LY = {}, all = [];
  const layer = (key, seg, cap, curve, fs, ro) => LY[key] || (LY[key] = (() => { const b = K.strip(seg), g = new THREE.InstancedBufferGeometry(); g.setIndex(b.index.clone()); g.setAttribute('position', b.attributes.position.clone()); const at = {}; for (const [n, k] of [['iA', 3], ['iB', 3], ['iW', 2], ['iS', 1]]) { at[n] = new THREE.InstancedBufferAttribute(new Float32Array(cap * k), k).setUsage(THREE.DynamicDrawUsage); g.setAttribute(n, at[n]); } const m = K.mk(g, dynV(curve), fs, U, { ro }); inner.add(m); const L = { m, g, at, cap, n: 0, put(x, y, z, dx, dy, dz, w, a, s) { if (this.n >= cap) return; const i = this.n++; at.iA.setXYZ(i, x, y, z); at.iB.setXYZ(i, dx, dy, dz); at.iW.setXY(i, w, a); at.iS.setX(i, s ?? i); } }; all.push(L); return L; })());
  const lines = e => e === 2 ? layer('l2', 18, M ? 90 : 150, JAG_C, BLT, 4) : e === 4 ? layer('l4', 6, 120, LINE_C, K.GRIT_F, 3) : layer('l' + e, 6, M ? 90 : 140, LINE_C, e === 3 ? K.GUST_F : K.LINE_F(e, 1.1, .5), 3);
  const flames = () => layer('f', 12, M ? 60 : 110, FLAME_C, FLAME_F, 3), gusts = () => layer('g', 18, M ? 60 : 110, GUST_C, K.GUST_F, 3), rings = e => layer('r' + e, 48, 12, RING_C, e === 4 ? K.GRIT_F : K.LINE_F(e, 1.1, .5), 1);
  const SO = {}; for (const e of els) if (e === 1 || e === 4) { const cap = M ? 40 : 64, g = (e === 1 ? K.crystal() : K.stone(1)).clone(); g.setAttribute('iS', new THREE.InstancedBufferAttribute(Float32Array.from({ length: cap }, (_, i) => i), 1)); const t = K.mk(g, INST_V, e === 1 ? ICE : ROCK, U, { ro: 2, solid: e === 4 }), m = new THREE.InstancedMesh(g, t.material, cap); m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); m.count = 0; m.frustumCulled = false; m.renderOrder = 2; inner.add(m); SO[e] = { m, cap, n: 0 }; }
  for (const e of els) { lines(e); rings(e); if (e === 0) flames(); if (e === 3) gusts(); }   // 一開始就全部建好：不要施放到一半才編著色器
  const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _p = new V3(), _s = new V3(), _d = new V3(), UP = new V3(0, 1, 0);
  const P = {
    rune(a, spin, rv) { const u = rune.material.uniforms; u.uA.value = a; u.uSpin.value = spin; u.uRv.value = Math.max(.02, rv); rune.visible = a > .01; },
    piece(x, y, z, ax, ay, az, w, h, el) { if (h < .004) return; _d.set(ax, ay, az); if (_d.lengthSq() < 1e-8) _d.set(0, 1, 0); _d.normalize(); const L = h * 2.1;
      if (el === 0) return flames().put(x, y, z, _d.x * L, _d.y * L, _d.z * L, w * 2.4, 1); if (el === 3) return gusts().put(x, y, z, _d.x * L, _d.y * L, _d.z * L, w * 1.6, 1); if (el === 2) return lines(2).put(x, y, z, _d.x * L * 1.3, _d.y * L * 1.3, _d.z * L * 1.3, w * .9, 1);
      const S = SO[el]; if (!S || S.n >= S.cap) return; _q.setFromUnitVectors(UP, _d); _p.set(x, y, z); if (el === 4) { const s = h * .8 + w * .6; _p.addScaledVector(_d, h * .6); _s.set(s, s * 1.15, s); } else _s.set(w * 1.35, L * 1.1, w * 1.35); _m.compose(_p, _q, _s); S.m.setMatrixAt(S.n++, _m); },
    beam(x, y, z, dx, dy, dz, len, w, el, tone, a = 1) { if (len < 1e-3 || a < .02 || w < .002) return; const k = len / (Math.hypot(dx, dy, dz) || 1); if (el === 0 && w > .05) flames().put(x, y, z, dx * k, dy * k, dz * k, w * 2.2, a); else if (el === 3 && w > .05) gusts().put(x, y, z, dx * k, dy * k, dz * k, w * 1.4, a); else lines(el).put(x, y, z, dx * k, dy * k, dz * k, w * 1.15, a); },
    ring(x, y, z, r, w, el, a = 1) { if (a < .02 || r < .01) return; rings(el).put(x, y, z, r, 0, 0, w, a); },
    zig(ax, ay, az, bx, by, bz, el, w, a = 1) { if (a < .02 || w < .003) return; const L = lines(2); L.put(ax, ay, az, bx - ax, by - ay, bz - az, w * 1.3, a); L.put(ax, ay, az, bx - ax, by - ay, bz - az, w * .7, a, L.n + 40); },
  };
  let dead = false;
  return { obj, update(t) { if (dead) return false; U.uT.value = t; for (const L of all) L.n = 0; for (const e in SO) SO[e].n = 0; const ok = plan.frame(t, P);
    for (const L of all) { L.g.instanceCount = L.n; L.m.visible = L.n > 0; for (const n in L.at) L.at[n].needsUpdate = true; } for (const e in SO) { const S = SO[e]; S.m.count = S.n; S.m.visible = S.n > 0; S.m.instanceMatrix.needsUpdate = true; } if (!ok) rune.visible = false; return ok; },
    dispose() { if (dead) return; dead = true; obj.removeFromParent(); rune.material.dispose(); for (const L of all) { L.g.dispose(); L.m.material.dispose(); } for (const e in SO) { SO[e].m.material.dispose(); SO[e].m.geometry.dispose(); SO[e].m.dispose(); } } };
}
// 給龍捲、雷雲、雙掌砲（fx3d/storm5）共用
export const KIT3 = { INST_V, PLACE, CURVE, burstS, burstR, burstF, burstB };
