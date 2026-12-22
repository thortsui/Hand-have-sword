# 新舊對照＋動圖：python compose.py <資料夾> <動圖影格資料夾>
import sys,glob;from PIL import Image,ImageDraw,ImageFont
d,g=sys.argv[1:3];F=ImageFont.truetype('C:/Windows/Fonts/msjhbd.ttc',30);im=Image.new('RGB',(1600,3260),'#15181a');D=ImageDraw.Draw(im)
for k,(f,t) in enumerate([('old_1','現在遊戲裡的（由上到下：衝擊環、光柱、漩渦、隕石）'),('new_1','新版'),('bright_1','新版放在亮背景')]):
    D.text((14,k*1086+4),t,font=F,fill='#fff');im.paste(Image.open(f'{d}/{f}.jpg'),(50,k*1086+46))
im.resize((1120,2282)).save(d+'/compare.jpg',quality=86)
fr=[Image.open(x).resize((900,624)).quantize(128,dither=0) for x in sorted(glob.glob(g+'/*.jpg'))];fr[0].save(d+'/new.gif',save_all=True,append_images=fr[1:],duration=80,loop=0)
