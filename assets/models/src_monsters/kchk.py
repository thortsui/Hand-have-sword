import re,io,subprocess
s=io.open(r'D:/Documents/ThorWorkSpace/MR Sword game/index.html',encoding='utf-8').read()
ms=re.findall(r'<script type="module">(.*?)</script>',s,re.S)
for i,m in enumerate(ms):
    f=r'C:/Users/ethan/AppData/Local/Temp/claude/s/102817539298/scratchpad/kchk%d.mjs'%i
    io.open(f,'w',encoding='utf-8').write(m)
    r=subprocess.run(['node','--check',f],capture_output=True,text=True)
    print(i,len(m),r.returncode,r.stderr[:800])
