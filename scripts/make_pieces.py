"""끝난 판의 보고서와 판정에서 덩이 파일을 만든다.

`--reuse` 가 읽는 `<판>.pieces.json` 은 생성기가 판을 돌면서 남긴다. 그것이 없던
때에 돈 판에서도 깨끗한 덩이를 가져다 쓸 수 있게, 보고서를 덩이로 갈라 같은 꼴의
파일을 만든다. 판정은 그 판의 `<판>.gate.json` 에서 읽는다.

    PYTHONIOENCODING=utf-8 envs/main/Scripts/python.exe scripts/make_pieces.py base11
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from run_solar_report import SECTION_GROUPS, headings_the_gate_blames  # noqa: E402


def split_into_groups(report: str) -> dict:
    """보고서를 덩이로 가른다. 소절은 제 부모 덩이에 붙는다."""
    owner = {}
    for heading, members in SECTION_GROUPS:
        for m in members:
            owner[m] = heading
    pieces, cur = {}, None
    for line in report.splitlines():
        head = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)[.:]?\s+(.*)$", line.strip())
        if head:
            key = f"{head.group(1)} {head.group(2).strip()}"
            cur = owner.get(key) or next(
                (o for m, o in owner.items() if m.split()[0] == head.group(1)), None)
        if cur:
            pieces.setdefault(cur, []).append(line)
    return {k: "\n".join(v).strip() for k, v in pieces.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="판 이름, 예: base11")
    args = ap.parse_args()

    reports = ROOT / "report"
    draft = reports / f"{args.name}.md"
    verdict = reports / f"{args.name}.gate.json"
    if not draft.exists():
        print(f"초안이 없다: {draft}")
        return 1
    if not verdict.exists():
        print(f"판정이 없다: {verdict}. 먼저 run_and_report.py --grade-only 를 돌린다.")
        return 1

    gate = json.loads(verdict.read_text(encoding="utf-8"))
    pieces = split_into_groups(draft.read_text(encoding="utf-8"))
    blamed = set(headings_the_gate_blames(gate))
    clean = sorted(h for h, _ in SECTION_GROUPS if h not in blamed and pieces.get(h))

    out = reports / f"{args.name}.pieces.json"
    out.write_text(json.dumps(
        {"pieces": pieces, "clean": clean,
         "gate_passed": bool(gate.get("verdict", {}).get("passed"))},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{out.name} 을 만들었다. 덩이 {len(pieces)}개 가운데 깨끗한 것 {len(clean)}개:")
    for h in clean:
        print(f"  {h}")
    if not clean:
        print("  (없다. 다음 판은 아홉 덩이를 다 쓴다.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
