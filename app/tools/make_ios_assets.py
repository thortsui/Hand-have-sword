# 產生 iOS 的 App 圖示（1024×1024，不能有透明）和啟動畫面（2732×2732 暗底＋中間圖示），取代 Capacitor 範本的預設圖
# 用法（在 app/ 底下）：python tools/make_ios_assets.py
# 圖示來源：根目錄的 icon-maskable-512.png（滿版、適合 iOS 圓角遮罩）。目前只有 512 的原圖 → 放大成 1024；有 1024 原圖時改這裡的 SRC
import os
from PIL import Image
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(APP)
SRC = os.path.join(ROOT, 'icon-maskable-512.png')
XC = os.path.join(APP, 'ios', 'App', 'App', 'Assets.xcassets')
BG = (16, 13, 10)   # #100d0a，跟遊戲背景同色
icon = Image.open(SRC).convert('RGB')
icon.resize((1024, 1024), Image.LANCZOS).save(os.path.join(XC, 'AppIcon.appiconset', 'AppIcon-512@2x.png'), optimize=True)
sp = Image.new('RGB', (2732, 2732), BG)
small = icon.resize((360, 360), Image.LANCZOS)
sp.paste(small, ((2732 - 360) // 2, (2732 - 360) // 2))
for n in ('splash-2732x2732.png', 'splash-2732x2732-1.png', 'splash-2732x2732-2.png'):
    sp.save(os.path.join(XC, 'Splash.imageset', n), optimize=True)
print('ok')
