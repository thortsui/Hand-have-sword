// 森林裡每一招「是不是真的在地圖上」（使用者 2026-12-23：「常常有技能是浮在螢幕上的不在地圖上 也要修正」）
//   ① 轉頭 20 度＋低頭 7 度＋走 0.5 公尺：從一台不動的世界鏡頭看，特效移動幾公尺（mv）
//   ② 底部離地幾公尺（lo）、中心高度（mid）　③ 鏡頭前 2 公尺立一面牆：特效還看得到幾成（occ，應該是 0）
// 用法：node tests/view-world-test.js run <輸出.json> [all] ；sum <json>
const fs = require('fs'), L = require('./cam-fx-lib.js'), [cmd, OUT, ALL] = process.argv.slice(2);
if (cmd === 'sum') { const R = JSON.parse(fs.readFileSync(OUT)), g = {}; for (const r of R.rows) { (g[r.kind] = g[r.kind] || []).push(r); } for (const k in g) { const a = g[k], f = (n, t) => { const v = a.map(r => r[n]).filter(x => x != null).sort((x, y) => x - y); return v.length ? v[v.length >> 1] + '/' + v[v.length - 1] : '-'; }; console.log(k.padEnd(9), a.length, '移動', f('mv'), ' 底', f('lo'), ' 中心', f('mid'), ' 穿牆', f('occ'), ' 最差', a.slice().sort((x, y) => (y.mv || 0) - (x.mv || 0))[0].nm); } console.log([...new Set(R.er)].slice(0, 4)); process.exit(0); }
(async () => { const g = await L.open({ w: 480, h: 222 });
  const list = await g.D(`(()=>{const m=new Set(),o=[];for(const s of SKILLS){const mu=s.els?s.els.length:s.el2!=null?2:1,k=${ALL ? 's.name' : "[s.kind,mu>1?mu:s.el??s.name,s.kind==='ougi'||s.kind==='fuse'||s.kind==='cannon'?s.name:'',(s.rep||1)>1].join('|')"};if(!m.has(k)){m.add(k);o.push([s.name,s.kind])}}return o})()`);
  await g.D(`__sim.vr(true);__sim.vrView(0,0,0,-.12);0`); await g.p.waitForTimeout(2500);
  await g.D(`window.__N=256;window.__rt=new THREE.WebGLRenderTarget(__N,__N);window.__buf=new Uint8Array(__N*__N*4);
    window.__R=(c,wall)=>{renderer.setRenderTarget(__rt);renderer.setClearColor(0,1);renderer.autoClear=false;renderer.clear();if(wall)renderer.render(wall,c);renderer.render(scene,c);renderer.readRenderTargetPixels(__rt,0,0,__N,__N,__buf);renderer.setRenderTarget(null);let n=0,sx=0,sy=0,lo=1e9;for(let y=0;y<__N;y++){let row=0;for(let x=0;x<__N;x++){const o=(y*__N+x)*4,l=Math.max(__buf[o],__buf[o+1],__buf[o+2]);if(l>45){n++;row++;sx+=x;sy+=y}}if(row>1&&lo>1e8)lo=y}return {n,x:sx/(n||1),y:sy/(n||1),lo}};
    window.__H=22;window.__sc=new THREE.OrthographicCamera(-__H,__H,__H,-__H,-80,80);__sc.position.set(0,__H-4,-8);__sc.rotation.y=Math.PI/2;__sc.updateMatrixWorld(true);window.__tc=__sc.clone();__tc.rotation.set(-Math.PI/2,0,0);__tc.position.set(0,0,-8);__tc.updateMatrixWorld(true);
    window.__wall=new THREE.Scene();{const m=new THREE.Mesh(new THREE.PlaneGeometry(200,200),new THREE.MeshBasicMaterial({color:0,side:2}));m.name='w';__wall.add(m)}
    window.__go=(nm,r)=>{const f=()=>{__sim.mpFrame(r,.75,1/30,true);space.scale.setScalar(1/(k||1));vrTick(1/30)};clearFire();clearLfx();MON.queue=[];MON.breakT=1e9;monClear();for(const q of palmSeals)q.hold=null;for(const e of fx3dLive.slice())fx3dKill(e);for(const e of ents.slice())killEnt(e);ents.length=0;for(const x of rings){space.remove(x.m)}rings.length=0;MON.hp=MON.maxHp;MON.over=false;VR.px=VR.pz=0;VR.yaw=0;VR.pitch=-.12;for(let j=0;j<8;j++)f();
      const i=lastHands.findIndex(x=>vis(x));if(i<0)return {r:'no hand'};const hide=space.children.concat(scene.children).filter(o=>o.visible&&o!==space);for(const o of hide)o.visible=false;
      try{castSkill(i,C[i],{...SKILLS.find(q=>q.name===nm)},lastHands)}catch(e){return {r:'ERR '+e.message.slice(0,100)}}
      const px=2*__H/__N;let mv=0,lo=null,mid=null,oc=0,on=0,bn=0,T=[];for(let t=1;t<=60;t++){f();if(![4,10,18,30,44,60].includes(t))continue;const V=[];for(const o of palmSeals.map(q=>q.h.obj).concat(hide))if(o.visible){V.push(o);o.visible=false}
        const a=__R(__sc),b=__R(__tc);if(a.n>bn){bn=a.n;lo=(a.lo-__N/2)*px+__H-4;mid=(a.y-__N/2)*px+__H-4}
        const c=VR.cam,w=__wall.children[0];w.position.copy(c.position).add(c.getWorldDirection(new THREE.Vector3()).multiplyScalar(2));w.quaternion.copy(c.quaternion);on+=__R(c).n;oc+=__R(c,__wall).n;
        const S=[VR.yaw,VR.pitch,VR.px];VR.yaw+=.35;VR.pitch-=.12;VR.px+=.5;vrTick(1e-5);animFire(1e-5,1);for(const o of palmSeals.map(q=>q.h.obj).concat(hide))o.visible=false;const a2=__R(__sc),b2=__R(__tc);[VR.yaw,VR.pitch,VR.px]=S;vrTick(1e-5);animFire(1e-5,1);
        if(a.n>25&&a2.n>5){const d=Math.max(Math.hypot(a.x-a2.x,a.y-a2.y),Math.hypot(b.x-b2.x,b.y-b2.y))*px;T.push(+d.toFixed(1));mv=Math.max(mv,d)}else if(a.n>25)T.push('消失');for(const o of V)o.visible=true}
      for(const o of hide)o.visible=true;return {r:'ok',mv:+mv.toFixed(2),lo:lo==null?null:+lo.toFixed(2),mid:mid==null?null:+mid.toFixed(2),occ:on?+(oc/on).toFixed(2):null,T}};0`);
  const H = L.res([L.hand({ s: .45, cx: .5, cy: .5 })]), rows = [];
  for (const [nm, kind] of list) { const r = await g.p.evaluate(a => { window.__a = a; return __sim.dbg('__go(__a[0],__a[1])'); }, [nm, H]); rows.push({ nm, kind, ...r }); if (r.r !== 'ok') console.log(nm, r.r); }
  fs.writeFileSync(OUT, JSON.stringify({ rows, er: g.er })); console.log(list.length); await g.close(); })().catch(e => { console.log('ERR', e.message.slice(0, 700)); process.exit(1); });
