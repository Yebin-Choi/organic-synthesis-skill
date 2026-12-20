"""반응 단계의 선택성 대리 지표와 원자 수지를 센다.

왜 이 두 가지인가. refs/prev_work/6b416728/doc2.md 가 정리한 대로 "부산물"은 두 가지로
갈리고, 수율과 이어지는 것은 그 가운데 하나뿐이다.

  - 부반응 부산물 (side product): 원치 않는 이성질체, 과반응물. 원하는 물질로 가는
    비율을 깎으므로 수율을 내린다.
  - 공동 생성물 (co-product): 축합의 물, 이탈기. 한 반응식 안에서 정해진 비율로 함께
    생기므로 수율과 무관하다. 수율 100% 여도 원자 경제성은 낮을 수 있다.

부반응 부산물은 역합성 모델의 기록에 아예 없다. 템플릿은 원하는 생성물 하나만 내놓기
때문이다. 그래서 그 자리를 ReTReK 의 STScore 로 메운다 (Ishida 2022, JCIM 62(6),
1357-1367). STScore = 1 / e(sum R_i) 이고 e(sum R_i) 는 주어진 반응물과 템플릿으로
열거되는 적용 가능한 생성물 패턴 수다. 한 반응물 짝에서 나올 수 있는 생성물이 많을수록
원하는 쪽으로만 갈 확률이 낮다는 뜻이므로, 이것이 선택성의 대리 지표다. 실제 부산물의
양을 잰 값이 아니라 가능한 생성물 수를 센 값이라는 점은 원문도 그렇게 못 박고 있다.

공동 생성물 쪽은 원자 수지로 직접 센다. 원자 지도가 붙은 반응 SMILES 에서 반응물의
무거운 원자 수에서 생성물의 무거운 원자 수를 빼면 떨어져 나가는 원자 수가 나온다.
이 값은 원자 경제성 (Trost 1991, Science 254, 1471-1477) 쪽이지 수율 쪽이 아니다.

수지가 맞지 않는 반응 (생성물이 반응물보다 무거운 원자가 많은 경우) 은 0 으로 세지
않고 셀 수 없음으로 표시한다. 템플릿이 시약을 생략했다는 뜻이라 수지 자체가 성립하지
않기 때문이다.
"""
import argparse, csv, gzip, json, os, sys
from pathlib import Path

from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem, Descriptors

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parent.parent


