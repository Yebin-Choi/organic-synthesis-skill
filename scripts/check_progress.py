"""도는 판이 제대로 가고 있는지 밖에서 본다.

한 판이 10분에서 20분을 넘긴다. 그동안 밖에서는 멈춘 것인지 도는 것인지 알 길이
없었다 — 생성기의 출력을 파이프로 받으면 버퍼에 고여 끝날 때까지 한 줄도 나오지
않기 때문이다. 그래서 생성기가 턴마다 `<판>.progress.json` 에 지금 어디쯤인지를
적고, 이 스크립트가 그것을 읽어 판정한다.

    python scripts/check_progress.py            # 가장 최근 판
    python scripts/check_progress.py base6      # 판을 골라서

판정은 셋이다.

- **돈다** — 진행 파일이 최근에 갱신됐다.
- **느리다** — 20분을 넘었지만 아직 갱신되고 있다. 고쳐쓰기를 거듭하는 중이다.
- **멈춘 것 같다** — 갱신이 끊긴 지 오래다. 한 호출의 시간 제한보다 오래 조용하면
  모델이 답을 안 주거나 프로세스가 죽은 것이다.

끝난 판은 `run_and_report.py <판> --grade-only` 로 읽는다.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "report"

SLOW_AFTER = 20 * 60
# 한 호출의 시간 제한보다 넉넉히 길게 잡는다. 생각을 오래 하는 설정에서는 한 턴이
# 몇 분씩 걸리므로, 조금 조용하다고 죽었다고 말하면 헛경보가 된다.
SILENT_MEANS_STUCK = 15 * 60


def newest() -> str | None:
    found = sorted(REPORTS.glob("*.progress.json"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    return found[0].name[: -len(".progress.json")] if found else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", help="판 이름. 없으면 가장 최근 것")
    args = ap.parse_args()

    name = args.name or newest()
    if not name:
        print("진행 파일이 없다. 아직 아무 판도 돌지 않았거나, 생성기가 "
              "심장 박동을 적기 전 판들이다")
        return 1

    where = REPORTS / f"{name}.progress.json"
    if not where.exists():
        # 심장 박동을 넣기 전에 시작한 판이거나, 아직 첫 턴을 못 마친 판이다.
        # 그래도 초안 파일이 자라고 있으면 도는 것이다. 그것만으로도 멈췄는지는
        # 가릴 수 있다.
        draft = REPORTS / f"{name}.md"
        if not draft.exists():
            print(f"{name}: 진행 파일도 초안도 없다. 아직 첫 답을 기다리는 중이거나 "
                  f"시작하지 못한 것이다")
            return 1
        quiet = time.time() - draft.stat().st_mtime
        receipt = REPORTS / f"{name}.receipt.json"
        if receipt.exists() and receipt.stat().st_mtime >= draft.stat().st_mtime:
            state = "끝났다"
        elif quiet > SILENT_MEANS_STUCK:
            state = f"멈춘 것 같다 — {quiet/60:.0f}분째 초안이 그대로다"
        else:
            state = "돈다"
        print()
        print(f"  {name}:  {state}   (진행 파일이 없어 초안의 수정 시각으로만 본다)")
        print(f"  {draft.name} {draft.stat().st_size:,} 바이트, "
              f"{quiet/60:.1f}분 전에 바뀜")
        print()
        return 0

    state = json.loads(where.read_text(encoding="utf-8"))
    quiet = time.time() - where.stat().st_mtime
    spent = state.get("흐른초", 0)

    if quiet > SILENT_MEANS_STUCK:
        verdict = f"멈춘 것 같다 — {quiet/60:.0f}분째 조용하다"
    elif spent > SLOW_AFTER:
        verdict = f"느리다 — {spent/60:.0f}분째지만 아직 돈다"
    else:
        verdict = "돈다"

    receipt = REPORTS / f"{name}.receipt.json"
    if receipt.exists() and receipt.stat().st_mtime >= where.stat().st_mtime:
        verdict = "끝났다 — `run_and_report.py %s --grade-only` 로 읽어라" % name

    print()
    print(f"  {name}:  {verdict}")
    print(f"  {state.get('단계', '?')}   {spent/60:.1f}분   "
          f"고쳐쓰기 {state.get('고쳐쓰기', '?')}번   "
          f"본문 {state.get('본문글자', 0):,}자")
    if state.get("걸린게이트") is not None:
        print(f"  마지막 판정: 게이트 {state['걸린게이트']}개 걸림   "
              f"멈춘 이유 {state.get('멈춘이유')}")
        for key in state.get("걸린것") or []:
            print(f"     - {key}")
    print(f"  마지막으로 적은 때 {state.get('적은 때')}  "
          f"({quiet/60:.1f}분 전)")

    draft = REPORTS / f"{name}.md"
    if draft.exists():
        print(f"  {draft.name} 은 지금 {draft.stat().st_size:,} 바이트다")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
