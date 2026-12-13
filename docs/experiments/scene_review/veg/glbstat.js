const fs=require('fs'); const b=fs.readFileSync(process.argv[2]); const jl=b.readUInt32LE(12); const J=JSON.parse(b.slice(20,20+jl).toString()); const bin=b.slice(20+jl+8);
const mats=J.materials.map(m=>m.name); const tri={}, verts={}, bbox={};
const acc=i=>J.accessors[i];
for(const me of J.meshes) for(const p of me.primitives){ const n=mats[p.material]; const c=p.indices!=null?acc(p.indices).count/3:acc(p.attributes.POSITION).count/3; tri[n]=(tri[n]||0)+c; const a=acc(p.attributes.POSITION); bbox[n]=bbox[n]||[[1e9,1e9,1e9],[-1e9,-1e9,-1e9]]; for(let k=0;k<3;k++){bbox[n][0][k]=Math.min(bbox[n][0][k],a.min[k]);bbox[n][1][k]=Math.max(bbox[n][1][k],a.max[k]);} }
let tot=0; for(const k in tri) tot+=tri[k];
console.log('total tris',tot,'nodes',J.nodes.length,'meshes',J.meshes.length,'images',(J.images||[]).length, 'size MB',(b.length/1e6).toFixed(2));
const veg=/foliage|hedge|flower|bark|ground|cobble|pave|curb/; for(const k of Object.keys(tri).sort()) if(veg.test(k)) console.log(k, Math.round(tri[k]), JSON.stringify(bbox[k].map(v=>v.map(x=>+x.toFixed(2)))));
// tree instances
const treeNodes=J.nodes.filter(n=>/tree/i.test(n.name||'')); console.log('tree nodes',treeNodes.length, treeNodes.slice(0,3).map(n=>n.name+JSON.stringify(n.translation)));
console.log('mesh using tree', J.nodes.filter(n=>n.mesh!=null && J.meshes[n.mesh].name && /tree/i.test(J.meshes[n.mesh].name)).length);
