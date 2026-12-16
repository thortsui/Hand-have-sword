# 全部角色跑 skin_audit（修正前＝備份檔、修正後＝現在的檔），一次一個角色、依序
# 用法：python docs/experiments/scratch_backup/local_run.py python -X utf8 docs/experiments/skin_audit/run_all.py
import subprocess, sys
for tag, extra in (('before', ['--backup', 'docs/experiments/skin_audit/backup']), ('after', [])):
    for c in ['01-hero', '03-fiancee', '04-baker', '05-flower-girl', '06-crafter', '13-guard']:
        with open(f'docs/experiments/skin_audit/{tag}_{c}.log', 'w', encoding='utf8') as lg:
            r = subprocess.run([sys.executable, '-X', 'utf8', 'tools/skin_audit.py', '--char', c, '--out', f'docs/experiments/skin_audit/{tag}_{c}.json'] + extra, stdout=lg, stderr=subprocess.STDOUT)
        print(tag, c, r.returncode, flush=True)
