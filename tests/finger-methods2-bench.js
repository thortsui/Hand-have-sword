const fs=require('fs');const M=JSON.parse(fs.readFileSync(process.argv[2]));
function run(f,x){let s=f.base;for(const t of f.trees){let i=0;while(!t[i][4]){const n=t[i];i=x[n[0]]<=n[1]?n[2]:n[3];}s+=t[i][5];}return 1/(1+Math.exp(-s));}
let err=0,nodes=0;M.fingers.forEach((f,j)=>{f.trees.forEach(t=>nodes+=t.length);M.X[j].forEach((x,k)=>err=Math.max(err,Math.abs(run(f,x)-f.check[k])));});
const compact=JSON.stringify(M.fingers.map(f=>({b:+f.base.toFixed(4),t:f.trees.map(t=>t.map(n=>n[4]?[+n[5].toFixed(4)]:[n[0],+n[1].toFixed(4),n[2],n[3]]))})));
// 特徵計算成本估計：21 點手掌座標＋仿射（照 python 的運算量做一次）
function feat(){const P=[];for(let i=0;i<21;i++)P.push([Math.random(),Math.random(),Math.random()]);const o=[];for(let r=0;r<3;r++)for(let i=0;i<21;i++){const a=P[i][0]-P[0][0],b=P[i][1]-P[0][1],c=P[i][2]-P[0][2];o.push(a*0.3+b*0.4+c*0.5,a*0.2-b*0.1,Math.hypot(a,b,c));}for(let k=0;k<200;k++)o.push(Math.atan2(o[k],o[k+1]),Math.acos(Math.max(-1,Math.min(1,o[k+2]/10))));return o;}
const N=20000;let t=process.hrtime.bigint();for(let n=0;n<N;n++){const k=n%200;for(let j=0;j<5;j++)run(M.fingers[j],M.X[j][k]);}
const tm=Number(process.hrtime.bigint()-t)/1e6/N;t=process.hrtime.bigint();for(let n=0;n<N;n++)feat();const tf=Number(process.hrtime.bigint()-t)/1e6/N;
console.log(JSON.stringify({maxErr:err,nodes,trees:M.fingers.reduce((a,f)=>a+f.trees.length,0),compactKB:(compact.length/1024).toFixed(1),inferMs:tm.toFixed(4),featApproxMs:tf.toFixed(4)}));
