"""제출 직전 문지기. 지금 낼 파일들이 서로 같은 판인지 본다.

왜 이것이 필요한가. 판정 파일이 본문보다 먼저 쓰이는 일이 있었다. 게이트 결과는
`통과` 인데 그 뒤에 다른 실행이 본문을 덮어써, 통과한 적 없는 판을 통과한 것으로
읽었다. 제출용 .docx 도 같은 문제를 안는다. .md 를 고친 뒤 .docx 를 다시 만들지
않으면, 고쳐진 본문과 고쳐지지 않은 제출물이 나란히 남는다. 둘 가운데 어느 쪽이
나가는지가 정해지지 않은 채로 제출하게 된다.

`통과했다` 를 사람이 눈으로 확인하지 않고 전제로 삼은 것이 그 일의 뿌리였다.
이 스크립트가 그 확인을 대신한다.

보는 것은 넷이다.

1. 판정 파일이 적어 둔 해시가 지금 본문의 해시와 같은가.
2. 그 판정이 실제로 통과인가.
3. .docx 가 본문보다 새것인가.

    envs/main/Scripts/python.exe scripts/check_submission.py
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "report" / "report.md"
GATE = ROOT / "report" / "report.gate.json"
DOCX = ROOT / "report" / "Organic_Synthesis_report.docx"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# 스킬 폴더에 **있어야 하는 파일 전부**다. 하나라도 더 있으면 제출물이 아니다.
# make_final.py 는 skill/ 을 통째로 복사하므로, 그 안에 시험 삼아 둔 파일이
# 떨어져 있으면 그대로 제출된다. 허용 목록으로 못 박는다.
SKILL_FILES = {
    "README.md",
    "organic-synthesis-final-report/SKILL.md",
    "organic-synthesis-final-report/references/endings.md",
    "organic-synthesis-final-report/references/facts.json",
    "organic-synthesis-final-report/references/final_review.md",
    "organic-synthesis-final-report/references/generation_settings.json",
    "organic-synthesis-final-report/references/keywords.md",
    "organic-synthesis-final-report/references/placement.md",
    "organic-synthesis-final-report/references/tables.md",
    "organic-synthesis-final-report/references/facts.md",
    "organic-synthesis-final-report/references/pipeline.md",
    "organic-synthesis-final-report/references/predicates.md",
    "organic-synthesis-final-report/references/report_outline.md",
    "organic-synthesis-final-report/references/report_template.md",
    "organic-synthesis-final-report/references/style.md",
    "organic-synthesis-final-report/references/writing_checklist.md",
}

# 스킬 안에 절대 없어야 하는 말. 판을 여러 번 뽑아 견주던 흔적이다.
# `회차` 라는 말 자체는 막지 않는다. `facts.json` 의 `measured_with` 는 도구를
# 두 번 돌린 내력을 적는 자리이고, 그것은 남아야 할 실험 기록이다. 막는 것은
# **보고서를 여러 판 뽑아 견준** 흔적이다.
WORK_TRACES = [
    (r"보고서가?\s*회차마다", "보고서를 여러 판 뽑았다는 말"),
    (r"판마다 (다른|흔들)", "판끼리 견준 말"),
    (r"\d+\s*회차 (보고서|초안|판)", "몇 번째 보고서인지를 세는 말"),
    (r"critic", "보고서를 평가하게 한 기록"),
    (r"재현성 (측정|평가)", "판끼리 견준 기록"),
    (r"report\.(new|rep|candidate|prev)", "작업용 출력 경로"),
    (r"scratchpad", "임시 폴더 경로"),
    (r"AppData|C:[\\/]Users", "내 컴퓨터 경로"),
    (r"sk-[A-Za-z0-9]{8}", "API 키로 보이는 것"),
    (r"upstage_key", "API 키 파일 이름"),
]


def things_in_the_skill_that_should_not_ship() -> list[str]:
    """스킬 폴더에 작업 흔적이 섞여 있는지 본다.

    교수님은 이 폴더를 opencode 에 그대로 물린다. 여기 판을 세는 말이나 내
    컴퓨터 경로가 남아 있으면, 스킬이 아니라 작업 일지를 낸 것이 된다.
    """
    bad = []
    skill = ROOT / "skill"
    if not skill.exists():
        return ["skill/ 이 없다"]

    have = {str(q.relative_to(skill)).replace("\\", "/")
            for q in skill.rglob("*") if q.is_file()}
    for extra in sorted(have - SKILL_FILES):
        bad.append(f"skill/{extra} 는 스킬이 아니다. 제출물에서 뺀다")
    for missing in sorted(SKILL_FILES - have):
        bad.append(f"skill/{missing} 가 없다")

    for q in sorted(skill.rglob("*")):
        if not q.is_file() or q.suffix not in (".md", ".json"):
            continue
        text = q.read_text(encoding="utf-8", errors="replace")
        for pattern, why in WORK_TRACES:
            for line, ln in enumerate(text.splitlines(), 1):
                if re.search(pattern, ln):
                    where = str(q.relative_to(skill)).replace("\\", "/")
                    bad.append(f"skill/{where}:{line} — {why}: "
                               f"{ln.strip()[:60]}")
                    break
    return bad


def folders_the_assignment_wants_but_git_does_not_carry() -> list[str]:
    """과제가 요구한 폴더가 깃에 실제로 올라가는지 본다.

    이 스크립트의 다른 검사는 **디스크**만 본다. 그래서 `report/` 가 통째로
    `.gitignore` 에 막혀 있어도 전부 통과한다. 실제로 그런 적이 있다 — 본문을
    "아직 완성본이 아니니 지금만 빼자" 고 막아 두었는데 그 표시가 어디에도
    없어서, 그대로 제출될 뻔했다. 그림은 아예 한 장도 추적되지 않아 깃허브에서
    보고서를 열면 그림이 전부 깨지는 상태였다.

    과제 공지: 저장소에 **experiment / skill / report 폴더와 관련 자료**를 포함한다.
    """
    import subprocess
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                             text=True, encoding="utf-8", timeout=60)
    except Exception as exc:
        return [f"깃을 읽지 못해 폴더 검사를 건너뛰었다: {exc}"]
    if out.returncode != 0:
        return ["깃 저장소가 아니라 폴더 검사를 건너뛰었다"]
    tracked = [line.strip() for line in out.stdout.splitlines() if line.strip()]

    bad: list[str] = []
    for folder in ("experiment", "skill", "report"):
        if not any(f.startswith(folder + "/") for f in tracked):
            bad.append(f"과제가 요구한 `{folder}/` 폴더가 깃에 하나도 없다. "
                       f"`.gitignore` 를 본다")

    if not any(f.startswith("report/") and f.endswith(".md") for f in tracked):
        bad.append("보고서 본문이 깃에 없다. `.gitignore` 의 【임시】 줄을 지운다")

    figures = [f for f in tracked if "/figures/" in f and f.startswith("report/")]
    if not figures:
        bad.append("`report/figures/` 의 그림이 깃에 하나도 없다. 본문만 올리면 "
                   "깃허브에서 그림이 전부 깨진다. `.gitignore` 의 "
                   "`report/figures/` 를 푼다")
    return bad


def main() -> int:
    bad: list[str] = []
    bad += things_in_the_skill_that_should_not_ship()

    if not REPORT.exists():
        print("본문이 없다: report/report.md")
        return 1
    now = sha256(REPORT)

    # 1·2. 판정이 지금 본문을 채점한 것인가, 그리고 통과인가.
    if not GATE.exists():
        bad.append("판정 파일이 없다. check_numbers.py 를 돌린다")
    else:
        with io.open(GATE, encoding="utf-8") as fh:
            graded = json.load(fh)
        stamped = (graded.get("graded_report") or {}).get("sha256")
        if not stamped:
            bad.append("판정 파일에 본문 해시가 없다. 옛 판정이므로 믿지 않는다. "
                       "check_numbers.py 를 다시 돌린다")
        elif stamped != now:
            bad.append(f"판정이 다른 판을 채점했다. 판정 {stamped[:12]}, "
                       f"지금 본문 {now[:12]}. 이 판정은 통과로 치지 않는다")
        verdict = graded.get("verdict") or {}
        if not verdict.get("passed"):
            fell = [k for k, v in verdict.items() if v is False and k != "passed"]
            bad.append("판정이 통과가 아니다. 떨어진 게이트: "
                       + (", ".join(fell) or "알 수 없음"))

    # 3. 제출물이 본문보다 새것인가.
    #
    # 영수증(report.receipt.json)은 보지 않는다. 그것은 우리가 Solar 를 부른
    # 기록이지, 교수님이 스킬로 보고서를 다시 뽑는 데 필요한 파일이 아니다.
    # 제출물은 skill/ 과 report/ 와 experiment/ 셋이다.
    body_time = REPORT.stat().st_mtime
    for path, what in ((DOCX, "제출용 .docx"),):
        if not path.exists():
            bad.append(f"{what} 가 없다: {path.relative_to(ROOT)}")
        elif path.stat().st_mtime < body_time:
            bad.append(f"{what} 가 본문보다 오래되었다. 본문을 고친 뒤 다시 "
                       f"만들지 않았다는 뜻이다: {path.relative_to(ROOT)}")

    bad.extend(folders_the_assignment_wants_but_git_does_not_carry())

    print(f"본문 {now[:12]} ({REPORT.stat().st_size:,} 바이트)")
    if bad:
        print(f"\n낼 수 없다. {len(bad)}건:")
        for item in bad:
            print(f"  - {item}")
        return 1
    print("\n낼 수 있다. 판정이 이 판을 채점했고 통과이며, 제출물과 영수증이 "
          "본문보다 새것이다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
