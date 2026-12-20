"""전수 경로에 나오는 구조를 모두 모아 변이원성 입력을 만든다.

build_tox_input.py 는 관문을 지난 경로만 다루던 시절의 입력을 만든다. 경로를 전부
꺼내 걸러야 하므로 전수 경로에 등장하는 구조를 모두 모은다.

경로에 나오는 구조를 다 넣는 까닭은 실제로 합성하려면 출발물질과 중간체를 손으로
다뤄야 하기 때문이다. 최종 약물만 채점하면 그 약이 안전한지만 알게 된다.
"""
import argparse, csv, gzip, json
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    if m is None:
        return None
    for a in m.GetAtoms():
        a.SetAtomMapNum(0)
    return Chem.MolToSmiles(m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "tox" / "tox_input_all.csv"))
    a = ap.parse_args()

    targets = {c["key"]: canon(c["smiles"])
               for c in json.loads((ROOT / "scripts" / "candidates.json")
                                   .read_text(encoding="utf-8"))}
    seen = {}
    for key in ORDER:
        f = ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz"
        d = json.load(gzip.open(f, "rt", encoding="utf-8"))
        for r in d["routes"]:
            for smi in r["starting_materials"]:
                c = canon(smi)
                if c:
                    seen.setdefault(c, (key, "출발물질"))
            for st in r["steps"]:
                rs = st.get("rsmi") or ""
                if ">>" not in rs:
                    continue
                prod, react = rs.split(">>", 1)
                for part in prod.split("."):
                    c = canon(part)
                    if c:
                        seen.setdefault(c, (key, "중간체"))
                for part in react.split("."):
                    c = canon(part)
                    if c:
                        seen.setdefault(c, (key, "전구체"))
    for key, c in targets.items():
        if c:
            seen[c] = (key, "후보")

    rows = [{"id": f"m{i:05d}", "smiles": smi, "candidate": cand, "role": role}
            for i, (smi, (cand, role)) in enumerate(sorted(seen.items()))]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "smiles", "candidate", "role"])
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print(f"변이원성 입력 {len(rows)}건 | {dict(Counter(r['role'] for r in rows))}")


if __name__ == "__main__":
    main()
