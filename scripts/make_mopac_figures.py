"""MOPAC 염기 세기 계산값과 실험 pKa 를 비교하는 그림 (보고서 7절).

입력  experiment/bonus/mopac_bases.json
출력  report/figures/fig_mopac_bases.png  (DPI 2000, 글자는 전부 영어)

순위가 어긋난 쌍은 짐작하지 않고 코드로 찾는다.
계산 순위와 실험 순위를 모든 쌍(15쌍)에서 비교해 부호가 다른 쌍을 잇는다.
"""
from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "experiment" / "bonus" / "mopac_bases.json"
OUT = ROOT / "report" / "figures" / "fig_mopac_bases.png"
# 300 이면 인쇄에 충분하다. 2000 은 그림 한 장을 1억 픽셀로 만들어
# 워드 파일을 10 MB 넘게 불렸다
DPI = 300


def discordant_pairs(rows):
    """실험 pKa 와 계산값의 대소 관계가 서로 반대인 쌍을 돌려준다."""
    bad = []
    for a, b in combinations(rows, 2):
        d_exp = a["pka_conj_acid"] - b["pka_conj_acid"]
        d_calc = a["proton_affinity_proxy"] - b["proton_affinity_proxy"]
        if d_exp * d_calc < 0:
            bad.append((a, b))
    return bad


def main() -> None:
    data = json.loads(SRC.read_text(encoding="utf-8"))
    rows = [r for r in data["rows"] if r["status"] == "ok"]
    bad = discordant_pairs(rows)
    total = len(rows) * (len(rows) - 1) // 2
    # JSON 에 적힌 일치 쌍 수와 맞는지 확인한다
    assert total - len(bad) == data["concordant_pairs"], (total, len(bad))
    assert total == data["total_pairs"]

    plt.rcParams["savefig.bbox"] = "tight"
    fig, ax = plt.subplots(figsize=(6.6, 4.8))

    for a, b in bad:
        ax.plot([a["pka_conj_acid"], b["pka_conj_acid"]],
                [a["proton_affinity_proxy"], b["proton_affinity_proxy"]],
                color="#c0392b", lw=1.6, ls="--", zorder=1)

    for rec, marker, color, label in (
        (True, "o", "#1f5fa8", "recommended by the condition models"),
        (False, "s", "#8a8a8a", "not recommended"),
    ):
        sub = [r for r in rows if r["recommended_by_models"] is rec]
        ax.scatter([r["pka_conj_acid"] for r in sub],
                   [r["proton_affinity_proxy"] for r in sub],
                   marker=marker, s=60, color=color, edgecolor="black",
                   linewidth=0.6, zorder=3, label=label)

    # 이름이 겹치지 않도록 점마다 손으로 정한 오프셋(pt)과 정렬을 쓴다
    offs = {
        "triethylamine": (-8, 7, "right"),
        "N,N-diisopropylethylamine": (-8, -3, "right"),
        "pyridine": (8, -3, "left"),
        "piperidine": (7, -11, "left"),
        "N-methylmorpholine": (8, -3, "left"),
        "aniline": (8, 4, "left"),
    }
    for r in rows:
        dx, dy, ha = offs.get(r["en"], (6, 4, "left"))
        ax.annotate(r["en"], (r["pka_conj_acid"], r["proton_affinity_proxy"]),
                    xytext=(dx, dy), textcoords="offset points",
                    ha=ha, fontsize=8)

    ax.plot([], [], color="#c0392b", lw=1.6, ls="--",
            label=f"rank-discordant pair ({len(bad)} of {total})")
    ax.set_xlabel("experimental conjugate-acid pKa (dimensionless)")
    ax.set_ylabel("calculated proton affinity (kcal/mol)")
    ax.set_xlim(3.6, 12.8)
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right", fontsize=8, frameon=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=DPI)
    print("saved", OUT)
    for a, b in bad:
        print("discordant:", a["en"], "<->", b["en"])


if __name__ == "__main__":
    main()
