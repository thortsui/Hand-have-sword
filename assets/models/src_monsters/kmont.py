# python kmont.py <group> <prefix-list,comma> <out> [scale]  : before row / after row per prefix
import sys,os,glob
from PIL import Image, ImageDraw
SP=r'C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/fxfix/K'
grp, pre, out = sys.argv[1], sys.argv[2].split(','), sys.argv[3]; sc=float(sys.argv[4]) if len(sys.argv)>4 else 0.33
rows=[]
for p in pre:
  for side in ['before','after']:
    fs=sorted(glob.glob(f'{SP}/{side}/{grp}/{p}-*.png'))
    if not fs: continue
    ims=[Image.open(f).convert('RGB') for f in fs]; ims=[i.resize((int(i.width*sc),int(i.height*sc))) for i in ims]
    rows.append((side[0].upper()+' '+p,ims))
W=max(sum(i.width for i in r[1]) for r in rows)+80; H=sum(r[1][0].height for r in rows)
M=Image.new('RGB',(W,H),(40,40,40)); d=ImageDraw.Draw(M); y=0
for lab,ims in rows:
  d.text((2,y+4),lab[:12],fill=(255,255,0)); x=80
  for i in ims: M.paste(i,(x,y)); x+=i.width
  y+=ims[0].height
M.save(f'{SP}/{out}.png'); print(M.size)
