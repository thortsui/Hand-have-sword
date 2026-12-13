const pw=require('playwright'),http=require('http'),fs=require('fs'),path=require('path');
const ROOT='D:/Documents/ThorWorkSpace/MR Sword game', SCR=__dirname, OUT=__dirname;
const mime={'.html':'text/html','.js':'text/javascript','.json':'application/json','.png':'image/png','.jpg':'image/jpeg','.glb':'model/gltf-binary'};
const srv=http.createServer((q,r)=>{let u=decodeURIComponent(q.url.split('?')[0]); const f=u.startsWith('/__/')?path.join(SCR,u.slice(4)):path.join(ROOT,u); fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);r.end();return;} r.writeHead(200,{'Content-Type':mime[path.extname(f)]||'application/octet-stream'}); r.end(d);});}).listen(8987);
const SHOTS=JSON.parse(fs.readFileSync(path.join(SCR,'shots.json'),'utf8'));
(async()=>{const b=await pw.chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']});
const pg=await b.newPage({viewport:{width:960,height:600}}); const errs=[]; pg.on('pageerror',e=>errs.push(e.message)); pg.on('console',m=>{if(m.type()==='error')errs.push(m.text().slice(0,200))});
await pg.goto('http://localhost:8987/__/view.html',{timeout:180000}); await pg.waitForFunction(()=>window.ready,null,{timeout:180000}); const ok=await pg.evaluate(()=>window.ready);
console.log('glb',ok);
for(const s of SHOTS){ await pg.evaluate(s=>window.shot(s.p,s.t,s.fov||50,s.night),s); await pg.waitForTimeout(200); await pg.screenshot({path:path.join(OUT,s.name+'.png'),timeout:240000}); console.log('shot',s.name);}
console.log(JSON.stringify(errs.slice(0,5))); await b.close(); srv.close();})().catch(e=>{console.error(e);process.exit(1)});
