"""출발물질, 시약, 용매의 녹는점과 끓는점을 EPI Suite 에서 찾아 반응 온도와 견준다.

최종 의약품은 반응 자리에 남지 않는다. 반응 자리에서 끓어 날아가거나 고체로 남아
섞이지 않는 것은 출발물질과 시약과 용매다. 그래서 그쪽을 조회한다.

EPI_PHYS.DB 와 EXP_MBVP.DB 는 한 번만 읽어 CAS -> 레코드 사전으로 만든다.
반응 온도는 ASKCOS 조건 추천의 1순위(점수가 가장 높은 조건) 온도를 쓴다.
용매는 Parrot 의 1순위 조건에서 읽는다. 용매의 CAS 는 experiment/cost_solvent_ids.json
(PubChem 에서 받은 값)을 먼저 보고, 없으면 출발물질·시약 목록의 같은 구조에서 가져온다.
둘 다 없으면 지어내지 않고 null 로 둔다.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episuite_gd39 import (APP, MBVP_FIELDS, PHYS_FIELDS, ROOT, to_float,
                           pad_cas)  # noqa: E402
from rdkit import Chem  # noqa: E402
from rdkit.Chem import Descriptors  # noqa: E402

OUT = ROOT / "experiment" / "bonus"
EXP = ROOT / "experiment"
CAS_TAIL = re.compile(r"\d{6}-\d{2}-\d$")


def build_index(db: Path, fields: list[str]) -> dict[str, dict]:
    """데이터베이스를 한 번 읽어 CAS(6자리 채움) -> 레코드 사전으로 만든다."""
    parts = [f.decode("latin-1") for f in db.read_bytes().split(b"\x00")]
    index: dict[str, dict] = {}
    for i, f in enumerate(parts):
        m = CAS_TAIL.search(f)
        # 레코드 앞 두 바이트 표식 때문에 정확히 같지는 않다. 먼저 나온 것을 쓴다.
        if m and len(f) <= len(m.group(0)) + 3:
            index.setdefault(m.group(0), dict(zip(fields, parts[i:i + len(fields)])))
    return index


def canon(smiles: str) -> str | None:
    mol = Chem.MolFromSmiles(smiles)
    return Chem.MolToSmiles(mol) if mol else None


def state_at(temp, mp, bp):
    """반응 온도에서의 상태를 가른다.

    - 온도를 모르면 판단 못 함.
    - 끓는점이 있고 반응 온도가 끓는점 이상이면 끓어 날아감.
    - 녹는점이 있고 반응 온도가 녹는점보다 낮으면 고체.
    - 녹는점이 있고 반응 온도가 녹는점 이상이며 끓는점 아래이거나 끓는점을
      모르면 액체. 끓는점이 없으면 끓는지는 모른다는 점을 이유에 적는다.
    - 녹는점이 없으면 고체인지 액체인지 못 가르므로 판단 못 함.
    """
    if temp is None:
        return "판단 못 함", "반응 온도를 조건 자료에서 못 찾았다"
    if bp is not None and temp >= bp:
        return "끓어 날아감", f"반응 온도 {temp} 도가 끓는점 {bp} 도 이상이다"
    if mp is None:
        return "판단 못 함", "녹는점이 데이터베이스에 없다"
    if temp < mp:
        return "고체", f"반응 온도 {temp} 도가 녹는점 {mp} 도보다 낮다"
    if bp is None:
        return "액체", f"반응 온도가 녹는점 {mp} 도 이상이다. 끓는점이 없어 끓는지는 모른다"
    return "액체", f"녹는점 {mp} 도 이상, 끓는점 {bp} 도 아래다"


def read_conditions():
    """반응마다 (후보, 경로 순위, 반응물 표준 SMILES 집합, 1순위 온도, 용매 SMILES)."""
    askcos = json.loads((EXP / "condition" / "askcos.json").read_text(encoding="utf-8"))
    meta = json.loads((EXP / "condition" / "parrot_input_meta.json")
                      .read_text(encoding="utf-8"))
    # Parrot: rxn_smiles 가 채워진 줄이 새 반응의 시작이다. 순서는 meta 와 같다.
    groups, cur = [], None
    with open(EXP / "condition" / "parrot_raw.csv", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["rxn_smiles"]:
                cur = []
                groups.append(cur)
            cur.append(row)
    top1 = [next((r for r in g if r["top-k"] == "top-1"), None) for g in groups]
    out = []
    for i, row in enumerate(askcos["rows"]):
        left = row["reaction_smiles"].split(">>")[0].split(".")
        reactants = {canon(s) for s in left}
        conds = row.get("conditions") or []
        temp = conds[0]["temperature_celsius"] if conds else None
        agents = ([canon(a) for a in conds[0].get("non_reactant_agents", [])]
                  if conds else [])
        solvents = []
        if len(groups) == len(askcos["rows"]) and top1[i] is not None:
            m = meta[i]
            assert (m["candidate"], m["route_rank"], m["depth"]) == \
                (row["candidate"], row["route_rank"], row["depth"])
            solvents = [s for s in (top1[i]["solvent1"], top1[i]["solvent2"]) if s]
        out.append({"candidate": row["candidate"], "route_rank": row["route_rank"],
                    "depth": row["depth"], "reactants": reactants,
                    "temp_c": temp, "agents": agents, "solvents": solvents})
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    phys_idx = build_index(APP / "EPI_PHYS.DB", PHYS_FIELDS)
    mbvp_idx = build_index(APP / "EXP_MBVP.DB", MBVP_FIELDS)
    reactions = read_conditions()
    routes = json.loads((EXP / "recommendation" / "routes.json").read_text(encoding="utf-8"))
    rec_rank = {c["candidate"]: c["recommended_route_rank"] for c in routes["candidates"]}

    leaves = json.loads((EXP / "cost_leaf_ids.json").read_text(encoding="utf-8"))
    reagents = json.loads((EXP / "cost_reagent_ids.json").read_text(encoding="utf-8"))

    # 대상 목록: (이름, CAS, 종류, SMILES, 쓰이는 후보, 이 대상이 든 반응 찾는 방식)
    targets = []
    known_cas = {}  # 표준 SMILES -> (이름, CAS), 용매 CAS 를 찾을 때 쓴다
    for x in leaves:
        c = canon(x["smiles"])
        targets.append({"name": x["name"], "cas": x.get("cas"), "kind": "출발물질",
                        "smiles": x["smiles"], "canon": c, "used_by": x["candidates"]})
        known_cas[c] = (x["name"], x.get("cas"))
    seen_cas = set()
    for x in reagents:
        # 같은 시약이 염 표기만 달라 두 번 실려 있다. CAS 가 같으면 한 번만 센다.
        if x.get("cas") in seen_cas:
            continue
        seen_cas.add(x.get("cas"))
        c = canon(x["smiles"])
        targets.append({"name": x["en"], "cas": x.get("cas"), "kind": "시약",
                        "smiles": x["smiles"], "canon": c, "used_by": None})
        known_cas.setdefault(c, (x["en"], x.get("cas")))

    # 용매 CAS 는 PubChem 에서 받아 둔 파일을 먼저 본다.
    solv_file = EXP / "cost_solvent_ids.json"
    if solv_file.exists():
        for x in json.loads(solv_file.read_text(encoding="utf-8")):
            known_cas[canon(x["smiles"])] = (x["en"], x.get("cas"))

    # 1순위 용매: 같은 구조가 위 목록에 있으면 그 CAS 를 쓰고 없으면 null.
    solvent_users: dict[str, list[dict]] = {}
    for r in reactions:
        for s in r["solvents"]:
            solvent_users.setdefault(canon(s) or s, []).append(r)
    for c, users in solvent_users.items():
        name, cas = known_cas.get(c, (None, None))
        targets.append({"name": name or c, "cas": cas, "kind": "용매", "smiles": c,
                        "canon": c, "used_by": sorted({u["candidate"] for u in users}),
                        "name_is_smiles": name is None})

    rows = []
    for t in targets:
        # 이 대상이 쓰이는 반응을 모은다. 추천 경로의 반응을 먼저 본다.
        if t["kind"] == "출발물질":
            hits = [r for r in reactions if t["canon"] in r["reactants"]
                    and r["candidate"] in t["used_by"]]
        elif t["kind"] == "시약":
            hits = [r for r in reactions if t["canon"] in r["agents"]]
        else:
            hits = [r for r in reactions
                    if t["canon"] in {canon(s) or s for s in r["solvents"]}]
        hits.sort(key=lambda r: (r["route_rank"] != rec_rank.get(r["candidate"]),
                                 r["route_rank"], r["depth"]))
        if t["kind"] == "시약" and hits:
            t["used_by"] = sorted({h["candidate"] for h in hits})

        mol = Chem.MolFromSmiles(t["smiles"])
        rec = {"name_en": t["name"], "cas": t["cas"], "kind": t["kind"],
               "used_by": t["used_by"],
               "molecular_weight_rdkit": round(Descriptors.MolWt(mol), 2) if mol else None}
        if t.get("name_is_smiles"):
            rec["smiles"] = t["smiles"]

        phys = mbvp = None
        if t["cas"]:
            padded = pad_cas(t["cas"])
            phys, mbvp = phys_idx.get(padded), mbvp_idx.get(padded)
        if phys is None and mbvp is None:
            rec["found_in_epi_suite"] = False
            rec["why"] = ("CAS 번호를 가진 목록에 없다" if not t["cas"] else
                          "EPI Suite 물성 데이터베이스에 이 CAS 가 없다")
            mp = bp = None
        else:
            src = phys if phys else {}
            # 둘 다 있으면 EPI_PHYS 를 먼저 쓰고, 값이 빈 칸이면 EXP_MBVP 로 채운다.
            def pick(pk, mk):
                v = to_float(src.get(pk)) if phys else None
                if v is None and mbvp:
                    v = to_float(mbvp.get(mk))
                return v
            mp, bp, vp = pick("MP", "EXP_MP"), pick("BP", "EXP_BP"), pick("VP", "EXP_VP")
            rec["found_in_epi_suite"] = True
            rec["melting_point_c"] = mp
            rec["boiling_point_c"] = bp
            rec["vapour_pressure_mmhg"] = vp
            rec["source"] = {
                "EPI_PHYS": ({k: phys.get(k) for k in
                              ("NAME", "VP_TYPE", "VP_REF", "VP_TEMP", "BP_PRESS", "TYPE")}
                             if phys else None),
                "EXP_MBVP": ({k: mbvp.get(k) for k in
                              ("NAME", "EXP_BPPR", "EXP_VPTYPE", "EXP_VPREF", "EXP_VPTEMP", "TYPE")}
                             if mbvp else None),
            }
        temp = hits[0]["temp_c"] if hits else None
        state, why_state = state_at(temp, mp, bp) if rec["found_in_epi_suite"] else \
            ("판단 못 함", "EPI Suite 에 없어 녹는점과 끓는점을 모른다")
        if temp is None and rec["found_in_epi_suite"]:
            state, why_state = "판단 못 함", "반응 온도를 조건 자료에서 못 찾았다"
        rec["reaction_temp_c"] = temp
        rec["반응 온도에서의 상태"] = state
        rec["state_reason"] = why_state
        # 경로 번호는 1 부터 센다. 보고서가 후보 1~3 으로 부르는 그 번호다.
        # 단계 번호는 넣지 않는다. depth 는 탐색 트리의 깊이라 반응 단계 수가 아니다.
        rec["temp_taken_from"] = (f"{hits[0]['candidate']} 후보 "
                                  f"{hits[0]['route_rank'] + 1}의 ASKCOS 1순위 조건"
                                  if hits else None)
        rows.append(rec)

    found = [r for r in rows if r["found_in_epi_suite"]]
    with_bp = [r for r in found if r.get("boiling_point_c") is not None]
    boiled = [r for r in rows if r["반응 온도에서의 상태"] == "끓어 날아감"]
    result = {
        "model": "EPI Suite 4.11 물성 데이터베이스 (EPI_PHYS.DB, EXP_MBVP.DB)",
        "stage": "bonus",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "question": "출발물질과 시약과 용매가 반응 온도에서 고체로 남거나 끓어 날아가는가",
        "rule": "반응 온도는 ASKCOS 1순위 조건. 끓는점 이상이면 끓어 날아감, 녹는점 미만이면 고체, 그 사이면 액체",
        "n_targets": len(rows),
        "n_found_in_epi_suite": len(found),
        "n_with_boiling_point": len(with_bp),
        "n_boils_off": len(boiled),
        "n_solvents": sum(r["kind"] == "용매" for r in rows),
        "n_solvents_with_cas": sum(r["kind"] == "용매" and bool(r["cas"]) for r in rows),
        "rows": rows,
    }
    (OUT / "episuite_reagents.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(f"{r['kind']:4s} {r['name_en'][:38]:38s} T={r['reaction_temp_c']} "
              f"MP={r.get('melting_point_c')} BP={r.get('boiling_point_c')} "
              f"-> {r['반응 온도에서의 상태']}")
    print(f"\n대상 {len(rows)}종, EPI 있음 {len(found)}, 끓는점 있음 {len(with_bp)}, "
          f"끓어 날아감 {len(boiled)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
