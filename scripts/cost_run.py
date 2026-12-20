"""비용 축. 조회한 단가와 적어 둔 가중치만으로 계산한다. 예측하지 않는다.

읽는 것
  experiment/extra/cost/prices.csv        공급자 카탈로그에서 조회한 포장별 가격
  experiment/extra/cost/densities.csv     액체를 mL 로 파는 경우의 밀도
  experiment/extra/cost/assumptions.json  당량·규모·가중치. 여기 적힌 것이 전부다
  experiment/*/raw/reactions.json 후보별 최상위 경로의 출발물질
  experiment/condition/askcos.json 단계별 상위 조건의 온도

쓰는 것
  experiment/cost/cost.json

단가를 못 찾은 물질은 0 원으로 치지 않는다. 못 찾았다고 적고, 그 단계의
재료비를 "계산 불가" 로 남긴다. 빈 값을 0 으로 바꾸면 비싼 경로가 공짜로 보인다.
"""

import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def read_prices(path):
    """포장별 가격을 물질별로 모은다."""
    per_cas = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            cas = row["cas"].strip()
            rec = per_cas.setdefault(cas, {
                "cas": cas, "name_en": row["name_en"], "role": row["role"],
                "supplier": row["supplier"], "product_no": row["product_no"],
                # 어느 스냅샷에서 왔는지 남긴다. 숫자를 의심하면 그 파일을 열면 된다.
                "url": row.get("url", ""), "snapshot": row.get("snapshot", ""),
                "fetched_at": row.get("fetched_at", ""),
                "packs": [], "note": row["note"],
            })
            if not row["price_krw"]:
                continue
            # 한 물질을 여러 공급자에서 조회했으면, 가격을 실제로 받아 온 쪽이
            # 그 물질의 출처다. 먼저 읽힌 행이 "없음" 이라고 해서 그쪽을 적지 않는다.
            if not rec["packs"]:
                rec.update({"supplier": row["supplier"],
                            "product_no": row["product_no"],
                            "url": row.get("url", ""),
                            "snapshot": row.get("snapshot", ""),
                            "fetched_at": row.get("fetched_at", "")})
            rec["packs"].append({
                "size": float(row["pack_size"]),
                "unit": row["pack_unit"],
                "price_krw": int(row["price_krw"]),
                "in_stock": row["in_stock"] == "yes",
                "note": row["note"],
            })
    return per_cas


def queried_on():
    """조회일은 적어 넣지 않는다. 저장된 페이지 원문이 찍힌 날짜에서 센다."""
    days = sorted({json.loads(f.read_text(encoding="utf-8"))["fetched_at"][:10]
                   for f in (ROOT / "experiment" / "extra" / "cost" / "snapshots").glob("*.json")})
    if not days:
        return None
    return days[-1] if len(days) == 1 else f"{days[0]}~{days[-1]}"


def read_densities(path):
    out = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[row["cas"].strip()] = {
                "g_per_ml": float(row["density_g_per_ml"]),
                "source": row["source"],
            }
    return out


def grams(pack, density):
    """포장량을 그램으로. 밀도를 모르는 액체는 환산하지 않는다."""
    if pack["unit"] == "g":
        return pack["size"]
    if pack["unit"] == "mL" and density:
        return pack["size"] * density["g_per_ml"]
    return None


def best_unit_price(rec, density):
    """재고 있는 포장 중 g당 최저가. 재고분이 없으면 주문 가능분에서 고른다."""
    priced = []
    for pack in rec["packs"]:
        g = grams(pack, density)
        if not g:
            continue
        priced.append({**pack, "grams": g, "krw_per_g": pack["price_krw"] / g})
    if not priced:
        return None
    stocked = [p for p in priced if p["in_stock"]]
    pool = stocked or priced
    pick = min(pool, key=lambda p: p["krw_per_g"])
    return {
        "krw_per_g": round(pick["krw_per_g"], 1),
        "pack_size": pick["size"],
        "pack_unit": pick["unit"],
        "pack_price_krw": pick["price_krw"],
        "from_stock": bool(stocked),
        "packs_considered": len(priced),
    }


def mol_weight(smiles):
    """분자량은 가격표가 아니라 구조에서 센다."""
    try:
        from rdkit import Chem
        from rdkit.Chem import Descriptors
        mol = Chem.MolFromSmiles(smiles)
        return round(Descriptors.MolWt(mol), 2) if mol else None
    except Exception:
        return None


