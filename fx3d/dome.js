// 元素球落地爆炸的「半球形攻擊範圍」特效（罩在地上的半球殼＋地面範圍環）
// 匯出：createDome(opts)
//   opts = { el: 0 火 1 冰 2 雷 3 風 4 土 5 金, radius: 半球半徑（公尺，常見 1.5～4）, linger: 停留秒數（預設 0.8，限 0.5～1）, mobile: bool }
//   回傳 { obj, update(t, dt) → false=播完可移除, dispose() }
//   obj：THREE.Group，原點＝半球底部中心（貼地），y 朝上；已依 radius 縮放，不要再去改 obj.scale
// 時間軸（以 update 累加的 dt 計）：0～0.12 秒撐開（略衝過頭再回彈）→ 停留 linger 秒 → 0.25 秒由上往下溶解淡出
// 風格：俐落細線＋明確邊界（半球 fresnel 亮邊、地上一圈硬邊範圍環），不做一團光暈；
//       另墊一層暗色（一般混色）描邊，亮背景上也看得出範圍
// V0.1.27：依元素在地上留下痕跡（火：焦黑＋餘燼；冰：放射狀霜花；雷：放電裂紋；風：螺旋刮痕＋揚塵；土：龜裂＋小石塊跳起），
//          殼上的經線有光沿著往上流，撐開那一刻從底部射出 0.2 秒的元素細絲
// 內部 renderOrder：地面痕跡（一般混色）0 → 暗環 0 → 殼正面（暗＋亮一次畫）1 → 殼背面（亮）2 → 地面痕跡發光 2 → 亮環 3 → 細絲 4；整體先後請由主程式設 obj.renderOrder（Group 排序）
// 效能（全品質下畫面不變）：
//   ① 殼以前正面每個像素要算兩次同樣的圖樣（暗殼一次、亮殼一次）→ 正面的暗＋亮合成一次畫（premultiplied，算式相同），背面另外一片；draw call 數不變、正面少算一層
//   ② 地面環／地面痕跡：一定沒有東西的地方（環的外圍、痕跡還沒擴散到的地方、已經熄掉的層）提前丟掉，不算角度、雜訊、Voronoi
//   ③ 幾何（半球、圓盤、細絲、石塊）模組層級共用；材質整組回收重用（見 createDome）→ 施放那一格不必重建
//   這個模組沒有 fbm；唯一的迴圈是土的 Voronoi（3×3，少算會讓裂縫斷掉 → 不跟品質係數走，只做上面的「沒東西就不算」）
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { DOME } from './fxpalette.js';   // 色表（2026-12-14）：顏色集中在 fx3d/fxpalette.js（快速版特效也讀同一張表），數值跟原本寫死的一樣

const COL = DOME;   // 表在 fx3d/fxpalette.js（DOME）：火、冰、雷、風、土、金
const T_GROW = 0.12, T_FADE = 0.25, RING_LIFT = 0.02;                        // 地面環抬高 2 公分，避免和地面打架
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _p = new THREE.Vector3(), _s = new THREE.Vector3();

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
  float mer=gl1(az*16.,.012,fa*16.)*smoothstep(.95,.55,el)*.22;
  // 沿經線往上流的光（每條經線各自的相位，有一半的經線有）
  float mid=floor(az*16.+.5), fph=fract(el*1.1-T*1.35+h3(vec3(mid,4.,1.)));
  mer+=gl1(az*16.,.016,fa*16.)*smoothstep(0.,.04,fph)*(1.-smoothstep(.08,.32,fph))*step(.4,h3(vec3(mid,8.,3.)))*smoothstep(.97,.6,el)*1.1;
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
  float cellOn=step(.38,h3(vec3(floor(g*vec2(1.,2.)),7.+floor(T*5.))));   // 結晶格一格格閃
  pat=tri*(.15+.85*cellOn)*1.15;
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
  float yb=el*7.-T*.9+.35*vn(vec3(az*20.,el*2.,0.));   // 地層線慢慢往上推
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
  float edge=0.;
  if(uDiss>0.){ float dn=(1.-el)*.85+vn(vec3(az*60.,el*3.,1.))*.15;   // 效能：溶解用的雜訊只在淡出時才算（以前每格每個像素都算）
    float k=dn-uDiss*1.02; if(k<0.) discard; edge=1.-smoothstep(0.,.035,k); }
  float a=pow(rim,4.)*.6+silh*.45+pat*(.3+.5*rim)+base*.9+scan+mer+edge*1.4;
