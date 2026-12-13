# 拼「修前｜修後」總覽
from PIL import Image, ImageDraw, ImageFont
import os
O='out'; F=ImageFont.truetype('C:/Windows/Fonts/msjh.ttc',22); W,H=640,360
def sheet(name, rows, title):
    im=Image.new('RGB',(W*2,(H+34)*len(rows)+44),(24,24,24)); d=ImageDraw.Draw(im); d.text((10,8),title,font=F,fill=(255,255,255))
    for i,(a,b,la,lb) in enumerate(rows):
        y=44+i*(H+34)
        for j,(f,l) in enumerate([(a,la),(b,lb)]):
            p=os.path.join(O,f+'.jpg')
            if os.path.exists(p): im.paste(Image.open(p).resize((W,H)),(j*W,y+30))
            d.text((j*W+8,y+4),l,font=F,fill=(255,230,150))
    im.save(name,quality=82); print(name)
sheet('sheet1_title_street.jpg',[('title_walk_B','title_walk_A','開始畫面｜修前','修後（淡化：地面紋理×0.55、往粉霧混 12%）'),('street_plaza_B','street_plaza_A','花店門口｜修前','修後（地面飽和×0.62、對比×0.70、混霧 22%、距離淡化）'),('street_lane_B','street_lane_A','林蔭段｜修前','修後')],'總覽 1：開始畫面＋商店街（背景淡化）')
sheet('sheet2_gate_rooms.jpg',[('gate_B','gate_A','森林城門｜修前（門頂 0.5 m 透空縫）','修後（門 5.5 m＋石門框、石牆依公尺貼圖）'),('room_table_B','room_table_A','深夜慘劇翻倒桌｜修前','修後（完整桌子側翻貼地、斷腳在地上、牆角石）'),('room_basin_B','room_basin_A','晨光鏡洗臉台｜修前','修後（石台座＋托架、地磚）'),('crafter_lamp_B','crafter_lamp_A','工藝品店吊燈｜修前（被燈罩封住）','修後（燈泡露出燈罩）')],'總覽 2：城門、室內、吊燈')
sheet('sheet3_forest.jpg',[('forest_fwd_B','forest_fwd_A','森林往前｜修前','修後（高畫質：草葉、地面去彩度、背後補光）'),('grass_close_B','grass_close_A','草近照｜修前（5 片寬三角）','修後（一叢 20 片、3 段彎曲）'),('cabin_lantern_B','cabin_lantern_A','木屋壁燈｜修前','修後（牆板＋橫臂、木板不扭曲）'),('dead_tree_B','dead_tree_A','枯樹樹枝｜修前','修後（樹枝從樹幹中心長出）'),('fence_B','fence_A','籬笆｜修前','修後（立柱埋 0.5 m、共用立柱）')],'總覽 3：森林')
sheet('sheet4_bunting_levels.jpg',[('street_bunting_B','street_bunting_A','彩旗｜修前（線繩、繩頭懸空）','修後（直徑 1.5 cm 繩＋牆上鐵鉤、旗掛繩上）'),('street_weeds_B','street_weeds_A','牆腳｜修前（沒有草）','修後（牆腳、路緣雜草）'),('forest_fwd_A_d0','forest_fwd_A_d3','畫質 低（4k 草三角形、無卡片）','畫質 極高（546k 葉片＋1000 卡片）'),('grass_close_A_d0','grass_close_A_d3','草近照 低','草近照 極高'),('street_plaza_A_d0','gate_A_d0','低畫質街道（雜草 240 叢）','低畫質城門（無貼圖、代表色）')],'總覽 4：彩旗、雜草、畫質分級')
