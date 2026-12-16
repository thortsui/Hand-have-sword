# V0.3.16 蒙皮修正：從 backup/（原檔）產生修正版，寫回 assets/models/chars/（一次一個檔、同一個行程依序跑）
# 用法（專案根目錄）：python docs/experiments/scratch_backup/local_run.py python -X utf8 docs/experiments/skin_audit/apply_fix.py
import os, sys
sys.path.insert(0, 'tools')
import skin_fix_v0316 as F
B, C = 'docs/experiments/skin_audit/backup', 'assets/models/chars'
for c in ['01-hero', '03-fiancee', '04-baker', '06-crafter', '13-guard']:
    for s in ['', '_u', '_k', '_uk', '_m']:
        print(c + s, F.fix(f'{B}/{c}{s}.glb', f'{C}/{c}{s}.glb', ['R1', 'R2', 'R6', 'R3', 'R4', 'R5']), flush=True)
    for s in ['_toon_m', '_toon_l']:
        print(c + s, F.fix(f'{B}/{c}{s}.glb', f'{C}/{c}{s}.glb', ['R1', 'R2', 'R6', 'R3', 'R4', 'R5'], ref=f'{C}/{c}.glb', ref_orig=f'{B}/{c}.glb'), flush=True)
