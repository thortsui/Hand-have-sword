import json,re,os
# 產生 facesite/index.html 裡 <!--NEW-START--> ～ <!--NEW-END--> 之間的新方法區段（資料：methods.json）
# methods.json 每筆有 round（1＝第一輪、2＝第二輪）；skin 空字串＋noimg＝沒有圖並寫原因；skinlbl＝貼膚色圖說明（可省略）
os.chdir(os.path.dirname(os.path.abspath(__file__)))
h=open("index.html",encoding="utf-8").read()
M=json.load(open("methods.json",encoding="utf-8"))
R1=[m for m in M if m.get("round",1)==1]; R2=[m for m in M if m.get("round",1)==2]
RZ={1:"第一輪",2:"第二輪"}

def row(m):
    return f'<tr><td>{m["zh"]}</td><td>{RZ[m.get("round",1)]}</td><td>{m["fp"]}</td><td>{m["mid"]}</td><td>{m["face"]}</td><td>{m["prof"]}</td></tr>'
base=('<tr><td>點深度工具（基準）</td><td>—</td><td>1.02 / 3.03</td><td>1.96</td><td>4.09</td><td>3.47</td></tr>'
      '<tr><td>中性模型（不量，對照）</td><td>—</td><td>1.72 / 3.59</td><td>4.10</td><td>中位 2.07 / P90 6.36</td><td>—</td></tr>')
rows=base+"".join(row(m) for m in M)

summary='''<div class="verdict"><b>全部方法的總結（舊方法 8 種＋第一輪 17 種＋第二輪 19 種）：</b>
<ul>
<li><b>最準：多方法融合（cube-fusion）的 GLS 相關誤差加權</b>。驗收組中線 1.36 mm、正面深度 P90 2.85 mm、正面 RMS 4.09（同一套相機下 ict3dmm 是 1.49、2.89、4.43），只有固定點 P90 輸 ict3dmm。關鍵是把「各方法誤差互相相關」算進去；單純平均、CUBE 多假設都只跟 ict3dmm 打平。單一方法仍是「人臉參數模型擬合（ict3dmm）」和 gp-posterior 最準。</li>
<li><b>換一張不在人臉庫裡的臉最穩：gp-posterior</b>。真人掃描頭 Lee 在理想相機下正面 RMS 4.73（ict3dmm 7.67、vce-joint 4.89）：人臉庫先驗再加一個小的平滑核，補上人臉庫以外的局部差異。</li>
<li><b>保留主角網格（拓樸、UV、骨架都不動）的方法裡，rim-poisson 中線最好：1.71 mm</b>（krig 2.08、點深度工具約 2.0、特徵曲線＋橡皮布 1.68 但只管臉中央）。ICT 網格的結果（ict3dmm、gp-posterior、cube-fusion）要進遊戲得先用 harmonic-transfer 轉成主角網格：大面形狀損失中位不到 0.15 mm，但眼瞼、鼻孔、上唇約 9% 小三角形翻面，要再修。</li>
<li><b>失敗的方法和原因</b>：
<ul>
<li>靠照片明暗、紋理的（暈渲、暈滃線、陰影測高、Asaro 大面、明暗分界線、鏡像立體、物方逐格）：AI 照片是柔光、每張重畫不一致，標準答案的棚燈也不守物理，量不到形狀。</li>
<li>照片角度不夠：前沿點要有俯拍、仰拍照片，現在 4 張都水平環繞，一個點都找不到。</li>
<li>訊號太弱或早就量到了：內部遮擋輪廓、軟組織厚度、牙弓形、型線光順，改善都在 0.1 mm 內；誤差是低頻的，瓶頸是觀測量太少，不是內插或光順方式。</li>
<li>先驗用錯：球諧 Kaula 先驗沒有人臉形狀相關（三種同化裡最差）；系集同化的局地化反而截掉真的人臉相關；VCE 在乾淨的標準答案頭上把相機誤差當成臉形。</li>
<li>主角照片互相不一致：Gemini 等高線轉地形、圓錐曲線放樣、支撐函數、斷裂線 TIN 在主角上做出額頭、口周凹凸或歪臉。有 5 種方法都量到主角側面照約 6° 傾斜。</li>
</ul></li>
<li><b>共同瓶頸是相機</b>：解出的相機每張照片有 1～6 mm 基準差，Lee 頭上相機姿態差 7～11°。inner-datum 證明不是座標基準的問題，要改善得加更多相機觀測（例如俯仰拍照片）。</li>
</ul></div>'''

