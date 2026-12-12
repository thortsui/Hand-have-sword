# 臉部貼圖實驗（顏色 tex-、法線 nrm-）區段：插在 <!--NEW-END--> 後面，用 <!--TEX-START--> / <!--TEX-END--> 包住，可重跑
import io, os, re, html
D = os.path.dirname(os.path.abspath(__file__)); ROOT = r'D:\Documents\ThorWorkSpace\MR Sword game\assets\models\chars'
def rows(summary, prefix):
    p = os.path.join(ROOT, summary)
    if not os.path.exists(p): return []
    s = io.open(p, encoding='utf-8').read(); out = []
    for line in s.splitlines():
        m = re.match(r'\|\s*(\d+)\s*\|\s*(.+?)\s*`([\w-]+)`\s*\|(.*)', line)
        if m: out.append((m.group(3), m.group(2), [c.strip() for c in m.group(4).split('|') if c.strip()]))
    return out
def block(title, lead, prefix, rs, cols):
    h = [f'<section class="m" id="{prefix}"><h2>{title}</h2><p class="lead">{lead}</p>']
    for key, name, vals in rs:
        img = lambda k: f'img/{prefix}-{key}_{k}.jpg'
        has = [k for k in ('proc', 'skin') if os.path.exists(os.path.join(D, img(k)))]
        nums = '　'.join(f'{c}：{v}' for c, v in zip(cols, vals))
        h.append(f'<article class="tm"><h3>{html.escape(name)} <code>{key}</code></h3><p class="note">{html.escape(nums)}</p>'
                 + ''.join(f'<img loading="lazy" src="{img(k)}" alt="{html.escape(name)} {k}" style="width:100%;border-radius:6px;margin-top:6px">' for k in has) + '</article>')
    h.append('</section>'); return '\n'.join(h)
tex = rows('face_tex/SUMMARY.md', 'tex')
nrm = rows('face_nrm/SUMMARY.md', 'nrm')
if not nrm:
    nrm = [(f[4:-9], f[4:-9], []) for f in sorted(os.listdir(os.path.join(D, 'img'))) if f.startswith('nrm-') and f.endswith('_proc.jpg')]
sec = '<!--TEX-START-->\n' + block('臉部顏色貼圖（15 種，只做實驗）',
    '標準答案是 Lee 掃描頭的真膚色貼圖；「不一致」模擬 AI 照片（燈光、色調、五官位置每張不同）。數字是 ΔE2000（越小越好）。最好的是組合法 combo。上排過程圖、下排主角貼膚色三視角。',
    'tex', tex, ['一致 UV', '一致 算圖', '一致 高頻', '不一致 UV', '不一致 算圖', '不一致 高頻', '接縫比', '看不到區'])
if nrm:
    sec += '\n' + block('臉部法線／凹凸貼圖（只做實驗）', '量貼圖能補回幾何方法剩下的誤差多少（法線角度誤差，越小越好）。網格不動時 combo、geo-residual 補回約 50%；在最好的幾何上再加細節只補回 2%。各方法數字見 face_nrm/SUMMARY.md。', 'nrm', nrm, [f'指標{i+1}' for i in range(12)])
sec += '\n<!--TEX-END-->'
p = os.path.join(D, 'index.html'); s = io.open(p, encoding='utf-8').read()
s = re.sub(r'<!--TEX-START-->.*?<!--TEX-END-->', '', s, flags=re.S)
s = s.replace('<!--NEW-END-->', '<!--NEW-END-->\n' + sec, 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('tex', len(tex), 'nrm', len(nrm))
