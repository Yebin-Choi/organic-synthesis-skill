"""AiZynthFinder 전수 경로 추출.

왜 따로 두는가: aizynth_run.py 는 기본 설정으로 돌아 routes_top10 만 남긴다.
AiZynthFinder 4.4.1 의 post_processing 기본값이 all_routes=False, max_routes=25 라서
(envs/aizynth/.../aizynthfinder/context/config.py) number_of_solved_routes 가 수천이어도
build_routes() 가 실제로 꺼내 주는 경로 객체는 25개가 상한이다. 그 상한을 풀어
풀린 경로를 전부 꺼내는 것이 이 스크립트의 일이다.

경로를 전부 들고 있으면 메모리가 커서 결과는 gzip 으로 쓴다.
"""
import argparse, gzip, json, time, traceback
from pathlib import Path

P = argparse.ArgumentParser()
P.add_argument("--key", required=True)
P.add_argument("--smiles", required=True)
P.add_argument("--config", required=True)
P.add_argument("--out", required=True)
P.add_argument("--iteration-limit", type=int, default=10000)
P.add_argument("--time-limit", type=int, default=3600)
P.add_argument("--max-transforms", type=int, default=6)
P.add_argument("--max-routes", type=int, default=100000)
a = P.parse_args()

rec = {
    "model": "aizynthfinder", "stage": "route_all", "candidate": a.key,
    "status": None, "error_category": None, "error_message": None,
    "artifact": a.out,
    "declared_budget": {"iteration_limit": a.iteration_limit,
                        "time_limit_s": a.time_limit,
                        "max_transforms": a.max_transforms},
}
t0 = time.time()
try:
    from aizynthfinder.aizynthfinder import AiZynthFinder
    import aizynthfinder
    rec["model_version"] = getattr(aizynthfinder, "__version__", "unknown")

    finder = AiZynthFinder(configfile=a.config)
    s = finder.config.search
    for attr, val in (("iteration_limit", a.iteration_limit),
                      ("time_limit", a.time_limit),
                      ("max_transforms", a.max_transforms),
                      ("return_first", False)):
        if hasattr(s, attr):
            setattr(s, attr, val)

    # 여기가 이 스크립트의 핵심. 기본값을 그대로 두면 25개에서 잘린다.
    pp = finder.config.post_processing
    pp_defaults = {k: getattr(pp, k, None) for k in ("all_routes", "max_routes", "min_routes")}
    pp.all_routes = True
    pp.max_routes = a.max_routes
    pp.min_routes = 1
    rec["post_processing_defaults"] = pp_defaults
    rec["post_processing_used"] = {k: getattr(pp, k, None)
                                   for k in ("all_routes", "max_routes", "min_routes")}

    finder.stock.select("zinc")
    finder.expansion_policy.select("uspto")
    try:
        finder.filter_policy.select("uspto")
        rec["filter_policy"] = "uspto"
    except Exception as e:
        rec["filter_policy"] = f"unavailable: {e.__class__.__name__}"

    finder.target_smiles = a.smiles
    finder.tree_search()
    t_search = time.time() - t0
    finder.build_routes()
    stats = finder.extract_statistics()
    rec["statistics"] = {k: (v if isinstance(v, (int, float, bool, str, type(None))) else str(v))
                         for k, v in stats.items()}
    rec["solved_routes_reported"] = int(stats.get("number_of_solved_routes", 0) or 0)

    def walk(node, steps, leaves):
        """경로 트리를 돌며 반응 단계와 잎 구조를 모은다.

        잎은 자식이 없는 mol 노드다. 역합성 트리에서 뿌리는 목표 물질이고
        잎이 출발물질이므로, 출발물질을 세려면 자식 유무로 갈라야 한다.
        """
        if not isinstance(node, dict):
            return
        kids = node.get("children") or []
        if node.get("type") == "mol" and not kids:
            smi = node.get("smiles")
            if smi:
                leaves.append({"smiles": smi, "in_stock": bool(node.get("in_stock"))})
        if node.get("type") == "reaction":
            md = node.get("metadata") or {}
            steps.append({
                "rsmi": md.get("mapped_reaction_smiles") or node.get("smiles"),
                "template_hash": md.get("template_hash"),
                "policy_probability": md.get("policy_probability"),
                "classification": md.get("classification"),
            })
        for ch in kids:
            walk(ch, steps, leaves)

    routes = []
    uniq_rxn = set()
    for i, d in enumerate(finder.routes.dicts or []):
        steps, leaves = [], []
        walk(d, steps, leaves)
        for st in steps:
            if st.get("rsmi"):
                uniq_rxn.add(st["rsmi"])
        routes.append({
            "route_id": f"{a.key}-R{i:05d}",
            "n_steps": len(steps),
            "steps": steps,
            "starting_materials": sorted({m["smiles"] for m in leaves}),
            "leaves_total": len(leaves),
            "leaves_in_stock": sum(1 for m in leaves if m["in_stock"]),
            "all_leaves_in_stock": bool(leaves) and all(m["in_stock"] for m in leaves),
        })

    scores = []
    try:
        for sc in finder.routes.scores or []:
            scores.append({k: (v if isinstance(v, (int, float)) else str(v))
                           for k, v in dict(sc).items()})
    except Exception:
        pass
    if len(scores) == len(routes):
        for r, sc in zip(routes, scores):
            r["scores"] = sc

    rec["routes_built"] = len(routes)
    rec["unique_reactions"] = len(uniq_rxn)
    rec["steps_min"] = min((r["n_steps"] for r in routes), default=None)
    rec["steps_max"] = max((r["n_steps"] for r in routes), default=None)
    rec["search_seconds"] = round(t_search, 2)
    rec["routes"] = routes
    rec["status"] = "ok" if routes else "failed"
    if not routes:
        rec["error_category"] = "no_route_built"
except Exception as e:
    rec["status"] = "failed"
    rec["error_category"] = e.__class__.__name__
    rec["error_message"] = str(e)[:500]
    rec["traceback"] = traceback.format_exc()[-2000:]

rec["wall_seconds"] = round(time.time() - t0, 2)
out = Path(a.out)
out.parent.mkdir(parents=True, exist_ok=True)
with gzip.open(out, "wt", encoding="utf-8") as fh:
    json.dump(rec, fh, ensure_ascii=False)
print(f"[{a.key}] status={rec['status']} routes={rec.get('routes_built')} "
      f"uniq_rxn={rec.get('unique_reactions')} steps={rec.get('steps_min')}-{rec.get('steps_max')} "
      f"wall={rec['wall_seconds']}s")
