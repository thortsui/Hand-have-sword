# 各人物：概念圖的正面／側面臉部裁切框（assets/concept/characters-v5）
P={'03':('03-fiancee-details.jpg',(0,0,580,392),(588,0,1168,392)),'04':('04-baker-details.jpg',(0,0,445,503),(452,0,893,503)),'05':('05-flower-girl-details.jpg',(0,0,388,354),(396,0,760,354)),
'06':('06-crafter-details.jpg',(0,0,452,512),(459,0,900,512)),'13':('13-guard-details.jpg',(0,0,430,442),(437,0,830,442))}
# 側臉自動抓不到點的人，用眼睛看格線標（raw_side.png 像素）：眼 y、鼻尖 x,y、嘴縫 y、下巴 y（有鬍子的下巴是估的骨頭位置）
SIDE={'04':(285,88,388,497,640),'05':(222,40,290,347,424),'06':(345,45,435,528,650)}
# 每人設定；沒寫的用主角的值。crow＝側臉輪廓可用的高度範圍（鬍子、眼鏡擋住的不能用），rows 的單位是標準化後像素
# hl/hw＝頭長、頭寬 m；nk＝脖子往內收比例（女性較細）；skin＝底色 BGR；hair＝髮色 BGR 倍率說明用
# mir＝照片哪一側被髮絲、眼鏡擋住就用另一側鏡像（+1 換掉人物 +X 側、-1 換掉 -X 側）；fore＝1 額頭露出來，照片的額頭皺紋也取；scalp＝頭皮底色 BGR、hup＝髮際線上移 m；side＝側面照片細節的比重；gap＝嘴縫塗暗的深度 m
DEF=dict(fore=0,mir=0,scalp=(20,17,18),hup=0,side=1,gap=.0045,crow=(182,428),hl=.188,hw=.166,nk=.15,skin=(129,156,200))
PR={'03':dict(mir=1,scalp=(24,24,30),crow=(205,428),hl=.180,hw=.158,nk=.27,skin=(148,174,214)),'04':dict(fore=1,side=.3,gap=.010,crow=(182,'nose+95'),hl=.192,hw=.165,nk=.04,skin=(120,150,196)),
'05':dict(mir=1,scalp=(28,34,46),crow=(208,420),hl=.180,hw=.157,nk=.28,skin=(150,175,215)),'06':dict(fore=1,mir=-1,scalp=(150,165,180),hup=.014,side=0,gap=.030,crow=('nose-28','nose+100'),hl=.188,hw=.164,nk=.14,skin=(122,150,190)),'13':dict(fore=1,hl=.190,hw=.168,nk=.08,skin=(112,142,186))}
def cfg(S):
    import os,json
    k=os.path.basename(os.path.normpath(S)).lstrip('p');c=dict(DEF,**PR.get(k,{}));c['id']=k;f=S+'/rows.json';c['rows']=json.load(open(f)) if os.path.exists(f) else [169,257,327,432]
    c['crow']=tuple(int(round(c['rows'][1]))+int(v[4:]) if isinstance(v,str) else v for v in c['crow']);return c
