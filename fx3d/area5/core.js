// fx3d/area5/core.js — 範圍招式新版：衝擊環、光柱、漩渦、隕石 × 五系（2026-12-22 使用者看圖選定；設定的招式特效風格「新版」才用）
// 材質跟元素球（orb5）同一套；每一系只用自己的顏色；動畫都在頂點著色器裡用 uT 算，每招 1～4 個 draw call。
// 介面同 classic：create*(el, opts) → { obj, update(t, dt) → false＝播完, dispose() }。衝擊環半徑約 2.2、光柱高 3（底在原點）、漩渦半徑約 1.5（面向 +Z）、隕石 from → 原點
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js';
import { KIT as K, createOrb } from '../orb5/core.js';
// 遊戲裡的倍率（火、冰、雷、風、土），補回主程式照舊版尺寸校的 novaEl、meteorEl
export const AREA_K = { Nova: [1, 1.4, 1.2, 1, 1], Pillar: [1.3, 1.35, 1.3, 1.3, 1.5], Vortex: [1, 1, 1, 1, 1], Meteor: [1, 1, 1, 1, 1.3] };
const V3 = THREE.Vector3;
const FN = /* glsl */`
float eo(float x){ x=clamp(x,0.,1.); return 1.-(1.-x)*(1.-x)*(1.-x); }
float pop(float x){ x=max(x,0.); return x<1.?1.10*eo(x):1.+.10*exp(-(x-1.)*4.); }
vec3 ringP(float a,float R,float y){ return vec3(cos(a)*R,y,sin(a)*R); }
vec3 jg(float s,float id,float amp,float fr,float n){ float x=s*n,i=floor(x),f=fract(x); vec3 a=sdir(id*13.1+i+fr),b=sdir(id*13.1+i+1.+fr); return mix(a,b,f)*amp; }
`;
// 火舌：一條寬帶，邊緣被雜訊撕開；根部白熱 → 金黃 → 橘 → 暗紅
const FLAME_F = `${K.HEAD}${K.COL(0)} varying vec2 vU; varying float vA,vR;
void main(){ float s=vU.x,y=vU.y; float n=vn(vec3(s*3.4-uT*4.2,y*1.7+vR*17.,vR*31.)),m=vn(vec3(s*8.-uT*7.,y*4.2+vR*9.,vR*11.)); float yy=y+(n-.5)*.75*s; float d=(1.-yy*yy)*(1.05-.55*s)+(n-.5)*.75+(m-.5)*.42-s*.38; d-=(1.-vA)*1.1;
  float e=smoothstep(1.,.6,abs(y))*smoothstep(0.,.16,s); float al=smoothstep(.06,.50,d)*e*smoothstep(1.,.85,s); if(al<.01) discard; float h=clamp(d*1.05-s*.25,0.,1.); vec3 c=mix(DK*1.3,MAIN*1.15,smoothstep(.06,.30,h)); c=mix(c,SUB*vec3(1.,.80,.6),smoothstep(.40,.78,h)); c=mix(c,HI,smoothstep(.86,1.,h)*.6); gl_FragColor=vec4(c*al*.80,al*.46); }`;
