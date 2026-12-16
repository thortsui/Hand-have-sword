# 一次重做：修正（apply_fix.py）→ 更新 lods.json 雜湊／大小 → 修正後檢查 → 表格 → 對照圖
# 用法：python docs/experiments/scratch_backup/local_run.py python -X utf8 docs/experiments/skin_audit/redo_all.py
import subprocess, sys, json, hashlib
def run(a, log=None):
    r = subprocess.run([sys.executable, '-X', 'utf8'] + a, capture_output=True, text=True, encoding='utf8')
    if log: open(log, 'w', encoding='utf8').write(r.stdout + r.stderr)
    print(' '.join(a), r.returncode, flush=True); return r
run(['docs/experiments/skin_audit/apply_fix.py'], 'docs/experiments/skin_audit/apply_fix.log')
p = 'assets/models/lods.json'; txt = open(p, encoding='utf8').read(); j = json.loads(txt)
for k, v in j['models'].items():
    if not k.startswith('chars/'): continue
    for lv, (f, sz, hs) in v.items():
        b = open('assets/models/' + f, 'rb').read(); h2 = hashlib.sha1(b).hexdigest()[:10]
        if h2 != hs or len(b) != sz:
            old = f'"{f}",\n{sz},\n"{hs}"'; assert txt.count(old) == 1
            txt = txt.replace(old, f'"{f}",\n{len(b)},\n"{h2}"'); print('lods', f, len(b), h2, flush=True)
open(p, 'w', encoding='utf8', newline='').write(txt)
for c in ['01-hero', '03-fiancee', '04-baker', '06-crafter', '13-guard']:
    run(['tools/skin_audit.py', '--char', c, '--out', f'docs/experiments/skin_audit/after_{c}.json'], f'docs/experiments/skin_audit/after_{c}.log')
run(['docs/experiments/skin_audit/make_table.py'])
run(['docs/experiments/skin_audit/make_compare.py'])
print('DONE', flush=True)
