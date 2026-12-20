"""경로를 거르는 과정 그림 두 장을 report/figures/ 에 만든다.

  fig6_funnel_concept.png  Introduction 용. 선별의 차례와 축만 보인다. 숫자가 없다
  fig9_funnel_counts.png   Materials and Methods 용. 선별마다 실제로 몇 개가
                           들어가 몇 개가 나왔는지 보인다

숫자는 experiment/route/ 의 기록에서만 읽는다. 손으로 적지 않는다.
캡션은 이 스크립트가 쓰지 않는다. facts.json 의 "그림 목록" 절에 있다.

머메이드로 그리지 않는 까닭: 보고서를 DOCX 로 내보내는데 머메이드는 거기 들어가지
않는다. 그래서 같은 모양을 matplotlib 으로 그린다.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "figures"
KO_FONT = Path("C:/Windows/Fonts/malgun.ttf")
# 300 이면 인쇄에 충분하다. 2000 으로 두었더니 그림 한 장이 1억 픽셀을 넘어
# 워드 파일이 14 MB 가 됐고, 워드가 그림을 줄여 그리느라 글씨가 뭉갰다.
DPI = 300

# 칸은 옅은 바탕에 같은 계열의 진한 테두리로 그린다. 알파로 섞으면 색이
# 칙칙해지고 겹친 자리마다 농도가 달라진다.
GATE, GATE_BG = "#2d6cb5", "#e4eefa"   # 자르는 선별
AXIS, AXIS_BG = "#4b8c3b", "#e8f3e3"   # 자르지 않고 견주는 축
COND, COND_BG = "#c07c1e", "#fbf0dc"   # 조건 예측
PLAIN, PLAIN_BG = "#8d8d8d", "#f2f2f2"  # 들머리와 마무리
EDGE = "#1b1b1b"
MUTE = "#5a5a5a"

# 칸 높이와 사이 간격을 줄 수로만 정한다. 자리마다 눈대중으로 주었더니
# 위아래 여백이 칸마다 달라 보였다.
H1, H2, H3 = 0.062, 0.088, 0.112   # 글 한 줄 / 두 줄 / 세 줄
GAP = 0.044                         # 칸과 칸 사이. 어디서나 같다


def setup_font() -> None:
    if KO_FONT.is_file():
        font_manager.fontManager.addfont(str(KO_FONT))
        plt.rcParams["font.family"] = font_manager.FontProperties(
            fname=str(KO_FONT)).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["savefig.bbox"] = "tight"
    plt.rcParams["figure.dpi"] = DPI


def box(ax, x, y, w, h, text, line, fill, fs=9.5):
    """칸 하나. 글씨는 어디서나 굵게 쓰고 칸 한가운데 둔다."""
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0,rounding_size=0.016",
        linewidth=1.4, edgecolor=line, facecolor=fill, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, color=EDGE, zorder=3,
            fontweight="bold", linespacing=1.6)


def down(ax, x, y0, y1, label=None, gap=0.055):
    """아래로 가는 화살표. 딸린 글은 화살표에서 gap 만큼 떼어 놓는다.

    붙여 두었더니 글이 화살표와 그 아래 칸에 겹쳐 읽히지 않았다.
    """
    ax.add_patch(FancyArrowPatch((x, y0), (x, y1), arrowstyle="-|>",
                                 mutation_scale=12, linewidth=1.3,
                                 color=MUTE, zorder=1))
    if label:
        ax.text(x + gap, (y0 + y1) / 2, label, ha="left", va="center",
                fontsize=8.5, color=MUTE, fontweight="bold")


def frame(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


# ------------------------------------------------------------- 개념 그림
def concept() -> Path:
    """선별의 차례와 축. 숫자는 넣지 않는다.

    칸을 모두 같은 너비로 그렸더니 선별을 거칠수록 경로가 줄어든다는 것이
    그림에서 전혀 읽히지 않았다. 그래서 칸을 내려갈수록 좁힌다. 좁아지는
    테두리를 뒤에 옅게 깔아 그 줄어듦이 한눈에 보이게 한다.

    그림 안에 설명글을 적지 않는다. 보고서가 캡션을 따로 달기 때문에 적으면
    캡션이 둘이 되고, 워드에서 그림을 줄여 앉힐 때 겹쳐 보인다.
    """
    fig, ax = frame(6.0, 6.3)
    cx = 0.5
    rows = [
        (0.90, "역합성 모델이 내놓은 경로 전부", PLAIN, PLAIN_BG, H1, 8.4),
        # 칸 안을 한 줄로 줄이고 `: ` 로 끊는다. 전에는 `1차 선별   변이원성` 처럼
        # 빈칸 셋으로 끊어 두어, 칸마다 빈칸 너비가 달라 보였다.
        (0.82, "1차 선별: 출발물질 구매 가능 여부, 단계 수", GATE, GATE_BG, H2, 8.2),
        (0.72, "2차 선별: 변이원성 (ReRx)", GATE, GATE_BG, H2, 8.2),
        (0.62, "3차 선별: 부산물 수 (반응식에서 셈)", GATE, GATE_BG, H2, 8.2),
        (0.54, "반응 조건 예측 (ASKCOS, Parrot)", COND, COND_BG, H2, 8.2),
    ]

    # 뒤에 깔 깔대기. 맨 윗칸의 너비에서 맨 아랫칸의 너비로 곧게 좁아진다.
    top_y = 0.985
    bottom_y = top_y - sum(h for _, _, _, _, h, _ in rows) - GAP * (len(rows) - 1)
    ax.fill(
        [cx - 0.90 / 2 - 0.030, cx + 0.90 / 2 + 0.030,
         cx + 0.54 / 2 + 0.030, cx - 0.54 / 2 - 0.030],
        [top_y + 0.012, top_y + 0.012, bottom_y - 0.012, bottom_y - 0.012],
        color="#e9eef4", zorder=0)

    y, prev = top_y, None
    for bw, text, line, fill, h, fs in rows:
        y -= h
        box(ax, cx - bw / 2, y, bw, h, text, line, fill, fs=fs)
        if prev is not None:
            down(ax, cx, prev, y + h)
        prev = y
        y -= GAP

    down(ax, cx, prev, y - 0.010)
    y -= 0.050
    # 문장형(`자르지 않고 비교하는 축`)은 그림의 머리말로 어색하다. 명사로 쓴다.
    ax.text(cx, y, "경로 비교 축 3개", ha="center", va="center",
            fontsize=8.4, color=EDGE, fontweight="bold")
    y -= 0.034

    # 축 칸은 세 줄이 아니라 두 줄로 쓴다. 세 줄을 넣었더니 글이 칸을 밀고
    # 나갈 듯이 꽉 찼다.
    aw, gapx = 0.208, 0.018
    total = 3 * aw + 2 * gapx
    y -= H2
    for i, t in enumerate(["온도\nEcoScale 벌점표",
                           "용매 등급\nCHEM21 지침",
                           "출발물질 단가\n공개 카탈로그"]):
        box(ax, cx - total / 2 + i * (aw + gapx), y, aw, H2, t,
            AXIS, AXIS_BG, fs=7.5)

    down(ax, cx, y, y - GAP)
    y -= GAP + H1
    box(ax, cx - 0.44 / 2, y, 0.44, H1, "물질마다 경로 하나를 제안",
        PLAIN, PLAIN_BG, fs=8.4)

    out = OUT / "fig6_funnel_concept.png"
    fig.savefig(out, dpi=DPI, facecolor="white", bbox_inches="tight",
                pad_inches=0.06)
    plt.close(fig)
    return out


# -------------------------------------------------------------- 숫자 그림
def counts() -> Path:
    """선별마다 들어간 수와 나온 수, 그리고 남은 경로의 용매 등급.

    둘을 좌우로 앉힌다. 위아래로 쌓았더니 그림이 한 쪽을 거의 다 먹었다.
    그림 안에 설명글은 적지 않는다 — 캡션이 따로 있다.
    """
    f = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                   .read_text(encoding="utf-8"))["합계"]
    sv = json.loads((ROOT / "experiment" / "route" / "solvent_routes.json")
                    .read_text(encoding="utf-8"))
    n0 = f["전수 경로 수"]
    n1 = f["관문 1 까지 남은 경로 수"]
    n2 = f["관문 2 까지 남은 경로 수"]
    n3 = f["관문 3 까지 남은 경로 수"]
    worst = sv["가장 나쁜 등급별 경로 수"]

    fig, ax = frame(9.4, 3.2)

    # 칸 이름을 짧게 쓴다. 긴 이름을 넣었더니 좁아진 아래쪽 칸에서 글이
    # 테두리를 넘어갔다. 무엇으로 걸렀는지는 캡션과 본문이 말한다.
    # ---- 왼쪽: 선별 ----
    cx, full, floor = 0.24, 0.46, 0.30
    rows = [("출발물질과 단계 수", n0, n1),
            ("변이원성", n1, n2),
            ("부산물 수", n2, n3)]
    bh, bgap = 0.175, 0.095
    y = 0.945
    for i, (name, aa, bb) in enumerate(rows):
        w = max(full * (bb / n0) ** 0.42, floor)
        y -= bh
        box(ax, cx - w / 2, y, w, bh,
            f"{i+1}차 선별   {name}\n{aa:,} \u2192 {bb:,}", GATE, GATE_BG, fs=9.0)
        y -= bgap
        # 화살표에 딸린 수는 `-5,148개` 로만 적는다. `5,148개가 걸렸다` 는
        # 길어서 화살표와 아래 칸에 겹쳤다.
        lab = "거른 경로 없음" if aa == bb else f"-{aa-bb:,}개"
        down(ax, cx, y + bgap, y + 0.012, lab, gap=0.045)
        y += 0.012
    ax.text(cx, y - 0.075, f"선별을 지난 경로 {n3:,}개", ha="center",
            va="center", fontsize=10.5, color=EDGE, fontweight="bold")

    # ---- 오른쪽: 용매 등급 ----
    bx, bw2 = 0.545, 0.44
    ax.text(bx + bw2 / 2, 0.925, "선별을 지난 경로가 쓰는 용매 가운데 가장 나쁜 등급",
            ha="center", va="center", fontsize=9.5, color=EDGE,
            fontweight="bold")
    yy, h2, vgap = 0.815, 0.150, 0.035
    for g in ["Recommended", "Problematic", "Hazardous", "Highly hazardous"]:
        n = worst[g]
        yy -= h2
        ax.add_patch(FancyBboxPatch(
            (bx, yy), bw2, h2, boxstyle="square,pad=0", linewidth=1.1,
            edgecolor="#cfcfcf", facecolor="white", zorder=2))
        frac = n / n3 if n3 else 0
        if frac > 0:
            ax.add_patch(FancyBboxPatch(
                (bx, yy), max(bw2 * frac, 0.004), h2, boxstyle="square,pad=0",
                linewidth=0, facecolor=AXIS_BG, zorder=3))
            ax.add_patch(FancyBboxPatch(
                (bx, yy), 0.006, h2, boxstyle="square,pad=0",
                linewidth=0, facecolor=AXIS, zorder=4))
        ax.text(bx + 0.016, yy + h2 / 2, g, ha="left", va="center",
                fontsize=9.0, color=EDGE, zorder=5, fontweight="bold")
        ax.text(bx + bw2 - 0.016, yy + h2 / 2, f"{n:,}개", ha="right",
                va="center", fontsize=9.0, color=EDGE, zorder=5,
                fontweight="bold")
        yy -= vgap

    out = OUT / "fig9_funnel_counts.png"
    fig.savefig(out, dpi=DPI, facecolor="white")
    plt.close(fig)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    setup_font()
    for p in (concept(), counts()):
        print(f"  {p.relative_to(ROOT)}  {p.stat().st_size//1024} KB")


if __name__ == "__main__":
    main()
