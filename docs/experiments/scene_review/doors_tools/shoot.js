const http=require('http'),fs=require('fs'),path=require('path');const {chromium}=require(process.env.PW);
const ROOT='D:/Documents/ThorWorkSpace/MR Sword game',OUT=path.join(__dirname,'doors');
const MIME={'.html':'text/html','.js':'text/javascript','.glb':'model/gltf-binary','.jpg':'image/jpeg','.png':'image/png'};
http.createServer((q,r)=>{let u=decodeURIComponent(q.url.split('?')[0]);let f=u==='/__v.html'?path.join(__dirname,'view.html'):path.join(ROOT,u);fs.readFile(f,(e,d)=>{if(e){r.writeHead(404);r.end();return;}r.writeHead(200,{'Content-Type':MIME[path.extname(f)]||'application/octet-stream'});r.end(d);});}).listen(8977);
const SH=JSON.parse(fs.readFileSync(path.join(__dirname,'shots.json'),'utf8'));
(async()=>{const b=await chromium.launch({args:['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']});const p=await b.newPage({viewport:{width:900,height:640}});
p.on('pageerror',e=>console.log('PE',e.message));
await p.goto('http://127.0.0.1:8977/__v.html');await p.waitForFunction(()=>window.ready,null,{timeout:180000});
for(const s of SH){const d=await p.evaluate(s=>shot(s.p,s.t,s.fov||45),s);fs.writeFileSync(path.join(OUT,s.n+'.jpg'),Buffer.from(d.split(',')[1],'base64'));console.log('ok',s.n);}
await b.close();process.exit(0);})();
