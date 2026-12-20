# -*- coding: utf-8 -*-
"""판 하나를 확정본과 절별로 견준다.

    PYTHONIOENCODING=utf-8 envs/main/Scripts/python.exe \
        scripts/compare_sections.py base20

절마다 확정본과 몇 퍼센트 닮았는지, 글자 수가 얼마나 차이 나는지, 그 절이
뼈대의 글자 범위 안에 드는지를 한 화면에 낸다. 닮은 정도가 낮은 차례로 내므로
맨 위가 다음에 고칠 절이다.

글자 수는 `check_numbers.py` 의 `split_body` 로 잰다. 직접 세면 캡션
(`Figure N:`, `Table N:`)을 본문으로 섞어 틀린다 — 실제로 7.2 를 348자로 잘못
재 상한을 쓸데없이 올렸다. 게이트가 쓰는 잣대 하나만 쓴다.
"""
import difflib
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _모듈(이름: str, 경로: str):
    spec = importlib.util.spec_from_file_location(이름, str(ROOT / 경로))
    m = importlib.util.module_from_spec(spec)
    sys.modules[이름] = m
    spec.loader.exec_module(m)
    return m


def 없앤다(s: str) -> str:
    return re.sub(r"\s+", "", s)


def main() -> int:
    판 = sys.argv[1] if len(sys.argv) > 1 else None
    if not 판:
        판들 = sorted((ROOT / "report").glob("base*.md"),
                      key=lambda p: p.stat().st_mtime)
        if not 판들:
            print("  볼 판이 없다")
            return 1
        판 = 판들[-1].stem
    글 = ROOT / f"report/{판}.md"
    확정 = ROOT / "report/report.final.md"
    if not 글.exists():
        print(f"  {글.name} 이 없다")
        return 1

    cn = _모듈("cn", "scripts/check_numbers.py")
    fb = cn.split_body(확정.read_text(encoding="utf-8"))
    gb = cn.split_body(글.read_text(encoding="utf-8"))

    n = lambda s: re.sub(r"[\s\.]+", "", s)
    줄 = []
    for 키, 확정글 in fb.items():
        g = next((v for k, v in gb.items() if n(k).startswith(n(키))
                  or n(키).startswith(n(k))), None)
        a, b = 없앤다(확정글), 없앤다(g or "")
        닮음 = difflib.SequenceMatcher(None, a, b).ratio() if b else 0.0
        줄.append((닮음, 키, len(a), len(b)))

    전체 = difflib.SequenceMatcher(
        None,
        없앤다("".join(fb.values())),
        없앤다("".join(gb.values()))).ratio()

    print(f"\n  {판} 을 확정본과 견준다. 전체 {전체*100:.1f}%\n")
    print(f"      {'절':<30} {'닮음':>7}  {'확정본':>7} {판[:8]:>8}  어긋남")
    for 닮음, 키, 확, 난 in sorted(줄):
        차 = 난 - 확
        말 = ("절이 없다" if 난 == 0
              else f"{차:+,}자" + ("  길다" if 차 > 확 * 0.2
                                   else "  짧다" if 차 < -확 * 0.2 else ""))
        print(f"      {키[:30]:<30} {닮음*100:6.1f}%  {확:7,} {난:8,}  {말}")
    낮은 = [k for _, k, _, b in sorted(줄) if b == 0 or _ < 0.9][:3]
    if 낮은:
        print(f"\n  다음에 고칠 절: {', '.join(낮은)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
