"""Solar 로 돌린 SynthEx 실행 다섯 건을 한 파일로 모은다.

보고서는 이 파일만 읽는다. 각 실행 폴더의 strategies.json 과 routes.json 과
manifest.json 에서 세 가지만 센다. 전략이 몇 개 나왔는지, 그 가운데 몇 개가
경로가 되었는지, 경로가 못 된 것은 무엇에 걸렸는지다.

쓰는 법:
    envs/main/Scripts/python.exe scripts/synthex/summarize_runs.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "tools" / "synthex" / "runs"
OUT = ROOT / "results" / "route" / "synthex_solar.json"

CANDIDATES = {
    "acetaminophen": "acetaminophen2-solar",
    "celecoxib": "celecoxib-solar",
    "imatinib": "imatinib-solar",
    "lapatinib": "lapatinib-solar",
    "valsartan": "valsartan-solar",
}


def read(path: Path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(folder: Path) -> dict:
    manifest = read(folder / "manifest.json") or {}
    strategies = read(folder / "strategies.json") or {}
    routes = read(folder / "routes.json") or []

    built, failed = [], []
    for item in routes:
        if "route" in item:
            built.append({
                "전략": item.get("strategy", ""),
                "단계 수": len(item["route"]["steps"]),
                "단계": [s["description"] for s in item["route"]["steps"]],
            })
        else:
            failure = item.get("failure") or {}
            failed.append({
                "전략": item.get("strategy", ""),
                "걸린 곳": failure.get("category", ""),
                "메시지": failure.get("message", ""),
            })

    usage = manifest.get("llm_usage") or {}
    failure = manifest.get("failure") or {}
    return {
        "끝낸 단계": manifest.get("completed_stages", []),
        "마지막 상태": manifest.get("status"),
        "멈춘 단계": failure.get("stage"),
        "멈춘 까닭": failure.get("message"),
        "전략 수": len(strategies.get("strategies", [])),
        "전략 목록": strategies.get("strategies", []),
        "경로가 된 전략 수": len(built),
        "단계가 있는 경로 수": sum(1 for r in built if r["단계 수"] > 0),
        "경로": built,
        "경로가 되지 못한 전략": failed,
        "모델 호출 수": usage.get("calls"),
        "걸린 시간 (초)": manifest.get("stage_durations_seconds"),
    }


def main() -> None:
    runs = {}
    for name, folder in CANDIDATES.items():
        path = RUNS / folder
        if path.exists():
            runs[name] = summarize(path)

    built_total = sum(r["경로가 된 전략 수"] for r in runs.values())
    stepped_total = sum(r["단계가 있는 경로 수"] for r in runs.values())
    finished = [n for n, r in runs.items() if r["마지막 상태"] == "complete"]
    stopped = {n: r["멈춘 까닭"] for n, r in runs.items() if r["마지막 상태"] != "complete"}
    strategy_total = sum(r["전략 수"] for r in runs.values())
    reasons: dict[str, int] = {}
    for r in runs.values():
        for f in r["경로가 되지 못한 전략"]:
            reasons[f["걸린 곳"]] = reasons.get(f["걸린 곳"], 0) + 1

    out = {
        "stage": "route",
        "model": "synthex",
        "내부 모델": "solar-pro-4",
        "왜 Solar 인가": (
            "저자 저장소는 Gemini 한 가지만 공급자로 둔다. 강의자료는 SynthEx 안쪽 "
            "경로 추론 모델을 Solar Pro 4 로 두는 설정을 쓴다. 저자 코드는 고치지 "
            "않고 scripts/synthex/solar_client.py 를 같은 자리에 끼워 돌렸다."),
        "완성 단계": "껐다. 출발물질이 구매 가능한지는 확인되지 않는다",
        "물질 수": len(runs),
        "전략 합계": strategy_total,
        "경로가 된 전략 합계": built_total,
        "단계가 있는 경로 합계": stepped_total,
        "끝까지 간 물질": finished,
        "도중에 멈춘 물질": stopped,
        "경로가 되지 못한 까닭별 건수": reasons,
        "물질별": runs,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{OUT}  물질 {len(runs)}종  전략 {strategy_total}개  경로 {built_total}개")
    for name, r in runs.items():
        print(f"  {name}: 전략 {r['전략 수']} / 경로 {r['경로가 된 전략 수']} / "
              f"끝낸 단계 {r['끝낸 단계']}")


if __name__ == "__main__":
    main()
