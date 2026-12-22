# 新舊對照＋動圖：python compose.py <資料夾> <動圖影格資料夾>
import sys,glob;from PIL import Image,ImageDraw,ImageFont
d,g=sys.argv[1:3];F=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',26);im=Image.new('RGB',(1600,2220),'#15181a');D=ImageDraw.Draw(im)
for k,(f,t) in enumerate([('old','現在遊戲裡的（上排：拿在手上、下排：飛行中）'),('new','新版'),('new_bright','新版放在亮背景')]):
    D.text((14,k*740+2),t,font=F,fill='#fff');a=Image.open(f'{d}/{f}.jpg').resize((1556,700));im.paste(a,(22,k*740+38))
im.resize((1200,1665)).save(d+'/compare.jpg',quality=88)
fr=[Image.open(x).resize((1000,450)).quantize(160,dither=0) for x in sorted(glob.glob(g+'/*.jpg'))];fr[0].save(d+'/new.gif',save_all=True,append_images=fr[1:],duration=83,loop=0)
