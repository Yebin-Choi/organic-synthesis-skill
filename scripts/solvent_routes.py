"""관문을 통과한 경로마다 그 경로가 쓰는 용매의 등급을 모은다.

조건 단계는 단계마다 용매를 내놓고, CHEM21 용매 지침은 용매마다 등급을 매겨 둔다.
등급은 Recommended, Problematic, Hazardous, Highly hazardous 네 가지다. 등급은
우리가 매기지 않고 개발자가 매긴 값을 쓴다(scripts/solvent_chem21.py).

경로의 등급은 그 경로가 쓰는 용매 가운데 가장 나쁜 것으로 본다. 단계마다 더하지
않는다. 한 단계라도 실험실에서 피해야 하는 용매를 쓰면 그 경로가 그만큼 나쁜
것이지, 다른 단계가 안전하다고 상쇄되지 않는다. 지침이 등급을 정할 때 세 점수를
더하지 않고 가장 엄한 항목으로 정하는 것과 같은 방식이다.

반응을 잇는 열쇠: 경로의 단계는 역방향 반응으로 적혀 있고 Parrot 은 정방향으로
적혀 있다. ASKCOS 결과가 같은 반응의 두 표기를 한 줄에 담고 있어 그것으로 잇는다.
"""
import argparse, csv, gzip, json
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]

# 나쁜 순서. 경로의 등급은 그 경로가 쓰는 용매 가운데 가장 나쁜 것으로 본다.
RANK = {"Recommended": 0, "Problematic": 1, "Hazardous": 2, "Highly hazardous": 3}


def canon(s):
    m = Chem.MolFromSmiles(s)
    return Chem.MolToSmiles(m) if m else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "solvent_routes.json"))
    a = ap.parse_args()

    # 용매 구조 -> 등급
    sv = json.loads((ROOT / "experiment" / "route" / "solvent_chem21.json")
                    .read_text(encoding="utf-8"))
    grade = {h["구조"]: h for h in sv["그 가운데 지침에 있는 용매"]}

    # 정방향 반응 -> 그 반응에 Parrot 이 1 순위로 내놓은 용매들
    fwd_solv = {}
    with (ROOT / "experiment" / "condition" / "parrot_raw_all.csv").open(
            encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("top-k") != "top-1":
                continue
            got = []
            for slot in ("solvent1", "solvent2"):
                v = (r.get(slot) or "").strip()
                if v:
                    c = canon(v)
                    if c:
                        got.append(c)
            fwd_solv[r["rxn_smiles"]] = got

    # 역방향 반응 -> 정방향 반응
    ask = json.loads((ROOT / "experiment" / "condition" / "askcos_all.json")
                     .read_text(encoding="utf-8"))
    retro_to_fwd = {r["retro_smiles"]: r["reaction_smiles"] for r in ask["rows"]}

    funnel = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                        .read_text(encoding="utf-8"))
    keep = {c["물질"]: {r["경로"] for r in c["관문 3 까지 남은 경로의 차례"]}
            for c in funnel["물질별"]}

    per_cand = []
    for key in ORDER:
        rows = []
        for r in json.load(gzip.open(
                ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
                "rt", encoding="utf-8"))["routes"]:
            if r["route_id"] not in keep[key]:
                continue
            names, grades, unknown = [], [], 0
            for st in r["steps"]:
                f = retro_to_fwd.get(st.get("rsmi") or "")
                if f is None:
                    unknown += 1
                    continue
                got = fwd_solv.get(f, [])
                if not got:
                    unknown += 1
                    continue
                for c in got:
                    g = grade.get(c)
                    if g:
                        names.append(g["용매"])
                        grades.append(g["최종 등급"])
                    else:
                        unknown += 1
            if not grades:
                continue
            worst = max(grades, key=lambda x: RANK[x])
            rows.append({
                "경로": r["route_id"], "단계 수": r["n_steps"],
                "가장 나쁜 용매 등급": worst,
                "등급별 단계 수": {g: grades.count(g) for g in sorted(set(grades),
                                                         key=lambda x: RANK[x])},
                "쓰는 용매": sorted(set(names)),
                "등급을 못 붙인 자리 수": unknown,
            })
        rows.sort(key=lambda x: (RANK[x["가장 나쁜 용매 등급"]], x["단계 수"]))
        counts = {g: sum(1 for x in rows if x["가장 나쁜 용매 등급"] == g)
                  for g in RANK}
        per_cand.append({
            "물질": key, "채점한 경로 수": len(rows),
            "가장 나쁜 등급별 경로 수": counts,
            "가장 좋은 경로": rows[0] if rows else None,
            "차례": rows,
        })

    total = {g: sum(c["가장 나쁜 등급별 경로 수"][g] for c in per_cand) for g in RANK}
    scored = sum(c["채점한 경로 수"] for c in per_cand)

    rec = {
     "무엇을 한 것인가": "관문을 통과한 경로마다 그 경로가 쓰는 용매의 등급을 모았다",
     "등급은 누가 매겼는가": ("CHEM21 용매 지침이 매겼다. 우리가 매기지 않는다. "
                    "experiment/route/solvent_chem21.json 을 보라"),
     "서지": sv["서지"], "DOI": sv["DOI"],
     "경로의 등급을 어떻게 정했는가": (
       "그 경로가 쓰는 용매 가운데 가장 나쁜 것으로 본다. 단계마다 더하지 않는다. "
       "한 단계라도 실험실에서 피해야 하는 용매를 쓰면 그 경로가 그만큼 나쁜 것이지 "
       "다른 단계가 안전하다고 상쇄되지 않는다. 지침이 안전과 건강과 환경 세 점수를 "
       "더하지 않고 가장 엄한 항목으로 등급을 정하는 것과 같은 방식이다"),
     "어느 용매를 보았는가": ("단계마다 Parrot 이 1 순위로 내놓은 용매다. ASKCOS 가 "
                    "같은 반응의 역방향과 정방향 표기를 한 줄에 담고 있어 "
                    "그것으로 경로의 단계와 이었다"),
     "거르는 데 쓰는가": (
       "쓰지 않는다. 점수 축으로 둔다. 경로를 자르는 것은 출발물질을 살 수 있는가와 "
       "변이원성 둘뿐이다. 다만 지침이 Highly hazardous 를 '실험실에서도 피해야 "
       "한다' 고 적으므로, 그 등급이 걸린 경로는 추천하지 않는다"),
     "채점한 경로 수": scored,
     "가장 나쁜 등급별 경로 수": total,
     "Highly hazardous 가 걸린 경로 수": total["Highly hazardous"],
     "물질별": per_cand,
    }
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"채점한 경로 {scored}개")
    for g in ("Recommended", "Problematic", "Hazardous", "Highly hazardous"):
        print(f"  {g:17s} {total[g]:5d}")
    print()
    for c in per_cand:
        b = c["가장 나쁜 등급별 경로 수"]
        print(f'  {c["물질"]:14s} 채점 {c["채점한 경로 수"]:4d}  '
              f'R{b["Recommended"]:4d} P{b["Problematic"]:4d} '
              f'H{b["Hazardous"]:4d} HH{b["Highly hazardous"]:4d}')


if __name__ == "__main__":
    main()
