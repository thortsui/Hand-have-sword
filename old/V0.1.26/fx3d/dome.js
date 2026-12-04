// 元素球落地爆炸的「半球形攻擊範圍」特效（罩在地上的半球殼＋地面範圍環）
// 匯出：createDome(opts)
//   opts = { el: 0 火 1 冰 2 雷 3 風 4 土 5 金, radius: 半球半徑（公尺，常見 1.5～4）, linger: 停留秒數（預設 0.8，限 0.5～1）, mobile: bool }
//   回傳 { obj, update(t, dt) → false=播完可移除, dispose() }
//   obj：THREE.Group，原點＝半球底部中心（貼地），y 朝上；已依 radius 縮放，不要再去改 obj.scale
// 時間軸（以 update 累加的 dt 計）：0～0.12 秒撐開（略衝過頭再回彈）→ 停留 linger 秒 → 0.25 秒由上往下溶解淡出
// 風格：俐落細線＋明確邊界（半球 fresnel 亮邊、地上一圈硬邊範圍環），不做一團光暈；
//       另墊一層暗色（一般混色）描邊，亮背景上也看得出範圍
// 內部 renderOrder：暗環 0 → 暗殼 1 → 亮殼 2 → 亮環 3；整體先後請由主程式設 obj.renderOrder（Group 排序）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';

const COL = [0xff7a26, 0x7cc8ff, 0x9a6cff, 0x3ef0b4, 0xe8a24e, 0xffc850];   // 火、冰、雷、風、土、金
const T_GROW = 0.12, T_FADE = 0.25, RING_LIFT = 0.02;                        // 地面環抬高 2 公分，避免和地面打架
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// ───────────────────────── 共用 GLSL ─────────────────────────
const COMMON = /* glsl */`
uniform vec3 uCol; uniform float uT; uniform float uOp; uniform float uInvR;
float h3(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float vn(vec3 x){ vec3 i=floor(x),f=fract(x); f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z); }
float rdg(float n,float k){ return pow(max(1.-abs(n*2.-1.),0.),k); }
// 週期細線（離整數的距離）：x＝座標，w＝半線寬（格子比例），fx＝x 的螢幕導數；太細時自動變淡而不是閃爍
float gl1(float x,float w,float fx){ float d=abs(fract(x+.5)-.5); float ww=max(w,fx*.6); return (1.-smoothstep(ww,ww+fx+1e-5,d))*min(1.,w/ww); }
// 單一細帶：d＝距離，w＝半寬，f＝導數
float band(float d,float w,float f){ float ww=max(w,f*.6); return (1.-smoothstep(ww,ww+f+1e-5,abs(d)))*min(1.,w/ww); }
`;

// ───────────────────────── 半球殼 ─────────────────────────
const SHELL_VS = /* glsl */`
varying vec3 vP; varying vec3 vN; varying vec3 vW;
void main(){ vP=position; vN=normalize(mat3(modelMatrix)*normal); vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz;
  gl_Position=projectionMatrix*viewMatrix*w; }`;

