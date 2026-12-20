"""단가가 필요한 물질 목록을 경로와 조건 결과에서 뽑는다.

손으로 고른 목록이 아니다. 최상위 경로의 출발물질과, 조건 모델이 1순위로 낸
시약(용매 제외)이 곧 목록이다. 경로가 바뀌면 목록도 바뀐다.

CAS 는 PubChem 에 SMILES 를 물어 받는다. 받은 값을 그대로 쓰되, 못 받은 것은
빈칸으로 두고 왜 빈칸인지 적는다. 손으로 채운 CAS 는 `cas_source` 에 그렇게 남는다.

    python scripts/cost_targets.py            # 저장된 CAS 를 쓰고 모자란 것만 조회
    python scripts/cost_targets.py --refresh  # 전부 다시 조회

나오는 것: experiment/extra/cost/targets.csv
"""

import argparse
import csv
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiment" / "extra" / "cost" / "targets.csv"
CAS_RE = re.compile(r"^\d{2,7}-\d{2}-\d$")
# 경로 세 개를 같은 기준으로 비교하려고 전부 본다.
ROUTE_RANKS = (0, 1, 2)

# PubChem 이 이 표기에서 CAS 를 안 돌려준다. 손으로 적은 값이고, 그 사실을 남긴다.
HAND_WRITTEN_CAS = {
    # 케토 형태로 이미 목록에 있는 720-94-5 를 엔올로 그린 것이다. 같은 물질이라
    # PubChem 이 이 표기에는 CAS 를 돌려주지 않는다.
    "Cc1ccc(C(=O)C=C(O)C(F)(F)F)cc1": "720-94-5",
    "O=C(O[Na])O[Na]": "497-19-8",
    "O=C(O[K])O[K]": "584-08-7",
    "O=C([O-])[O-].[Na+].[Na+]": "497-19-8",
    "O=C([O-])[O-].[K+].[K+]": "584-08-7",
}


def pug(path: str):
    req = urllib.request.Request(
        "https://pubchem.ncbi.nlm.nih.gov/rest/pug/" + path,
        headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def identify(smiles: str) -> dict:
    """PubChem 에서 CID, 이름, CAS 를 받는다. 실패는 실패로 남긴다."""
    out = {"cid": None, "name": None, "cas": None, "cas_source": None}
    try:
        q = urllib.parse.quote(smiles, safe="")
        cid = pug(f"compound/smiles/{q}/cids/JSON")["IdentifierList"]["CID"][0]
        out["cid"] = cid
        syn = pug(f"compound/cid/{cid}/synonyms/JSON")["InformationList"]["Information"][0]["Synonym"]
        out["name"] = syn[0]
        for s in syn:
            if CAS_RE.fullmatch(s):
                out["cas"] = s
                out["cas_source"] = "PubChem 동의어"
                break
    except Exception as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    if not out["cas"] and smiles in HAND_WRITTEN_CAS:
        out["cas"] = HAND_WRITTEN_CAS[smiles]
        out["cas_source"] = "PubChem 이 이 표기에서 CAS 를 안 돌려줘 손으로 적었다"
    return out


def route_leaves(ranks=(0,)) -> dict[str, list[str]]:
    """후보별 출발물질. 다른 단계가 만드는 것은 뺀다.

    ranks 를 넓히면 경로 1, 2 의 출발물질도 목록에 들어온다. 경로를 비교해
    고르려면 3개 경로의 조달 사정을 같은 기준으로 봐야 하기 때문이다.
    """
    out: dict[str, list[str]] = {}
    for path in sorted(ROOT.glob("experiment/*/raw/reactions.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        # 경로마다 따로 뽑는다. 3개 경로를 한 덩어리로 보면, 경로 1 에서는
        # 사 와야 하는 출발물질인데 경로 2 가 그것을 만들어 내는 경우 그
        # 물질이 통째로 빠진다. 그러면 경로 1 은 단가를 조회조차 하지 않은
        # 물질을 가진 채 비교에 들어간다.
        for rank in sorted({r["route_rank"] for r in d["reactions"]} & set(ranks)):
            rx = [r for r in d["reactions"] if r["route_rank"] == rank]
            prods, reacts = set(), set()
            for r in rx:
                left, _, prod = r["reaction_smiles"].partition(">>")
                reacts |= set(left.split("."))
                prods.add(prod)
            for smi in sorted(reacts - prods):
                who = out.setdefault(smi, [])
                if d["candidate"] not in who:
                    who.append(d["candidate"])
    return out


def top_condition_reagents() -> dict[str, list[str]]:
    """1순위 조건의 비반응물 성분. 용매는 뺀다 — 비용 전제가 그렇다."""
    askcos = json.loads((ROOT / "experiment" / "condition" / "askcos.json")
                        .read_text(encoding="utf-8"))
    names = json.loads((ROOT / "scripts" / "reagent_names.json")
                       .read_text(encoding="utf-8"))["map"]
    out: dict[str, list[str]] = {}
    for row in askcos["rows"]:
        if row["route_rank"] != 0:
            continue
        conds = row.get("conditions") or []
        if not conds:
            continue
        for smi in conds[0]["non_reactant_agents"]:
            kind = (names.get(smi) or {}).get("kind")
            if kind == "용매":
                continue
            out.setdefault(smi, []).append(row["candidate"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true",
                    help="저장된 CAS 를 무시하고 전부 다시 조회한다")
    args = ap.parse_args()

    known: dict[str, dict] = {}
    if OUT.is_file() and not args.refresh:
        with OUT.open(encoding="utf-8") as fh:
            known = {r["smiles"]: r for r in csv.DictReader(fh)}

    names = json.loads((ROOT / "scripts" / "reagent_names.json")
                       .read_text(encoding="utf-8"))["map"]
    rows, asked = [], 0
    for role, table in (("leaf", route_leaves(ROUTE_RANKS)), ("reagent", top_condition_reagents())):
        for smiles, cands in table.items():
            prev = known.get(smiles)
            if prev and prev.get("cas"):
                ident = {"cid": prev.get("cid") or None, "name": prev["name_en"],
                         "cas": prev["cas"], "cas_source": prev.get("cas_source")}
            else:
                ident = identify(smiles)
                asked += 1
                time.sleep(0.3)
            rows.append({
                "smiles": smiles,
                "role": role,
                "candidates": " ".join(cands),
                "cid": ident.get("cid") or "",
                "name_en": ident.get("name") or "",
                "name_ko": (names.get(smiles) or {}).get("ko", ""),
                "kind": (names.get(smiles) or {}).get("kind", ""),
                "cas": ident.get("cas") or "",
                "cas_source": ident.get("cas_source") or "",
            })

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    no_cas = [r for r in rows if not r["cas"]]
    print(f"{OUT.relative_to(ROOT)}: {len(rows)}행 "
          f"(출발물질 {sum(1 for r in rows if r['role'] == 'leaf')}, "
          f"시약 {sum(1 for r in rows if r['role'] == 'reagent')}), "
          f"PubChem 조회 {asked}건")
    if no_cas:
        print(f"CAS 를 못 받은 것 {len(no_cas)}종: "
              f"{', '.join(r['smiles'][:30] for r in no_cas)}")


if __name__ == "__main__":
    main()
