# 修正前（backup/）／修正後（assets/models/chars/）對照小圖：每組 左＝前、右＝後，存 img/cmp_*.png（長邊 512）
# 用法：python docs/experiments/scratch_backup/local_run.py python -X utf8 docs/experiments/skin_audit/make_compare.py
import subprocess, sys, os
from PIL import Image, ImageDraw
B, C, I = 'docs/experiments/skin_audit/backup', 'assets/models/chars', 'docs/experiments/skin_audit/img'
JOBS = [  # 名稱, 檔名, 片段, 時間, 視角, 額外參數
    ('hero_hair_enter_full', '01-hero', 'enter', 3.2, 'side', ['--bone', 'neutral_bone']),
    ('hero_hair_enter_head', '01-hero', 'enter', 3.2, 'side', ['--at', 'head', '--zoom', '0.1']),
    ('hero_hair_walk_head_u', '01-hero_u', 'walk_happy', 0.2, 'back', ['--at', 'head', '--zoom', '0.1']),
    ('hero_toonl_enter_head', '01-hero_toon_l', 'enter', 3.2, 'side', ['--at', 'head', '--zoom', '0.1']),
    ('hero_cape_spike_idle_front', '01-hero', 'idle', 1.5, 'front', ['--hide', 'sword,scabbard']),
    ('hero_cape_spike_cast_side', '01-hero', 'cast', 0.75, 'side', []),
    ('hero_toonl_spike_idle_front', '01-hero_toon_l', 'idle', 1.5, 'front', []),
    ('hero_cape_cast_back', '01-hero', 'cast', 0.75, 'back', ['--at', 'spine_03', '--zoom', '0.25']),
    ('fiancee_shawl_wave_front', '03-fiancee', 'wave', 1.667, 'front', ['--at', 'spine_03', '--zoom', '0.25']),
    ('fiancee_shawl_leanout_front', '03-fiancee', 'lean_out', 0.75, 'front', ['--at', 'spine_03', '--zoom', '0.25']),
    ('guard_cloak_leanout_front', '13-guard', 'lean_out', 0.5, 'front', ['--at', 'spine_03', '--zoom', '0.2']),
    ('guard_cloak_leanout_back', '13-guard', 'lean_out', 0.5, 'back', ['--at', 'spine_03', '--zoom', '0.2']),
    ('guard_wave_front', '13-guard', 'wave', 1.667, 'front', ['--at', 'spine_03', '--zoom', '0.2']),
    ('guard_toonm_leanout_front', '13-guard_toon_m', 'lean_out', 0.5, 'front', ['--at', 'spine_03', '--zoom', '0.2']),
    ('baker_vest_wave_front', '04-baker', 'wave', 1.5, 'front', ['--at', 'upperarm_r', '--zoom', '0.1']),
    ('crafter_vest_leanout_front', '06-crafter', 'lean_out', 2.25, 'front', ['--at', 'upperarm_r', '--zoom', '0.1']),
]
only = sys.argv[1:]
for name, f, clip, t, view, extra in JOBS:
    if only and name not in only:
        continue
    outs = []
    for tag, d in (('前', B), ('後', C)):
        o = f'{I}/_{name}_{"b" if tag == "前" else "a"}.png'
        subprocess.run([sys.executable, '-X', 'utf8', 'tools/skin_audit_img.py', f'{d}/{f}.glb', clip, str(t), o, '--view', view, '--size', '256',
                        '--title', f'{f} {clip} t{t} {view}'] + extra, check=True, stdout=subprocess.DEVNULL)
        outs.append((tag, o))
    W = Image.new('RGB', (512, 276), 'white'); dr = ImageDraw.Draw(W)
    for i, (tag, o) in enumerate(outs):
        W.paste(Image.open(o), (i * 256, 20)); os.remove(o)
    dr.text((100, 4), 'BEFORE', fill=(180, 0, 0)); dr.text((356, 4), 'AFTER', fill=(0, 120, 0))
    W.save(f'{I}/cmp_{name}.png'); print(name, flush=True)
