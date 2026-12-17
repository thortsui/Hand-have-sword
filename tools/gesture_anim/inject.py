# 技能表手勢動畫（skgif）：把 assets/ui/gesture_anim/manifest.json 的手心／指尖位置寫進 index.html 的 SKG_A（重做動畫後跑一次）
# 用法：python tools/gesture_anim/inject.py
import json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
m = json.load(open(os.path.join(ROOT, 'assets', 'ui', 'gesture_anim', 'manifest.json'), encoding='utf-8'))
o = {g: {k: v[k] for k in ('palm', 'tip', 'thumbTip', 'web', 'mid')} for g, v in m['g'].items()}
js = re.sub(r'"(\w+)":', r'\1:', json.dumps(o, separators=(',', ':')))
p = os.path.join(ROOT, 'index.html'); s = open(p, encoding='utf-8').read()
s2 = re.sub(r'const SKG_A = (?:__SKG_A__|\{[^\n]*?\}\});', 'const SKG_A = ' + js + ';', s, count=1)
assert s2 != s or js in s, '找不到 SKG_A'
open(p, 'w', encoding='utf-8', newline='').write(s2)
print('SKG_A', len(js), 'chars')
