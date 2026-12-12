import sys
from PIL import Image
SP=r'C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/fxfix/K'
box=tuple(int(v) for v in sys.argv[1].split(',')); out=sys.argv[2]; fs=sys.argv[3:]
ims=[Image.open(f'{SP}/{f}.png').convert('RGB').crop(box) for f in fs]
w,h=ims[0].size; cols=min(len(ims),4); rows=(len(ims)+cols-1)//cols
M=Image.new('RGB',(w*cols,h*rows))
for i,im in enumerate(ims): M.paste(im,(w*(i%cols),h*(i//cols)))
M.save(f'{SP}/{out}.png'); print(M.size)
