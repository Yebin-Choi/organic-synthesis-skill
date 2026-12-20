"""ASKCOS v2 context_recommender 질의. 반응 하나마다 조건 후보를 받는다.

n_conditions는 10으로 고정한다. 작은 값에서는 점수 상위 후보가 반환되지 않는 것이
설치 검증에서 실측됐다 (강의자료의 top-1이 3개 질의에서 누락). 보고서에는 상위 3개만 싣는다.
이 값은 운영자 파라미터이므로 레코드에 남긴다.
"""
import argparse, glob, json, time, urllib.request
from pathlib import Path

URL = "http://localhost:9901/api/v2/condition/FP"
N_CONDITIONS = 10

def query(rxn, timeout=120):
    body = json.dumps({"smiles": rxn, "n_conditions": N_CONDITIONS}).encode("utf-8")
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        out = json.loads(resp.read().decode("utf-8"))
    return out, time.time() - t0

P = argparse.ArgumentParser(); P.add_argument("--out", required=True); a = P.parse_args()

rows, failures = [], 0
targets = []
for f in sorted(glob.glob("experiment/*/raw/reactions.json")):
    d = json.load(open(f, encoding="utf-8"))
    targets += d["reactions"]

for i, m in enumerate(targets, 1):
    try:
        out, dt = query(m["reaction_smiles"])
        cands = []
        for c in (out if isinstance(out, list) else [])[:N_CONDITIONS]:
            cands.append({"temperature": c.get("temperature"), "score": c.get("score"),
                          "agents": [{"name": g.get("smi_or_name"), "role": g.get("role")}
                                     for g in (c.get("agents") or [])]})
        rows.append({"candidate": m["candidate"], "route_rank": m["route_rank"], "depth": m["depth"],
                     "reaction_smiles": m["reaction_smiles"], "n_returned": len(cands),
                     "seconds": round(dt, 2), "conditions": cands, "status": "ok"})
        print(f"  [{i}/{len(targets)}] {m['candidate']:14s} {len(cands)}개 조건  {dt:.1f}s", flush=True)
    except Exception as e:
        failures += 1
        rows.append({"candidate": m["candidate"], "route_rank": m["route_rank"], "depth": m["depth"],
                     "reaction_smiles": m["reaction_smiles"], "status": "failed",
                     "error_category": e.__class__.__name__, "error_message": str(e)[:300]})
        print(f"  [{i}/{len(targets)}] {m['candidate']:14s} 실패 {e.__class__.__name__}", flush=True)

rec = {"model": "askcos_v2_context_recommender_FP", "stage": "condition",
       "endpoint": URL,
       "operator_parameters": {"n_conditions": N_CONDITIONS,
                               "note": "작은 값에서 점수 상위 후보가 누락되는 것이 실측됐다. 보고는 상위 3개."},
       "n_reactions": len(targets), "n_failed": failures,
       "status": "ok" if failures == 0 else ("failed" if failures == len(targets) else "ok"),
       "reportable": failures < len(targets),
       "attribution": "none" if failures == 0 else "model",
       "rows": rows}
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"완료: {len(targets)}건 중 실패 {failures}건")
