"""비용 자료를 경로별로 다시 묶는다.

cost.json 은 후보마다 최상위 경로 하나만 본다. 경로를 비교해 고르려면
경로 3개 전부의 출발물질을 알아야 한다.

재료비 총액은 쓰지 않는다. 후보 다섯 중 넷이 단가를 다 못 받아 총액이 나오지
않기 때문이다. 대신 "출발물질 몇 개 중 몇 개의 단가가 잡히는가" 를 쓴다.
이것은 경로를 고르는 근거로 실제로 쓸 수 있고, 지금 가진 자료로 바로 된다.
단가가 전부 잡힌 경로는 총액도 함께 적는다.

원본 cost.json 은 건드리지 않는다. cost_by_route.json 으로 따로 쓴다.
"""
import csv, json, sys
from pathlib import Path
from collections import defaultdict
from rdkit import Chem, RDLogger
from rdkit.Chem import Descriptors

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parents[1]


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    return Chem.MolToSmiles(m) if m else None


def main():
    cost = json.loads((ROOT / "experiment/cost/cost.json").read_text(encoding="utf-8"))
    prices = cost["unit_prices"]          # CAS -> {krw_per_g, ...}

    # 가격을 찾아본 적이 있는 CAS. 이것이 있어야 "찾아봤지만 없었다" 와
    # "아예 찾아보지 않았다" 를 구분할 수 있다. 경로 0 만 조회했기 때문에
    # 이 구분 없이 경로를 견주면 경로 0 이 거저 유리해진다.
    queried = {}
    with open(ROOT / "experiment/extra/cost/prices.csv", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            queried.setdefault(row["cas"], row.get("status"))

    # SMILES -> CAS. 목록에 올렸는지와 CAS 를 받았는지는 다른 사실이다. CAS 가
    # 빈 행을 빼 버리면 "목록에 올렸지만 CAS 를 못 받은 것" 과 "목록에 올리지도
    # 않은 것" 이 구별되지 않는다. 앞은 조회를 끝낸 것이고 뒤는 빠뜨린 것이다.
    cas_of, on_list = {}, set()
    with open(ROOT / "experiment/extra/cost/targets.csv", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            c = canon(row["smiles"])
            if not c:
                continue
            on_list.add(c)
            if row.get("cas"):
                cas_of[c] = {"cas": row["cas"], "name_en": row.get("name_en") or None}

    # cost.json 과 같은 전제를 쓴다. 전제를 따로 두면 두 표의 숫자가 어긋난다.
    asm = json.loads((ROOT / "experiment/extra/cost/assumptions.json").read_text(encoding="utf-8"))
    eq = asm["당량"]["값"]
    scale_mmol = asm["기준 규모"]["값"]

    routes = []
    for path in sorted(ROOT.glob("experiment/*/raw/reactions.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        cand = d["candidate"]
        by_rank = defaultdict(list)
        for r in d["reactions"]:
            by_rank[int(r["route_rank"])].append(r)

        for rank in sorted(by_rank):
            prods, reacts = set(), set()
            for r in by_rank[rank]:
                left, _, prod = r["reaction_smiles"].partition(">>")
                reacts |= set(left.split("."))
                prods.add(prod)
            leaves = sorted(reacts - prods)

            rows, priced, material = [], 0, 0.0
            for smi in leaves:
                c = canon(smi) or smi
                hit = cas_of.get(c)
                cas = hit["cas"] if hit else None
                unit = prices.get(cas) if cas else None
                krw = unit.get("krw_per_g") if isinstance(unit, dict) else None
                mol = Chem.MolFromSmiles(c)
                mw = round(Descriptors.MolWt(mol), 2) if mol else None
                for_scale = None
                if krw is not None and mw:
                    priced += 1
                    # 1 mmol 당 그램 = MW / 1000. cost.json 과 같은 식이다.
                    for_scale = round(krw * mw / 1000.0 * eq * scale_mmol, 1)
                    material += for_scale
                rows.append({
                    "smiles": c,
                    "name_en": (hit or {}).get("name_en"),
                    "cas": cas,
                    "mw": mw,
                    "krw_per_g": krw,
                    "krw_for_scale": for_scale,
                    # 사다리 차례가 중요하다. CAS 없음을 먼저 보면, 목록에 아예
                    # 올리지 않은 출발물질도 CAS 가 없으니 "CAS 못 찾음" 이 되어
                    # "가격을 조회하지 않음" 에 영영 닿지 못한다. 그러면 아래
                    # comparable 이 늘 참이 되어 경고가 무용지물이 된다.
                    # 목록에 올렸는지를 먼저 묻는다.
                    "status": ("단가 있음" if krw is not None
                               else "가격을 조회하지 않음" if c not in on_list
                               else "CAS 못 찾음" if cas is None
                               else "조회했으나 판매 없음" if cas in queried
                               else "가격을 조회하지 않음"),
                })

            not_queried = sum(1 for r in rows if r["status"] == "가격을 조회하지 않음")
            routes.append({
                "candidate": cand,
                "route_rank": rank,
                "steps": len(by_rank[rank]),
                "n_leaves": len(leaves),
                "n_priced": priced,
                "priced_complete": priced == len(leaves) and len(leaves) > 0,
                "n_not_queried": not_queried,
                "material_krw": round(material, 1) if priced == len(leaves) and leaves else None,
                "material_krw_partial": round(material, 1),
                "sourcing_ratio": round(priced / len(leaves), 3) if leaves else None,
                "comparable": not_queried == 0,
                "leaves": rows,
            })

    out = {
        "source": "experiment/cost/cost.json 의 단가를 경로 3개 전부의 출발물질에 다시 붙인 것",
        "queried_on": cost.get("queried_on"),
        "metric": "재료비 총액이 아니라 출발물질 중 단가가 잡히는 비율을 쓴다. "
                  "후보 다섯 중 넷이 총액을 못 내기 때문이다.",
        "comparability_warning": "처음에는 경로 0 의 출발물질만 조회해서, 경로 0 이 "
                                 "거저 유리해 보였다. 지금은 경로 세 개의 출발물질을 "
                                 "모두 조회했다. 그래도 이 값으로 경로를 "
                                 "고르지 않는다. comparable 이 참인 경로끼리만 견줄 수 있다.",
        "n_routes": len(routes),
        "routes": routes,
    }
    p = ROOT / "experiment/cost/cost_by_route.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"경로 {len(routes)}개에 조달 자료를 붙였다 -> {p.relative_to(ROOT)}")
    for r in routes:
        money = (f" | 재료비 {r['material_krw']:,.0f}원" if r["material_krw"] is not None
                 else " | 재료비 계산 불가")
        print(f"  {r['candidate']:16s} 경로 {r['route_rank']} | {r['steps']}단계 | "
              f"출발물질 {r['n_leaves']}개 중 단가 {r['n_priced']}개{money}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
