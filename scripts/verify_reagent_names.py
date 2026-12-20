"""scripts/reagent_names.json 의 이름이 그 SMILES 를 가리키는지 PubChem 으로 대조한다.

이름 -> PubChem 정규 SMILES 를 받아 RDKit 정규 SMILES 로 맞춘 뒤, 표에 적힌 SMILES 와
같은지 본다. 이름을 추측해 적는 것을 막기 위한 검사다.

결과는 experiment/env/reagent_name_check.json 에 남긴다. 대조 실패 항목은 보고서에서
이름 대신 SMILES 를 쓴다.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from rdkit import Chem
from rdkit import RDLogger
from rdkit.Chem import rdMolDescriptors

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "scripts" / "reagent_names.json"
OUT = ROOT / "experiment" / "env" / "reagent_name_check.json"
BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{}/property/SMILES,CanonicalSMILES,IsomericSMILES/JSON"


def canon(smiles: str) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol)


def formula(smiles: str) -> str | None:
    """전하·염 표기와 무관한 조성식. H 는 수소화물 비교 때문에 포함한다."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    try:
        return rdMolDescriptors.CalcMolFormula(mol)
    except Exception:
        return None


def pubchem_smiles(name: str) -> list[str]:
    url = BASE.format(urllib.parse.quote(name, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": "reagent-name-check"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    props = data.get("PropertyTable", {}).get("Properties", [])
    out = []
    for p in props:
        for k in ("SMILES", "CanonicalSMILES", "IsomericSMILES", "ConnectivitySMILES"):
            if p.get(k):
                out.append(p[k])
    return out


def strip_charges_and_salts(smiles: str) -> set[str]:
    """염·반대이온이 달라도 비교되도록 조각별 정규 SMILES 집합을 돌려준다."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return set()
    frags = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=False)
    out = set()
    for f in frags:
        try:
            out.add(Chem.MolToSmiles(f))
        except Exception:
            pass
    return out


def main():
    table = json.loads(SRC.read_text(encoding="utf-8"))["map"]
    rows = []
    for smi, info in table.items():
        ours = canon(smi)
        rec = {
            "smiles": smi,
            "ko": info["ko"],
            "en": info["en"],
            "kind": info["kind"],
            "our_canonical": ours,
            "pubchem": [],
            "match": None,
            "match_mode": None,
            "error": None,
        }
        try:
            cands = pubchem_smiles(info["en"])
        except Exception as e:  # 네트워크·미등록 모두 여기로
            rec["error"] = f"{type(e).__name__}: {e}"
            rows.append(rec)
            time.sleep(0.3)
            continue

        pc_canon = [canon(c) for c in cands]
        pc_canon = [c for c in pc_canon if c]
        rec["pubchem"] = sorted(set(pc_canon))

        if ours and ours in pc_canon:
            rec["match"] = True
            rec["match_mode"] = "exact"
        else:
            # 염·전하 표기 차이를 허용한 조각 단위 비교
            ourfrags = strip_charges_and_salts(smi)
            hit = any(ourfrags & strip_charges_and_salts(c) for c in cands)
            if hit:
                rec["match"] = True
                rec["match_mode"] = "fragment"
            else:
                # ASKCOS 는 염을 공유결합으로(O[Na]) 적고 PubChem 은 이온으로([OH-].[Na+])
                # 적는다. 같은 물질이므로 조성식으로 비교한다.
                ourf = formula(smi)
                pcf = {formula(c) for c in cands}
                pcf.discard(None)
                rec["our_formula"] = ourf
                rec["pubchem_formula"] = sorted(pcf)
                if ourf and ourf in pcf:
                    rec["match"] = True
                    rec["match_mode"] = "formula"
                else:
                    rec["match"] = False
                    rec["match_mode"] = "none"
        rows.append(rec)
        time.sleep(0.3)

    ok = [r for r in rows if r["match"] is True]
    bad = [r for r in rows if r["match"] is not True]
    out = {
        "n": len(rows),
        "matched": len(ok),
        "unmatched": len(bad),
        "exact": sum(1 for r in rows if r["match_mode"] == "exact"),
        "fragment": sum(1 for r in rows if r["match_mode"] == "fragment"),
        "rows": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(ok)}/{len(rows)} matched (exact {out['exact']}, fragment {out['fragment']})")
    for r in bad:
        print(f"  UNMATCHED  {r['ko']} ({r['en']})  ours={r['our_canonical']}  "
              f"pubchem={r['pubchem'][:2]}  err={r['error']}")


if __name__ == "__main__":
    main()