out=['<!--NEW-START-->','  <section style="display:flex;flex-direction:column;gap:8px;margin:32px 0 8px">',
 f'    <h2 style="margin:0">新方法（2026-12-12，借用地圖、測量、工程的做法，不換 AI）：第一輪 {len(R1)} 種＋第二輪 {len(R2)} 種</h2>',
 '    <p style="margin:0;opacity:.75">全部用標準答案頭驗收組量，相機用照片標點解出來（跟點深度工具同一套）。單位 mm，越小越好。固定點＝眼角、嘴角、鼻翼、耳等；第一輪的「臉面」是整張臉正面深度 RMS 或中位／P90，第二輪統一用正面深度中位／P90。第二輪的對照：中性模型 1.72 / 3.59、4.10、2.07 / 6.36；krig 1.27 / 3.14、2.08、1.58 / 4.00。harmonic-transfer 那一列是「轉換損失」，不是誤差。</p>',
 '    <div style="overflow-x:auto"><table class="nums" style="min-width:620px"><tr><td><b>方法</b></td><td><b>輪</b></td><td><b>固定點 中位/P90</b></td><td><b>中線</b></td><td><b>臉面／正面深度</b></td><td><b>側剖面</b></td></tr>'+rows+'</table></div>',
 '    '+summary,
 '  </section>']
idx=8
for rd,L in ((1,R1),(2,R2)):
    intro={1:"第一輪：17 種（地形內插、測量平差、剖面、明暗反推等）。",
           2:"第二輪：19 種（剪影的微分幾何、截面造型、造船光順、形態測量、統計同化、多方法融合、拓樸轉換、相機基準）。"}[rd]
    out.append(f'  <h2 id="round{rd}" style="margin:36px 0 4px">{RZ[rd]}</h2><p style="margin:0 0 8px;opacity:.75">{intro}</p>')
    for m in L:
        imgs="".join(f'<img loading="lazy" src="img/{x}" alt="{m["zh"]} 過程">' for x in m["imgs"])
        if m.get("skin"):
            lbl=m.get("skinlbl","貼膚色（正面、斜側、側面）")
            skin=f'<p class="skinlbl" style="margin:10px 0 4px;font-size:.85rem;opacity:.75">{lbl}</p><img loading="lazy" src="img/{m["skin"]}" alt="{m["zh"]} 貼膚色">'
        else: skin=""
        noimg=f'<div class="empty">{m["noimg"]}</div>' if m.get("noimg") else ""
        out.append(f'''  <section class="method">
    <div class="info">
      <p class="col-h">方法・{RZ[rd]}</p>
      <div class="top"><span class="idx">{idx}</span><h2>{m["zh"]}</h2><span class="pill {m["pill"][0]}">{m["pill"][1]}</span></div>
      <p><b>借用：</b>{m["geo"]}。{m["desc"]}</p>
      <table class="nums">
        <tr><td>固定點（中位 / P90）</td><td>{m["fp"]} mm</td></tr>
        <tr><td>中線</td><td>{m["mid"]} mm</td></tr>
        <tr><td>{"臉面深度" if rd==1 else "正面深度（中位 / P90）"}</td><td>{m["face"]} mm</td></tr>
        <tr><td>側面剖面</td><td>{m["prof"]}{"" if m["prof"]=="—" else " mm"}</td></tr>
      </table>
      <div class="verdict">{m["verdict"]}</div>
      <p class="files">{m["files"]}</p>
    </div>
    <div class="out"><p class="col-h">產出</p>
      {imgs}{skin}{noimg}
    </div>
    <div class="orig"><p class="col-h">原圖</p>
      <img loading="lazy" src="img/photo_front.jpg" alt="主角正面照"><img loading="lazy" src="img/photo_side.jpg" alt="主角側面照"></div>
  </section>''')
        idx+=1
out.append('<!--NEW-END-->')
blk="\n".join(out)
if '<!--NEW-START-->' in h:
    h=re.sub(r'<!--NEW-START-->.*?<!--NEW-END-->',lambda _:blk,h,flags=re.S)
else:
    i=h.index('\n</div>\n\n<div id="lb"'); h=h[:i]+"\n"+blk+h[i:]
# 靜態區的圖也加 lazy loading（已有的不重複加）
h=re.sub(r'<img (?!loading=)(src="img/)',r'<img loading="lazy" \1',h)
open("index.html","w",encoding="utf-8").write(h)
need=[x for m in M for x in m["imgs"]+([m["skin"]] if m.get("skin") else [])]
miss=[x for x in need if not os.path.exists("img/"+x)]
json.dump(["img/"+x for x in need],open("newfiles.json","w"))
allimg=sorted(set(re.findall(r'src="(img/[^"]+)"',h)))
print("missing",miss,"| distinct imgs referenced",len(allimg),"| all exist",all(os.path.exists(x) for x in allimg))
