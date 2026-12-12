# 方法 sh-geoid：重力場球諧展開＋Kaula 先驗（大地水準面模型）：頭半徑殘差 r−r_模板 展開到 L 階，各階變異數照 ICT 族群擬合的 Kaula 冪次律
#   共用核心在 face_more_assim5.py（三種方法只差在先驗 P）。不用神經網路。
# 用法（DGX face-more 容器）：python -X utf8 /fm/src/face_more_sh-geoid.py gt|lee|hero [--grid ...] [--k v ...]
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_assim5 as A5

if __name__ == "__main__":
    A5.main("sh-geoid", sys.argv[1:])
