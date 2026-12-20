"""AiZynthFinder 단일 후보 탐색. 선언된 예산을 기록하고, 예산 소진 여부를 함께 남긴다.

예산을 크게 잡고 '도달했는가'를 기록하는 이유: 예산이 결과를 정했다면 그 실패는
약물 측면이 아니라 운영자 파라미터 측면이다. 그 구분이 보고서의 중심 축이므로
한도값과 도달 여부를 레코드에 넣는다.
"""
import argparse, json, os, sys, time, traceback
from pathlib import Path

P = argparse.ArgumentParser()
P.add_argument("--key", required=True)
P.add_argument("--smiles", required=True)
P.add_argument("--config", required=True)
P.add_argument("--out", required=True)
P.add_argument("--iteration-limit", type=int, default=10000)
P.add_argument("--time-limit", type=int, default=3600)
P.add_argument("--max-transforms", type=int, default=6)
a = P.parse_args()

rec = {
    "model": "aizynthfinder", "stage": "route", "candidate": a.key,
    "status": None, "error_category": None, "error_message": None,
    "attribution": None, "blocked_by": None, "reportable": False,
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
    rec["effective_budget"] = {k: getattr(s, k, None) for k in
                               ("iteration_limit", "time_limit", "max_transforms", "return_first")}

    finder.stock.select("zinc")
    finder.expansion_policy.select("uspto")
    try:
        finder.filter_policy.select("uspto")
        rec["filter_policy"] = "uspto"
    except Exception as e:
        rec["filter_policy"] = f"unavailable: {e.__class__.__name__}"

    finder.target_smiles = a.smiles
    finder.tree_search()
    finder.build_routes()
    stats = finder.extract_statistics()
    rec["statistics"] = {k: (v if isinstance(v, (int, float, bool, str, type(None))) else str(v))
                         for k, v in stats.items()}

    solved = int(stats.get("number_of_solved_routes", 0) or 0)
    # iterations는 statistics 최상위가 아니라 statistics["profiling"] 안에 있다 (4.4.1 실측).
    # 최상위에서 찾으면 None이 되어 소진 판정이 항상 False가 된다.
    prof = stats.get("profiling")
    if isinstance(prof, str):
        import ast as _ast
        try: prof = _ast.literal_eval(prof)
        except Exception: prof = {}
    iters = (prof or {}).get("iterations") if isinstance(prof, dict) else None
    rec["iterations_used"] = iters
    rec["budget_exhausted"] = bool(iters is not None and iters >= a.iteration_limit)
    rec["time_exhausted"] = bool(time.time() - t0 >= a.time_limit * 0.98)

    routes = []
    for i, d in enumerate(finder.routes.dicts or []):
        if i >= 10:
            break
        routes.append(d)
    rec["routes_top10"] = routes

    # 4.4.1 statistics에는 target_in_original_stock 키가 없다 (실측). 재고 여부는 직접 묻는다.
    try:
        target_in_stock = bool(finder.stock(finder.target_mol))
    except Exception:
        target_in_stock = False
    rec["target_in_stock"] = target_in_stock
    if target_in_stock:
        rec["status"] = "not_applicable"
        rec["error_category"] = "target_in_stock"
        rec["attribution"] = "none"
        rec["error_message"] = "타깃이 재고에 있어 역합성 탐색이 성립하지 않는다 (대조군)"
    elif solved > 0:
        rec["status"] = "ok"
        rec["attribution"] = "none"
        rec["reportable"] = True
    else:
        rec["status"] = "failed"
        rec["error_category"] = "no_solved_route"
        # 예산이 결과를 정했는지가 귀속을 가른다
        if rec["budget_exhausted"] or rec["time_exhausted"]:
            rec["attribution"] = "operator_parameter"
            rec["error_message"] = ("선언된 예산을 소진하고 solved route 0건. "
                                    "예산 사다리로 민감도를 측정해야 약물 측면 진술이 가능하다")
        else:
            rec["attribution"] = "drug"
            rec["error_message"] = ("예산을 소진하지 않고 탐색이 종료되며 solved route 0건. "
                                    "탐색 트리 난이도에 대한 약물 측면 진술")
except Exception as e:
    rec["status"] = "failed"
    rec["error_category"] = e.__class__.__name__
    rec["error_message"] = str(e)[:500]
    rec["attribution"] = "model"
    rec["traceback"] = traceback.format_exc()[-2000:]

rec["wall_seconds"] = round(time.time() - t0, 2)
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[{a.key}] status={rec['status']} attribution={rec['attribution']} "
      f"wall={rec['wall_seconds']}s solved={rec.get('statistics',{}).get('number_of_solved_routes')}")
