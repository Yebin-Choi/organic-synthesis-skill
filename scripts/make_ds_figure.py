# -*- coding: utf-8 -*-
"""7.4 반응 중심의 접근성 그림.

BIOVIA Discovery Studio 2025 Client 에서 받은 화면이다. 반응 중심인 아마이드
질소를 주황으로 칠하고, 그 질소에서 둘레 원자까지의 거리를 Discovery Studio 의
거리 모니터로 재어 화면에 띄운 채로 받았다. 숫자는 Discovery Studio 가 그린
것이고 이 스크립트가 얹은 것이 아니다.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "experiment" / "bonus" / "ds_capture" / "ds_distances.jpg"
# 이 스크립트와 make_accessibility_figure.py 가 한동안 같은 파일에 썼다. 뒤엣것은
# 원자 좌표로 다시 그린 matplotlib 그림이라, 돌리는 차례에 따라 캡쳐가 조용히
# 그림으로 바뀌었다. 과제는 캡쳐 화면을 요구하므로 이름을 갈라 둔다.
OUT = ROOT / "report" / "figures" / "ds_distances.jpg"

im = Image.open(SRC)
w, h = im.size
fig = plt.figure(figsize=(5.2, 5.2 * h / w))
ax = fig.add_axes([0, 0, 1, 1])
ax.imshow(im)
ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)
fig.savefig(OUT, dpi=300)
print("썼다:", OUT, Image.open(OUT).size)
