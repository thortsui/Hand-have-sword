# -*- coding: utf-8 -*-
"""
建模總覽清單產生器（給 models.html 用）
=====================================

用途：
  掃描「已提交（含已 git add）」的遊戲模型，產生 assets/models/models_index.json。
  models.html（線上 https://thortsui.github.io/Hand-have-sword/models.html）讀這份清單，
  列出所有人物、怪物、場景，每個模型的各畫質／舊版都能切換，可以自由轉動、放大縮小。

規則（使用者 2026-12-14：「之後每次模型更新都要更新連結」）：
  每次新增或修改 .glb，提交前一定要重跑：
      python tools/build_models_index.py
  然後把 assets/models/models_index.json 跟模型一起提交。

為什麼只列已提交的檔：
  線上網頁只拿得到推上 GitHub 的檔；沒提交的（例如別的 session 正在做的 07～22 號人物、
  還在等使用者看圖的臉形候選）列進來只會變成 404。

用法：
  python tools/build_models_index.py            # 產生清單
  python tools/build_models_index.py --check    # 只檢查清單是不是最新（不是最新回傳 1）
"""
import json, os, re, struct, subprocess, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'models', 'models_index.json')

# 中文名稱：怪物照 index.html 的 MON 表、人物照概念圖編號
NAMES = {
    'slime': '史萊姆', 'bat': '蝙蝠', 'golem': '石像', 'boss': '史萊姆王', 'icehog': '冰晶刺蝟',
    'crow': '骷髏烏鴉', 'knight': '暗影騎士', 'fairy': '治療精靈', 'lizard': '火焰蜥蜴',
    'mole': '殭屍鼴鼠', 'mirror': '鏡面魔像', 'mimic': '寶箱怪', 'skeleton': '骷髏士兵',
    'jiangshi': '中式殭屍', 'eboss': '元素魔像',
    '01-hero': '主角', '02-heroine': '女主角', '03-fiancee': '未婚妻', '04-baker': '麵包師',
    '05-flower-girl': '花店女孩', '06-crafter': '工匠', '13-guard': '守衛',
    'street': '商店街',
    'rune_zombie': '殭屍模式：石化殭屍', 'zombie_office': '殭屍模式：腐爛上班族', 'zombie_guard': '殭屍模式：盔甲亡靈衛兵',
}
# 檔名結尾 → 顯示名稱、排序（同一個模型的各版本照這個順序排）
SUFFIX = [
    ('_toon_l', '低（動漫）', 0), ('_toon_m', '中（動漫）', 1),
    ('_ac_l', '低（動漫 C）', 0), ('_ac_m', '中（動漫 C）', 1),   # 2026-12-14 場景／道具／怪物的動漫風格 C（make_anime_c.py）
    ('_l', '低', 0), ('_m', '中', 1),   # V0.3.12 稽核修：這一組之前被併進上一行的註解裡，_l／_m 檔被當成獨立模型（bat_l 變成一個新模型）
    ('_uk', '極高（手機 KTX2）', 3.5), ('_k', '高（手機 KTX2）', 2.5),   # 2026-12-15 手機用壓縮貼圖版（tools/ktx2/make_ktx2.mjs）；要排在 _u／'' 前面比對
    ('_u', '極高', 3), ('', '高（原檔）', 2),
]


def tracked(patterns):
    """git 已追蹤或已暫存的檔（--cached 包含 git add 過但還沒 commit 的）"""
    out = subprocess.run(['git', 'ls-files', '--cached', '--'] + patterns, cwd=ROOT,
                         capture_output=True, text=True, encoding='utf-8').stdout
    return [l.strip() for l in out.splitlines() if l.strip()]


def glb_info(path):
    """讀 GLB 的 JSON 區塊：三角形數、網格數、材質數、動畫名稱、有沒有骨架"""
    with open(path, 'rb') as f:
        head = f.read(20)
        n = struct.unpack('<I', head[12:16])[0]
        j = json.loads(f.read(n))
    acc = j.get('accessors', [])
    tris = 0
    for m in j.get('meshes', []):
        for p in m.get('primitives', []):
            if p.get('mode', 4) != 4:
                continue  # 只算三角形
            if 'indices' in p:
                tris += acc[p['indices']]['count'] // 3
            else:
                tris += acc[p['attributes']['POSITION']]['count'] // 3
    return {
        'tris': tris,
        'meshes': len(j.get('meshes', [])),
        'materials': len(j.get('materials', [])),
        'anims': [a.get('name', f'動畫{i}') for i, a in enumerate(j.get('animations', []))],
        'skinned': bool(j.get('skins')),
    }


def split(name):
    """'01-hero_toon_l' → ('01-hero', '_toon_l')"""
    for suf, _, _ in SUFFIX:
        if suf and name.endswith(suf):
            return name[:-len(suf)], suf
    return name, ''


def group_of(base, rel):
    if '/street/' in rel:
        return '場景'
    if '/chars/' in rel:
        return '人物'
    return '怪物'


def build():
    files = tracked(['assets/models/*.glb', 'old/*/assets/models/*.glb'])
    models = {}
    for rel in files:
        # 只要遊戲模型：assets/models/ 第一層、chars/、street/、zombie/，以及 old/<版本>/ 的同樣位置；bench 等實驗資料夾不列
        m = re.match(r'^(?:old/(V[\d.]+)/)?assets/models/(?:(chars|street|zombie)/)?([^/]+)\.glb$', rel)
        if not m:
            continue
        oldver, sub, name = m.groups()
        base, suf = split(name)
        key = (sub or '') + '/' + base
        label, order = next((l, o) for s, l, o in SUFFIX if s == suf)
        if sub == 'chars' and suf == '_m':
            label = '手機版（舊）'
        if oldver:
            label = f'舊版 {oldver}' + ('' if not suf else f'（{label}）')
            order = 10
        p = os.path.join(ROOT, rel)
        info = glb_info(p)
        info.update({'file': rel, 'label': label, 'order': order, 'bytes': os.path.getsize(p)})
        mo = models.setdefault(key, {'id': base, 'name': NAMES.get(base, base),
                                     'group': group_of(base, '/' + (sub or '') + '/'), 'variants': []})
        mo['variants'].append(info)
    out = []
    for mo in models.values():
        mo['variants'].sort(key=lambda v: (v['order'], v['label']))
        # 預設顯示「高（原檔）」；沒有的話顯示第一個
        mo['default'] = next((i for i, v in enumerate(mo['variants']) if v['label'] == '高（原檔）'), 0)
        out.append(mo)
    gorder = {'人物': 0, '怪物': 1, '場景': 2}
    out.sort(key=lambda m: (gorder[m['group']], m['id']))
    ver = re.search(r"APP_VER\s*=\s*'([^']+)'", open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read())
    return {'version': ver.group(1) if ver else '', 'models': out}


def main():
    data = build()
    old = None
    if os.path.exists(OUT):
        old = json.load(open(OUT, encoding='utf-8'))
    same = old is not None and {k: v for k, v in old.items() if k != 'built'} == data
    if '--check' in sys.argv:
        print('清單是最新的' if same else '清單不是最新的，請重跑 python tools/build_models_index.py')
        sys.exit(0 if same else 1)
    data['built'] = old['built'] if same else datetime.date.today().isoformat()
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    n = sum(len(m['variants']) for m in data['models'])
    print(f"寫入 {os.path.relpath(OUT, ROOT)}：{len(data['models'])} 個模型、{n} 個檔（版本 {data['version']}）")


if __name__ == '__main__':
    main()
