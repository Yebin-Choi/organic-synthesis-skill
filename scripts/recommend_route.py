"""후보마다 추천 합성 경로를 하나 고르고, 나머지를 왜 뺐는지 적는다.

Solar 가 고르게 두지 않는다. 고르게 두면 돌릴 때마다 추천이 바뀌어
교수가 스킬을 다시 돌렸을 때 다른 보고서가 나온다. 여기서 계산해
파일로 남기고, 보고서는 그 파일을 읽어 문장으로 풀기만 한다.

고르는 방식은 두 단계다. 먼저 쓸 수 없는 경로를 뺀다. 그다음 남은 것 중에서
고른다. 한 줄로 점수를 매겨 합치지 않는다. 합치면 어떤 근거로 뽑혔는지
보고서에 쓸 수 없기 때문이다.

제외
    독성   경로에 변이원성 양성 구조가 있고, 같은 후보에 양성이 없는 경로가 있다
    위험   경로가 위험 시약을 쓰고, 같은 후보에 그 시약을 안 쓰는 경로가 있다

선택 (남은 것 중, 위에서부터 차례로 본다)
    1 단계 수가 적은 것
    2 출발물질 단가가 모두 조회되는 것
    3 합성 비용가 싼 것
    4 1순위 조건의 최고 온도가 낮은 것
    5 경로 번호가 빠른 것

수율은 고르는 데 쓰지 않는다. 우리 경로 반응이 전부 모델 학습 범위 밖이라
값을 수치로 읽을 수 없기 때문이다. 대신 경로마다 "수율을 판단할 수 없음" 을
기록해 둔다. 이것 자체가 과제가 묻는 모델의 한계다.

    python scripts/recommend_route.py

나오는 것: experiment/recommendation/routes.json
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 경로에 실제로 등장하는 것만 적는다. 쓰이지도 않는 시약을 목록에 넣지 않는다.
# 분류 근거는 널리 쓰이는 취급 주의 사유이고, 우리가 매긴 점수가 아니다.
HAZARDS = {
    "O=S(Cl)Cl":              ("thionyl chloride", "물과 세차게 반응하고 염화수소를 낸다"),
    "O=P(Cl)(Cl)Cl":          ("phosphoryl chloride", "물과 세차게 반응하고 염화수소를 낸다"),
    "O=C(Cl)C(=O)Cl":         ("oxalyl chloride", "물과 반응해 일산화탄소와 염화수소를 낸다"),
    "BrB(Br)Br":              ("boron tribromide", "물과 폭발적으로 반응한다"),
    "[BH3-]C#N.[Na+]":        ("sodium cyanoborohydride", "산과 만나면 사이안화수소를 낸다"),
    "C[Si](C)(C)N=[N+]=[N-]": ("trimethylsilyl azide", "아자이드라 충격과 열에 터질 수 있다"),
    "CCCC[Sn](=O)CCCC":       ("dibutyltin oxide", "유기주석 화합물이라 독성이 높다"),
}


def josa(word: str, pair: str = "을를") -> str:
    """받침이 있으면 앞 조사를, 없으면 뒤 조사를 고른다.

    이것을 안 하면 "삼브로민화붕소을 쓴다" 같은 문장이 나온다.
    """
    ch = word.strip()[-1] if word.strip() else ""
    if not ("가" <= ch <= "힣"):
        return pair[1]
    return pair[0] if (ord(ch) - 0xAC00) % 28 else pair[1]


def _caveats(best):
    """추천했지만 마음이 놓이지 않는 점을 적는다.

    추천은 남은 것 중 제일 낫다는 뜻이지 좋다는 뜻이 아니다. 둘을 섞어 쓰면
    보고서가 없는 자신감을 부린다.
    """
    out = []
    if best["hazards"]:
        head = ", ".join(h["name"] for h in best["hazards"])
        out.append(f"{head}{josa(head)} 쓰는 경로다. 같은 물질의 3개 경로가 "
                   f"모두 이 시약을 써서 그것을 이유로 뺄 수 없었다")
    if not best["priced_complete"]:
        miss = best["n_leaves"] - best["n_priced"]
        out.append(f"출발물질 {best['n_leaves']}개 가운데 {miss}개는 단가가 잡히지 "
                   f"않는다. 단계 수가 적다는 것이 구하기 쉽다는 뜻은 아니다")
    if not best["yield_readable"]:
        # 몇 단계 가운데 몇이 범위 밖인지까지 적는다. "이 경로의 반응은" 이라고만
        # 쓰면 두 단계 가운데 하나만 밖인 경우까지 전부 밖인 것으로 읽힌다.
        total = best.get("steps")
        usable = best.get("yield_steps_usable", 0)
        if total == 1 and not usable:
            out.append("하나뿐인 단계가 수율 모델의 학습 범위 밖이라 이 경로는 "
                       "수율로 뒷받침할 수 없다")
        elif total and not usable:
            out.append(f"{total}단계 가운데 수율을 쓸 수 있는 단계가 하나도 없다. "
                       f"값이 나온 단계가 하나뿐이고 그마저 학습 범위 밖이다")
        elif total and usable < total:
            out.append(f"{total}단계 가운데 수율을 쓸 수 있는 단계는 {usable}개뿐이다. "
                       f"나머지는 값이 없거나 학습 범위 밖이다")
        else:
            out.append("이 경로의 반응이 수율 모델의 학습 범위 밖이라 "
                       "수율로 뒷받침할 수 없다")
    return out


def route_steps(candidate: str, rank: int) -> dict:
    """그 경로가 실제로 거치는 단계. {깊이: 반응식} 으로 돌려준다.

    조건과 수율 결과는 반응식으로 중복 제거되어 저장된다. 여러 경로가 함께 쓰는
    단계는 가장 낮은 순위에만 줄이 있다. 그래서 (물질, 순위) 로만 줄을 찾으면
    추천 경로가 1위가 아닐 때 단계가 통째로 사라진다. lapatinib Route 3 은 세
    단계 가운데 둘이 Route 1 과 글자까지 같은 반응이어서, 쓸 수 있는 수율이
    둘이나 있는데 하나도 없는 것으로 적혔다. 위험 시약도 같은 까닭으로 빠졌다.
    경로의 단계를 먼저 세우고, 줄은 반응식으로 찾는다.
    """
    rows = load(f"experiment/{candidate}/raw/reactions.json")
    if isinstance(rows, dict):
        rows = rows.get("reactions") or rows.get("rows") or []
    return {r["depth"]: r["reaction_smiles"]
            for r in rows if r.get("route_rank") == rank}


def by_reaction(rows: list) -> dict:
    """반응식으로 줄을 찾는 대조표. 같은 반응식이 여러 줄이면 첫 줄을 쓴다."""
    out = {}
    for r in rows:
        out.setdefault(r.get("reaction_smiles"), r)
    return out


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def gather():
    """경로 하나하나에 대해 고르는 데 쓸 값을 모은다."""
    tox = {(r["candidate"], r["route_rank"]): r
           for r in load("experiment/tox/ames_by_route.json")["routes"]}
    cost = {(r["candidate"], r["route_rank"]): r
            for r in load("experiment/cost/cost_by_route.json")["routes"]}

    # 1순위 조건의 온도. 반응마다 하나씩이라 경로에서는 가장 높은 것을 쓴다.
    temps = defaultdict(list)
    agents = defaultdict(set)
    askcos_by_rxn = by_reaction(load("experiment/condition/askcos.json")["rows"])
    for key in cost:
        cand, rank = key
        for smi in route_steps(cand, rank).values():
            row = askcos_by_rxn.get(smi)
            if row is None:
                continue
            conds = row.get("conditions") or []
            if not conds:
                continue
            t = conds[0].get("temperature_celsius")
            if t is not None:
                temps[key].append(float(t))
            agents[key] |= set(conds[0].get("non_reactant_agents") or [])

    # 수율을 쓸 수 있는지는 각 모델이 스스로 단 깃발로 판정한다.
    # 토큰이 어휘에 있다고 쓸 수 있는 것이 아니다. Yield-BERT 는 어휘는 다
    # 아는데(23건 모두 미지 토큰 0) 학습한 반응군이 Buchwald-Hartwig 하나뿐이다.
    yb = load("experiment/yield/yieldbert_our_routes.json")
    drfp = load("experiment/yield/drfp.json")
    yield_flags = {
        "Yield-BERT": {"ok": bool(yb.get("reportable")),
                       "why": yb.get("error_message")},
        "DRFP": {"ok": bool((drfp.get("our_routes") or {}).get("reportable")),
                 "why": (drfp.get("our_routes") or {}).get("error_message")},
    }
    yield_ok = any(v["ok"] for v in yield_flags.values())

    # 위 두 플래그는 처음 쓴 좁은 모델 둘의 것이고 경로를 가리지 않는다. 그것을
    # 경로마다 그대로 붙였더니, 다시 학습한 모델로는 범위 안인 경로에까지 "학습
    # 범위 밖" 이라는 말이 달렸다. 다섯 물질 가운데 넷이 거짓이었다. 경로별로 다시
    # 학습한 모델의 판정을 읽는다.
    uspto = load("experiment/yield/drfp_uspto.json")
    uspto_by_rxn = by_reaction(uspto.get("rows", []))
    in_domain, out_count, ok_count = {}, {}, {}
    for key in cost:
        cand, rank = key
        for smi in route_steps(cand, rank).values():
            row = uspto_by_rxn.get(smi)
            if row is None:
                # 채점된 줄이 아예 없는 단계다. 범위 밖과는 다르다.
                in_domain[key] = False
                continue
            in_domain[key] = in_domain.get(key, True) and bool(row.get("in_domain"))
            if row.get("in_domain"):
                ok_count[key] = ok_count.get(key, 0) + 1
            else:
                out_count[key] = out_count.get(key, 0) + 1

    routes = []
    for key in sorted(cost):
        cand, rank = key
        c, t = cost[key], tox.get(key, {})

        # 경로에 등장하는 모든 것에서 위험 시약을 찾는다. 출발물질로도,
        # 조건이 미는 시약으로도 들어올 수 있다.
        present = {l["smiles"] for l in c["leaves"]} | agents.get(key, set())
        hz = [{"smiles": s, "name": HAZARDS[s][0], "why": HAZARDS[s][1]}
              for s in sorted(present & set(HAZARDS))]

        routes.append({
            "candidate": cand,
            "route_rank": rank,
            "steps": c["steps"],
            "n_leaves": c["n_leaves"],
            "n_priced": c["n_priced"],
            "priced_complete": c["priced_complete"],
            "material_krw": c["material_krw"],
            "max_celsius": round(max(temps[key]), 1) if temps.get(key) else None,
            "tox_positive": t.get("n_positive"),
            "tox_unscored": t.get("n_unscored"),
            "hazards": hz,
            "yield_readable": in_domain.get(key, False),
            "yield_steps_out_of_domain": out_count.get(key, 0),
            # 범위 밖인 단계만 세면 "3단계 가운데 1단계가 밖" 이 되어 나머지 둘은
            # 멀쩡한 것으로 읽힌다. 그런데 그 둘은 채점된 줄 자체가 없다.
            # lapatinib 은 세 단계 가운데 값이 있는 것이 하나뿐이고 그마저 범위
            # 밖이라 쓸 수 있는 단계가 없다. 쓸 수 있는 단계를 직접 센다.
            "yield_steps_usable": ok_count.get(key, 0),
        })
    return routes, yield_flags


def judge(routes, yield_flags):
    """후보마다 뺄 것을 빼고 남은 것 중에서 하나를 고른다."""
    out = []
    by_cand = defaultdict(list)
    for r in routes:
        by_cand[r["candidate"]].append(r)

    for cand in sorted(by_cand):
        group = sorted(by_cand[cand], key=lambda r: r["route_rank"])

        # 뺄 수 있으려면 대안이 있어야 한다. 전부 양성이면 양성을 이유로 뺄 수 없다.
        tox_floor = min((r["tox_positive"] or 0) for r in group)
        clean_exists = any(not r["hazards"] for r in group)

        for r in group:
            reasons = []
            if (r["tox_positive"] or 0) > tox_floor:
                reasons.append({
                    "axis": "독성",
                    "text": f"변이원성 양성 구조가 {r['tox_positive']}건 있다. "
                            f"같은 물질의 다른 경로는 {tox_floor}건이다",
                })
            if r["hazards"] and clean_exists:
                # 시약마다 왜 위험한지를 따로 적는다. 하나만 적으면 나머지가
                # 왜 걸렸는지 보고서에 쓸 수 없다.
                parts = [f"{h['name']}은 {h['why']}" if josa(h["name"], "은는") == "은"
                         else f"{h['name']}: {h['why']}" for h in r["hazards"]]
                head = ", ".join(h["name"] for h in r["hazards"])
                reasons.append({
                    "axis": "조건",
                    "text": f"{head}{josa(head)} 쓴다. " + ". ".join(parts) +
                            ". 같은 물질에 이 시약을 쓰지 않는 경로가 있다",
                })
            r["excluded"] = bool(reasons)
            r["exclusion_reasons"] = reasons

        alive = [r for r in group if not r["excluded"]]
        if not alive:          # 전부 걸리면 빼지 않는다. 고를 것이 없어지기 때문이다.
            for r in group:
                r["excluded"] = False
                r["exclusion_reasons"] = []
            alive = group

        def order(r):
            return (
                r["steps"],
                0 if r["priced_complete"] else 1,
                r["material_krw"] if r["material_krw"] is not None else float("inf"),
                r["max_celsius"] if r["max_celsius"] is not None else float("inf"),
                r["route_rank"],
            )

        ranked = sorted(alive, key=order)
        best = ranked[0]
        for r in group:
            r["recommended"] = r is best

        # 왜 이것이 뽑혔는지를 비교로 적는다. "점수가 높아서" 라고 쓰지 않는다.
        # 남은 경로의 단계 수가 다 같으면 단계 수는 아무것도 가르지 않았다. 그런데도
        # "가장 적다" 라고 적으면 그것이 뽑은 까닭처럼 읽힌다. 다섯 가운데 넷이
        # 동률이었다. 동률일 때는 동률이라고 적고, 실제로 가른 것을 뒤에 둔다.
        same_steps = sum(1 for r in alive if r["steps"] == best["steps"])
        if len(alive) == 1:
            # 견줄 상대가 없으면 "가장 적다" 는 말이 되지 않는다.
            why = [f"관문을 지난 경로가 이것 하나뿐이다({best['steps']}단계)"]
        elif same_steps > 1:
            why = [f"남은 경로 {len(alive)}개가 모두 {best['steps']}단계라 "
                   f"단계 수로는 갈리지 않았다"]
        else:
            why = [f"남은 경로 중 단계 수가 가장 적다({best['steps']}단계)"]
        if best["priced_complete"]:
            why.append("출발물질 단가가 모두 조회된다")
            if best["material_krw"] is not None:
                why.append("그 전제에서 합성 비용을 끝까지 낼 수 있다")
        if best["max_celsius"] is not None:
            why.append(f"1순위 조건의 최고 온도는 {best['max_celsius']}도다")
        if not best["hazards"]:
            # 위험 시약 판정은 위에서 askcos.json 하나만 읽는다. Parrot 조건은
            # 보지 않는다. 그런데 `위험 시약을 쓰지 않는다` 라고 적어 두었더니
            # 보고서가 그 말을 쓰고 바로 다음 문장에 Parrot 이 제안한 thionyl
            # chloride 를 적었다. 같은 시약으로 다른 경로는 빼 놓고서다.
            # 잰 범위를 말에 담는다.
            why.append("ASKCOS 1순위 조건에 위험 시약이 없다")


        out.append({
            "candidate": cand,
            "recommended_route_rank": best["route_rank"],
            "why_recommended": why,
            "n_excluded": sum(1 for r in group if r["excluded"]),
            "caveats": _caveats(best),
            "yield_usable": any(r["yield_readable"] for r in group),
            "routes": group,
        })
    return out


def main():
    routes, yield_flags = gather()
    verdicts = judge(routes, yield_flags)
    out = {
        "what": "후보마다 추천 합성 경로 하나와 나머지를 뺀 이유",
        "why_not_the_model": "보고서를 쓰는 모델이 고르게 두면 돌릴 때마다 추천이 "
                             "달라진다. 여기서 계산해 두고 보고서는 읽기만 한다",
        "exclusion_rules": ["독성: 같은 물질에 양성이 더 적은 경로가 있을 때",
                            "조건: 같은 물질에 그 위험 시약을 쓰지 않는 경로가 있을 때"],
        "selection_order": ["단계 수", "단가 조회 완결", "합성 비용", "최고 온도", "경로 번호"],
        "yield_excluded_because": "수율 모델 둘 다 우리 경로 반응을 학습 범위 밖으로 "
                                  "표시했다. 아래 yield_flags 가 각 모델이 단 이유다",
        "yield_flags": yield_flags,
        "hazard_list": [{"smiles": s, "name": n, "why": w}
                        for s, (n, w) in sorted(HAZARDS.items())],
        "n_candidates": len(verdicts),
        "n_routes": sum(len(v["routes"]) for v in verdicts),
        "candidates": verdicts,
    }
    p = ROOT / "experiment/recommendation/routes.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"후보 {len(verdicts)}종, 경로 {out['n_routes']}개 -> {p.relative_to(ROOT)}\n")
    for v in verdicts:
        print(f"{v['candidate']}  추천 Route {v['recommended_route_rank'] + 1}")
        for c in v.get("caveats") or []:
            print(f"    (주의) {c}")
        for w in v["why_recommended"]:
            print(f"    - {w}")
        for r in v["routes"]:
            for e in r["exclusion_reasons"]:
                print(f"    Route {r['route_rank'] + 1} 제외({e['axis']}): {e['text']}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
