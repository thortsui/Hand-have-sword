# 衣服初稿總覽：python sheet_of.py <暫存根> [人物…] → of_sheet.jpg（正、側、背）
import sys;from PIL import Image
S=sys.argv[1];K=sys.argv[2:] or['03','04','05','06','13'];o=Image.new('RGB',(3*400,len(K)*560))
for r,k in enumerate(K):
    for c,n in enumerate('fsb'):o.paste(Image.open(f'{S}/of_{k}_{n}.png').convert('RGB'),(c*400,r*560))
o.save(S+'/of_sheet.jpg',quality=88)
