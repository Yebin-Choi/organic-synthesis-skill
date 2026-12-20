"""solved 경로에서 반응식을 뽑는다. 하류 모델(조건·수율)의 입력이 여기서 나온다.

AiZynthFinder의 route dict는 mol 노드와 reaction 노드가 번갈아 나오는 트리다.
반응 하나는 '그 reaction 노드의 부모 mol'이 생성물이고 '자식 mol들'이 반응물이다.
역합성이므로 트리에서 내려갈수록 출발물질에 가까워진다.

solved 경로만 쓴다. 미해결 경로의 반응은 재고에 없는 물질을 반응물로 갖는다.
"""
import argparse, json
from pathlib import Path

def walk(node, out, depth=0):
    if node.get("type") == "reaction":
        children = [c for c in (node.get("children") or []) if c.get("type") == "mol"]
        # 부모 생성물은 호출자가 넘겨준다 (node에 없다)
        out.append({"depth": depth,
                    "reactants": [c["smiles"] for c in children],
                    "product": node.get("_product")})
    for c in node.get("children") or []:
        if node.get("type") == "mol":
            c["_product"] = node.get("smiles")
        walk(c, out, depth + 1)

def route_reactions(route):
    out = []
    walk(route, out)
    return [r for r in out if r["product"] and r["reactants"]]

P = argparse.ArgumentParser()
P.add_argument("--run", required=True, help="aizynth_run.json")
P.add_argument("--out", required=True)
P.add_argument("--max-routes", type=int, default=3,
               help="후보당 쓸 상위 경로 수. 늘리면 하류 호출 수가 곱으로 늘어난다")
a = P.parse_args()

d = json.loads(Path(a.run).read_text(encoding="utf-8"))
routes = d.get("routes_top10") or []
stats = d.get("statistics") or {}

# seen 을 경로 밖에 두었더니 경로끼리 겹치는 반응이 뒤 경로에서 통째로 사라졌다.
# 같은 물질의 경로들은 마지막 반응을 공유하는 일이 흔하다. 열다섯 경로 가운데 여섯이
# 반응을 잃었고, 하필 추천 경로 셋이 거기 들었다. 그림도 단계 수도 비용도 다 틀렸다.
# 경로마다 새로 센다.
picked = []
for idx, route in enumerate(routes[: a.max_routes]):
    seen = set()
    for r in route_reactions(route):
        rxn = ".".join(sorted(r["reactants"])) + ">>" + r["product"]
        if rxn in seen:
            continue
        seen.add(rxn)
        picked.append({"candidate": d["candidate"], "route_rank": idx,
                       "depth": r["depth"], "reaction_smiles": rxn,
                       "n_reactants": len(r["reactants"])})

rec = {"candidate": d["candidate"],
       "source": a.run,
       "routes_considered": min(len(routes), a.max_routes),
       "top_route_steps": stats.get("number_of_steps"),
       "n_reactions": len(picked),
       "reactions": picked}
# 경로마다 목표 물질로 끝나는지 스스로 본다. 중복 제거가 경로를 넘나들었을 때
# 그림이 목표 물질을 만들지 않는 채로 조용히 나왔다. 사람이 그림을 열어 보기 전에는
# 아무것도 알려 주지 않았다. 여기서 끊는다.
target = (routes[0] or {}).get("smiles") if routes else None
if target:
    for idx in range(min(len(routes), a.max_routes)):
        mine = [r for r in picked if r["route_rank"] == idx]
        if not mine:
            continue
        prods = [r["reaction_smiles"].split(">>")[1] for r in mine]
        reacts = {y for r in mine for y in r["reaction_smiles"].split(">>")[0].split(".")}
        final = [x for x in prods if x not in reacts]
        if len(final) != 1 or final[0] != target:
            raise SystemExit(
                f"{d['candidate']} 경로 {idx}: 목표 물질로 끝나지 않는다. "
                f"끝 생성물 {final} / 목표 {target}")

Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{d['candidate']:14s} 상위 {rec['routes_considered']}경로 → 서로 다른 반응 {len(picked)}건")
