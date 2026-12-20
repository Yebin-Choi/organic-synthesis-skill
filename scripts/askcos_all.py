"""관문 3 을 지난 경로의 모든 반응에 ASKCOS 조건을 붙인다.

askcos_run.py 는 관문을 지난 경로만 다루던 시절의 입력(experiment/*/raw/reactions.json)
을 읽는다. 전수 경로를 걸러야 하므로 관문 3 을 지난 경로에서 반응을 모은다.

동시 요청 수 8 은 실측으로 정했다. 하나씩 보내면 초당 2.3건, 8개씩 보내면
초당 6.3건이다. 근거는 experiment/route/throughput.json 에 있다.

역합성 기록은 생성물 >> 반응물 이고 ASKCOS 는 반응물 >> 생성물 을 받는다.
"""
import argparse, gzip, json, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "http://localhost:9901/api/v2/condition/FP"
N_CONDITIONS = 10
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]


def targets():
    funnel = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                        .read_text(encoding="utf-8"))
    keep = {c["물질"]: {r["경로"] for r in c["관문 3 까지 남은 경로의 차례"]}
            for c in funnel["물질별"]}
    out, seen = [], set()
    for key in ORDER:
        for r in json.load(gzip.open(
                ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
                "rt", encoding="utf-8"))["routes"]:
            if r["route_id"] not in keep[key]:
                continue
            for st in r["steps"]:
                rs = st.get("rsmi") or ""
                if ">>" in rs and rs not in seen:
                    seen.add(rs)
                    out.append({"candidate": key, "retro_smiles": rs})
    return out


def query(m):
    prod, react = m["retro_smiles"].split(">>", 1)
    fwd = f"{react}>>{prod}"
    body = json.dumps({"smiles": fwd, "n_conditions": N_CONDITIONS}).encode("utf-8")
    req = urllib.request.Request(URL, data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=300) as fh:
            out = json.loads(fh.read().decode("utf-8"))
        dt = time.perf_counter() - t0
        rows = out if isinstance(out, list) else (out.get("result") or [])
        cands = [{"temperature": c.get("temperature"), "score": c.get("score"),
                  "agents": [{"name": g.get("smi_or_name"), "role": g.get("role")}
                             for g in (c.get("agents") or [])]}
                 for c in rows[:N_CONDITIONS]]
        return {**m, "reaction_smiles": fwd, "n_returned": len(cands),
                "seconds": round(dt, 2), "conditions": cands, "status": "ok"}
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as e:
        return {**m, "reaction_smiles": fwd, "status": "failed",
                "error_category": type(e).__name__, "error_message": str(e)[:300]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=str(ROOT / "experiment" / "condition" / "askcos_all.json"))
    a = ap.parse_args()

    ms = targets()
    print(f"반응 {len(ms)}건, 동시 {a.workers}")
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        rows = list(ex.map(query, ms))
    wall = time.perf_counter() - t0
    failed = [r for r in rows if r["status"] != "ok"]
    empty = [r for r in rows if r["status"] == "ok" and r["n_returned"] == 0]
    rec = {
        "model": "askcos_v2_context_recommender_FP", "stage": "condition",
        "endpoint": URL,
        "입력을 고른 법": "관문 3 을 지난 경로에 나오는 고유 반응 전부",
        "operator_parameters": {
            "n_conditions": N_CONDITIONS, "workers": a.workers,
            "note": ("조건 수가 작으면 점수 상위 후보가 빠지는 것이 실측됐다. "
                     "동시 요청 수 8 은 처리량 실측으로 정했다")},
        "n_reactions": len(ms), "n_failed": len(failed),
        "조건이 하나도 안 나온 반응 수": len(empty),
        "걸린 시간 초": round(wall, 1),
        "초당 반응 수": round(len(ms) / wall, 2) if wall else None,
        "status": "ok" if len(failed) < len(ms) else "failed",
        "reportable": len(failed) < len(ms),
        "attribution": "none" if not failed else "model",
        "rows": rows,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"완료 {len(ms)}건, 실패 {len(failed)}건, 조건 0개 {len(empty)}건, {wall:.1f}초")


if __name__ == "__main__":
    main()
