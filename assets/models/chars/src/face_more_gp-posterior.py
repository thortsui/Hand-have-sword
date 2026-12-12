# 方法 gp-posterior：高斯過程形狀模型後驗（GPMM，Lüthi 2017）：核＝ICT PCA 共變異數＋σ²·exp(−d²/ℓ²) 3D 向量高斯核，解析條件化
#   共用核心在 face_more_assim5.py（三種方法只差在先驗 P）。不用神經網路。
# 用法（DGX face-more 容器）：python -X utf8 /fm/src/face_more_gp-posterior.py gt|lee|hero [--grid ...] [--k v ...]
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import face_more_assim5 as A5

if __name__ == "__main__":
    A5.main("gp-posterior", sys.argv[1:])
