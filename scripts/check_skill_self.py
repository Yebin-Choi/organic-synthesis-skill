"""스킬 폴더가 스스로 금지한 표현을 쓰고 있지 않은지 본다.

구성 파일이 "이렇게 쓰지 마라" 고 하면서 그 표현을 쓰면, 모델은 지시를 읽고
그 문구를 그대로 베낀다. 실제로 report_outline.md 가 "~라고 판단되면" 을 쓰고
있었고, 보고서에 그대로 나왔다. 사람이 읽어서는 잘 안 보인다.

금지 표현 표 자체와, "나쁨:" 으로 시작하는 보기 줄은 건너뛴다. 거기는 쓰지
말라는 것을 보여 주는 자리다.

규칙을 적으려면 그 표현을 한 번은 적어야 한다. `깔리다` 를 쓰지 않는다 처럼
따옴표 안에 넣어 금지하는 줄은 그 표현을 쓴 것이 아니라 가리킨 것이므로
건너뛴다. 가리킨 것과 쓴 것을 가르는 조건은 두 가지를 모두 만족하는 것이다.
표현이 역따옴표 안에 있고, 같은 줄에 금지를 뜻하는 말이 있어야 한다. 둘 중
하나만으로는 건너뛰지 않는다.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_checker():
    spec = importlib.util.spec_from_file_location(
        "check_numbers", ROOT / "scripts" / "check_numbers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 같은 줄에 이 가운데 하나가 있으면 그 줄은 금지를 적는 줄이다
PROHIBITION_MARKERS = (
    "쓰지 않는다", "쓰지 마", "라고 쓰지", "쓰면 반려", "반려다",
    "틀리다", "대신", "하지 않는다", "넣지 않는다", "적지 않는다",
    "만들지 않는다", "쓰는 것이 아니", "고친 말", "번역투",
    "늘어놓지 않는다", "쓰지 말", "빗댄 말을", "같은 자산 파일",
)


def backtick_spans(line: str) -> list[tuple[int, int]]:
    """역따옴표로 묶인 구간의 (시작, 끝) 목록."""
    spans, start = [], None
    for i, ch in enumerate(line):
        if ch != "`":
            continue
        if start is None:
            start = i + 1
        else:
            spans.append((start, i))
            start = None
    return spans


def is_quoted_prohibition(line: str, parts: tuple[str, ...],
                          next_line: str = "") -> bool:
    """그 표현을 쓴 것이 아니라 쓰지 말라고 가리킨 줄인가.

    금지하는 말이 줄바꿈 뒤로 넘어가는 일이 잦다. `개발자가 공개한 저장소`\n라는 말도 쓰지
    않는다 처럼 적히면 같은 줄만 봐서는 금지인지 알 수 없으므로 다음 줄까지 본다.
    """
    joined = line + " " + next_line
    if not any(m in joined for m in PROHIBITION_MARKERS):
        return False
    spans = backtick_spans(line)
    if not spans:
        return False
    for fragment in parts:
        at = line.find(fragment)
        while at != -1:
            end = at + len(fragment)
            if any(s <= at and end <= e for s, e in spans):
                break
            at = line.find(fragment, at + 1)
        else:
            return False
    return True


def lines_to_scan(path: Path) -> list[tuple[int, str]]:
    text = path.read_text(encoding="utf-8")
    if path.name == "style.md":
        # 금지 표현 표 아래는 전부 "쓰지 마라" 는 보기다
        text = text.split("## 6. 쓰지 않는 말")[0]
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        # 쓰지 말라고 보여 주는 줄과 표의 행은 건너뛴다
        if stripped.startswith(("- 나쁨", "나쁨", "|", ">")) or '"' in stripped:
            continue
        out.append((i, line))
    return out


def main() -> int:
    phrases = load_checker().banned_phrases()
    hits = []
    for path in sorted((ROOT / ".claude/skills/organic-synthesis-final-report").rglob("*.md")):
        scanned = lines_to_scan(path)
        following = {num: scanned[i + 1][1] if i + 1 < len(scanned) else ""
                     for i, (num, _) in enumerate(scanned)}
        for number, line in scanned:
            for parts in phrases:
                if all(fragment in line for fragment in parts):
                    if is_quoted_prohibition(line, tuple(parts), following[number]):
                        continue
                    hits.append({
                        "file": str(path.relative_to(ROOT)).replace("\\", "/"),
                        "line": number,
                        "phrase": " ~ ".join(parts),
                        "text": line.strip()[:100],
                    })
    print(json.dumps({
        "banned_phrases_checked": len(phrases),
        "files_checked": len(list((ROOT / ".claude/skills/organic-synthesis-final-report").rglob("*.md"))),
        "hits": hits,
        "clean": not hits,
    }, ensure_ascii=False, indent=1))
    if hits:
        print(f"\n스킬 폴더가 스스로 금지한 표현을 {len(hits)}곳에서 쓴다.",
              file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())
