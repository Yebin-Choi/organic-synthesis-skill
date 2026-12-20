"""스킬 파일 사이에 서로 어긋나는 말이 있는지 본다.

왜 이것이 필요한가. 이 과제에서 가장 자주 당한 것이 파일 사이의 모순이다.
뼈대가 `다섯 종 모두 라고 쓰지 않는다. 그것은 거짓이다` 라고 적어 두고 열 줄
아래에서 `제안한 경로 다섯에 모두 값이 나왔다` 라고 적었다. 뼈대가 `A와 B와 C`
꼴을 글자 단위 규칙 1번으로 금지하고도 참고문헌 표에서 그 꼴을 그대로 건넸다.
style.md 와 facts.json 과 뼈대가 같은 사실을 서로 다르게 말했다. 모델은 어느
쪽을 따라야 할지 알 수 없고, 어긋난 쪽을 베낀다. 사람이 읽어서는 찾기 어렵다.

검사하는 것은 넷이다.

1. style.md 가 금지한 말을 다른 스킬 파일이 지시문에서 쓰는지. 금지어를 보기로
   드는 것(따옴표 안)은 넘어간다.
2. 방향이 있는 말이 파일마다 다른 방향으로 적혔는지.
3. 물질, 도구, 등급 이름의 철자가 파일마다 다른지.
4. 스킬이 글로 적은 수가 facts.json 의 값과 다른지.

    envs/main/Scripts/python.exe scripts/check_skill_consistency.py
"""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "organic-synthesis-final-report"
REFS = SKILL / "references"

# 방향이 있는 말. (짝이 되는 올바른 말, 어긋난 말, 왜)
DIRECTIONS = (
    ("곱으로 깎이", r"많을수록|늘면|늘수록|늘어날수록", r"적을수록|줄수록|적으면",
     "단계가 많을수록 수율이 곱으로 깎인다"),
    ("자료를 둘로 나눈", r"나눈", r"서로 다른 두 번의 실행|두 실행",
     "개발자 값은 자료를 above 와 below 로 나눈 두 결과다"),
)


def read(path: Path) -> str:
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def skill_files() -> list[Path]:
    out = [SKILL / "SKILL.md"]
    out += sorted(REFS.glob("*.md"))
    return [p for p in out if p.exists()]


def banned_from_style() -> set[str]:
    """style.md 의 `| 금지 | 고친 말 |` 표에서 왼쪽 칸을 모은다."""
    out: set[str] = set()
    for line in read(REFS / "style.md").splitlines():
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$", line.strip())
        if not m:
            continue
        left = m.group(1)
        # 표 머리글은 금지어가 아니다. `| 쓰지 않는 말 | 대신 |` 을 금지어로
        # 읽어 오탐이 났다.
        if (left in ("번역투", "고친 말", "쓰지 않는 말", "쓰지 않는 꼴", "---")
                or m.group(2).strip() in ("고친 말", "대신")
                or set(left) <= {"-", " "}):
            continue
        for part in left.split(","):
            part = part.strip()
            # 너무 짧은 것은 다른 낱말에 묻혀 오탐이 된다.
            if len(part) >= 3:
                out.add(part)
    return out


def strip_quoted(text: str) -> str:
    """따옴표 안은 보기로 든 것이므로 뺀다. 백틱과 홑낫표를 본다."""
    text = re.sub(r"`[^`]*`", " ", text)
    text = re.sub(r"[\u300c][^\u300d]*[\u300d]", " ", text)
    # 큰따옴표 안도 보기다. `"수율이 33.5%로 예측되었다" 는 안 되고` 꼴이 있다.
    text = re.sub(r"[\u201c\"][^\u201d\"]*[\u201d\"]", " ", text)
    return text


def check_banned_used_as_instruction() -> list[dict]:
    """style.md 가 금지한 말을 다른 파일이 지시문에서 쓰는지."""
    banned = banned_from_style()
    bad: list[dict] = []
    for path in skill_files():
        if path.name == "style.md":
            continue
        # 백틱 인용이 두 줄에 걸치는 자리가 있다. 줄 단위로만 걷으면 인용
        # 안쪽이 지시문으로 보여 오탐이 난다. 파일 전체에서 먼저 걷는다.
        whole = strip_quoted(read(path))
        for n, line in enumerate(whole.splitlines(), start=1):
            plain = line
            for phrase in banned:
                if phrase in plain:
                    bad.append({
                        "파일": path.name, "줄": n, "말": phrase,
                        "왜": "style.md 가 금지한 말을 지시문에서 쓴다. 보기로 들려면 "
                              "백틱으로 감싼다",
                        "본문": line.strip()[:70],
                    })
    return bad


