# 每人一張：左邊概念圖（正、側、背），右邊模型（正、斜、側、背）。python sheet_people.py <暫存根> <概念圖資料夾> → people_NN.jpg
import sys;from PIL import Image,ImageDraw,ImageFont
S,C=sys.argv[1:3];B={'03':('03-fiancee','未婚妻',((80,16,515,952),(690,21,309,949),(1186,21,504,947))),'04':('04-baker','麵包師',((38,30,609,923),(758,35,221,923),(1142,37,571,914))),'05':('05-flower-girl','賣花女',((55,22,580,929),(729,23,420,931),(1177,24,615,928))),'06':('06-crafter','工匠',((45,44,594,913),(785,50,290,910),(1149,47,572,913))),'13':('13-guard','守衛',((37,45,576,855),(635,49,515,885),(1178,50,588,857)))}
F=ImageFont.truetype('C:/Windows/Fonts/msjh.ttc',26);f=lambda p:Image.open(p).convert('RGB')
for k,(n,z,bx) in B.items():
    t=f(f'{C}/{n}-turnaround'+('-b' if k=='13' else '')+'.jpg');H=720;P=[t.crop((x-12,y-12,x+w+12,y+h+12)) for x,y,w,h in bx];P=[p.resize((int(p.width*H/p.height),H)) for p in P];M=[f(f'{S}/of_{k}_{c}.png') for c in'fqsb'];w=max(sum(p.width for p in P),4*530);o=Image.new('RGB',(w,H+760+80),(245,245,245));d=ImageDraw.Draw(o);d.text((12,3),z+'　概念圖',font=F,fill=(20,20,20));d.text((12,H+43),z+'　新模型（正、斜、側、背）',font=F,fill=(20,20,20));x=(w-sum(p.width for p in P))//2
    for p in P:o.paste(p,(x,40));x+=p.width
    for i,m in enumerate(M):o.paste(m.crop((15,0,545,760)),(i*530,H+80))
    o.save(f'people_{k}.jpg',quality=88);o.resize((o.width//2,o.height//2)).save(f'{S}/pv_{k}.jpg')