def load_templates(path):
    """template_hash -> retro_template 색인. 탭 구분 gzip csv."""
    idx = {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        rd = csv.DictReader(fh, delimiter="\t")
        for row in rd:
            h = row.get("template_hash")
            t = row.get("retro_template")
            if h and t:
                idx[h] = t
    return idx


def heavy_atoms(smiles):
    m = Chem.MolFromSmiles(smiles)
    return None if m is None else m.GetNumHeavyAtoms()


def mol_weight(smiles):
    m = Chem.MolFromSmiles(smiles)
    return None if m is None else Descriptors.MolWt(m)


def split_retro_rsmi(rsmi):
    """AiZynthFinder 는 역방향으로 적는다: 생성물 >> 반응물."""
    if not rsmi or ">>" not in rsmi:
        return None, None
    left, right = rsmi.split(">>", 1)
    return left.strip(), right.strip()


def strip_maps(smiles):
    m = Chem.MolFromSmiles(smiles)
    if m is None:
        return None
    for at in m.GetAtoms():
        at.SetAtomMapNum(0)
    return Chem.MolToSmiles(m)


def reverse_template(retro_template):
    """역합성 템플릿 (생성물패턴 >> 반응물패턴) 을 정방향으로 뒤집는다."""
    if ">>" not in retro_template:
        return None
    prod_pat, react_pat = retro_template.split(">>", 1)
    return f"{react_pat.strip()}>>{prod_pat.strip()}"


def count_applicable_products(forward_smarts, reactant_smiles_list):
    """e(sum R_i): 이 반응물들에 정방향 템플릿을 적용해 나오는 서로 다른 생성물 수."""
    try:
        rxn = AllChem.ReactionFromSmarts(forward_smarts)
    except Exception:
        return None, "template_parse_failed"
    if rxn is None:
        return None, "template_parse_failed"
    try:
        rxn.Initialize()
    except Exception:
        return None, "template_init_failed"

    n_need = rxn.GetNumReactantTemplates()
    mols = []
    for smi in reactant_smiles_list:
        m = Chem.MolFromSmiles(smi)
        if m is None:
            return None, "reactant_parse_failed"
        mols.append(m)
    if len(mols) < n_need:
        return None, "too_few_reactants"

    import itertools
    products = set()
    # 템플릿이 요구하는 반응물 수에 맞춰 순서를 바꿔 가며 적용한다.
    # 템플릿은 반응물 자리의 순서를 가리므로 조합만으로는 적용되지 않는 경우가 있다.
    for combo in itertools.permutations(mols, n_need):
        try:
            outs = rxn.RunReactants(combo)
        except Exception:
            continue
        for tup in outs:
            for p in tup:
                try:
                    Chem.SanitizeMol(p)
                    products.add(Chem.MolToSmiles(p))
                except Exception:
                    continue
    if not products:
        return None, "no_product_enumerated"
    return len(products), None


def analyse_step(step, templates):
    """한 단계의 선택성 대리 지표와 원자 수지."""
    out = {
        "template_hash": step.get("template_hash"),
        "coproduct_heavy_atoms": None,
        "atom_economy": None,
        "balance": None,
        "n_applicable_products": None,
        "stscore": None,
        "note": None,
    }
    prod_side, react_side = split_retro_rsmi(step.get("rsmi"))
    if not prod_side or not react_side:
        out["note"] = "반응 SMILES 없음"
        out["balance"] = "셀 수 없음"
        return out

    prod_clean = strip_maps(prod_side)
    react_parts = [strip_maps(s) for s in react_side.split(".")]
    if prod_clean is None or any(p is None for p in react_parts):
        out["note"] = "구조 해석 실패"
        out["balance"] = "셀 수 없음"
        return out

    hp = heavy_atoms(prod_clean)
    hr = sum(heavy_atoms(p) or 0 for p in react_parts)
    if hp is None:
        out["balance"] = "셀 수 없음"
        out["note"] = "생성물 원자 수 산출 실패"
    elif hr < hp:
        out["balance"] = "셀 수 없음"
        out["note"] = ("반응물의 무거운 원자가 생성물보다 적다. 템플릿이 시약을 "
                       "생략했다는 뜻이라 수지가 성립하지 않는다")
    else:
        out["balance"] = "맞음"
        out["coproduct_heavy_atoms"] = hr - hp
        mw_p = mol_weight(prod_clean)
        mw_r = sum(mol_weight(p) or 0.0 for p in react_parts)
        if mw_p is not None and mw_r > 0:
            out["atom_economy"] = round(mw_p / mw_r, 4)

    th = step.get("template_hash")
    tmpl = templates.get(th) if th else None
    if not tmpl:
        out["note"] = (out["note"] + "; " if out["note"] else "") + "템플릿을 찾지 못함"
        return out
    fwd = reverse_template(tmpl)
    if not fwd:
        out["note"] = (out["note"] + "; " if out["note"] else "") + "템플릿 뒤집기 실패"
        return out
    n, err = count_applicable_products(fwd, react_parts)
    if n is None:
        out["note"] = (out["note"] + "; " if out["note"] else "") + f"STScore 산출 불가: {err}"
    else:
        out["n_applicable_products"] = n
        out["stscore"] = round(1.0 / n, 6)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--routes", required=True,
                    help="aizynth_all_routes.json.gz 경로")
    ap.add_argument("--templates",
                    default=str(ROOT / "models" / "aizynth" / "uspto_templates.csv.gz"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--rsmi", action="append", default=None,
                    help="검산용. 경로 대신 반응 SMILES 를 직접 넣는다")
    ap.add_argument("--template-hash", action="append", default=None)
    a = ap.parse_args()

    templates = load_templates(a.templates)

    if a.rsmi:
        hashes = a.template_hash or [None] * len(a.rsmi)
        rows = [analyse_step({"rsmi": r, "template_hash": h}, templates)
                for r, h in zip(a.rsmi, hashes)]
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return

    data = json.load(gzip.open(a.routes, "rt", encoding="utf-8"))
    key = data.get("candidate")

    # 같은 단계가 경로 여럿에 겹쳐 나오므로 반응 단위로 한 번만 계산한다.
    cache = {}
    routes_out = []
    for r in data.get("routes") or []:
        steps = []
        for st in r.get("steps") or []:
            ck = (st.get("rsmi"), st.get("template_hash"))
            if ck not in cache:
                cache[ck] = analyse_step(st, templates)
            steps.append(cache[ck])
        countable = [s for s in steps if s["balance"] == "맞음"]
        sts = [s["stscore"] for s in steps if s["stscore"] is not None]
        routes_out.append({
            "route_id": r.get("route_id"),
            "n_steps": r.get("n_steps"),
            "coproduct_heavy_atoms_total":
                sum(s["coproduct_heavy_atoms"] for s in countable) if countable else None,
            "steps_countable": len(countable),
            "steps_total": len(steps),
            "stscore_product": round(_prod(sts), 6) if sts else None,
            "stscore_steps": len(sts),
            "n_applicable_products_max":
                max((s["n_applicable_products"] for s in steps
                     if s["n_applicable_products"] is not None), default=None),
        })

    rec = {
        "candidate": key,
        "source": a.routes,
        "기준": ("부반응 부산물은 역합성 기록에 없어 ReTReK STScore (Ishida 2022) 로 "
                 "대신한다. 공동 생성물은 원자 수지로 센다. 공동 생성물은 수율이 아니라 "
                 "원자 경제성 쪽이다 (doc2.md)"),
        "STScore 정의": "1 / e(sum R_i). e 는 반응물과 템플릿으로 열거되는 생성물 수",
        "경로 수": len(routes_out),
        "고유 반응 수": len(cache),
        "수지를 셀 수 있던 반응 수": sum(1 for v in cache.values() if v["balance"] == "맞음"),
        "수지를 셀 수 없던 반응 수": sum(1 for v in cache.values() if v["balance"] != "맞음"),
        "STScore 가 나온 반응 수": sum(1 for v in cache.values() if v["stscore"] is not None),
        "routes": routes_out,
        "reactions": [dict(v, rsmi=k[0]) for k, v in cache.items()],
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as fh:
        json.dump(rec, fh, ensure_ascii=False)
    print(f"[{key}] routes={rec['경로 수']} uniq_rxn={rec['고유 반응 수']} "
          f"balance_ok={rec['수지를 셀 수 있던 반응 수']} "
          f"stscore_ok={rec['STScore 가 나온 반응 수']}")


def _prod(xs):
    v = 1.0
    for x in xs:
        v *= x
    return v


if __name__ == "__main__":
    main()
