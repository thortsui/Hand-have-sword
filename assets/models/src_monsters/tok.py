import json,glob,os,sys,collections
root=os.path.expanduser('~/.claude/projects')
day=sys.argv[1]; seen=set(); tot=collections.Counter(); byproj=collections.Counter(); bymodel=collections.Counter()
for f in glob.glob(root+'/**/*.jsonl',recursive=True):
  if os.path.getmtime(f)<1764950400-86400*2: continue
  for line in open(f,encoding='utf8',errors='ignore'):
    try: d=json.loads(line)
    except: continue
    ts=d.get('timestamp','')
    if ts[:10]<day: continue
    m=d.get('message') or {}
    u=m.get('usage') if isinstance(m,dict) else None
    if not u: continue
    k=(m.get('id'),d.get('requestId'))
    if k in seen: continue
    seen.add(k)
    for x in ('input_tokens','output_tokens','cache_creation_input_tokens','cache_read_input_tokens'): tot[x]+=u.get(x) or 0
    s=sum((u.get(x) or 0) for x in ('input_tokens','output_tokens','cache_creation_input_tokens','cache_read_input_tokens'))
    byproj[f.split('projects')[1].split(os.sep)[1][:50]]+=s; bymodel[m.get('model')]+=s
print(dict(tot), sum(tot.values())); print(byproj.most_common(6)); print(bymodel.most_common())
