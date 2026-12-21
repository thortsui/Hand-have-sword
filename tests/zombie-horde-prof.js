// 殭屍群每格花多少主執行緒時間（2026-12-20）：殭屍更新（拆成推擠 sep／寫矩陣 draw）、vrTick、畫場景；CPU 原速與降速 4 倍（模擬手機 CPU）
// 用法：node tests/zombie-horde-prof.js [low,mid,high,ultra]（真的顯示卡 ANGLE D3D11；第二個參數 sw＝軟體繪圖，DGX Docker 用）；2026-12-21 起先載入 Blender 模型再量（之前漏了 zbModel，量到的是方塊殭屍）
const path=require('path'),http=require('http'),fs=require('fs');const { chromium } = require((()=>{try{return require.resolve('playwright');}catch(e){return path.join(process.env.APPDATA||'','npm/node_modules/playwright');}})());
const root=path.join(__dirname,'..'), lvs=(process.argv[2]||'low,mid,high,ultra').split(',');
const srv=http.createServer((q,r)=>{let f=path.join(root,decodeURIComponent(q.url.split('?')[0]));fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);r.end();return;}r.writeHead(200,{'content-type':f.endsWith('.js')?'text/javascript':f.endsWith('.html')?'text/html':f.endsWith('.json')?'application/json':'application/octet-stream'});r.end(d);});});
srv.listen(0,async()=>{const port=srv.address().port,b=await chromium.launch({args:process.argv[3]==='sw'?['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']:['--use-angle=d3d11','--enable-gpu','--ignore-gpu-blocklist']});
for(const lv of lvs){const ctx=await b.newContext({viewport:{width:1280,height:720},serviceWorkers:'block'});const pg=await ctx.newPage();
await pg.goto(`http://127.0.0.1:${port}/index.html?sim&nofps&q=${lv}`,{waitUntil:'load'});
await pg.waitForFunction(()=>window.__sim&&window.__sim.dbg('FX3D.every(Boolean) && !!FX3X.dome && !!FOREST2'),null,{timeout:300000,polling:500});
const D=s=>pg.evaluate(x=>window.__sim.dbg(x),s);
await D(`(async()=>{await zbLoad(); await zbModel(); __sim.phoneLike(true); ZB.want=true; try{__sim.vr(true);}finally{ZB.want=false;} ZB.W.setAdaptive(false); MON.hp=1e6; for(let i=0;i<300;i++){vrTick(1/30);__sim.monTick(1/30);} return 0;})()`);
const cdp=await ctx.newCDPSession(pg);
for(const rate of [1,4]){await cdp.send('Emulation.setCPUThrottlingRate',{rate});
const r=await D(`(()=>{const W=ZB.W; W.S.prof={sep:0,draw:0,n:0}; let a=0,bb=0,c=0,d=0; const n=120; const tk=W.tick; for(let i=0;i<n;i++){const t0=performance.now(); W.tick(1/60,{px:0}); const t1=performance.now(); vrTick(1/60); const t2=performance.now(); renderer.render(VR.scene,VR.cam); const t3=performance.now(); a+=t1-t0; bb+=t2-t1; c+=t3-t2;} return {zb:+(a/n).toFixed(2), vrTick:+(bb/n).toFixed(2), render:+(c/n).toFixed(2), alive:W.stats().alive, sep:+(W.S.prof.sep/W.S.prof.n).toFixed(2), draw:+(W.S.prof.draw/W.S.prof.n).toFixed(2)};})()`);
console.log(lv,'x'+rate,JSON.stringify(r));}
await ctx.close();}
await b.close();srv.close();});