const SHELL_FS = /* glsl */`
uniform float uFlash; uniform float uDiss; uniform float uScan; uniform float uScanA;
varying vec3 vP; varying vec3 vN; varying vec3 vW;
void main(){
  vec3 V=normalize(cameraPosition-vW), N=normalize(vN);
  float rim=1.-abs(dot(N,V));
  vec3 p=normalize(vP); float y=clamp(p.y,0.,1.);
  float az=atan(p.z,p.x)/6.2831853+.5; float fa=min(fwidth(az),fwidth(fract(az+.5)));   // 接縫處導數修正
  float el=asin(y)/1.5707963; float fe=fwidth(el);
  float T=uT, pat=0.;
  // 共通：科幻細經線（每 22.5 度一條，接近頂端淡出避免擠成一團）
  float mer=gl1(az*16.,.012,fa*16.)*smoothstep(.95,.55,el)*.45;
#if EL==0
  // 火：往上竄、會扭動的火絲＋貼地一排尖尖的火舌輪廓（會跳）
  float u=az*26.+.32*sin(el*7.-T*6.+az*37.);
  float fl=vn(vec3(az*44.,el*4.-T*3.,1.3));
  pat=gl1(u,.05,fa*26.*2.)*smoothstep(.35,.75,fl)*(1.-el*.75)*1.3;
  float tid=floor(az*20.), tx=fract(az*20.)-.5, th=.12+.3*h3(vec3(tid,floor(T*9.),2.));
  float tw=.42*(1.-el/th);
  pat+=band(abs(tx)-tw,.035,fa*20.*1.5)*step(el,th)*1.4;
#elif EL==1
  // 冰：碎裂的三角結晶格
  vec2 g=vec2(az*22.,el*6.); float fg=fa*22.+fe*6.;
  float tri=max(gl1(g.y,.025,fe*6.),max(gl1(g.x+g.y,.025,fg),gl1(g.x-g.y,.025,fg)));
  float cellOn=step(.38,h3(vec3(floor(g*vec2(1.,2.)),7.)));
  pat=tri*(.35+.65*cellOn)*1.15;
#elif EL==2
  // 雷：會跳動的電紋（每秒換 14 次形狀）
  float ts=floor(T*14.); vec3 q=p*3.4+vec3(ts*1.73,ts*.91,ts*.37);
  float v=max(rdg(vn(q),16.),smoothstep(.6,1.,rdg(vn(q*2.2+7.1),22.))*.8);
  pat=smoothstep(.45,.9,v)*1.8*(.75+.25*step(.5,fract(T*23.)));
#elif EL==3
  // 風：斜繞的螺旋氣流線（一段一段往上捲）
  float u=az*10.+el*2.4-T*1.4; float fu=fa*10.+fe*2.4;
  float id=floor(u+.5);
  float dash=smoothstep(.0,.08,fract(el*1.3+h3(vec3(id,3.,1.))-T*1.6))*(1.-smoothstep(.38,.48,fract(el*1.3+h3(vec3(id,3.,1.))-T*1.6)));
  pat=gl1(u,.035,fu)*dash*1.5;
  pat+=gl1(az*7.-el*1.6+T*.9,.02,fa*7.+fe*1.6)*.35;
#elif EL==4
  // 土：歪斜的地層線＋岩石裂紋
  float yb=el*7.+.35*vn(vec3(az*20.,el*2.,0.));
  pat=gl1(yb,.035,fe*7.*1.6)*(.45+.55*step(.42,vn(vec3(az*14.,floor(yb+.5),2.))))*.9;
  pat+=smoothstep(.7,.95,rdg(vn(p*4.6),22.))*(1.-el*.7)*1.5;
#else
  // 金：精密經緯網格＋沿經線跑的光脈衝
  float m1=gl1(az*24.,.018,fa*24.)*smoothstep(.95,.7,el), l1=gl1(el*6.,.018,fe*6.);
  float id=floor(az*24.+.5), ph=fract(el*.9-T*1.8+h3(vec3(id,5.,2.)));
  pat=(m1+l1)*.55+gl1(az*24.,.03,fa*24.)*smoothstep(.0,.04,ph)*(1.-smoothstep(.12,.2,ph))*1.6*step(.5,h3(vec3(id,9.,4.)));
#endif
  float base=1.-smoothstep(0.,.05+fe,el);                                  // 貼地的亮邊
  float scan=band(el-uScan,.006,fe)*uScanA;                                // 往上掃的掃描線
  float silh=smoothstep(.86,.98,rim);                                      // 輪廓硬邊
  // 由上往下溶解（淡出用），溶解前緣一條亮線
  float dn=(1.-el)*.85+vn(vec3(az*60.,el*3.,1.))*.15, edge=0.;
  if(uDiss>0.){ float k=dn-uDiss*1.02; if(k<0.) discard; edge=1.-smoothstep(0.,.035,k); }
#ifdef DARK
  float a=.14+smoothstep(.7,.97,rim)*.85+pat*.45+base*.6+mer*.35;   // .14：整片淡淡壓暗，亮背景上像有色玻璃罩
  if(!gl_FrontFacing) a=0.;
  gl_FragColor=vec4(vec3(.03,.02,.06),clamp(a,0.,1.)*uOp);
#else
  float a=pow(rim,4.)*.6+silh*.45+pat*(.4+.6*rim)+base*.9+scan+mer+edge*1.4;
  a*=gl_FrontFacing?1.:.42;
  a*=1.+uFlash;
  vec3 c=mix(uCol,vec3(1.),clamp(pat*.3+base*.45+scan*.6+edge*.7+uFlash*.25,0.,.8));
  gl_FragColor=vec4(c*a,uOp);
#endif
  #include <colorspace_fragment>
}`;

