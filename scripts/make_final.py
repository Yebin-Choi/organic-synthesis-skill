"""제출본만 모아 `final/` 에 놓는다.

교수가 저장소를 받으면 `final/` 하나만 열어도 낼 것이 다 보여야 한다. 그래서
여기에는 **낼 것만** 둔다. 실험 코드, 모델, 중간 판, 메모는 넣지 않는다.

이 폴더는 손으로 만들지 않는다. 늘 이 스크립트로 다시 만든다. 손으로 한 번
고치면 어느 쪽이 제출본인지 알 수 없게 된다 — 보고서 판이 셋으로 늘어 헷갈린
일이 이미 있었다.

    envs/main/Scripts/python.exe scripts/make_final.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
FINAL = ROOT / "final"

# (어디서, final 안 어디로). 없으면 그 자리를 알리고 넘어간다.
FILES = [
    (ROOT / "report" / "Organic_Synthesis_report.docx",
     FINAL / "report" / "Organic_Synthesis_report.docx"),
    (ROOT / "report" / "report.md", FINAL / "report" / "report.md"),
    (ROOT / "report" / "report.gate.json", FINAL / "report" / "report.gate.json"),
    (ROOT / "report" / "report.receipt.json",
     FINAL / "report" / "report.receipt.json"),
]
TREES = [(ROOT / "skill", FINAL / "skill"),
         (ROOT / "report" / "figures", FINAL / "report" / "figures")]

GUIDE = """# 제출물

| 무엇 | 어디 |
|---|---|
| 보고서 (워드) | `report/Organic_Synthesis_report.docx` |
| 보고서 (마크다운 원본) | `report/report.md` |
| 게이트 판정 | `report/report.gate.json` |
| 생성 영수증 (모델, 토큰, 입력 해시) | `report/report.receipt.json` |
| 스킬 | `skill/` |

보고서는 사람이 쓴 것이 아니라 `skill/` 을 Solar Pro 4 에 물려 뽑은 것이다.
다시 뽑는 법은 저장소 뿌리의 `README.md` 에 있다.

이 폴더는 `scripts/make_final.py` 가 만든다. 여기 있는 파일을 직접 고치지 않는다.
"""


def main() -> int:
    if FINAL.exists():
        shutil.rmtree(FINAL)
    (FINAL / "report").mkdir(parents=True)

    missing = []
    for src, dst in FILES:
        if src.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            print(f"  넣음  {dst.relative_to(ROOT)}  ({src.stat().st_size:,} 바이트)")
        else:
            missing.append(str(src.relative_to(ROOT)))

    for src, dst in TREES:
        if src.exists():
            shutil.copytree(src, dst)
            n = sum(1 for p in dst.rglob("*") if p.is_file())
            print(f"  넣음  {dst.relative_to(ROOT)}/  (파일 {n}개)")
        else:
            missing.append(str(src.relative_to(ROOT)) + "/")

    (FINAL / "README.md").write_text(GUIDE, encoding="utf-8")
    print(f"  넣음  final/README.md")

    if missing:
        print("\n아직 없는 것:")
        for m in missing:
            print(f"  - {m}")
        print("이것을 만들고 다시 돌려라.")
        return 1
    print("\nfinal/ 을 다시 만들었다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