// 實體塊（冰晶、岩石）共用頂點：place() 給位置、長軸方向、尺寸、自轉
const SOLID_V = place => `${K.HEAD}${FN} attribute float aId; varying vec3 vN,vV,vL,vP; varying float vR,vS,vG;\n${place}
void main(){ vec3 o,d=vec3(0.,1.,0.),S; float an=0.; vS=0.; vG=0.; place(o,d,S,an,vS,vG); mat3 B=basis(normalize(d)); float c=cos(an),s=sin(an); mat3 T=mat3(c,0.,-s,0.,1.,0.,s,0.,c); vec3 q=T*position,n=T*normalize(normal);
  vN=normalize(normalMatrix*(B*normalize(n/max(S,vec3(1e-4))))); vL=position; vP=position*1.6+aId*3.; vR=h1(aId+3.); vec4 mv=modelViewMatrix*vec4(B*(q*S)+o,1.); vV=projectionMatrix[2][3]==0.?vec3(0.,0.,1.):-mv.xyz; gl_Position=S.y<.002?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
// 光斑：中心亮、放射狀細紋（雷、收尾爆閃）
const GLOW_V = (r, k) => `${K.HEAD}${FN} varying vec2 vU; varying float vA; void main(){ vU=position.xy; float R=${r}; vA=${k}; vec4 mv=modelViewMatrix*vec4(0.,OFFY,0.,1.); mv.xy+=vU*length(modelViewMatrix[0].xyz)*R; gl_Position=vA<.01?vec4(2.,2.,2.,1.):projectionMatrix*mv; }`;
const GLOW_F = el => `${K.HEAD}${K.COL(el)} varying vec2 vU; varying float vA; void main(){ float d=length(vU),a=atan(vU.y,vU.x); float ray=.4+.8*vn(vec3(cos(a)*4.,sin(a)*4.,floor(uT*18.)*1.7)); float g=pow(max(0.,1.-d),2.6)*ray,c=1.-smoothstep(.10,.17,d); vec3 e=(MAIN*g*.9+HI*c)*vA; gl_FragColor=vec4(e,clamp(c+g*.3,0.,1.)*vA); }`;

// ───── 衝擊環（1 秒，往外擴到 2.2）
const NOVA = {
  fire: n => `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),in2=step(${n * .72 | 0}.,aId); float an=aId/${n}.*6.2832*(1.+in2*2.)+r*.4, e=eo(uT/.72); float R=mix(.25+1.75*e,.15+1.05*e*r2,in2); float H=(.62+.95*r)*(1.-.35*e)*eo(uT/.10)*(1.-smoothstep(.62,1.,uT)*.6);
    float y=s*H; vec3 p=ringP(an+s*.35*sin(aId*7.+uT*5.),R+s*s*(.18+.55*(1.-e)),y); p.xz+=vec2(sin(uT*7.+aId+s*4.),cos(uT*6.+aId*2.+s*4.))*.05*s; w=(.24+.15*r2)*(1.-.45*s)*(.6+.6*e); a=1.-smoothstep(.55+.15*r,.92+.08*r,uT); return p; }`,
  emb: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.),an=h1(aId+5.)*6.2832,t=max(0.,uT-(1.-s)*.05); float R=.2+(1.2+1.6*r)*eo(t/.8); w=.014*(.5+r2)*sin(3.1416*pow(s,1.5)); a=1.-smoothstep(.4+.4*r2,.6+.4*r2,uT); return ringP(an+t*.4,R,(1.6+1.8*r2)*t-2.2*t*t+.05); }`,
  ice: n => `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),k=(aId+.5)/${n}.; float R=.30+1.80*sqrt(k), q=aId*2.39996; float t0=.02+.34*k, u=pop((uT-t0)/.13); float br=smoothstep(.70+.12*r,1.,uT); vec3 out1=vec3(cos(q),0.,sin(q)); d=normalize(vec3(0.,1.,0.)+out1*(.25+.5*r)); float L=(.34+.50*r2)*(1.15-.35*k); S=vec3(.085+.07*r,L*u,.085+.07*r)*step(t0,uT)*(1.-br*br); o=out1*R+vec3(0.,-.05-.5*br*br,0.); an=r*6.; sm=0.; g=0.; }`,
  iceS: `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),q=r*6.2832,t=max(0.,uT-.05-.3*r2); float R=(.3+1.5*r2)+(.5+.8*r)*t; o=vec3(cos(q)*R,(1.2+1.4*r)*t-2.6*t*t+.1,sin(q)*R); d=normalize(sdir(aId+20.)+sin(uT*9.+aId)*.6); S=vec3(.022,.05+.05*r,.022)*step(.001,t)*(1.-smoothstep(.6,.95,uT)); an=uT*8.; sm=1.; g=0.; }`,
  chill: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),e=eo(uT/.8); float an=aId*2.39996+s*(.9+r)+uT*.5,R=(.3+1.8*r2)*e+.15; w=(.12+.14*r)*sin(3.1416*s); a=.9*smoothstep(0.,.15,uT)*(1.-smoothstep(.55,1.,uT)); return ringP(an,R,.06+.16*r+.15*uT); }`,
  bolt: n => `${FN} vec3 rp(float a,float R,float fr,float id){ return ringP(a,R,.10+.10*sin(a*3.+fr)); } vec3 curve(float s,out float w,out float a){ float fr=floor(uT*18.)*3.7+aId,e=eo(uT/.7),R=.2+1.95*e; float fl=.5+.5*step(.3,h1(aId+floor(uT*24.)*1.7)); a=fl*(1.-smoothstep(.6,1.,uT)); float q=aId/${n}.*6.2832;
    if(aId<${n}.){ float an=q+s*(6.2832/${n}.)*1.5; w=.095*(.6+.6*h1(aId+fr))*(1.-.35*e); return rp(an,R,fr,aId)+jg(s,aId,.10,fr,6.)*sin(3.1416*s); }
    if(aId<${2 * n}.){ vec3 d=normalize(vec3(cos(q),.35+.9*h1(aId+fr),sin(q))+sdir(aId+fr)*.35); w=.066*(1.-s*.9); return rp(q,R,fr,aId)+d*s*(.40+.65*h1(aId+fr+2.))+jg(s,aId,.07,fr,6.)*s; }
    float qq=h1(aId+fr)*6.2832; vec3 d=vec3(cos(qq),0.,sin(qq)); w=.060*(1.-s*.6)*(1.-e*.4); a*=1.-smoothstep(.45,.85,uT); return d*s*R+vec3(0.,.12,0.)+jg(s,aId,.26,fr,8.)*sin(3.1416*s); }`,
  wind: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.),bl=step(aId,5.5),e=eo(uT/.75); float an=aId*mix(2.39996,1.0472,bl)+s*mix(1.1+1.3*r,1.5,bl)-uT*mix(5.+4.*r,7.,bl); float R=(.2+1.95*e*mix(.45+.55*sqrt(r2),.95,bl))*(.90+.12*s); w=mix(.012+.022*r*r,.13,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=smoothstep(0.,.05,uT)*(1.-smoothstep(.5+.2*r,.85+.15*r,uT)); return ringP(an,R,.08+mix(r3*.75,.22+.2*sin(aId*2.),bl)*(1.-.35*e)+.12*s); }`,
  rock: n => `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),k=(aId+.5)/${n}.; float R=.35+1.70*sqrt(k),q=aId*2.39996,t0=.02+.36*k,t=uT-t0; vec3 u=vec3(cos(q),0.,sin(q)); float up=pop(t/.12), sink=smoothstep(.72,1.,uT); d=normalize(vec3(0.,1.,0.)+u*(.45+.7*r)); float L=.36+.40*r2; S=vec3(.24+.13*r,L,.18+.12*r2)*step(0.,t); o=u*R+vec3(0.,-L*.95+up*L*.95-sink*.95,0.); an=r*6.; sm=0.; g=exp(-max(t,0.)*7.)*.35; }`,
  rub: `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),q=r*6.2832,t=max(0.,uT-.03-.32*r2); float R=.3+1.4*r2+(.6+.8*r)*t; o=vec3(cos(q)*R,max(.02,(1.8+1.6*h1(aId+9.))*t-4.6*t*t),sin(q)*R); d=sdir(aId+20.); S=vec3(.03+.05*r*r)*step(.001,t)*(1.-smoothstep(.8,1.,uT)); an=uT*7.; sm=1.; g=0.; }`,
  grit: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.),an=h1(aId+5.)*6.2832,e=eo((uT-(1.-s)*.10)/.75); w=.018*(.5+r2)*sin(3.1416*pow(s,.8)); a=1.-smoothstep(.45,.85,uT); return ringP(an,.2+(1.3+1.1*r)*e,.04+.55*r2*sin(3.1416*min(1.,e))); }`,
};
// ───── 光柱（2 秒，高 3）
const PIL = {
  fire: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),lf=.42+.3*r,k=floor(uT/lf+r2),ph=fract(uT/lf+r2); float gr=eo(uT/.25),y0=ph*2.5*gr*(.75+.25*r); float an=aId*2.39996+k+uT*3.2,R=(.34-.10*y0/2.5)*(.35+.65*sqrt(h1(aId+k*3.)))*(1.-.4*s); float y=y0+s*(.75+.55*r)*gr; float th=an+s*1.0; vec3 p=ringP(th,R+.10*sin(y*3.-uT*7.+aId)*s,y); w=(.27+.12*r2)*(1.-.35*s)*(1.-.35*y0/2.5); a=sin(3.1416*min(1.,ph*1.15+.08))*.35+.65; a*=1.-smoothstep(1.55,2.,uT); return p; }`,
  base: n => `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.); float an=aId/${n}.*6.2832+uT*1.4,R=.40+.16*sin(uT*4.+aId)+s*.30; w=(.17+.09*r2)*(1.-.4*s); a=eo(uT/.15)*(1.-smoothstep(1.5,1.95,uT)); return ringP(an+s*.6,R,s*(.45+.4*r)*(.8+.2*sin(uT*9.+aId*3.))); }`,
  emb: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.),lf=.6+.5*r2,ph=max(0.,fract(uT/lf+r)-(1.-s)*.05); float an=aId*2.4+uT*2.5+ph*3.; w=.013*(.5+r2)*sin(3.1416*pow(s,1.5)); a=smoothstep(0.,.1,ph)*(1.-smoothstep(.6,.95,ph))*(1.-smoothstep(1.6,2.,uT)); return ringP(an,.35+.45*ph*r+.1,ph*3.4); }`,
  ice: n => `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),big=step(aId,.5),md=step(aId,6.5); float q=aId*2.39996,t0=big>.5?0.:.05+.02*aId; vec3 u=vec3(cos(q),0.,sin(q)); float k=pop((uT-t0)/.18),br=smoothstep(1.62+.2*r,2.,uT); float L=big>.5?2.75:mix(.45+.35*r2,1.15+.75*r2,md),W=big>.5?.34:mix(.10+.05*r,.17+.08*r,md),R=big>.5?0.:mix(.55+.28*r,.27+.08*r,md); d=normalize(vec3(0.,1.,0.)+u*(big>.5?0.:mix(.75+.4*r,.22+.16*r,md))); S=vec3(W,L*k,W)*step(t0,uT)*(1.-br*br); o=u*R+vec3(0.,-.05,0.); an=r*6.; sm=0.; g=0.; }`,
  iceS: `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),q=r*6.2832+uT*(.6+.6*r2),b=smoothstep(1.6,2.,uT); float R=.65+.45*r2+b*.7,y=.2+2.3*h1(aId+7.)*eo(uT/.5)+.1*sin(uT*2.+aId); o=vec3(cos(q)*R,y-b*b*.6,sin(q)*R); d=normalize(sdir(aId+20.)+sin(uT*2.+aId)*.4); S=vec3(.028,.075+.06*r,.028)*eo((uT-.1)/.3)*(1.-smoothstep(1.75,2.,uT)); an=uT*2.; sm=1.; g=0.; }`,
  chill: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.); float an=aId*2.39996+s*(1.6+r)+uT*.8,R=.45+.6*r2+.25*uT*.5; w=(.13+.14*r)*sin(3.1416*s); a=.85*smoothstep(0.,.25,uT)*(1.-smoothstep(1.5,2.,uT)); return ringP(an,R,.08+.35*r*r+.08*sin(uT*2.+aId)); }`,
  bolt: n => `${FN} vec3 tk(float s,float id,float fr){ float q=id*2.4+fr; vec3 top=vec3(cos(q)*.34,3.1,sin(q)*.34),bt=vec3(cos(q*1.7)*.12,0.,sin(q*1.7)*.12); return mix(top,bt,s)+jg(s,id,.30,fr,11.)*sin(3.1416*min(1.,s*1.02)); }
    vec3 curve(float s,out float w,out float a){ float fr=floor(uT*16.+h1(aId+9.))*3.7,fl=.45+.55*step(.3,h1(aId+floor(uT*24.)*1.7)); a=fl*(1.-smoothstep(1.55,2.,uT)); float gr=min(1.,uT/.07);
    if(aId<${n}.){ w=.085*(.45+.75*h1(aId+fr))*(aId<1.5?1.6:1.); return tk(s*gr,aId,fr); }
    if(aId<${3 * n}.){ float pr=mod(aId,${n}.),s0=floor((.08+.8*h1(aId+6.+fr))*11.)/11.; vec3 d=normalize(vec3(cos(aId*2.4+fr),-.55,sin(aId*2.4+fr))+sdir(aId+fr)*.4); w=.048*(1.-s*.9); return tk(s0,pr,floor(uT*16.+h1(pr+9.))*3.7)+d*s*(.5+.7*h1(aId+4.+fr))+jg(s,aId,.06,fr,7.)*s; }
    float q=aId*2.4+fr; w=.045*(1.-s*.9); return vec3(cos(q),.03,sin(q))*s*(.6+.7*h1(aId+fr))+jg(s,aId,.09,fr,7.)*s*vec3(1.,.35,1.); }`,
  wind: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.),bl=step(aId,7.5),gr=eo(uT/.35); float y=mix(fract(r3+uT*(.35+.3*r))*2.6,aId*.36+.12,bl)+s*mix(.35+.4*r,.30,bl); y*=gr; float R=(.16+.30*y*.75+.10*y*y*.35)*mix(.55+.6*r2,1.02,bl); float an=aId*mix(2.39996,2.1,bl)+s*mix(2.+1.8*r,3.4,bl)-uT*mix(8.+4.*r,9.5-aId*.4,bl); w=mix(.012+.022*r*r,.085+.012*aId,bl)*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),1.7))),.8); a=gr*(1.-smoothstep(1.5,1.95,uT))*mix(sin(3.1416*fract(r3+uT*(.35+.3*r))),1.,bl); vec3 p=ringP(an,R,y); p.x+=.10*sin(y*1.6-uT*3.)*y*.5; return p; }`,
  rock: n => `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),big=step(aId,4.5); float q=aId*2.39996,t0=.03*aId*mix(.35,1.,big),t=uT-t0; vec3 u=vec3(cos(q),0.,sin(q)); float up=eo(t/.17),sink=smoothstep(1.62,2.,uT); float L=aId<.5?1.75:mix(.30+.25*r2,.95+.50*r2,big),W=aId<.5?.42:mix(.20+.10*r,.28+.08*r,big),R=aId<.5?0.:mix(.66+.25*r,.38+.08*r,big); d=normalize(vec3(0.,1.,0.)+u*(aId<.5?.03:mix(.7,.16+.10*r,big))); S=vec3(W,L,W*(.75+.3*r2))*step(0.,t); o=u*R+vec3(0.,-L*.95+up*L*1.75-sink*(L*1.8+.2)+.02*sin(uT*60.)*exp(-t*6.),0.); if(big<.5) o.y-=up*L*.75; an=r*6.; sm=0.; g=exp(-max(t,0.)*5.)*.3; }`,
  rub: `void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float sm,out float g){ float r=h1(aId+3.),r2=h1(aId+11.),q=r*6.2832,t=max(0.,uT-.12*r2); float R=.35+(.55+.9*r)*min(t,.7),y=(2.2+2.6*r2)*t-4.*t*t; o=vec3(cos(q)*R,max(.03,y),sin(q)*R); d=sdir(aId+20.); S=vec3(.035+.075*r*r)*step(.001,t)*(1.-smoothstep(1.6,1.95,uT)); an=min(uT,.9)*7.; sm=1.; g=0.; }`,
  grit: `${FN} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+17.),ph=fract(uT*(.8+.5*r)+r2); float an=aId*2.4+s*(1.3+r)+uT*2.; w=.014*(.5+r2)*sin(3.1416*pow(s,.8)); a=.8*sin(3.1416*ph)*(1.-smoothstep(1.4,1.8,uT)); return ringP(an,.6+.35*r,ph*1.7*(.4+.6*r2)+s*.12); }`,
};
// ───── 漩渦（2.8 秒：0～2.3 往中心捲、2.3～2.45 塌縮、之後爆開）；圓盤面向 +Z，中心往後凹
const VX = `${FN} float col(){ return 1.-eo((uT-2.2)/.22); } float bst(){ return eo((uT-2.42)/.36); } float gr(){ return eo(uT/.45); }
vec3 sp(float an,float R){ float z=-.75*exp(-R*1.7)+.12; return vec3(cos(an)*R,sin(an)*R,z); }`;
const spiral = (arm, turn, wd) => `${VX} vec3 curve(float s,out float w,out float a){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.); float b=bst(),c=col(); if(uT>2.42){ float an=aId*2.39996; float R=.05+(1.0+.9*r)*b*(.55+.45*s); w=(${wd})*.7*(1.-b)*sin(3.1416*s); a=1.-b; return vec3(cos(an+s*.4)*R,sin(an+s*.4)*R,.1+.5*(r2-.5)*b); }
  float ph=fract(uT*(.42+.25*r)+r2); float R=(1.55*pow(1.-ph,.8)*(1.-.45*s)+.05)*gr()*c; float an=${arm}+ph*${turn}+s*(1.1+.7*r)+uT*2.4; w=(${wd})*(.35+.65*min(1.,R))*pow(max(0.,sin(3.1416*pow(clamp(s,0.,1.),.8))),.8); a=smoothstep(0.,.18,ph)*(1.-smoothstep(.88,1.,ph))*smoothstep(0.,.2,uT); return sp(an,R)+vec3(0.,0.,(r3-.5)*.22); }`;
const VOR = {
  fire: spiral('floor(mod(aId,4.))*1.5708+(r3-.5)*.9', '3.6', '.20+.12*r2'), emb: spiral('aId*2.39996', '3.6', '.014'),
  ice: spiral('floor(mod(aId,3.))*2.0944+(r3-.5)*1.1', '3.2', '.05+.07*r2'), wind: spiral('aId*2.39996', '4.', 'aId<9.5?.11:.013+.024*r*r'), grit: spiral('floor(mod(aId,3.))*2.0944+(r3-.5)*1.3', '3.', '.012+.030*r2'),
  sol: (lo, hi, sm) => `${VX.replace(FN, '')} void place(out vec3 o,out vec3 d,out vec3 S,out float an,out float s1,out float g){ float r=h1(aId+3.),r2=h1(aId+13.),r3=h1(aId+29.),b=bst(); float ph=fract(uT*(.36+.2*r)+r2),R=(1.5*pow(1.-ph,.8)+.06)*gr()*col(),q=floor(mod(aId,3.))*2.0944+(r3-.5)*1.2+ph*3.2+uT*2.4+.6; o=sp(q,R)+vec3(0.,0.,(r3-.5)*.3); float k=smoothstep(0.,.15,ph)*(1.-smoothstep(.9,1.,ph)*.6); if(uT>2.42){ o=sdir(aId+2.)*(.08+1.7*b*(.5+.7*r)); k=1.-b; } d=normalize(vec3(-sin(q),cos(q),.2)+sdir(aId)*.5); float z=mix(${lo},${hi},r2*r2)*k; S=${sm ? 'vec3(z*.42,z*1.3,z*.42)' : 'vec3(z)'}; an=uT*(2.+3.*r); s1=1.; g=0.; }`,
  bolt: n => `${VX} vec3 curve(float s,out float w,out float a){ float fr=floor(uT*16.+h1(aId+9.))*3.7,r=h1(aId+3.),b=bst(); float fl=.5+.5*step(.3,h1(aId+floor(uT*24.)*1.7)); a=fl*smoothstep(0.,.15,uT); if(uT>2.42){ vec3 d=sdir(aId+floor(uT*18.)); w=.07*(1.-s*.85)*(1.-b*.6); a=1.-b; return d*s*(.4+1.3*b)+jg(s,aId,.12,fr,8.)*s; }
    float arm=mod(aId,5.)*1.2566; if(aId<${n}.){ float R=(.06+1.45*s*(.85+.3*r))*gr()*col(); w=.062*(1.-.55*s)*(.6+.7*h1(aId+fr)); return sp(arm+uT*3.6-s*2.6+(r-.5)*.4,R)+jg(s,aId,.13,fr,9.)*(.25+s)*col(); }
    float s0=.2+.7*h1(aId+6.+fr),R=(.06+1.45*s0)*gr()*col(),q=arm+uT*3.6-s0*2.6; w=.030*(1.-s*.9); vec3 d=normalize(vec3(cos(q+1.),sin(q+1.),.3)+sdir(aId+fr)*.7); return sp(q,R)+(d*s*(.2+.3*h1(aId+4.))+jg(s,aId,.05,fr,6.)*s)*col(); }`,
};

function run(dur, parts, opts, off = 0) {
  const obj = new THREE.Group(); obj.scale.setScalar(opts.scale ?? 1);
  const U = { uT: { value: 0 }, uF: { value: 0 }, uH: { value: .5 }, uSeed: { value: ((opts.seed ?? 1) * .6180339) % 1 * 9 }, uD: { value: new V3(0, 1, 0) }, uUp: { value: new V3(0, 1, 0) } };
  for (const p of parts) obj.add(p(U));
  const k = dur / (opts.dur && opts.dur !== dur ? opts.dur : dur);   // 遊戲指定長度時整段加快或放慢
  return { obj, update(t) { U.uT.value = t * k; U.uH.value = Math.min(1, Math.max(0, (dur - t * k) / .5)); return t * k < dur; }   /* uH：最後 0.5 秒淡出（長度不固定的招式用） */, dispose() { obj.traverse(o => { if (o.material) o.material.dispose(); }); } };
}
const box = (g, r, y0, y1) => { const b = g.clone ? Object.assign(new THREE.InstancedBufferGeometry(), {}) : g; b.index = g.index; for (const k in g.attributes) b.setAttribute(k, g.attributes[k]); b.instanceCount = g.instanceCount; b.userData.real = 1; b.boundingBox = new THREE.Box3(new V3(-r, y0, -r), new V3(r, y1, r)); return b; };   // 遊戲用包圍盒把漩渦底部貼地
const G = {}, bx = (key, g, a) => G[key] || (G[key] = box(g, ...a));
const BX = { n: [2.2, 0, 1], p: [.8, 0, 3], v: [1.5, -1.5, 1.5] };
const R_ = (b, n, seg, curve, fs, ro) => U => K.mk(bx(b + 'r' + seg + '*' + n, K.instG('rib' + seg, K.strip(seg), n), BX[b]), K.RIB_V(curve), fs, U, { ro });
const S_ = (b, kind, n, place, fs, ro, solid) => U => K.mk(bx(b + kind + n, K.instG(kind, kind === 'cry' ? K.crystal() : K.stone(+kind[3]), n), BX[b]), SOLID_V(place), fs, U, { ro, solid });
const GL = (b, el, r, k, off = 0) => U => K.mk(bx(b + 'q', K.quad(), BX[b]), GLOW_V(r, k).replace('OFFY', off.toFixed(2)), GLOW_F(el), U, { ro: 4 });
const FIRE_E = K.LINE_F(0, 1.1, .3), ICE = K.ICE_F, BOLT_F = K.LINE_F(2, 1.15, .75);
export function createNova(el, o = {}) {
  const M = !!o.mobile, p = (a, b) => M ? b : a, b = 'n';
  return run(1, el === 0 ? [R_(b, p(90, 48), 12, NOVA.fire(p(90, 48)), FLAME_F, 2), R_(b, p(40, 16), 6, NOVA.emb, FIRE_E, 3)]
    : el === 1 ? [R_(b, p(16, 8), 14, NOVA.chill, K.CHILL_F, 1), S_(b, 'cry', p(58, 34), NOVA.ice(p(58, 34)), ICE, 2), S_(b, 'cry', p(36, 14), NOVA.iceS, ICE, 3)]
      : el === 2 ? [R_(b, p(66, 39), 18, NOVA.bolt(p(22, 13)), BOLT_F, 2), GL(b, 2, '1.+.6*uT', '1.-smoothstep(.25,.8,uT)', .2)]
        : el === 3 ? [R_(b, p(90, 44), 28, NOVA.wind, K.GUST_F, 2)]
          : [S_(b, p('sto2', 'sto1'), p(60, 32), NOVA.rock(p(60, 32)), K.ROCK_F, 1, true), S_(b, 'sto1', p(50, 20), NOVA.rub, K.ROCK_F, 1, true), R_(b, p(36, 16), 8, NOVA.grit, K.GRIT_F, 3)], o);
}
export function createPillar(el, o = {}) {
  const M = !!o.mobile, p = (a, b) => M ? b : a, b = 'p';
  return run(2, el === 0 ? [R_(b, p(60, 32), 12, PIL.fire, FLAME_F, 2), R_(b, p(18, 10), 12, PIL.base(p(18, 10)), FLAME_F, 3), R_(b, p(40, 16), 6, PIL.emb, FIRE_E, 4)]
    : el === 1 ? [R_(b, p(14, 7), 14, PIL.chill, K.CHILL_F, 3), S_(b, 'cry', p(24, 16), PIL.ice(p(24, 16)), ICE, 2), S_(b, 'cry', p(26, 12), PIL.iceS, ICE, 3)]
      : el === 2 ? [R_(b, p(38, 22), 26, PIL.bolt(p(9, 5)), BOLT_F, 2), GL(b, 2, '1.0', '(.7+.3*step(.4,h1(floor(uT*18.))))*(1.-smoothstep(1.5,1.9,uT))', .05)]
        : el === 3 ? [R_(b, p(96, 46), 28, PIL.wind, K.GUST_F, 2)]
          : [S_(b, p('sto2', 'sto1'), p(16, 12), PIL.rock(p(16, 12)), K.ROCK_F, 1, true), S_(b, 'sto1', p(44, 18), PIL.rub, K.ROCK_F, 1, true), R_(b, p(24, 12), 14, PIL.grit, K.GRIT_F, 3)], o);
}
export function createVortex(el, o = {}) {
  const M = !!o.mobile, p = (a, b) => M ? b : a, b = 'v', FL = 'smoothstep(2.25,2.44,uT)*(1.-smoothstep(2.5,2.78,uT))+.0', q = { ...o }; delete q.dur;
  return run(2.8, el === 0 ? [R_(b, p(64, 32), 14, VOR.fire, FLAME_F, 2), R_(b, p(40, 16), 6, VOR.emb, FIRE_E, 3), GL(b, 0, '.5+.8*smoothstep(2.4,2.7,uT)', FL)]
    : el === 1 ? [R_(b, p(34, 18), 20, VOR.ice, K.CHILL_F, 1), S_(b, 'cry', p(110, 46), VOR.sol('.07', '.30', 1), ICE, 2), GL(b, 1, '.5+.8*smoothstep(2.4,2.7,uT)', FL)]
      : el === 2 ? [R_(b, p(44, 26), 20, VOR.bolt(p(15, 10)), BOLT_F, 2), GL(b, 2, '.55+.9*smoothstep(2.4,2.7,uT)', '(.75+.25*step(.4,h1(floor(uT*18.))))*(1.-smoothstep(2.5,2.78,uT))')]
        : el === 3 ? [R_(b, p(120, 56), 22, VOR.wind, K.GUST_F, 2), GL(b, 3, '.5+.8*smoothstep(2.4,2.7,uT)', FL)]
          : [S_(b, p('sto2', 'sto1'), p(54, 26), VOR.sol('.06', '.30', 0), K.ROCK_F, 1, true), R_(b, p(80, 36), 16, VOR.grit, K.GRIT_F, 2)], q);
}
// 隕石：放大的飛行球沿 from → 原點等速砸下（爆炸由主程式做）
const MET_K = [2.4, 2.1, 2.2, 2.5, 2.2];
export function createMeteor(el, o = {}) {
  const from = (o.from || new V3(-2.6, 4.4, 1.2)).clone(), to = (o.to || new V3()).clone(), life = o.fallTime ?? o.land ?? o.dur ?? .9;
  const h = createOrb(el, { mobile: o.mobile, seed: o.seed, bolt: true }), obj = new THREE.Group(); h.obj.scale.setScalar(MET_K[el] * (o.scale ?? 1));   // 倍率只放大隕石本身，不能動到 from（不然跟傷害球對不上）
  obj.add(h.obj);
  const d = to.clone().sub(from).normalize(), w = new V3(), q = new THREE.Quaternion(), st = { flying: true, dir: w, heat: 1 };
  return { obj, update(t, dt) { const u = Math.min(1, t / life); h.obj.position.lerpVectors(from, to, u);   // 等速：跟主程式的傷害球同一個位置
     w.copy(d).applyQuaternion(obj.getWorldQuaternion(q)); h.update(t, dt, st); return t < life; }, dispose: h.dispose };
}
// 給融合技（fx3d/fuse5）共用
BX.f = [1.6, -1.6, 1.6];
export const KIT2 = { run, R_, S_, GL, FN, FLAME_F, PIL, NOVA };
