"""독성 축 입력: 후보 5종 + solved 경로에 등장하는 모든 중간체·출발물질.

중간체를 넣는 이유는 과제가 묻는 것이 최종 약물의 안전성이 아니라
'이 경로를 따라가면 무엇을 다루게 되는가'이기 때문이다.
"""
import json, glob, csv
from pathlib import Path
from rdkit import Chem

rows, seen = [], {}
for c in json.load(open("scripts/candidates.json", encoding="utf-8")):
    smi = c["smiles"]; seen[smi] = (c["key"], "candidate", c["key"])
for f in sorted(glob.glob("experiment/*/raw/reactions.json")):
    d = json.load(open(f, encoding="utf-8"))
    for r in d["reactions"]:
        left, right = r["reaction_smiles"].split(">>")
        for smi in left.split("."):
            seen.setdefault(smi, (d["candidate"], "precursor", f"{d['candidate']}_r{r['route_rank']}d{r['depth']}"))
        seen.setdefault(right, (d["candidate"], "intermediate", f"{d['candidate']}_r{r['route_rank']}d{r['depth']}"))

out = []
for smi, (cand, role, origin) in seen.items():
    m = Chem.MolFromSmiles(smi)
    if m is None:
        continue
    out.append({"id": f"{role}_{len(out):03d}", "smiles": Chem.MolToSmiles(m),
                "candidate": cand, "role": role, "origin": origin})
Path("experiment/tox").mkdir(parents=True, exist_ok=True)
with open("experiment/tox/tox_input.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["id", "smiles", "candidate", "role", "origin"])
    w.writeheader(); w.writerows(out)
from collections import Counter
print("독성 입력", len(out), "건 |", dict(Counter(r["role"] for r in out)))
