// 遊戲實拍：node game.js <根> <輸出.jpg> <neo|classic> [鏡頭]   前兩排融合技 8 招、中兩排合球（手上）、最下排雙掌技 5 例；真的用施法函式放在森林前方 9 公尺
const http=require('http'),fs=require('fs'),path=require('path');const {chromium}=require(path.join(process.env.APPDATA,'npm/node_modules/playwright'));const [root,out,ver,cm]=process.argv.slice(2);
const M={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.wasm':'application/wasm','.svg':'image/svg+xml','.glb':'model/gltf-binary'};
const srv=http.createServer((q,r)=>{fs.readFile(path.join(root,decodeURIComponent(q.url.split('?')[0])),(e,d)=>{r.writeHead(e?404:200,{'content-type':M[path.extname(q.url.split('?')[0])]||'application/octet-stream'});r.end(e?'':d)})}).listen(0,async()=>{
const b=await chromium.launch({args:['--use-angle=d3d11','--enable-gpu','--ignore-gpu-blocklist']});try{const c=await b.newContext({viewport:{width:900,height:600},serviceWorkers:'block'}),p=await c.newPage(),er=[];p.on('pageerror',e=>er.push(e.message.slice(0,200)));p.on('console',m=>{if(/error|warning/.test(m.type())&&!/404|X4000|GPU stall/.test(m.text()))er.push(m.text().slice(0,300))});
await p.goto(`http://127.0.0.1:${srv.address().port}/index.html?sim&q=high&fq=high&fxver=${ver}`);await p.waitForFunction(()=>window.__sim&&__sim.dbg('FX3D.every(Boolean)&&!!FX3X.dome&&!!FX3X.fuse&&!!FX3X.dual2'),null,{timeout:60000,polling:300});const D=s=>p.evaluate(x=>__sim.dbg(x),s);
await p.evaluate(()=>{__sim.phoneLike(true);__sim.vr(true);__sim.vrView(0,0,0,-.05)});await p.waitForFunction(()=>__sim.dbg('!!VR.forest'),null,{timeout:30000}).catch(()=>console.log('森林逾時'));await p.waitForTimeout(1200);
await D(`MON.queue=[];MON.breakT=1e9;MON.list.length=0;0`);const sh=[];
const N=['蒸氣爆炸','電漿爆','冰晶雷暴','暴風雪','熔岩爆','冰岩崩','磁暴岩','巨岩爆','','',...'01,02,03,04,12,13,14,23,24,34'.split(','),'0,1,2','0,3,4','1,2,3','0,1,2,3','1,2,3,4'],TT=[.45,1.0,1.7,1.5,1.4,1.5,1.6,1.25];
for(let n=0;n<25;n++){if(n===8||n===9){sh.push('');continue}
const u=await p.evaluate(([n,nm,T])=>__sim.dbg(`(()=>{for(const e of fx3dLive.slice())fx3dKill(e);clearFire();clearLfx();MON.list.length=0;const n=${n};let orb=null,m=null,info='';
if(n>9&&n<20){orb=makeDuoOrb(${+nm[0]||0},${+nm[1]||0},true);const pos=space.worldToLocal(VR.cam.localToWorld(new V3(0,-.04,-1.0)));for(let i=0;i<30;i++)orb.userData.upd(pos,.13,i/30,WUP,1/30,1);}
else{MON.packing=true;m=monSpawn('slime');MON.packing=false;const fix=()=>{m.w.x=0;m.w.z=-9;m.hp=m.maxHp=1e9};fix();for(let i=0;i<6;i++){tickMon(1/30);fix()}
const mid=space.worldToLocal(new V3(0,1.0,-9));
if(n<8){const k=Object.keys(FUSE).find(k=>FUSE[k].name==='${nm}').split(',').map(Number);vrArea(mid.clone(),{kind:'fuse',el:k[0]},()=>fuseInstant('${nm}',mid,fxS()*1.6))}
else{const e='${nm}'.split(',').map(Number);castDual2(dual2Of(e.slice(0,2),e.slice(-2)),mid,null)}
for(let i=0;i<Math.round(${T}*30);i++){__sim.monTick(1/30);fix()}
const bx=new THREE.Box3(),w=new V3();info=fx3dLive.map(e=>{e.h.obj.updateWorldMatrix(true,true);e.h.obj.getWorldPosition(w);return w.toArray().map(v=>+v.toFixed(2)).join('/')+' x'+e.h.obj.getWorldScale(new V3()).x.toFixed(2)}).join(' ');}
renderer.autoClear=false;renderer.clear();renderer.render(VR.scene,VR.cam);renderer.render(scene,VR.cam);renderer.autoClear=true;const s=renderer.domElement.toDataURL('image/jpeg',.92);if(orb)orb.userData.kill();if(m){const j=MON.list.indexOf(m);if(j>=0)MON.list.splice(j,1);m.hp=0;monFree(m)}return s+'|'+info})()`),[n,N[n],n<8?TT[n]:2.2]);const [a,b2]=u.split('|');console.log(N[n],b2);sh.push(a)}
await p.setContent('<body style="margin:0;width:1500px;display:grid;grid-template-columns:repeat(5,300px)">'+sh.map(u=>`<div style="width:300px;height:300px;background:url(${u}) center/450px"></div>`).join(''));await p.setViewportSize({width:1500,height:1500});await p.screenshot({path:out,type:'jpeg',quality:88});console.log('錯誤',er.length,[...new Set(er)].slice(0,4))}catch(e){console.log('FAIL',e.message.slice(0,500))}finally{await b.close();srv.close()}});
