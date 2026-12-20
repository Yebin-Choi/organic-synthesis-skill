"""조건 단계가 내놓은 용매를 ICH Q3C 등급에 붙인다.

조건 단계는 단계마다 용매를 내놓는데 지금 그 용매로 아무것도 하지 않고 있다.
ICH Q3C(R5) 는 잔류 용매를 독성 위험으로 Class 1(피해야 함), Class 2(제한),
Class 3(독성 낮음) 으로 나눈 공표된 공식 지침이다.

이 등급은 완제 의약품에 남는 양을 규제하려고 만든 것이지 합성 공정의 난이도를
재려고 만든 것이 아니다. 그러므로 "이 용매를 쓰면 안 된다" 가 아니라 "이 용매가
남으면 규제가 더 엄하다" 로 읽는다.

Parrot 은 용매를 SMILES 로 돌려주고 Q3C 표는 이름으로 적혀 있다. 이름을 우리가
구조로 옮기면 그 짝이 우리 것이 되므로, PubChem 에 이름을 물어 받은 구조로
짝짓는다. PubChem 이 답하지 못한 이름은 짝짓지 않고 그대로 남긴다.
"""
import argparse, csv, json, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{}/property/SMILES,IsomericSMILES,CanonicalSMILES/JSON"


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    return Chem.MolToSmiles(m) if m else None


def name_to_smiles(name):
    url = PUG.format(urllib.parse.quote(name, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": "coursework-reference-check"})
    try:
        with urllib.request.urlopen(req, timeout=40) as fh:
            props = json.loads(fh.read())["PropertyTable"]["Properties"][0]
    except (urllib.error.URLError, OSError, KeyError, IndexError, ValueError):
        return None
    for k in ("SMILES", "CanonicalSMILES", "IsomericSMILES"):
        if props.get(k):
            return props[k]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "solvent_q3c.json"))
    a = ap.parse_args()

    q3c = json.loads((ROOT / "refs" / "ich" / "q3c_solvent_class.json")
                     .read_text(encoding="utf-8"))

    table, unresolved = {}, []
    for row in q3c["용매"]:
        smi = name_to_smiles(row["용매"])
        c = canon(smi) if smi else None
        if c:
            table[c] = {"Q3C 이름": row["용매"], "등급": row["등급"],
                        "농도 한도 ppm": row.get("농도 한도 ppm"),
                        "PDE mg/day": row.get("PDE mg/day")}
        else:
            unresolved.append(row["용매"])
        time.sleep(0.25)

    seen = {}
    with (ROOT / "experiment" / "condition" / "parrot_raw_all.csv").open(
            encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            for slot in ("solvent1", "solvent2"):
                v = (r.get(slot) or "").strip()
                if not v:
                    continue
                c = canon(v)
                if c:
                    seen[c] = seen.get(c, 0) + 1

    hits, misses = [], []
    for c, n in sorted(seen.items(), key=lambda x: -x[1]):
        if c in table:
            hits.append({"구조": c, "나온 횟수": n, **table[c]})
        else:
            misses.append({"구조": c, "나온 횟수": n})

    rec = {
     "무엇을 한 것인가": "조건 단계가 내놓은 용매를 ICH Q3C 등급에 붙였다",
     "근거": q3c["근거"], "판본": q3c["판본"], "받은 곳": q3c["받은 곳"],
     "등급의 뜻": q3c["등급의 뜻"],
     "어떻게 읽어야 하는가": q3c["어떻게 읽어야 하는가"],
     "짝짓는 법": ("Q3C 표는 이름으로 적혀 있고 조건 단계는 구조로 돌려준다. 이름을 "
              "우리가 구조로 옮기면 그 짝이 우리 것이 되므로 PubChem 에 이름을 "
              "물어 받은 구조로 짝지었다"),
     "표에 실은 등급": "Class 1 과 Class 2 만. Class 3 은 원문 표가 2단 조판이라 이름을 깨끗이 뽑지 못했다",
     "표시 없음의 뜻": ("Class 1 에도 Class 2 에도 없다는 뜻이지 Class 3 이라는 뜻이 아니다. "
                "Class 3 목록을 싣지 못했으므로 단정하지 않는다"),
     "Q3C 용매 가운데 구조를 받은 수": len(table),
     "구조를 받지 못한 이름": unresolved,
     "조건에 나온 서로 다른 용매 수": len(seen),
     "그 가운데 Q3C 에 걸린 용매": hits,
     "표시가 없는 용매": misses,
    }
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Q3C 구조 확보 {len(table)}/{len(q3c['용매'])} | 조건 용매 {len(seen)}종 중 "
          f"걸린 것 {len(hits)}종")
    for h in hits:
        print(f'  Class {h["등급"]}  {h["Q3C 이름"]:24s} {h["나온 횟수"]:5d}회')


if __name__ == "__main__":
    main()
