"""관문 4 에 몇 개를 넣을 수 있는지 정하려고 조건 도구의 처리량을 잰다.

관문 4 는 ASKCOS 와 Parrot 을 거친다. 둘 다 Docker 안에서 돌아 한 반응을
처리하는 데 드는 시간이 앞의 관문들과 자릿수가 다르다. 그래서 몇 개를 넣을지를
짐작으로 정하지 않고 실제로 재서 정한다.

동시 요청 수를 바꿔 가며 재는 까닭은, 한 번에 하나씩 보내면 대기 시간이 그대로
쌓여 처리량이 도구의 실제 한계보다 낮게 나오기 때문이다.
"""
import argparse, gzip, json, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "http://localhost:9901/api/v2/condition/FP"
N_CONDITIONS = 10
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]


def survivor_reactions(limit):
    """관문 3 을 지난 경로에 나오는 고유 반응을 모은다."""
    funnel = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                        .read_text(encoding="utf-8"))
    keep = {c["물질"]: {r["경로"] for r in c["관문 3 까지 남은 경로의 차례"]}
            for c in funnel["물질별"]}
    seen = []
    for key in ORDER:
        routes = json.load(gzip.open(
            ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
            "rt", encoding="utf-8"))["routes"]
        for r in routes:
            if r["route_id"] not in keep[key]:
                continue
            for st in r["steps"]:
                rs = st.get("rsmi") or ""
                if ">>" in rs and rs not in seen:
                    seen.append(rs)
    return seen[:limit] if limit else seen


def ask(rsmi, timeout=180):
    """역합성 기록은 생성물 >> 반응물 이고 ASKCOS 는 반응물 >> 생성물 을 받는다."""
    prod, react = rsmi.split(">>", 1)
    body = json.dumps({"smiles": f"{react}>>{prod}",
                       "n_conditions": N_CONDITIONS}).encode("utf-8")
    req = urllib.request.Request(URL, data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            fh.read()
        return time.perf_counter() - t0, None
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        return time.perf_counter() - t0, type(e).__name__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=16)
    ap.add_argument("--workers", default="1,4,8")
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "throughput.json"))
    a = ap.parse_args()

    ws = [int(x) for x in a.workers.split(",")]
    pool = survivor_reactions(a.sample * len(ws))
    print(f"잴 반응 {len(pool)}건을 설정 {len(ws)}개에 나눠 쓴다")
    runs = []
    for i, w in enumerate(ws):
        # 설정마다 다른 반응을 쓴다. 같은 반응을 다시 보내면 도구가 앞서 계산한
        # 것을 돌려줄 수 있어 뒤에 잰 설정이 공짜로 빨라진다
        rxns = pool[i * a.sample:(i + 1) * a.sample]
        if not rxns:
            break
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=w) as ex:
            res = list(ex.map(ask, rxns))
        wall = time.perf_counter() - t0
        errs = [e for _, e in res if e]
        ok = [d for d, e in res if not e]
        runs.append({
            "동시 요청 수": w, "보낸 반응 수": len(rxns), "성공한 반응 수": len(ok),
            "실패한 반응 수": len(errs), "걸린 시간 초": round(wall, 1),
            "초당 반응 수": round(len(ok) / wall, 3) if wall else None,
            "반응 하나당 평균 초": round(sum(ok) / len(ok), 2) if ok else None,
            "실패 종류": sorted(set(errs)) or None,
        })
        print(f"  동시 {w:2d} -> {wall:6.1f}초, 성공 {len(ok)}/{len(rxns)}, "
              f"초당 {len(ok)/wall if wall else 0:.3f}건")

    best = max((r for r in runs if r["초당 반응 수"]),
               key=lambda r: r["초당 반응 수"], default=None)
    out = {
        "잰 것": "ASKCOS context_recommender 의 반응 조건 추천 처리량",
        "주소": URL, "조건 수": N_CONDITIONS,
        "표본을 고른 법": ("관문 3 을 지난 경로에 나오는 고유 반응을 앞에서부터. "
                       "설정마다 서로 다른 반응을 써서 앞선 실행의 계산 결과가 "
                       "뒤 실행을 공짜로 빠르게 만들지 않도록 했다"),
        "실행": runs,
        "가장 빠른 설정": best,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if best:
        print(f"가장 빠른 설정: 동시 {best['동시 요청 수']}, 초당 {best['초당 반응 수']}건")


if __name__ == "__main__":
    main()
