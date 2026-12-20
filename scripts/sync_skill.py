"""스킬을 opencode 가 찾는 모든 자리에 같은 내용으로 둔다.

왜 이것이 필요한가. 교수가 이 저장소를 opencode 에서 연다. opencode 공식 문서가
적은 프로젝트 탐색 경로는 `.opencode/skills` 이고, `.claude/skills` 와
`.agents/skills` 는 호환 경로다. 더해 `opencode.json` 의 `skills` 로 디렉터리를
직접 가리킬 수 있다. 어느 하나에만 두면 설정이 조금만 달라도 스킬이 안 뜬다.
같은 과목의 다른 과제에서 이미 세 자리에 같은 파일을 두어 돌아간 전례가 있어,
그 구조를 그대로 따른다.

원본은 `.claude/skills/<이름>` 하나다. 파이프라인 스크립트가 전부 그 경로에서
읽으므로 원본을 옮기지 않는다. 나머지 세 자리는 이 스크립트가 복사한다. 손으로
고치면 갈라지므로 고치지 않는다.

    envs/main/Scripts/python.exe scripts/sync_skill.py
    envs/main/Scripts/python.exe scripts/sync_skill.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
NAME = "organic-synthesis-final-report"
SOURCE = ROOT / ".claude" / "skills" / NAME
# opencode 가 보는 자리들. `skill` 은 opencode.json 이 가리키는 곳이다.
COPIES = (
    ROOT / ".opencode" / "skills" / NAME,
    ROOT / ".agents" / "skills" / NAME,
    ROOT / "skill" / NAME,
)


def is_junk(path: Path, folder: Path) -> bool:
    """스킬과 상관없는 파일인지 본다.

    도구가 만든 상태 폴더(.omc 같은 점으로 시작하는 폴더)가 원본 안에 생기면
    동기화가 그것까지 제출 폴더로 옮긴다. 실제로 교수님이 볼 `skill/` 에
    플러그인 상태 파일이 들어간 적이 있다. 점으로 시작하는 이름은 전부 건너뛴다.
    """
    return any(part.startswith(".") for part in path.relative_to(folder).parts)


def fingerprint(folder: Path) -> dict:
    """폴더 안 파일마다 상대 경로와 해시. 숨은 파일은 세지 않는다."""
    out = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not is_junk(path, folder):
            out[str(path.relative_to(folder)).replace("\\", "/")] = (
                hashlib.sha256(path.read_bytes()).hexdigest())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="복사하지 않고 같은지만 본다")
    args = ap.parse_args()

    if not SOURCE.is_dir():
        print(f"원본이 없다: {SOURCE.relative_to(ROOT)}")
        return 1
    want = fingerprint(SOURCE)
    print(f"원본 {SOURCE.relative_to(ROOT)}  파일 {len(want)}개")

    bad = 0
    for dest in COPIES:
        rel = dest.relative_to(ROOT)
        if args.check:
            got = fingerprint(dest) if dest.is_dir() else {}
            if got == want:
                print(f"  같음   {rel}")
            else:
                missing = sorted(set(want) - set(got))
                differ = sorted(k for k in set(want) & set(got)
                                if want[k] != got[k])
                extra = sorted(set(got) - set(want))
                print(f"  다름   {rel}"
                      + (f" | 없는 파일 {len(missing)}" if missing else "")
                      + (f" | 내용 다름 {len(differ)}" if differ else "")
                      + (f" | 남는 파일 {len(extra)}" if extra else ""))
                bad += 1
            continue
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        # 점으로 시작하는 것은 도구가 만든 상태 폴더다. 제출물에 넣지 않는다.
        shutil.copytree(SOURCE, dest, ignore=shutil.ignore_patterns(".*"))
        print(f"  복사함 {rel}")

    if args.check and bad:
        print(f"\n{bad}곳이 원본과 다르다. sync_skill.py 를 돌린다.")
        return 1
    if args.check:
        print("\n네 자리가 모두 같다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
