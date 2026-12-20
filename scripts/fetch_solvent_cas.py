"""용매의 CAS 번호를 PubChem 에서 받아 experiment/cost_solvent_ids.json 에 저장한다.

verify_reagent_names.py 와 같은 PUG REST 를 쓴다. SMILES 로 CID 를 받고, 그 CID 의
동의어 목록에서 CAS 형식에 맞는 것을 읽는다. PubChem 이 돌려준 값만 쓰고, 못 받으면
cas 를 null 로 둔다. 동의어가 여럿이면 가장 먼저 나온 CAS 를 쓴다.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episuite_reagents import EXP, canon, read_conditions  # noqa: E402

PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound"
CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")
OUT = EXP / "cost_solvent_ids.json"
NAMES = Path(__file__).resolve().parent / "reagent_names.json"


def get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "solvent-cas-fetch"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    names = json.loads(NAMES.read_text(encoding="utf-8"))["map"]
    by_canon = {canon(k): (k, v) for k, v in names.items()}
    have = {canon(x["smiles"]) for x in json.loads(
        (EXP / "cost_reagent_ids.json").read_text(encoding="utf-8"))}
    have |= {canon(x["smiles"]) for x in json.loads(
        (EXP / "cost_leaf_ids.json").read_text(encoding="utf-8"))}
    solvents = []
    for r in read_conditions():
        for s in r["solvents"]:
            c = canon(s) or s
            if c not in solvents:
                solvents.append(c)
    rows = []
    for c in solvents:
        if c in have:
            continue  # 출발물질·시약 목록에 이미 CAS 가 있다
        smi, info = by_canon.get(c, (c, {"en": c, "ko": c}))
        rec = {"smiles": smi, "en": info["en"], "ko": info["ko"], "kind": "용매",
               "cas": None, "cid": None}
        try:
            q = urllib.parse.quote(smi, safe="")
            cids = get(f"{PUG}/smiles/{q}/cids/JSON")["IdentifierList"]["CID"]
            rec["cid"] = cids[0]
            time.sleep(0.3)
            syn = get(f"{PUG}/cid/{cids[0]}/synonyms/JSON")["InformationList"][
                "Information"][0].get("Synonym", [])
            cas = [s for s in syn if CAS_RE.match(s)]
            if cas:
                rec["cas"] = cas[0]
                rec["cas_source"] = "PubChem 동의어 목록 (CID %d)" % cids[0]
                if len(cas) > 1:
                    rec["cas_other"] = cas[1:]
            else:
                rec["cas_source"] = "PubChem 이 이 표기에서 CAS 를 돌려주지 않았다"
        except Exception as e:  # 네트워크·미등록
            rec["cas_source"] = f"PubChem 조회 실패: {type(e).__name__}"
        rows.append(rec)
        print(rec["en"], rec["cid"], rec["cas"], rec.get("cas_other"))
        time.sleep(0.3)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
