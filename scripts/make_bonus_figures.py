"""추가 분석용 그림 두 장. 그림 6은 CPK, 그림 7은 하네스 재현성."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from matplotlib.font_manager import FontProperties

ROOT = Path(__file__).resolve().parents[1]
FIG = ROOT / "report" / "figures"
KO = FontProperties(fname="C:/Windows/Fonts/malgun.ttf")


def fig6() -> None:
    src = ROOT / "experiment" / "figures_bonus" / "fig_cpk_candidates.png"
    shutil.copyfile(src, FIG / "fig7_cpk.png")



def _gate_total(d):
    """이 비교를 채점한 게이트 수. scored_with 에 적혀 있다."""
    import re
    m = re.search(r"(\d+)", str(d.get("scored_with") or ""))
    if m:
        return int(m.group(1))
    return max((r.get("gates_passed") or 0) for r in d["runs"] if r.get("ok")) or 1


def fig7() -> None:
    d = json.loads((ROOT / "experiment" / "harness" / "harness_compare.json")
                   .read_text(encoding="utf-8"))
    runs = [r for r in d["runs"] if r["ok"]]
    modes = ["paste", "tools"]
    label = {"paste": "붙여넣기", "tools": "스스로 읽기"}
    color = {"paste": "#8c8c8c", "tools": "#2f5fd0"}

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.0))

    # 왼쪽: 통과한 게이트 수. 0 부터 그린다. 7 부터 자르면 한 칸 차이가 세 배로
    # 보인다. 실제 차이는 게이트 하나이고, 그 하나가 통과와 불통과를 가른다는
    # 것은 빨간 선과 글귀가 말해 준다.
    ax = axes[0]
    # 끝까지 가지 못한 실행을 빼고 그리면 "3회씩" 이라고 적어 놓고 막대는 둘만
    # 서는 일이 생긴다. 실패도 빈 막대로 세워 수를 맞춘다.
    for i, m in enumerate(modes):
        mine = [r for r in d["runs"] if r["mode"] == m]
        n = len(mine)
        for j, r in enumerate(mine):
            x = i + (j - (n - 1) / 2) * 0.26
            if r.get("ok"):
                ax.bar(x, r["gates_passed"], width=0.24, color=color[m])
            else:
                # 상한까지 채우면 통과한 것으로 읽힌다. 낮게 세우고 글로 밝힌다.
                ax.bar(x, _gate_total(d) * 0.16, width=0.24, facecolor="white",
                       edgecolor="#b0b0b0", linewidth=1.0, hatch="///")
                ax.text(x, _gate_total(d) * 0.18, "실패", fontproperties=KO,
                        fontsize=8.5, ha="center", va="bottom", color="#777777")
    ax.set_xticks(range(len(modes)))
    ax.set_xticklabels([label[m] for m in modes], fontproperties=KO)
    # 게이트 수와 주석을 자료에서 읽는다. 9 로 박아 두었더니 게이트가 23개로 늘어난
    # 뒤에도 "9개 전부 통과해야 한다" 가 그려져, 독자가 보는 그림과 읽는 글이 서로
    # 다른 실험이 되었다.
    total = _gate_total(d)
    ax.set_ylim(0, total * 1.18)
    step = max(1, round(total / 3))
    ax.set_yticks(sorted({0, step, step * 2, total}))
    ax.axhline(total, color="#d62728", linestyle="--", linewidth=1.2)
    ax.text(-0.45, total * 1.02, f"{total}개 전부 통과해야 한다", fontproperties=KO,
            fontsize=9.5, color="#d62728")
    seen = d["summary"]["paste"].get("failed_gates_seen") or []
    if seen:
        # 게이트 이름이 길어 왼쪽으로 넘쳤다. 수만 적고 이름은 본문에 맡긴다.
        word = f"{len(seen)}종류가 걸렸다" if len(seen) > 1 else "1종류가 걸렸다"
        ax.text(0, max(r["gates_passed"] for r in runs if r["mode"] == "paste") + 0.4,
                word, fontproperties=KO, fontsize=9, ha="center", va="bottom",
                color="#444444")
    ax.set_ylabel("통과한 게이트 수", fontproperties=KO)
    n_each = {m: sum(1 for r in d["runs"] if r["mode"] == m) for m in modes}
    n_bad = {m: sum(1 for r in d["runs"] if r["mode"] == m and not r.get("ok"))
             for m in modes}
    tail = f"실행 {n_each['paste']}회씩" if len(set(n_each.values())) == 1 \
        else " / ".join(f"{label[m]} {n_each[m]}회" for m in modes)
    # 제목이 길어 왼쪽으로 잘렸다. 빗금 설명은 캡션 아래 설명 줄에 맡긴다.
    ax.set_title(f"기계 검사 통과 ({tail}, 게이트 {total}개)", fontproperties=KO,
                 fontsize=11.5)

    # 가운데: 쪽수
    ax = axes[1]
    allv = [r["estimated_pages"] for r in runs]
    for i, m in enumerate(modes):
        vals = [r["estimated_pages"] for r in runs if r["mode"] == m]
        # 같은 값이 겹쳐 한 점으로 보이므로 가로로 조금 벌린다
        xs = [i + (j - (len(vals) - 1) / 2) * 0.13 for j in range(len(vals))]
        ax.scatter(xs, vals, s=80, color=color[m], zorder=3,
                   edgecolor="white", linewidth=1.2)
    ax.set_xticks(range(len(modes)))
    ax.set_xticklabels([label[m] for m in modes], fontproperties=KO)
    ax.set_xlim(-0.55, 1.55)
    # 데이터가 5.2~5.5 에 모여 있다. 범위를 그만큼만 잡아야 흩어진 정도가 보인다.
    pad = max(0.12, (max(allv) - min(allv)) * 0.6)
    ax.set_ylim(min(allv) - pad, max(allv) + pad)
    ax.set_ylabel("추정 쪽수", fontproperties=KO)
    ax.set_title("분량 (추정)", fontproperties=KO, fontsize=12)
    ax.grid(axis="y", alpha=0.3)

    # 오른쪽: 프롬프트 토큰
    ax = axes[2]
    means = [d["summary"][m]["prompt_tokens_mean"] for m in modes]
    ax.bar([label[m] for m in modes], means,
           color=[color[m] for m in modes], width=0.5)
    for i, v in enumerate(means):
        ax.text(i, v, f"{v:,}", ha="center", va="bottom",
                fontproperties=KO, fontsize=10)
    # 축 눈금도 실제 개수로 읽히게 한다. 축은 천 개 단위인데 막대에 적힌 숫자는
    # 전체 개수라 둘이 어긋나 보이던 것을 고친다.
    ax.yaxis.set_major_formatter(
        mticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
    ax.set_ylabel("평균 프롬프트 토큰 수", fontproperties=KO)
    ax.set_title("한 번 쓰는 데 든 입력량", fontproperties=KO, fontsize=12)
    for lbl in ax.get_xticklabels():
        lbl.set_fontproperties(KO)
    ax.set_ylim(0, max(means) * 1.2)

    # 그림 위에 제목을 달지 않는다. 설명은 그림 아래 캡션에 있고, 둘이 같은
    # 말을 하면 읽는 사람이 어느 쪽을 보아야 하는지 헷갈린다.
    fig.tight_layout()
    fig.savefig(FIG / "fig8_harness.png", dpi=300, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig6()
    fig7()
    for n in ("fig7_cpk.png", "fig8_harness.png"):
        print(n, (FIG / n).stat().st_size // 1024, "KB")
