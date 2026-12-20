"""EcoScale 의 온도 항목을 ASKCOS 1순위 조건에서 낸다.

EcoScale (Van Aken, Strekowski, Patiny, Beilstein J. Org. Chem. 2006, 2, 3) 은
100 점에서 벌점을 빼서 공정을 채점한다. 원문의 온도 벌점표는 이렇다.

    실온 1시간 미만      0
    실온 24시간 미만     1
    가열 1시간 미만      2
    가열 1시간 이상      3
    0도로 냉각          4
    0도 미만으로 냉각    5

여기서 낼 수 있는 것은 이 표 하나뿐이다. EcoScale 점수 전체는 낼 수 없다.
안전 항목은 시약마다 위험 기호가 있어야 하고, 설비 항목과 정제 항목은 이번
과제의 어느 도구도 예측해 주지 않는다. 그러므로 여기서 내는 값을 EcoScale
점수라고 부르지 않는다. EcoScale 온도 벌점이라고 부른다.

반응 시간도 어느 도구가 예측해 주지 않는다. 표가 실온과 가열에서 시간으로
갈리므로, 그 두 자리는 점수 하나가 아니라 범위로 낸다. 0도와 0도 미만 냉각은
시간과 무관해 값이 하나로 정해진다.

원문은 실온이 몇 도까지인지를 숫자로 말하지 않는다. 그 선은 우리가 30도로
정했고, 정한 것이라고 밝힌다.
"""
import argparse, gzip, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]
ROOM_MAX_C = 30.0


def penalty(celsius):
    """원문 표를 그대로 옮긴다. 시간을 모르는 자리는 범위로 돌려준다."""
    if celsius < 0:
        return 5, 5, "0도 미만으로 냉각"
    if celsius < 1:
        return 4, 4, "0도로 냉각"
    if celsius <= ROOM_MAX_C:
        return 0, 1, "실온. 1시간 미만이면 0, 24시간 미만이면 1"
    return 2, 3, "가열. 1시간 미만이면 2, 1시간 이상이면 3"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "ecoscale_temp.json"))
    a = ap.parse_args()

    ask = json.loads((ROOT / "experiment" / "condition" / "askcos_all.json")
                     .read_text(encoding="utf-8"))
    top = {}
    for r in ask["rows"]:
        if r["status"] != "ok" or not r["conditions"]:
            continue
        k = r["conditions"][0].get("temperature")
        if k is None:
            continue
        c = k - 273.15
        lo, hi, why = penalty(c)
        top[r["retro_smiles"]] = {"켈빈": round(k, 1), "섭씨": round(c, 1),
                                  "벌점 최소": lo, "벌점 최대": hi, "어느 칸인가": why}

    funnel = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                        .read_text(encoding="utf-8"))
    keep = {c["물질"]: {r["경로"] for r in c["관문 3 까지 남은 경로의 차례"]}
            for c in funnel["물질별"]}

    per_cand, worst = [], []
    for key in ORDER:
        rows = []
        for r in json.load(gzip.open(
                ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
                "rt", encoding="utf-8"))["routes"]:
            if r["route_id"] not in keep[key]:
                continue
            steps = [top[st["rsmi"]] for st in r["steps"]
                     if (st.get("rsmi") or "") in top]
            if len(steps) != r["n_steps"]:
                continue
            lo = sum(s["벌점 최소"] for s in steps)
            hi = sum(s["벌점 최대"] for s in steps)
            sub = [s for s in steps if s["벌점 최소"] == 5]
            rows.append({
                "경로": r["route_id"], "단계 수": r["n_steps"],
                "온도 벌점 최소": lo, "온도 벌점 최대": hi,
                "0도 미만이 필요한 단계 수": len(sub),
                "가장 낮은 섭씨": min(s["섭씨"] for s in steps),
                "가장 높은 섭씨": max(s["섭씨"] for s in steps),
            })
        rows.sort(key=lambda x: (x["온도 벌점 최소"], x["단계 수"]))
        per_cand.append({
            "물질": key, "채점한 경로 수": len(rows),
            "벌점이 가장 낮은 경로": rows[0] if rows else None,
            "벌점이 가장 높은 경로": rows[-1] if rows else None,
            "0도 미만이 필요한 경로 수": sum(1 for x in rows
                                   if x["0도 미만이 필요한 단계 수"]),
            "차례": rows,
        })
        if rows:
            worst.append((key, rows[-1]["온도 벌점 최대"]))

    out = {
        "무엇을 낸 것인가": "EcoScale 의 온도 항목만 낸 값. EcoScale 점수가 아니다",
        "근거": ("Van Aken, K.; Strekowski, L.; Patiny, L. Beilstein J. Org. Chem. "
               "2006, 2, 3. 원문 Table 1 의 다섯째 항목"),
        "원문 벌점표": {"실온 1시간 미만": 0, "실온 24시간 미만": 1,
                  "가열 1시간 미만": 2, "가열 1시간 이상": 3,
                  "0도로 냉각": 4, "0도 미만으로 냉각": 5},
        "온도 항목만 쓰는 까닭": (
            "EcoScale 은 온도 말고도 시약의 위험 기호와 설비와 정제를 함께 더해 "
            "점수를 낸다. 그 가운데 온도는 이번 자료로 낼 수 있다. 일부만 더해 놓고 "
            "EcoScale 점수라고 부르면 원문의 기준선(>75 excellent, >50 acceptable, "
            "<50 inadequate)과 견줄 수 있는 값처럼 보이는데 그렇지 않다. 그래서 온도 "
            "벌점이라고만 부르고 기준선과 견주지 않는다"),
        "범위로 내는 까닭": (
            "원문 표가 실온과 가열에서 반응 시간으로 갈리는데 어느 도구도 반응 시간을 "
            "예측해 주지 않는다. 0도와 0도 미만 냉각만 시간과 무관해 값이 하나다"),
        "실온의 윗선을 우리가 정했다": (
            f"원문은 실온이 몇 도까지인지를 숫자로 말하지 않는다. {ROOM_MAX_C:.0f}도로 "
            "정했다"),
        "온도의 출처": "ASKCOS 1순위 조건의 온도. 620개 반응 모두에 값이 있었다",
        "채점한 반응 수": len(top),
        "물질별": per_cand,
    }
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in per_cand:
        lo = c["벌점이 가장 낮은 경로"]
        print(f'{c["물질"]:14s} 경로 {c["채점한 경로 수"]:4d}  '
              f'최저벌점 {lo["온도 벌점 최소"] if lo else "-"}~{lo["온도 벌점 최대"] if lo else "-"}  '
              f'0도미만 필요 경로 {c["0도 미만이 필요한 경로 수"]:4d}')


if __name__ == "__main__":
    main()