def leaf_sets(root):
    """후보별 최상위 경로의 출발물질. 다른 단계가 만들어 내는 것은 뺀다."""
    out = {}
    for path in sorted(root.glob("experiment/*/raw/reactions.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        rx = [r for r in d["reactions"] if r["route_rank"] == 0]
        prods, reacts = set(), set()
        for r in rx:
            left, _, prod = r["reaction_smiles"].partition(">>")
            reacts |= set(left.split("."))
            prods.add(prod)
        # 최종 생성물은 다른 단계의 반응물로 쓰이지 않는 생성물이다
        final = sorted(prods - reacts)
        out[d["candidate"]] = {
            "steps": d["top_route_steps"],
            "leaves": sorted(reacts - prods),
            "product": final[0] if len(final) == 1 else None,
        }
    return out


def difficulty(celsius, rules):
    """온도 하나로 공정 난이도 가중을 고른다. 겹치지 않는 구간이다."""
    if celsius is None:
        return None, "온도 없음"
    if celsius < rules["저온"]["기준_섭씨"]:
        return rules["저온"]["가중"], "저온"
    if celsius > rules["고온"]["기준_섭씨"]:
        return rules["고온"]["가중"], "고온"
    return rules["그 외"]["가중"], "보통"


def step_temperatures(askcos_path):
    """후보별로 최상위 경로 각 단계의 1순위 조건 온도."""
    d = json.loads(askcos_path.read_text(encoding="utf-8"))
    out = {}
    for row in d["rows"]:
        if row["route_rank"] != 0:
            continue
        conds = row.get("conditions") or []
        top = conds[0] if conds else None
        top3 = [c["temperature_celsius"] for c in conds[:3]]
        out.setdefault(row["candidate"], []).append({
            "depth": row["depth"],
            "step": (row["depth"] + 1) // 2,
            "celsius": round(top["temperature_celsius"], 2) if top else None,
            # 1순위에 가중이 안 붙어도 2·3순위에는 붙을 수 있다. 그 사실을 센다
            "celsius_top3_min": round(min(top3), 2) if top3 else None,
            "celsius_top3_max": round(max(top3), 2) if top3 else None,
            "agents": list(top["non_reactant_agents"]) if top else [],
        })
    for v in out.values():
        v.sort(key=lambda s: s["step"])
    return out


def main():
    cost_dir = ROOT / "experiment" / "extra" / "cost"
    prices = read_prices(cost_dir / "prices.csv")
    densities = read_densities(cost_dir / "densities.csv")
    assumptions = json.loads((cost_dir / "assumptions.json").read_text(encoding="utf-8"))
    ids = {r["smiles"]: r for r in json.loads(
        (ROOT / "experiment" / "cost_leaf_ids.json").read_text(encoding="utf-8"))}
    # 이름표가 먼저다. 용매까지 전부 들어 있어야 "표에 없는 성분" 과 "용매라서 뺀 성분" 이
    # 섞이지 않는다. CAS 는 가격 조회용으로 따로 붙인 표에서 덮어쓴다.
    reagents = {smi: dict(v) for smi, v in json.loads(
        (ROOT / "scripts" / "reagent_names.json").read_text(encoding="utf-8"))["map"].items()}
    for r in json.loads((ROOT / "experiment" / "cost_reagent_ids.json").read_text(encoding="utf-8")):
        reagents.setdefault(r["smiles"], {}).update(
            {k: v for k, v in r.items() if k in ("cas", "cas_source", "ko", "en", "kind")})
    temps = step_temperatures(ROOT / "experiment" / "condition" / "askcos.json")

    eq = assumptions["당량"]["값"]
    scale_mmol = assumptions["기준 규모"]["값"]
    rules = assumptions["공정 난이도 가중치"]

    # 물질별 단가표
    unit_prices = {}
    for cas, rec in prices.items():
        unit_prices[cas] = best_unit_price(rec, densities.get(cas))

    candidates = []
    for name, info in sorted(leaf_sets(ROOT).items()):
        rows, missing, material = [], [], 0.0
        for smi in info["leaves"]:
            ident = ids.get(smi, {})
            cas = ident.get("cas")
            up = unit_prices.get(cas)
            mw = mol_weight(smi)
            row = {"smiles": smi, "cas": cas, "name_en": ident.get("name"),
                   "mw": mw, "krw_per_g": up["krw_per_g"] if up else None}
            if up and mw:
                # 1 mmol 당 그램 = MW / 1000
                row["krw_for_scale"] = round(up["krw_per_g"] * mw / 1000.0 * eq * scale_mmol, 1)
                row["pack"] = f"{up['pack_size']:g} {up['pack_unit']}"
                row["from_stock"] = up["from_stock"]
                material += row["krw_for_scale"]
            else:
                row["krw_for_scale"] = None
                row["why"] = (prices.get(cas, {}).get("note") or "가격표에 없음") if cas else "CAS 없음"
                missing.append(smi)
            rows.append(row)

        steps = []
        for st in temps.get(name, []):
            w, label = difficulty(st["celsius"], rules)
            lo, _ = difficulty(st["celsius_top3_min"], rules)
            hi, _ = difficulty(st["celsius_top3_max"], rules)
            agents, agent_cost, agent_missing = [], 0.0, []
            for smi in st["agents"]:
                rg = reagents.get(smi)
                if rg is None:
                    agents.append({"smiles": smi, "in_name_table": False})
                    agent_missing.append(smi)
                    continue
                if rg["kind"] == "용매":
                    # 전제대로 용매는 비용에서 뺀다
                    agents.append({"smiles": smi, "ko": rg["ko"], "kind": rg["kind"],
                                   "counted": False, "why": "용매는 전제에서 제외"})
                    continue
                up = unit_prices.get(rg.get("cas"))
                mw = mol_weight(smi)
                row_a = {"smiles": smi, "ko": rg["ko"], "kind": rg["kind"],
                         "cas": rg.get("cas"), "mw": mw, "counted": False,
                         "krw_per_g": up["krw_per_g"] if up else None}
                if up and mw:
                    row_a["krw_for_scale"] = round(up["krw_per_g"] * mw / 1000.0 * eq * scale_mmol, 1)
                    row_a["counted"] = True
                    agent_cost += row_a["krw_for_scale"]
                else:
                    row_a["why"] = "단가를 못 찾았다"
                    agent_missing.append(smi)
                agents.append(row_a)
            steps.append({**st, "weight": w, "band": label,
                          "band_top3_widens": bool((lo and lo != 1.0) or (hi and hi != 1.0)),
                          "agent_rows": agents,
                          "agent_krw": round(agent_cost, 1),
                          "agent_unpriced": agent_missing,
                          "agent_cost_complete": not agent_missing})
        weight_product = 1.0
        for st in steps:
            if st["weight"]:
                weight_product *= st["weight"]
        reagent_total = round(sum(s["agent_krw"] for s in steps), 1)
        reagent_complete = all(s["agent_cost_complete"] for s in steps)

        complete = not missing
        prod_mw = mol_weight(info["product"]) if info.get("product") else None
        candidates.append({
            "candidate": name,
            "steps": info["steps"],
            "n_leaves": len(info["leaves"]),
            "n_priced": len(info["leaves"]) - len(missing),
            "leaves": rows,
            "material_krw": round(material, 1) if complete else None,
            "material_krw_partial": round(material, 1),
            "priced_complete": complete,
            "reagent_krw": reagent_total,
            "reagent_cost_complete": reagent_complete,
            "step_conditions": steps,
            "n_steps_widened_by_top3": sum(1 for s in steps if s["band_top3_widens"]),
            "difficulty_weight": round(weight_product, 3),
            "weighted_krw": round(material * weight_product, 1) if complete else None,
            "product_mw": prod_mw,
            # 1 mmol 기준을 생성물 1 g 기준으로 바꾼 값. 수율은 반영하지 않는다.
            # 난이도 가중은 여기 곱하지 않는다. 곱해 버리면 "재료비" 라는 이름이
            # 재료비가 아닌 수를 가리키게 된다. 가중을 쓴 값은 weighted_krw 다
            "material_krw_per_gram_product": (
                round(material * 1000.0 / prod_mw, 1)
                if complete and prod_mw else None),
        })

    n_leaf_total = len({r["smiles"] for c in candidates for r in c["leaves"]})
    n_leaf_priced = len({r["smiles"] for c in candidates for r in c["leaves"]
                         if r["krw_per_g"] is not None})
    full = [c for c in candidates if c["priced_complete"]]

    out = {
        "stage": "cost",
        "source": "Sigma-Aldrich, TCI, ChemScene 한국 카탈로그에서 조회한 단가",
        "queried_on": queried_on(),
        "status": "ok",
        "reportable": True,
        "attribution": "none",
        "assumptions": assumptions,
        "n_leaves": n_leaf_total,
        "n_leaves_priced": n_leaf_priced,
        "n_candidates_fully_priced": len(full),
        "candidates": candidates,
        "unit_prices": unit_prices,
    }
    dest = ROOT / "experiment" / "cost" / "cost.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"출발물질 {n_leaf_total}종 중 단가를 찾은 것 {n_leaf_priced}종")
    print(f"전부 찾은 후보 {len(full)}종: {[c['candidate'] for c in full] or '없음'}")
    for c in candidates:
        mk = c["material_krw"]
        print(f"  {c['candidate']:15s} leaf {c['n_priced']}/{c['n_leaves']}"
              f"  재료비 {('%.0f원' % mk) if mk is not None else '계산 불가':>10s}"
              f"  시약 {c['reagent_krw']:>8.0f}원{'' if c['reagent_cost_complete'] else ' (일부)'}"
              f"  난이도가중 {c['difficulty_weight']}")
    print(f"\n{dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
