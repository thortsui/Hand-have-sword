# -*- coding: utf-8 -*-
"""下載取樣（全部 CC0，Versilian Studios）到 samples/（不進 git），並用 ffmpeg 轉成 44.1 kHz／16-bit／單聲道。
用法：python fetch_samples.py     （約 110 個檔；已下載的會跳過）
來源：
  VCSL  https://github.com/sgossner/VCSL        （CC0 1.0）
  VSCO 2 Community Edition  https://github.com/sgossner/VSCO-2-CE   （CC0 1.0）"""
import os, sys, json, subprocess, urllib.request, urllib.parse
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'samples')
VCSL = 'https://raw.githubusercontent.com/sgossner/VCSL/master/'; VSCO = 'https://raw.githubusercontent.com/sgossner/VSCO-2-CE/master/'
def api(repo): 
    req = urllib.request.Request('https://api.github.com/repos/sgossner/%s/git/trees/master?recursive=1' % repo, headers={'User-Agent': 'sample-fetch-script'})
    return [t['path'] for t in json.load(urllib.request.urlopen(req))['tree']]
WANT = [  # (倉庫, 路徑開頭, 檔名要包含的字串之一, 存到哪個子資料夾)
    ('VSCO-2-CE', 'Woodwinds/Flute/susNV/', [''], 'flute_sus'),
    ('VSCO-2-CE', 'Woodwinds/Flute/stac/', ['_v2_rr1', '_v3_rr1'], 'flute_stac'),
    ('VCSL', 'Aerophones/Edge-blown Aerophones/Ocarina, Typical/Sustains/Sus/', [''], 'ocarina'),
    ('VCSL', 'Chordophones/Zithers/Dan Tranh/Normal/', [''], 'dantranh'),
    ('VCSL', 'Chordophones/Zithers/Dan Tranh/Tremolo/', [''], 'dantranh_trem'),
    ('VCSL', 'Membranophones/Struck Membranophones/Bass Drum 2/', ['bassdrum_hit'], 'bassdrum'),
    ('VCSL', 'Membranophones/Struck Membranophones/Tom 1/', [''], 'tom'),
    ('VCSL', 'Idiophones/Struck Idiophones/Woodblock/', [''], 'woodblock'),
    ('VSCO-2-CE', 'VSCO 1 Percussion/drums/bass/', ['sidehit'], 'rim'),
]
def main():
    trees = {r: api(r) for r in ('VCSL', 'VSCO-2-CE')}; n = 0; manifest = []
    for repo, pref, keys, sub in WANT:
        os.makedirs(os.path.join(OUT, sub), exist_ok=True)
        for p in trees[repo]:
            if p.startswith(pref) and p.lower().endswith('.wav') and any(k in p for k in keys):
                dst = os.path.join(OUT, sub, os.path.basename(p)); manifest.append(dict(repo=repo, path=p, local=sub + '/' + os.path.basename(p)))
                if os.path.exists(dst): continue
                url = (VCSL if repo == 'VCSL' else VSCO) + urllib.parse.quote(p); tmp = dst + '.orig'
                urllib.request.urlretrieve(url, tmp)
                subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', tmp, '-ac', '1', '-ar', '44100', '-c:a', 'pcm_s16le', dst], check=True); os.remove(tmp); n += 1
    json.dump(manifest, open(os.path.join(HERE, 'samples_manifest.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('下載', n, '個；清單共', len(manifest), '個')
if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); main()
