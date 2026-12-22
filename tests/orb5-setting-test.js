// 新版元素球（fx3d/orb5）＋設定切換：預設＝新版；選「原本風格」重新整理後用原本的球、設定頁顯示正確、再選回新版；五系的球與飛行球都做得出來；特效檔清單有 orb5；手機模擬
// 用法：node tests/orb5-setting-test.js
const http=require('http'),fs=require('fs'),path=require('path');const {chromium}=require(path.join(process.env.APPDATA,'npm/node_modules/playwright')),root=path.join(__dirname,'..');
const M={'.html':'text/html','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.wasm':'application/wasm','.svg':'image/svg+xml','.glb':'model/gltf-binary'};let bad=0;const ok=(n,v,x='')=>{if(!v)bad++;console.log((v?'✓ ':'✗ ')+n,x)};
const srv=http.createServer((q,r)=>{const u=decodeURIComponent(q.url.split('?')[0]);fs.readFile(path.join(root,u),(e,d)=>{r.writeHead(e?404:200,{'content-type':M[path.extname(u)]||'application/octet-stream'});r.end(e?'':d)})}).listen(0,async()=>{const b=await chromium.launch({args:['--use-angle=d3d11','--enable-gpu','--ignore-gpu-blocklist']});try{
for(const [nm,o] of [['電腦',{viewport:{width:1280,height:720}}],['手機',{viewport:{width:412,height:915},deviceScaleFactor:2,isMobile:true,hasTouch:true}]]){const c=await b.newContext({...o,serviceWorkers:'block'}),p=await c.newPage(),er=[];p.on('pageerror',e=>er.push(e.message.slice(0,200)));const D=s=>p.evaluate(x=>__sim.dbg(x),s),U=`http://127.0.0.1:${srv.address().port}/index.html?sim&q=high&fq=high`;
const rdy=()=>p.waitForFunction(()=>window.__sim&&__sim.dbg('FX3D.every(Boolean)'),null,{timeout:40000,polling:200}),st=()=>D(`(()=>{const r=[];for(let e=0;e<5;e++)for(const g of [makeOrb(e,32,true),makeBolt3d(e)]){for(let i=0;i<9;i++)g.userData.upd(new V3(0,0,-1),.2,i/30,i%2?WUP:new V3(0,0,1),1/30,1);let k=0;g.traverse(o=>{if(o.isMesh&&/uD,uUp/.test(o.material.vertexShader||''))k++});r.push(k>0);g.userData.kill()}return {neo:ORB5_ON,style:FX_STYLE,all:r.every(Boolean),none:!r.some(Boolean),url:JSON.stringify(qpFxUrls('high','high')).includes('orb5')}})()`);
await p.goto(U);await rdy();let s=await st();ok(nm+' 沒設定過＝新版，五系球和飛行球都是新的',s.neo&&s.all&&s.url&&s.style==='classic',JSON.stringify(s));
const pick=v=>Promise.all([p.waitForEvent('load'),p.evaluate(v=>{const e=document.getElementById('setFxStyle');e.value=v;e.onchange({target:e})},v)]);
await pick('classic');await rdy();s=await st();ok(nm+' 選「原本風格」→ 原本的球',!s.neo&&s.none&&!s.url,JSON.stringify(s));
await pick('neo');await rdy();s=await st();ok(nm+' 選回「新版」',s.neo&&s.all,JSON.stringify(s));
await pick('fx1');await rdy();s=await st();ok(nm+' 選「1 號」不受影響',!s.neo&&s.style==='fx1'&&s.none,JSON.stringify(s));
ok(nm+' 頁面錯誤 0',!er.length,JSON.stringify(er.slice(0,3)));await c.close()}
}catch(e){ok('執行',false,e.message.slice(0,300))}finally{await b.close();srv.close();console.log(bad?`有 ${bad} 項未過`:'全部通過');process.exit(bad?1:0)}});
