"""생성 회차끼리 보고서가 얼마나 달라지는지 잰다.

재현성은 게이트로는 안 보인다. 게이트는 한 판이 규칙을 지켰는지만 보지, 같은
스킬로 다시 뽑았을 때 같은 글이 나오는지는 보지 않는다. 채점자는 제 환경에서
다시 뽑아 보므로, 회차마다 글이 크게 흔들리면 그 자체가 감점거리다.

이 도구는 판정하지 않는다. 숫자를 내놓을 뿐이다. 무엇이 흔들렸는지는 사람이 본다.

    python scripts/compare_drafts.py 앞판.md 뒷판.md [또 다른 판.md ...]
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path


def sections(text: str) -> dict[str, list[str]]:
    """절 제목별로 본문 줄을 모은다. 표, 그림, 캡션 줄은 뺀다."""
    out: dict[str, list[str]] = {}
    name = "(머리말)"
    for line in text.splitlines():
        t = line.strip()
        if t.startswith("## "):
            name = t[3:].strip()
            out.setdefault(name, [])
            continue
        if not t or t.startswith(("|", "![")) or re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        out.setdefault(name, []).append(t)
    return out


def sentence_count(lines: list[str]) -> int:
    return sum(len([s for s in re.split(r"(?<=다)\.\s*", l) if s.strip()]) for l in lines)


def ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a.split(), b.split()).ratio()


def compare(old: Path, new: Path) -> int:
    a, b = old.read_text(encoding="utf-8"), new.read_text(encoding="utf-8")
    sa, sb = sections(a), sections(b)
    print(f"\n{old.name} -> {new.name}")
    print(f"  크기 {len(a.encode('utf-8')):,} -> {len(b.encode('utf-8')):,} 바이트"
          f" ({len(b.encode('utf-8')) - len(a.encode('utf-8')):+,})")
    print(f"  낱말 단위로 같은 정도: {ratio(a, b) * 100:.1f}%")
    names = list(dict.fromkeys(list(sa) + list(sb)))
    rows = []
    for name in names:
        la, lb = sa.get(name, []), sb.get(name, [])
        rows.append((ratio("\n".join(la), "\n".join(lb)), name,
                     sentence_count(la), sentence_count(lb)))
    rows.sort()
    print("  절별 (많이 바뀐 차례)")
    for r, name, ca, cb in rows:
        mark = "  <-- 크게 바뀌었다" if r < 0.7 else ""
        print(f"    {r * 100:5.1f}%  {name[:34]:<34} 문장 {ca}->{cb}{mark}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drafts", nargs="+", type=Path)
    args = parser.parse_args()
    drafts = [p for p in args.drafts]
    missing = [p for p in drafts if not p.exists()]
    if missing:
        print("없는 파일: " + ", ".join(str(p) for p in missing))
        return 1
    if len(drafts) < 2:
        print("판 둘 이상을 줘야 한다")
        return 1
    for old, new in zip(drafts, drafts[1:]):
        compare(old, new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
