import sys;from PIL import Image
P=sys.argv[1];o=Image.new('RGB',(1500,2480))
for i,n in enumerate(('idle','back','walk','wave')):o.paste(Image.open(f'{P}_{n}.jpg'),(0,i*620))
o.resize((1200,1984)).save(P+'4.jpg',quality=86);c=Image.new('RGB',(1800,1200),(140,142,144))
for i in range(5):c.paste(Image.open(f'{P}_c{i}.jpg').crop((440,0,1060,620)).resize((600,600)),(i%3*600,i//3*600))
c.save(P+'c.jpg',quality=88)
