# 新舊對照＋動圖：python compose.py <資料夾> <動圖影格資料夾>
import sys,glob;from PIL import Image,ImageDraw,ImageFont
d,g=sys.argv[1:3];F=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',30);S=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',20)
N=[a+'：'+b for a in ['掌心法印','結界','護罩','劍氣','突刺','飛劍'] for b in '火冰雷風土']+['連印疊陣','雙色法印','附屬：岩塊','附屬：冰刺','附屬：混合']
def lab(im):
    D=ImageDraw.Draw(im)
    for i,n in enumerate(N): D.text((i%5*300+8,i//5*230+4),n,font=S,fill='#fff',stroke_width=2,stroke_fill='#111')
    return im
im=Image.new('RGB',(3040,1670),'#15181a');D=ImageDraw.Draw(im)
for k,(f,t) in enumerate([('old_1','原本的'),('new_1','新版')]):
    x=k*1530;D.text((x+14,4),t,font=F,fill='#fff');im.paste(lab(Image.open(f'{d}/{f}.jpg')),(x+5,48))
im.resize((2128,1169)).save(d+'/compare.jpg',quality=86)
fr=[lab(Image.open(x)).resize((900,966)).quantize(128,dither=0) for x in sorted(glob.glob(g+'/*.jpg'))];fr[0].save(d+'/new.gif',save_all=True,append_images=fr[1:],duration=100,loop=0);print(len(fr))
