"""독성 결과를 경로별로 다시 묶는다.

ames.json 은 분자 하나에 한 줄이다. 같은 분자가 경로 0, 1, 2 에 모두 나와도
한 줄뿐이라 "이 경로에 변이원성 양성이 끼어 있는가" 를 물을 수 없다.
모델을 다시 돌릴 필요는 없다. 예측은 구조만 보기 때문이다.
여기서는 경로에 등장하는 분자를 모아 경로마다 판정을 다시 붙인다.

원본 ames.json 은 건드리지 않는다. 결과는 ames_by_route.json 으로 따로 쓴다.
"""
import json, glob, sys
from pathlib import Path
from collections import defaultdict
from rdkit import Chem
from rdkit import RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    return Chem.MolToSmiles(m) if m else None


def main():
    ames = json.loads((ROOT / "experiment/tox/ames.json").read_text(encoding="utf-8"))
    # 행마다 키 이름이 다르다. 무기물처럼 점수를 못 낸 행은 canonical_smiles 로 들어온다.
    by_smiles = {}
    for r in ames["rows"]:
        key = r.get("canonical") or r.get("canonical_smiles")
        if key:
            by_smiles[key] = r

    # 경로마다 거기 등장하는 분자를 모은다.
    members = defaultdict(set)      # (후보, 경로번호) -> {정규 SMILES}
    unparsed = defaultdict(set)     # 구조를 못 읽은 것
    for f in sorted(glob.glob(str(ROOT / "experiment/*/raw/reactions.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        cand = d["candidate"]
        for r in d["reactions"]:
            rank = int(r["route_rank"])
            left, right = r["reaction_smiles"].split(">>")
            for smi in left.split(".") + [right]:
                c = canon(smi)
                if c is None:
                    unparsed[(cand, rank)].add(smi)
                else:
                    members[(cand, rank)].add(c)

    routes = []
    for (cand, rank) in sorted(members):
        hits, missing, scored = [], [], []
        for c in sorted(members[(cand, rank)]):
            row = by_smiles.get(c)
            pred = (row or {}).get("ames_prediction", "")
            if row is None or pred in ("", None):
                # 모델이 점수를 못 낸 구조다. 무기 시약이 여기 걸린다.
                missing.append({"canonical": c,
                                "role": (row or {}).get("role"),
                                "status": (row or {}).get("structure_status", "모델 입력에 없음")})
                continue
            scored.append({"canonical": c, "role": row["role"],
                           "score": float(row["ames_score"]),
                           "prediction": int(pred)})
            if int(pred) == 1:
                hits.append(c)
        n_unparsed = len(unparsed.get((cand, rank), ()))
        routes.append({
            "candidate": cand,
            "route_rank": rank,
            "n_structures": len(members[(cand, rank)]),
            "n_scored": len(scored),
            "n_unscored": len(missing) + n_unparsed,
            "unscored": missing,
            "n_positive": len(hits),
            "positives": hits,
            "max_score": max((s["score"] for s in scored), default=None),
            "members": scored,
        })

    out = {
        "source": "experiment/tox/ames.json 의 구조별 예측을 경로 단위로 다시 묶은 것",
        "model": ames.get("model"),
        "threshold": ames["rows"][0]["threshold"] if ames["rows"] else None,
        "n_routes": len(routes),
        "routes": routes,
    }
    p = ROOT / "experiment/tox/ames_by_route.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"경로 {len(routes)}개에 독성 판정을 붙였다 -> {p.relative_to(ROOT)}")
    for r in routes:
        mark = f"양성 {r['n_positive']}건" if r["n_positive"] else "양성 없음"
        warn = f" | 점수 못 낸 구조 {r['n_unscored']}건" if r["n_unscored"] else ""
        print(f"  {r['candidate']:16s} 경로 {r['route_rank']} | 구조 {r['n_structures']}개 | {mark}{warn}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
