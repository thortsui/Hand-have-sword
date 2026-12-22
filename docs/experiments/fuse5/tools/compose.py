# 新舊對照＋動圖：python compose.py <資料夾> <動圖影格資料夾>
import sys,glob;from PIL import Image,ImageDraw,ImageFont
d,g=sys.argv[1:3];F=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',30);S=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',20)
N=['蒸氣爆炸','電漿爆','冰晶雷暴','暴風雪','熔岩爆','冰岩崩','磁暴岩','巨岩爆','','','火＋冰','火＋雷','火＋風','火＋土','冰＋雷','冰＋風','冰＋土','雷＋風','雷＋土','風＋土','火冰雷','火風土','冰雷風','火冰雷風','冰雷風土']
def lab(im):
    D=ImageDraw.Draw(im)
    for i,n in enumerate(N): D.text((i%5*300+8,i//5*260+4),n,font=S,fill='#fff',stroke_width=2,stroke_fill='#111')
    return im
im=Image.new('RGB',(3040,2720),'#15181a');D=ImageDraw.Draw(im)
for k,(f,t) in enumerate([('old_1','現在遊戲裡的'),('new_1','新版'),('new_2','新版（收尾）'),('bright_1','新版放在亮背景')]):
    x,y=k%2*1530,k//2*1360;D.text((x+14,y+4),t,font=F,fill='#fff');im.paste(lab(Image.open(f'{d}/{f}.jpg')),(x+5,y+48))
im.resize((2128,1904)).save(d+'/compare.jpg',quality=86)
fr=[lab(Image.open(x)).resize((1000,867)).quantize(128,dither=0) for x in sorted(glob.glob(g+'/*.jpg'))];fr[0].save(d+'/new.gif',save_all=True,append_images=fr[1:],duration=100,loop=0);print(len(fr))
