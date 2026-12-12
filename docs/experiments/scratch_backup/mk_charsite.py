import os, json, sys
from PIL import Image
R="D:/Documents/ThorWorkSpace/MR Sword game/assets/"
O="C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/charsite/img/"
C=[("01","hero","主角"),("03","fiancee","未婚妻"),("04","baker","麵包師"),("05","flower-girl","賣花女孩"),("06","crafter","工匠"),
("07","tavern","酒館老闆"),("08","tailor","裁縫"),("09","bookseller","書商"),("10","blacksmith","鐵匠"),("11","herbalist","藥草師"),
("12","fruit-seller","水果攤販"),("13","guard","衛兵"),("14","kid","小孩"),("15","musician","樂師"),("16","couple-man","情侶・男"),
("17","couple-woman","情侶・女"),("18","granny","老奶奶"),("19","coop-mage","連機・法師"),("20","coop-warrior","連機・戰士"),
("21","coop-swordmaster","連機・劍聖"),("22","coop-villager","連機・村民")]
def save(im,name,w=1100):
    im=im.convert("RGB")
    if im.width>w: im=im.resize((w,round(im.height*w/im.width)),Image.LANCZOS)
    im.save(O+name,quality=80); return name
def hcat(paths,h=700):
    ims=[Image.open(p).convert("RGB") for p in paths]
    ims=[i.resize((round(i.width*h/i.height),h),Image.LANCZOS) for i in ims]
    out=Image.new("RGB",(sum(i.width for i in ims),h),(40,40,40));x=0
    for i in ims: out.paste(i,(x,0)); x+=i.width
    return out
data=[]
for n,s,zh in C:
    v5=R+"concept/characters-v5/"
    if n=="01": t,d=v5+"01-hero-turnaround-d.jpg",v5+"01-hero-details-d.jpg"
    elif n=="21": t,d=v5+"21-coop-swordmaster-turnaround-b.jpg",v5+"21-coop-swordmaster-details.jpg"
    elif n=="06": t,d=v5+"06-crafter-turnaround.jpg",v5+"06-crafter-details-b.jpg"
    else: t,d=v5+f"{n}-{s}-turnaround.jpg",v5+f"{n}-{s}-details.jpg"
    pv=R+f"models/chars/progress/{n}_preview.png"
    if os.path.exists(pv): m=Image.open(pv)
    else:
        P=R+f"models/chars/preview/{n}-{s}-"
        m=hcat([P+k+".png" for k in ("front","q34","side","back","face") if os.path.exists(P+k+".png")])
    data.append(dict(n=n,zh=zh,new=n not in("01","03","04","05","06","13"),
      t=save(Image.open(t),f"{n}_t.jpg"),d=save(Image.open(d),f"{n}_d.jpg") if os.path.exists(d) else None,m=save(m,f"{n}_m.jpg",1400)))
json.dump(data,open(O+"../data.json","w",encoding="utf-8"),ensure_ascii=False)
print(len(data))