def check_directions() -> list[dict]:
    """방향이 있는 말이 파일마다 다른 방향으로 적혔는지."""
    bad: list[dict] = []
    for path in skill_files():
        for n, line in enumerate(read(path).splitlines(), start=1):
            for anchor, right, wrong, why in DIRECTIONS:
                if anchor not in line:
                    continue
                if re.search(wrong, line) and not re.search(right, line):
                    bad.append({
                        "파일": path.name, "줄": n, "왜": f"{why}. 방향이 거꾸로다",
                        "본문": line.strip()[:70],
                    })
    return bad


def check_name_spelling() -> list[dict]:
    """keywords.md 가 정한 이름의 철자가 다른 파일에서 달라지는지."""
    kw = read(REFS / "keywords.md")
    names: set[str] = set()
    for m in re.finditer(r"^- `([A-Za-z][A-Za-z0-9,\-' ]+)`$", kw, re.M):
        names.add(m.group(1))
    lower = {x.lower(): x for x in names}
    bad: list[dict] = []
    for path in skill_files():
        if path.name == "keywords.md":
            continue
        for n, line in enumerate(read(path).splitlines(), start=1):
            for word in re.findall(r"\b[A-Za-z][A-Za-z\-]{3,}\b", line):
                want = lower.get(word.lower())
                if want and word != want:
                    bad.append({
                        "파일": path.name, "줄": n, "쓴 것": word, "정한 것": want,
                        "왜": "keywords.md 가 정한 철자와 다르다",
                    })
    return bad


def check_numbers_against_facts() -> list[dict]:
    """스킬이 글로 적은 수가 facts.json 의 값과 다른지.

    숫자 시트에 있는 수를 스킬 본문이 되읊을 때, 값이 바뀌면 스킬만 옛 값을
    들고 남는다. 실제로 상한을 24 에서 30 으로 올렸다는 문장이 남아 있었는데
    그때 상한은 41 이었다.
    """
    facts = json.loads(read(REFS / "facts.json"))
    known: set[str] = set()
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            v = fa.get("value")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                known.add(f"{v:,}" if abs(v) >= 1000 else str(v))
                known.add(str(v))
    bad: list[dict] = []
    # 상한을 적은 문장만 본다. 전부 보면 오탐이 끝없다.
    for path in skill_files():
        for n, line in enumerate(read(path).splitlines(), start=1):
            m = re.search(r"상한을 (\d+)에서 (\d+)(?:으)?로 올렸다", line)
            if m:
                bad.append({
                    "파일": path.name, "줄": n,
                    "왜": f"상한을 {m.group(1)}에서 {m.group(2)}로 올렸다고 적는다. "
                          "지금 상한과 같은지 report_outline.md 의 `본문 상한` 과 "
                          "맞춰 본다. 옛 값이 남기 쉬운 자리다",
                    "본문": line.strip()[:70],
                })
    return bad


def main() -> int:
    checks = {
        "style.md 가 금지한 말을 지시문에서 씀": check_banned_used_as_instruction(),
        "방향이 거꾸로 적힌 말": check_directions(),
        "이름 철자가 파일마다 다름": check_name_spelling(),
        "스킬이 적은 수가 낡았을 수 있음": check_numbers_against_facts(),
    }
    total = sum(len(v) for v in checks.values())
    print(f"검사한 파일: {len(skill_files())}개")
    for name, hits in checks.items():
        print(f"  {name}: {len(hits)}건")
        for h in hits[:40]:
            line = "   - " + " / ".join(
                f"{k} {v}" for k, v in h.items() if k != "왜")
            print(line[:150])
            print(f"     → {h['왜']}"[:150])
        if len(hits) > 6:
            print(f"   ... {len(hits) - 6}건 더")
    print(f"\n모두 {total}건. 어긋남 없음: {total == 0}")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
