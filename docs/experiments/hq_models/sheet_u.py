import sys;from PIL import Image
S=sys.argv[1];o=Image.new('RGB',(1560,1040),(170,170,170))
for i,k in enumerate(('03','05','04','06','13')):o.paste(Image.open(f'{S}/of_{k}_u.png').convert('RGB'),(i%3*520,i//3*520))
o.save(S+'/ofu.jpg',quality=88)
