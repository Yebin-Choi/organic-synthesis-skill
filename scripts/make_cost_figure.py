"""그림 8. 왼쪽은 물질별 g당 단가, 오른쪽은 후보별로 단가를 몇 종 찾았는지.

단가를 못 찾은 물질은 막대를 0 으로 그리지 않는다. 0 으로 그리면 비싼 물질이
공짜로 보인다. 못 찾은 것은 오른쪽 그림에서 빠진 칸으로만 센다.
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "figures" / "fig6_cost.png"

for name in ("Malgun Gothic", "맑은 고딕", "Gulim"):
    if any(f.name == name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = name
        break
plt.rcParams["axes.unicode_minus"] = False

# 물질 이름은 그래프에서도 영문 그대로 쓴다. 한글로 옮기지 않는다.
#
# 출발물질은 카탈로그가 영문 이름을 함께 주지만, 조건 모델이 낸 시약은 원자료에
# 한글 이름(`ko`)밖에 없다. 그래서 한동안 왼쪽 칸에 한글 시약명이 아홉 자리
# 섞여 나왔다. CAS 번호로 바꿔 보았더니 읽을 수가 없었다. 아래 표로 옮긴다.
# 모두 통용되는 영문 이름이고, 보고서 본문이 쓰는 이름과 같다.
REAGENT_EN = {
    "25895-60-7": "Sodium cyanoborohydride",
    "56602-33-6": "BOP",
    "7087-68-5": "N,N-Diisopropylethylamine",
    "56553-60-7": "Sodium triacetoxyborohydride",
    "121-44-8": "Triethylamine",
    "818-08-6": "Dibutyltin oxide",
    "10025-87-3": "Phosphorus oxychloride",
    "584-08-7": "Potassium carbonate",
    "64-19-7": "Acetic acid",
    "497-19-8": "Sodium carbonate",
}


def main():
    cost = json.loads((ROOT / "experiment" / "cost" / "cost.json").read_text(encoding="utf-8"))

    # 왼쪽: 단가가 있는 물질만. 이름은 영문 카탈로그 이름을 짧게 자른다
    named = {}
    for c in cost["candidates"]:
        for r in c["leaves"]:
            if r["krw_per_g"] is not None:
                named[r["cas"]] = (r["name_en"] or r["cas"], r["krw_per_g"], "출발물질")
    for c in cost["candidates"]:
        for st in c["step_conditions"]:
            for a in st.get("agent_rows", []):
                if a.get("krw_per_g") is not None:
                    # 이름은 영문이다. `ko` 를 먼저 보던 탓에 왼쪽 칸에
                    # 한글 시약명이 아홉 자리 섞여 나왔다. 바로 위 주석이
                    # 영문으로 쓴다고 적어 두고 있었는데 코드가 달랐다.
                    named.setdefault(a["cas"], (REAGENT_EN.get(a["cas"])
                                                or a.get("name_en")
                                                or a["cas"], a["krw_per_g"], "시약"))

    rows = sorted(named.values(), key=lambda t: t[1])
    labels = [t[0][:34] for t in rows]
    values = [t[1] for t in rows]
    colors = ["#3f6fb5" if t[2] == "출발물질" else "#9aa7bd" for t in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 5.4),
                                   gridspec_kw={"width_ratios": [1.65, 1.0]})

    ax1.barh(range(len(rows)), values, color=colors)
    ax1.set_yticks(range(len(rows)))
    ax1.set_yticklabels(labels, fontsize=8)
    ax1.set_xscale("log")
    ax1.set_xlabel("g당 단가 (원, 로그 눈금)")
    ax1.set_title(f"단가를 찾은 물질 {len(rows)}종", fontsize=10)
    ax1.grid(axis="x", alpha=0.3)
    for i, v in enumerate(values):
        ax1.text(v * 1.08, i, f"{v:,.0f}", va="center", fontsize=7)
    handles = [plt.Rectangle((0, 0), 1, 1, color="#3f6fb5"),
               plt.Rectangle((0, 0), 1, 1, color="#9aa7bd")]
    ax1.legend(handles, ["출발물질", "조건 모델이 낸 시약"], fontsize=8, loc="lower right")

    # 후보 차례는 보고서 표 2 와 같게 맞춘다. cost.json 이 담긴 차례대로 그리면
    # 그림만 순서가 달라져서, 같은 다섯 후보인데 표와 그림을 눈으로 못 맞춘다.
    ORDER = ["celecoxib", "imatinib", "lapatinib", "valsartan", "acetaminophen"]
    # cost.json 은 **최상위 경로**(rank 0)만 담는다. 보고서가 말하는 것은 제안한
    # 경로이고 둘은 같지 않다 — celecoxib 는 후보 3, lapatinib 은 후보 3,
    # valsartan 은 후보 2 다. 최상위 경로로 그리면 그림이 본문과 어긋난다.
    # 실제로 valsartan 이 3/4 로 그려져 본문의 `4개를 모두 찾아 끝까지 냈다` 와
    # 정면으로 부딪쳤다. 제안한 경로를 경로별 자료에서 다시 찾아 쓴다.
    picked = json.loads((ROOT / "experiment" / "recommendation"
                         / "routes.json").read_text(encoding="utf-8"))
    want = {c["candidate"]: c["recommended_route_rank"]
            for c in picked["candidates"]}
    by_route = json.loads((ROOT / "experiment" / "cost"
                           / "cost_by_route.json").read_text(encoding="utf-8"))
    cands = [r for r in by_route["routes"]
             if want.get(r["candidate"]) == r["route_rank"]]
    cands.sort(key=lambda c: ORDER.index(c["candidate"])
               if c["candidate"] in ORDER else len(ORDER))
    names = [c["candidate"] for c in cands]
    found = [c["n_priced"] for c in cands]
    missing = [c["n_leaves"] - c["n_priced"] for c in cands]
    x = range(len(cands))
    ax2.bar(x, found, color="#3f6fb5", label="단가를 찾음")
    ax2.bar(x, missing, bottom=found, color="#d9534f", label="카탈로그에 없음")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels(names, fontsize=9, rotation=20, ha="right")
    ax2.set_ylabel("제안한 경로의 출발물질 수 (종)")
    ax2.set_title("후보별 출발물질 단가 조회 결과", fontsize=10)
    ax2.legend(fontsize=8)
    ax2.grid(axis="y", alpha=0.3)
    for i, c in enumerate(cands):
        ax2.text(i, c["n_leaves"] + 0.08, f"{c['n_priced']}/{c['n_leaves']}",
                 ha="center", fontsize=8)
    ax2.set_ylim(0, max(c["n_leaves"] for c in cands) + 0.8)

    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300)
    print(f"wrote {OUT.relative_to(ROOT)}  (물질 {len(rows)}종, 후보 {len(cands)}종)")


if __name__ == "__main__":
    main()
