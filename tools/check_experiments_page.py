import sys, re
from html.parser import HTMLParser
root, files = sys.argv[1], set(open(sys.argv[2], encoding='utf-8').read().split('\n'))
dirs = set()
for f in files:
    p = f.split('/')
    for i in range(1, len(p)): dirs.add('/'.join(p[:i]))
class P(HTMLParser):
    def __init__(s):
        super().__init__(); s.stack=[]; s.links=[]; s.tables=[]; s.cur=None; s.row=None; s.err=[]
    def handle_starttag(s, t, a):
        if t in ('meta','link','br','img'): return
        s.stack.append(t)
        if t=='table': s.cur={'head':0,'rows':[]}; s.tables.append(s.cur)
        if t=='tr': s.row=0
        if t in('td','th') and s.row is not None: s.row+=1
        if t=='a': s.links.append(dict(a)['href'])
    def handle_endtag(s, t):
        if not s.stack or s.stack[-1]!=t: s.err.append((t, s.stack[-3:], s.getpos())); 
        else: s.stack.pop()
        if t=='tr' and s.cur is not None: s.cur['rows'].append(s.row); s.row=None
p=P(); p.feed(open(root+'/experiments.html',encoding='utf-8').read())
print('tag errors', p.err[:5], 'unclosed', p.stack)
for t in p.tables: print('table cols per row', set(t['rows']), 'rows', len(t['rows'])-1)
bad=[]; gh=0
for h in p.links:
    m=re.match(r'https://github\.com/thortsui/Hand-have-sword/(blob|tree)/main/([^?#]+)', h) or re.match(r'https://raw\.githubusercontent\.com/thortsui/Hand-have-sword/main/([^?#]+)', h)
    if not m: continue
    gh+=1
    kind = m.group(1) if m.lastindex==2 else 'raw'; path = m.group(m.lastindex)
    ok = (path in dirs) if kind=='tree' else (path in files)
    if not ok: bad.append((kind,path))
print('links total', len(p.links), 'github', gh, 'bad', bad)
print('other links', [h for h in p.links if 'thortsui/Hand-have-sword/' not in h])
