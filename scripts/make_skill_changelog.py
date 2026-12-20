"""스킬을 언제 무엇 때문에 고쳤는지의 기록을 git 이력에서 뽑는다.

왜 이것이 필요한가. 스킬을 여러 차례 고쳤다. 고친 까닭은 거의 모두 보고서가
무엇인가를 틀리게 썼기 때문이고, 그 틀린 것이 무엇이었는지는 커밋 글에만 남아
있다. 채점 항목에 재현성이 있으므로, 스킬이 어떤 문제를 보고 어떻게 바뀌었는지가
한 자리에 모여 있어야 한다. 사람이 손으로 적으면 곧 낡으므로 이력에서 뽑는다.

    envs/main/Scripts/python.exe scripts/make_skill_changelog.py
"""
from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "experiment" / "스킬_수정_기록.md"

# 스킬이 거쳐 온 두 이름. 가운데에 폴더 이름을 바꾼 적이 있다.
SKILL_PATHS = (
    ".claude/skills/organic-synthesis-final-report",
    ".claude/skills/retrosynthesis-route-report",
    "skill",
)


def git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True)
    return out.stdout.decode("utf-8", "replace")


def commits() -> list[dict]:
    raw = git("log", "--format=%H%x1f%ad%x1f%s%x1f%b%x1e",
              "--date=format:%Y-%m-%d %H:%M", "--", *SKILL_PATHS)
    rows = []
    for chunk in raw.split("\x1e"):
        chunk = chunk.strip("\n")
        if not chunk:
            continue
        parts = chunk.split("\x1f")
        if len(parts) < 3:
            continue
        sha, when, subject = parts[0], parts[1], parts[2]
        body = parts[3] if len(parts) > 3 else ""
        body = "\n".join(
            line for line in body.splitlines()
            if not line.startswith("Co-Authored-By:")).strip()
        stat = git("show", "--stat", "--format=", sha, "--", *SKILL_PATHS)
        files = [line.strip().split("|")[0].strip()
                 for line in stat.splitlines() if "|" in line]
        rows.append({"sha": sha[:7], "when": when, "subject": subject,
                     "body": body, "files": files})
    return rows


def main() -> int:
    rows = commits()
    rows.reverse()  # 오래된 것부터
    w: list[str] = []
    w.append("# 스킬 수정 기록")
    w.append("")
    w.append("이 파일은 `scripts/make_skill_changelog.py` 가 git 이력에서 뽑는다. "
             "손으로 고치지 않는다.")
    w.append("")
    w.append(f"스킬을 고친 횟수: **{len(rows)}회**")
    w.append("")
    w.append("고친 까닭은 거의 모두 보고서가 무엇인가를 틀리게 썼기 때문이다. "
             "보고서 본문은 손으로 고치지 않고, 스킬의 프롬프트를 고쳐 Solar Pro 4 "
             "로 다시 뽑는다. 그래야 같은 스킬을 받은 사람이 같은 보고서를 얻는다.")
    w.append("")
    w.append("| # | 언제 | 무엇을 고쳤나 | 건드린 파일 |")
    w.append("|---|---|---|---|")
    for i, r in enumerate(rows, start=1):
        names = ", ".join(sorted({Path(f).name for f in r["files"]})) or "-"
        w.append(f"| {i} | {r['when']} | {r['subject']} | {names} |")
    w.append("")
    w.append("---")
    w.append("")
    for i, r in enumerate(rows, start=1):
        w.append(f"## {i}. {r['subject']}")
        w.append("")
        w.append(f"`{r['sha']}` · {r['when']}")
        w.append("")
        if r["body"]:
            w.append(r["body"])
            w.append("")
        if r["files"]:
            w.append("건드린 파일:")
            for f in sorted(set(r["files"])):
                w.append(f"- `{f}`")
            w.append("")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(w) + "\n")
    print(f"{OUT.relative_to(ROOT)}  {OUT.stat().st_size:,} 글자  {len(rows)}회분")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