#ifdef BACKF
  a*=.3;   // 背面（看進去的另一側）淡一點，地上的痕跡才看得到
#endif
  a*=1.+uFlash;
  vec3 c=mix(uCol,vec3(1.),clamp(pat*.3+base*.45+scan*.6+edge*.7+uFlash*.25,0.,.8));
#ifdef BACKF
  gl_FragColor=vec4(c*a,uOp);   // 加法混色（SrcAlpha, One）
  #include <colorspace_fragment>
#else
  // 效能：正面的暗殼（一般混色）＋亮殼（加法）合成一次畫：輸出 暗色×ad＋亮色×uOp、alpha＝ad，用 (One, OneMinusSrcAlpha) 混色 → 跟分兩次畫的算式一樣
  float ad=clamp(.14+smoothstep(.7,.97,rim)*.85+pat*.45+base*.6+mer*.35,0.,1.)*uOp;   // .14：整片淡淡壓暗，亮背景上像有色玻璃罩
  //   （亮色先夾到 1 再乘 uOp：分兩次畫時亮殼的輸出也是先被夾到 1 才乘透明度）
  gl_FragColor=vec4(linearToOutputTexel(vec4(vec3(.03,.02,.06),1.)).rgb*ad+clamp(linearToOutputTexel(vec4(c*a,1.)).rgb,0.,1.)*uOp,ad);
#endif
}`;

// ───────────────────────── 地面範圍環 ─────────────────────────
const RING_VS = /* glsl */`
varying vec3 vP;
void main(){ vP=position; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;

const RING_FS = /* glsl */`
uniform float uShockR; uniform float uShockA; uniform float uSpoke; uniform float uTicks; uniform float uPulse; uniform float uRMax;
varying vec3 vP;
void main(){
  float r=length(vP.xz), fr=fwidth(r), iR=uInvR;
  if(r>uRMax+1.7*fr) discard;   // 效能：比邊界線、邊光、衝擊環都還外面的地方一定是空的（圓盤半徑 1.7，衝擊環跑完之後外圈一大片都用不到）→ 不算角度與各條線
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

// ───────────────────────── 地面痕跡（依元素） ─────────────────────────
// BASE＝一般混色（焦黑、霜、刮痕、龜裂，亮暗背景都看得到）；沒有 BASE＝加法發光（餘燼、電光、霜的亮點）
// uRev＝從中心擴散出去的半徑（0→1.15），uOp＝整體透明度
const DECAL_FS = /* glsl */`
uniform float uRev;
varying vec3 vP;
vec2 h22(vec2 p){ return vec2(h3(vec3(p,1.7)),h3(vec3(p,9.3))); }
// Voronoi：回傳（到最近邊界的距離, 格子亂數）
vec2 vor(vec2 p){ vec2 i=floor(p),f=fract(p); float d1=8.,d2=8.; vec2 id=vec2(0.);
  for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++){ vec2 b=vec2(float(x),float(y)), o=h22(i+b), r=b+o-f; float d=dot(r,r); if(d<d1){d2=d1;d1=d;id=i+b;} else if(d<d2) d2=d; }
  return vec2(sqrt(d2)-sqrt(d1), h3(vec3(id,3.1))); }
