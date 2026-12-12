# 方法 ens-assim：系集卡爾曼同化＋Gaspari-Cohn 局地化（氣象 EnKF）：背景誤差共變異數＝ICT 身分係數隨機抽 Ne 顆頭的樣本共變異數，局地化截掉遠距離假相關
#   共用核心在 face_more_assim5.py（三種方法只差在先驗 P）。不用神經網路。
# 用法（DGX face-more 容器）：python -X utf8 /fm/src/face_more_ens-assim.py gt|lee|hero [--grid ...] [--k v ...]
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_assim5 as A5

if __name__ == "__main__":
    A5.main("ens-assim", sys.argv[1:])