// ───────────────────────── 地面範圍環 ─────────────────────────
const RING_VS = /* glsl */`
varying vec3 vP;
void main(){ vP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;

const RING_FS = /* glsl */`
uniform float uShockR; uniform float uShockA; uniform float uSpoke; uniform float uTicks; uniform float uPulse;
varying vec3 vP;
void main(){
  float r=length(vP.xz), fr=fwidth(r), iR=uInvR;
  float a=atan(vP.z,vP.x)/6.2831853+.5, fa=min(fwidth(a),fwidth(fract(a+.5)));
  float rIn=1.-.22*iR;                                                     // 內圈：邊界往內 22 公分
  float inside=1.-smoothstep(1.-fr,1.,r);
#ifdef DARK
  float al=band(r-1.,.075*iR,fr)*.8+band(r-(1.+.09*iR),.02*iR,fr)*.5+band(r-rIn,.025*iR,fr)*.45+inside*.16+band(r-uShockR,.04*iR,fr)*uShockA*.4;
  gl_FragColor=vec4(vec3(.03,.02,.06),clamp(al,0.,1.)*uOp);
#else
  float core=band(r-1.,.012*iR,fr);                                         // 外圈白芯
  float ring=band(r-1.,.04*iR,fr);                                          // 外圈元素色
  float glow=exp(-abs(r-1.)/(.07*iR))*.35;                                  // 很窄的邊光（不是大光暈）
  float inner=band(r-rIn,.008*iR,fr)*.8;
  // 兩圈之間的刻度，慢慢轉
  float tickZone=step(rIn+.03*iR,r)*step(r,1.-.06*iR);
  float ticks=gl1(a*uTicks+uT*.25,.14,fa*uTicks)*tickZone*.9;
  float fill=inside*(.05+smoothstep(.45,1.,r)*.12);                         // 範圍內淡淡上色
  float pulse=band(r-uPulse,.01*iR,fr)*inside*.55*step(.02,uPulse);         // 範圍內往外跑的雷達細環
  float spokes=gl1(a*12.,.012,fa*12.)*inside*smoothstep(.1,.4,r)*uSpoke;   // 爆開瞬間的放射細線
  float shock=band(r-uShockR,.02*iR,fr)*uShockA+exp(-max(uShockR-r,0.)/(.15*iR))*step(r,uShockR)*step(1.,r)*uShockA*.3;
  float outer=band(r-(1.+.09*iR),.006*iR,fr)*.7;                            // 外側再一條很細的線，貼地邊界更明確
  float al=core*1.6+ring+glow+inner+outer+ticks+fill+pulse+spokes+shock;
  vec3 c=mix(uCol,vec3(1.),clamp(core*.8+shock*.5+spokes*.4,0.,.85));
  gl_FragColor=vec4(c*al,uOp);
#endif
  #include <colorspace_fragment>
}`;

export function createDome(opts = {}) {
  const el = clamp(Math.round(typeof opts.el === 'number' ? opts.el : 5), 0, 5);
  const R = Math.max(0.2, +opts.radius || 2.5), L = clamp(opts.linger ?? 0.8, 0.5, 1), mobile = !!opts.mobile;
  const TOTAL = T_GROW + L + T_FADE;
  const col = new THREE.Color(COL[el]);
  const defines = { EL: el };

  // 共用 uniforms（殼和環各一份透明度）
  const base = { uCol: { value: col }, uT: { value: 0 }, uInvR: { value: 1 / R } };
  const US = { ...base, uOp: { value: 0 }, uFlash: { value: 0 }, uDiss: { value: 0 }, uScan: { value: 0 }, uScanA: { value: 0 } };
  const UR = { ...base, uOp: { value: 0 }, uShockR: { value: 1 }, uShockA: { value: 0 }, uSpoke: { value: 0 },
    uTicks: { value: Math.max(24, Math.round(2 * Math.PI * R / 0.22)) }, uPulse: { value: 0 } };

  const obj = new THREE.Group();
  const shellGeo = new THREE.SphereGeometry(1, mobile ? 32 : 56, mobile ? 10 : 18, 0, Math.PI * 2, 0, Math.PI / 2);
  const ringGeo = new THREE.CircleGeometry(1.7, mobile ? 48 : 96); ringGeo.rotateX(-Math.PI / 2);   // 1.7：容得下往外跑的衝擊環

  const mats = [];
  const mk = (geo, vs, fs, U, dark, side, order, lift) => {
    const mat = new THREE.ShaderMaterial({
      uniforms: U, vertexShader: vs, fragmentShader: COMMON + fs, defines: dark ? { ...defines, DARK: 1 } : defines,
      transparent: true, depthWrite: false, depthTest: true, side,
      blending: dark ? THREE.NormalBlending : THREE.AdditiveBlending,
    });
    mats.push(mat);
    const m = new THREE.Mesh(geo, mat); m.renderOrder = order; m.frustumCulled = false; m.position.y = lift; obj.add(m); return m;
  };
  const lift = RING_LIFT / R;   // obj 會整體縮放 R 倍，所以抬高量要先除回來
  mk(ringGeo, RING_VS, RING_FS, UR, true, THREE.DoubleSide, 0, lift);
  mk(shellGeo, SHELL_VS, SHELL_FS, US, true, THREE.FrontSide, 1, 0);
  mk(shellGeo, SHELL_VS, SHELL_FS, US, false, THREE.DoubleSide, 2, 0);
  mk(ringGeo, RING_VS, RING_FS, UR, false, THREE.DoubleSide, 3, lift);
  obj.scale.setScalar(R * 0.15);

  let age = 0;
  return {
    obj,
    update(t, dt) {
      age += Math.max(0, dt || 0);
      US.uT.value = t;
      // 撐開：0.12 秒 easeOutCubic 到 1.04 倍，再很快彈回 1
      const g = clamp(age / T_GROW, 0, 1), eo = 1 - Math.pow(1 - g, 3);
      const s = g < 1 ? 0.15 + 0.89 * eo : 1 + 0.04 * Math.exp(-(age - T_GROW) / 0.05);
      obj.scale.setScalar(R * s);
      const tf = clamp((age - T_GROW - L) / T_FADE, 0, 1);                 // 淡出進度
      US.uFlash.value = 1.4 * Math.exp(-age / 0.07);
      US.uOp.value = clamp(age / 0.03, 0, 1) * (1 - 0.35 * tf);
      US.uDiss.value = tf;
      // 掃描線：撐開時從地面掃到頂一次，停留時每 0.7 秒淡淡再掃一次
      if (age < 0.3) { US.uScan.value = age / 0.3 * 1.05; US.uScanA.value = 1.1; }
      else { US.uScan.value = ((age - 0.3) / 0.7 % 1) * 1.05; US.uScanA.value = 0.45 * (1 - tf); }
      UR.uOp.value = clamp(age / 0.03, 0, 1) * (1 - tf);
      const sk = clamp(age / 0.35, 0, 1);
      UR.uShockR.value = 1 + 0.55 * Math.sqrt(sk); UR.uShockA.value = (1 - sk) * (1 - sk) * 1.4;
      UR.uSpoke.value = 1.2 * Math.exp(-age / 0.09);
      UR.uPulse.value = age > T_GROW ? ((age - T_GROW) / 0.55) % 1 : 0;
      return age < TOTAL;
    },
    dispose() { obj.removeFromParent(); for (const m of mats) m.dispose(); shellGeo.dispose(); ringGeo.dispose(); },
  };
}
export const DOME_TIMING = { grow: T_GROW, fade: T_FADE };