void main(){
  vec2 p=vP.xz; float r=length(p), fr=fwidth(r)+1e-4;
  if(r>uRev+.06) discard;   // 效能：痕跡還沒擴散到這裡（下面的 rev 一定是 0，而每一項都乘 rev）→ 不算雜訊（結果一樣）
  float an=atan(p.y,p.x); float T=uT;
  float rev=smoothstep(uRev+.02,uRev-.12,r+.08*(vn(vec3(p*3.,1.))-.5));
  float edgeN=r+.22*(vn(vec3(p*2.4,4.))-.5);
  vec3 c=vec3(0.); float a=0.;
#if EL==0
  // 火：焦黑燒痕（不規則邊）＋閃爍的餘燼點＋細細的熱裂紋
  float sc=smoothstep(1.02,.62,edgeN)*rev;
  #ifdef BASE
  if(sc<=0.) discard;   // 效能：燒痕範圍外（透明度 0）不算
  float n=vn(vec3(p*9.,2.)); c=mix(vec3(.04,.025,.015),vec3(.16,.09,.05),n*n); a=sc*(.68+.27*n);
  #else
  vec2 g=p*13.; vec2 gi=floor(g), gf=fract(g)-.5; float hh=h3(vec3(gi,5.)); vec2 o=(h22(gi)-.5)*.6;
  float em=smoothstep(.16,.02,length(gf-o))*step(.55,hh)*(.55+.45*sin(T*(6.+8.*hh)+hh*40.));
  float hc=smoothstep(.75,.97,rdg(vn(vec3(p*4.2,7.)),14.))*smoothstep(.95,.3,edgeN);
  float rim=exp(-abs(edgeN-.88)/.07)*rev*(.5+.5*vn(vec3(p*7.,T*2.)));        // 燒到的邊緣還在發紅
  float k=(em*1.3+hc*.8)*sc+rim; c=mix(vec3(1.,.3,.05),vec3(1.,.8,.4),em*.6)*k; a=k;
  #endif
#elif EL==1
  // 冰：放射狀霜花（主枝＋人字形側枝，越外越細）＋淡淡的霜面
  float K=13.; float ja=an+.12*(vn(vec3(r*5.,an*2.,3.))-.5); float ai=floor(ja/6.2831853*K+.5);
  float ln=.72+.32*h3(vec3(ai,2.,2.));                                   // 每根主枝長度不同
  float acr=(fract(ja/6.2831853*K+.5)-.5)*6.2831853/K*r;               // 到主枝的橫向距離（公尺比例）
  float reach=smoothstep(ln+.03,ln-.12,r)*rev;
  float w=.016*(1.15-r/ln);
  float spoke=band(acr,w,fr*1.2)*smoothstep(.02,.08,r);
  float side=gl1((r+abs(acr)*1.25)*14.,.05,fr*14.*1.5)*step(abs(acr),.09*(1.05-r/ln))*smoothstep(.06,.15,r);
  float frost=max(spoke,side*.75)*reach;
  float sheet=smoothstep(.75,.2,r+.25*(vn(vec3(p*6.,9.))-.5))*rev*(.35+.65*vn(vec3(p*14.,1.)));
  #ifdef BASE
  c=mix(vec3(.2,.38,.56),vec3(.9,.96,1.),spoke*.75+sheet*.5); a=frost*.9+sheet*.38;
  #else
  float gl=frost*(.4+.6*pow(max(0.,sin(r*9.-T*5.+ai)),6.));            // 光沿霜枝往外跑
  c=vec3(.6,.85,1.)*gl*1.2; a=gl*.8;
  #endif
#elif EL==2
  // 雷：地面放電裂紋（鋸齒放射線＋分岔，每 1/12 秒換形狀、亮度閃爍）
  float ts=floor(T*12.);
  float K=9.; float ja=an+.35*(vn(vec3(r*7.,ts*.37,1.))-.5)*smoothstep(0.,.3,r);
  float acr=(fract(ja/6.2831853*K+.5)-.5)*6.2831853/K*r;
  float ai=floor(ja/6.2831853*K+.5), ln=.7+.35*h3(vec3(ai,ts,4.));
  float mn=band(acr,.008*(1.2-r),fr)*smoothstep(ln,ln-.1,r);
  float K2=19.; float jb=an+.5*(vn(vec3(r*9.,ts*.53,8.))-.5);
  float acr2=(fract(jb/6.2831853*K2+.5)-.5)*6.2831853/K2*r, bi=floor(jb/6.2831853*K2+.5);
  float brl=step(.45,h3(vec3(bi,ts,6.)));
  float br=band(acr2,.005,fr)*smoothstep(.25,.35,r)*smoothstep(.7,.55,r)*brl;
  float crk=max(mn,br*.8)*rev;
  float scor=smoothstep(.55,.0,r+.15*(vn(vec3(p*5.,2.))-.5))*rev;   // 中心一小片燒黑
  #ifdef BASE
  c=vec3(.06,.04,.09); a=crk*.7+scor*.45;
  #else
  float fl=.65+.35*step(.5,fract(T*23.)); c=mix(vec3(.62,.42,1.),vec3(1.),.4)*crk*1.4*fl; a=crk*fl*.8;
  #endif
#elif EL==3
  // 風：螺旋刮痕（一段一段的細溝）＋被捲起往外散的揚塵
  float u=an/6.2831853*7.+log(max(r,.02))*2.6;
  float sid=floor(u+.5), dash=smoothstep(.2,.45,vn(vec3(sid*3.,r*6.,1.)));
  float scr=gl1(u,.05,fwidth(u)*1.3)*dash*smoothstep(.08,.2,r)*smoothstep(1.,.8,edgeN)*rev;
  float dust=smoothstep(1.05,.4,edgeN)*rev*smoothstep(.35,.75,vn(vec3(p*3.5-normalize(p+1e-4)*T*1.2,an*.5+T*.6)));
  #ifdef BASE
  c=mix(vec3(.66,.58,.46),vec3(.08,.07,.05),scr); a=dust*.45+scr*.75;
  #else
  float ph=fract(u*.0+r*1.5-T*1.6+h3(vec3(sid,2.,2.))); float run=smoothstep(0.,.05,ph)*(1.-smoothstep(.1,.35,ph));
  c=vec3(.5,1.,.82)*scr*(.35+run)*1.2; a=scr*(.35+run)*.7;
  #endif
#elif EL==4
  // 土：龜裂（Voronoi 裂縫＋放射長裂縫），裂開的地塊邊緣亮一點
  float reach=smoothstep(1.02,.8,edgeN)*rev;
  // 效能：龜裂範圍外每一項都是 0；發光那層只有中心 0.55 以內、前 0.8 秒有東西 → 這些地方不算 Voronoi（3×3 格）和它的扭曲雜訊（結果一樣）
  #ifdef BASE
  if(reach<=0.) discard;
  #else
  if(reach<=0.||r>=.55||T>=.8) discard;
  #endif
  vec2 v=vor(p*4.2+vec2(vn(vec3(p*3.,1.)),vn(vec3(p*3.,5.)))*.5);
  float K=7.; float ja=an+.3*(vn(vec3(r*4.,1.,7.))-.5); float acr=(fract(ja/6.2831853*K+.5)-.5)*6.2831853/K*r;
  float cw=.035*(1.2-r);
  float crk=max(smoothstep(cw,cw*.3,v.x/4.2),band(acr,.01*(1.3-r),fr)*smoothstep(.05,.15,r))*reach;
  float lip=smoothstep(cw*3.5,cw,v.x/4.2)*(1.-crk)*reach;
  #ifdef BASE
  c=mix(vec3(.62,.52,.4),vec3(.07,.05,.035),crk); a=crk*.85+lip*.28+reach*.12*v.y;
  #else
  c=vec3(1.,.62,.25)*crk*.35*smoothstep(.55,0.,r)*(1.-smoothstep(.2,.8,T)); a=c.r*.5;
  #endif
#else
  // 金：一圈圈細的光紋（範圍標記）
  float ring=gl1(r*7.,.03,fr*7.)*smoothstep(1.,.85,r)*rev;
  #ifdef BASE
  c=vec3(.08,.06,.02); a=ring*.35;
  #else
  c=vec3(1.,.85,.4)*ring*.6; a=ring*.4;
  #endif
#endif
#ifdef BASE
  gl_FragColor=vec4(c,clamp(a,0.,1.)*uOp);
#else
  gl_FragColor=vec4(c,uOp);   // 加法混色（SrcAlpha, One）
#endif
  #include <colorspace_fragment>
}`;

// ───────────────────────── 撐開瞬間的元素細絲 ─────────────────────────
const FIL_VS = /* glsl */`
attribute float aU; attribute float aS; varying float vU; varying float vS;
void main(){ vU=aU; vS=aS; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`;
const FIL_FS = /* glsl */`
uniform vec3 uCol; uniform float uHead; uniform float uOp; varying float vU; varying float vS;
void main(){ float tail=.5; float on=smoothstep(uHead-tail,uHead,vU)*(1.-smoothstep(uHead,uHead+.02,vU));
  float prof=1.-smoothstep(.15,1.,abs(vS)); float hot=smoothstep(uHead-.15,uHead,vU);
  float a=on*prof*uOp; vec3 c=mix(uCol,vec3(1.),.1+.3*hot)*a*1.1;
  gl_FragColor=vec4(c,1.);
  #include <colorspace_fragment>
}`;

// ── 效能：幾何模組層級快取（同參數只建一次、所有半球共用、永遠不釋放）──
const GEOS = {};
function domeGeos(mobile) {
  const k = mobile ? 1 : 0; if (GEOS[k]) return GEOS[k];
  const shell = new THREE.SphereGeometry(1, mobile ? 32 : 56, mobile ? 10 : 18, 0, Math.PI * 2, 0, Math.PI / 2);
  const ring = new THREE.CircleGeometry(1.7, mobile ? 48 : 96); ring.rotateX(-Math.PI / 2);   // 1.7：容得下往外跑的衝擊環
  const decal = new THREE.CircleGeometry(1.3, mobile ? 40 : 72); decal.rotateX(-Math.PI / 2);
  return GEOS[k] = { shell, ring, decal };
}
// 撐開瞬間的元素細絲幾何＋（土）小石塊的亂數：只跟元素、手機版有關 → 各算一次
const FILS = {}; let ROCK_GEO = null;
function filData(el, mobile) {
  const key = el * 2 + (mobile ? 1 : 0); if (FILS[key]) return FILS[key];
  const rnd = (() => { let a = 977 + el * 131; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })();
  const NFIL = mobile ? 14 : 28, NPF = el === 2 ? 12 : 10;
  const fP = [], fU = [], fS = [], fI = [];
  for (let i = 0; i < NFIL; i++) {
    const a0 = i / NFIL * Math.PI * 2 + rnd() * 0.3, em = 0.55 + 0.55 * rnd(), tw = el === 3 ? 1.0 + 0.4 * rnd() : (rnd() - 0.5) * 0.5, ph = rnd() * 6.28;
    for (let k = 0; k < NPF; k++) {
      const u = k / (NPF - 1); let x, y, z, nx, ny, nz, az;
      if (el === 4) {        // 土：貼著地面往外竄、拱起一點
        const rr = 1 + 0.5 * u; az = a0 + (rnd() - 0.5) * 0.05 * u; x = Math.cos(az) * rr; z = Math.sin(az) * rr; y = 0.04 + 0.18 * Math.sin(u * Math.PI) * (0.5 + 0.5 * rnd()); nx = 0; ny = 1; nz = 0;
      } else {
        let e = u * em; az = a0 + tw * u;
        if (el === 2 && k > 0 && k < NPF - 1) { az += (rnd() - 0.5) * 0.12; e += (rnd() - 0.5) * 0.06; }   // 雷：鋸齒
        if (el === 0) az += 0.05 * Math.sin(u * 9 + ph) * u;                                               // 火：扭動
        const rr = 1.012 + (el === 3 ? 0.08 * u : 0.02);
        nx = Math.cos(az) * Math.cos(e); ny = Math.sin(e); nz = Math.sin(az) * Math.cos(e); x = nx * rr; y = ny * rr; z = nz * rr;
      }
      const sx = -Math.sin(az), sz = Math.cos(az), w = 0.016 * (1 - 0.6 * u), v0 = fP.length / 3;
      fP.push(x + sx * w, y, z + sz * w, x - sx * w, y, z - sz * w, x + nx * w, y + ny * w, z + nz * w, x - nx * w, y - ny * w, z - nz * w);
      fU.push(u, u, u, u); fS.push(1, -1, 1, -1);
      if (k < NPF - 1) fI.push(v0, v0 + 1, v0 + 4, v0 + 4, v0 + 1, v0 + 5, v0 + 2, v0 + 3, v0 + 6, v0 + 6, v0 + 3, v0 + 7);
    }
  }
  const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(fP, 3));
  geo.setAttribute('aU', new THREE.Float32BufferAttribute(fU, 1)); geo.setAttribute('aS', new THREE.Float32BufferAttribute(fS, 1)); geo.setIndex(fI);
  const RK = [];   // 土：範圍裡的小石塊（亂數接在細絲後面，順序跟以前一樣）
  if (el === 4) { const NR = mobile ? 8 : 18;
    for (let i = 0; i < NR; i++) { const a = rnd() * Math.PI * 2, r = 0.15 + 0.75 * Math.sqrt(rnd()); RK.push({ x: Math.cos(a) * r, z: Math.sin(a) * r, vy: 1.1 + 0.9 * rnd(), d: 0.02 + 0.12 * rnd(), s: 0.022 + 0.03 * rnd(), ax: new THREE.Vector3(rnd() - 0.5, rnd() - 0.5, rnd() - 0.5).normalize(), sp: 4 + 8 * rnd() }); } }
  return FILS[key] = { geo, RK };
}

// 建一組半球（跟半徑無關的部分）；init(R, L) 再設定跟這次施放有關的值
function buildDome(el, mobile) {
  const col = new THREE.Color(COL[el]);
  const defines = { EL: el };
  // 共用 uniforms（殼和環各一份透明度）
  const base = { uCol: { value: col }, uT: { value: 0 }, uInvR: { value: 1 } };
  const US = { ...base, uOp: { value: 0 }, uFlash: { value: 0 }, uDiss: { value: 0 }, uScan: { value: 0 }, uScanA: { value: 0 } };
  const UR = { ...base, uOp: { value: 0 }, uShockR: { value: 1 }, uShockA: { value: 0 }, uSpoke: { value: 0 }, uTicks: { value: 24 }, uPulse: { value: 0 }, uRMax: { value: 1.7 } };

  const obj = new THREE.Group();
  const { shell: shellGeo, ring: ringGeo, decal: decalGeo } = domeGeos(mobile);

  const mats = [], meshes = [];
  const add = (geo, mat, order) => { mats.push(mat); const m = new THREE.Mesh(geo, mat); m.renderOrder = order; m.userData.ro = order; m.frustumCulled = false; obj.add(m); meshes.push(m); return m; };
  const mkRing = (dark, order) => add(ringGeo, new THREE.ShaderMaterial({
    uniforms: UR, vertexShader: RING_VS, fragmentShader: COMMON + RING_FS, defines: dark ? { ...defines, DARK: 1 } : defines,
    transparent: true, depthWrite: false, depthTest: true, side: THREE.DoubleSide, blending: dark ? THREE.NormalBlending : THREE.AdditiveBlending }), order);
  const ringD = mkRing(true, 0);
  // 殼正面：暗＋亮一次畫（premultiplied）；殼背面：只有亮的（加法）。背面排在正面後面畫（加法混色，先後不影響結果）
  add(shellGeo, new THREE.ShaderMaterial({ uniforms: US, vertexShader: SHELL_VS, fragmentShader: COMMON + SHELL_FS, defines,
    transparent: true, depthWrite: false, depthTest: true, side: THREE.FrontSide,
    blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor }), 1);
  add(shellGeo, new THREE.ShaderMaterial({ uniforms: US, vertexShader: SHELL_VS, fragmentShader: COMMON + SHELL_FS, defines: { ...defines, BACKF: 1 },
    transparent: true, depthWrite: false, depthTest: true, side: THREE.BackSide, blending: THREE.AdditiveBlending }), 2);
  const ringB = mkRing(false, 3);

  // 地面痕跡：一般混色（焦黑／霜／刮痕／龜裂）＋加法發光（餘燼／電光／霜的亮點）
  const UD = { ...base, uOp: { value: 0 }, uRev: { value: 0 } };
  const decals = [];
  for (const [isBase, order] of [[true, 0], [false, 2]]) {
    decals.push(add(decalGeo, new THREE.ShaderMaterial({ uniforms: UD, vertexShader: RING_VS, fragmentShader: COMMON + DECAL_FS, defines: isBase ? { ...defines, BASE: 1 } : defines,
      transparent: true, depthWrite: false, depthTest: true, side: THREE.DoubleSide, blending: isBase ? THREE.NormalBlending : THREE.AdditiveBlending }), order));
  }

  // 撐開瞬間從底部射出的元素細絲（十字交叉的細帶，任何角度都看得到）
  const FD = filData(el, mobile);
  const UF = { uCol: base.uCol, uHead: { value: 0 }, uOp: { value: 0 } };
  const fil = add(FD.geo, new THREE.ShaderMaterial({ uniforms: UF, vertexShader: FIL_VS, fragmentShader: FIL_FS, transparent: true, depthWrite: false, depthTest: true, side: THREE.DoubleSide, blending: THREE.AdditiveBlending }), 4);

  // 土：範圍裡的小石塊被震得跳起來、落地
  let rocks = null; const RK = FD.RK;
  if (el === 4) {
    if (!ROCK_GEO) ROCK_GEO = new THREE.DodecahedronGeometry(1, 0);
    const rm = new THREE.MeshLambertMaterial({ color: 0x6e5a45, emissive: 0x231a10, flatShading: true }); mats.push(rm);
    rocks = new THREE.InstancedMesh(ROCK_GEO, rm, RK.length); rocks.frustumCulled = false; rocks.renderOrder = 1; rocks.userData.ro = 1; obj.add(rocks); meshes.push(rocks);
  }

  let age = 0, R = 1, L = 0.8, TOTAL = 1;
  return {
    obj,
    // 每次施放（新建或從池子拿出來）都呼叫：把所有會變的狀態設回一開始的值
    init(R1, L1) {
      R = R1; L = L1; TOTAL = T_GROW + L + T_FADE; age = 0;
      base.uT.value = 0; base.uInvR.value = 1 / R;
      US.uOp.value = 0; US.uFlash.value = 0; US.uDiss.value = 0; US.uScan.value = 0; US.uScanA.value = 0;
      UR.uOp.value = 0; UR.uShockR.value = 1; UR.uShockA.value = 0; UR.uSpoke.value = 0; UR.uPulse.value = 0; UR.uRMax.value = 1.7;
      UR.uTicks.value = Math.max(24, Math.round(2 * Math.PI * R / 0.22));
      UD.uOp.value = 0; UD.uRev.value = 0; UF.uHead.value = 0; UF.uOp.value = 0;
      const lift = RING_LIFT / R;   // obj 會整體縮放 R 倍，所以抬高量要先除回來
      for (const m of meshes) { m.renderOrder = m.userData.ro; m.visible = true; }
      ringD.position.y = lift; ringB.position.y = lift; decals[0].position.y = lift * 0.5; decals[1].position.y = lift * 0.5;
      if (rocks) { rocks.instanceMatrix.array.fill(0); rocks.instanceMatrix.needsUpdate = true; }
      obj.position.set(0, 0, 0); obj.quaternion.identity(); obj.scale.setScalar(R * 0.15); obj.visible = true; obj.renderOrder = 0;
    },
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
      // 效能：地面環最外面有東西的半徑（邊光往外 0.6/R 以後小到看不見；衝擊環還在跑就要包到它）→ 更外面的像素在著色器裡直接丟掉
      UR.uRMax.value = Math.max(1 + 0.6 / R, UR.uShockA.value > 0 ? UR.uShockR.value + 0.05 / R : 0);
      UR.uSpoke.value = 1.2 * Math.exp(-age / 0.09);
      UR.uPulse.value = age > T_GROW ? ((age - T_GROW) / 0.55) % 1 : 0;
      UD.uOp.value = clamp(age / 0.03, 0, 1) * (1 - tf);
      UD.uRev.value = 1.15 * (1 - Math.pow(1 - clamp(age / 0.28, 0, 1), 3));
      if (el === 4) decals[1].visible = t < 0.8;   // 效能：土的發光痕跡 0.8 秒後整層是 0 → 不畫
      UF.uHead.value = age / 0.2 * 1.5; UF.uOp.value = 1 - clamp((age - 0.17) / 0.1, 0, 1); fil.visible = UF.uOp.value > 0;
      if (rocks) {
        for (let i = 0; i < RK.length; i++) {
          const k = RK[i], ta = Math.max(0, age - k.d), y = Math.max(0, k.vy * ta - 3.5 * ta * ta), sc = k.s * (ta > 0 ? 1 : 0) * (1 - tf);
          _q.setFromAxisAngle(k.ax, ta * k.sp * (y > 0 ? 1 : 0.2)); _m.compose(_p.set(k.x, k.s * 0.6 + y, k.z), _q, _s.set(sc, sc * 0.8, sc)); rocks.setMatrixAt(i, _m);
        }
        rocks.instanceMatrix.needsUpdate = true;
      }
      return age < TOTAL;
    },
    kill() { obj.removeFromParent(); if (rocks) rocks.dispose(); },   // 池子滿了：只釋放專屬的幾何，材質不 dispose（重用過的材質身上掛著好幾種場景狀態的 program，一釋放會全部被刪、下次重編），放掉讓 GC 收（幾何是共用的，也不釋放）
  };
}
// ── 效能：整組回收。半球播完時不把材質丟掉，整組（群組＋網格＋材質）收進池子；下次同元素（同手機版）直接拿出來、init() 把所有狀態設回一開始再用 ──
//   施放那一格不必重建材質、上傳頂點；每種最多留 POOL_MAX 組，超過的照舊釋放。回傳一次性的租約：dispose 兩次、或舊租約之後還被 update 都不會動到下一位使用者
const POOL = new Map(), POOL_MAX = 8;
export function createDome(opts = {}) {
  const el = clamp(Math.round(typeof opts.el === 'number' ? opts.el : 5), 0, 5);
  const R = Math.max(0.2, +opts.radius || 2.5), L = clamp(opts.linger ?? 0.8, 0.5, 1), mobile = !!opts.mobile;
  const key = el * 2 + (mobile ? 1 : 0), a = POOL.get(key), B = (a && a.pop()) || buildDome(el, mobile);
  B.init(R, L); let dead = false;
  return {
    obj: B.obj,
    update(t, dt) { return dead ? false : B.update(t, dt); },
    dispose() { if (dead) return; dead = true; B.obj.removeFromParent(); let p = POOL.get(key); if (!p) POOL.set(key, p = []); if (p.length < POOL_MAX) p.push(B); else B.kill(); },
  };
}
export const DOME_TIMING = { grow: T_GROW, fade: T_FADE };
