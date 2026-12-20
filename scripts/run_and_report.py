"""한 판을 돌리고 그 판이 어떤지를 한 화면에 낸다.

고치는 일이 판마다 되풀이된다. 돌리고, 판정을 읽고, 확정된 글과 견주고, 어느 절이
어긋났는지 보고, 스킬을 고치고, 다시 돌린다. 그때마다 명령을 네다섯 개씩 쓰면
무엇을 안 보고 넘겼는지 알 수 없다. 그래서 한 번에 낸다.

    python scripts/run_and_report.py base6

판 이름만 준다. `report/base6.md` 와 `report/base6.receipt.json`,
`report/base6.log` 가 만들어진다. 이미 있으면 멈춘다 — 같은 자리에 두 생성을
겹쳐 돌리면 두 판이 섞인다.

`--grade-only` 를 주면 돌리지 않고 이미 있는 판만 다시 읽는다.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "report"
FINAL = REPORTS / "report.final.md"


def tight(text: str) -> str:
    return re.sub(r"\s+", "", text)


def run_one(name: str, extra: list[str]) -> int:
    out = REPORTS / f"{name}.md"
    log = REPORTS / f"{name}.log"
    # 모드를 여기서 박아 두면, 다른 모드를 주었을 때 같은 깃발이 두 번 들어간다.
    # 뒤엣것이 이겨서 돌기는 하지만 로그만 보아서는 무엇으로 돈 것인지 알 수 없다.
    args = [sys.executable, str(ROOT / "scripts" / "run_solar_report.py"),
            "--output", str(out),
            "--receipt", str(REPORTS / f"{name}.receipt.json"), *extra]
    if not any(a == "--mode" for a in extra):
        args[2:2] = ["--mode", "tools"]
    print(f"돌린다: {name}  (로그 {log.relative_to(ROOT).as_posix()})", flush=True)
    with log.open("w", encoding="utf-8") as sink:
        done = subprocess.run(args, stdout=sink, stderr=subprocess.STDOUT, check=False)
    return done.returncode


def show(name: str) -> int:
    receipt_path = REPORTS / f"{name}.receipt.json"
    draft_path = REPORTS / f"{name}.md"
    if not draft_path.exists():
        print(f"{draft_path.name} 이 없다")
        return 1
    draft = draft_path.read_text(encoding="utf-8")

    print()
    print("=" * 64)
    print(f"  {name}")
    print("=" * 64)

    receipt = {}
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        finish = receipt.get("finish_reason")
        mark = "  ← 출력 상한에 걸려 끊겼다. 이 판은 쓸 수 없다" if finish == "length" else ""
        print(f"걸린 시간 {receipt.get('seconds')}초   고쳐쓰기 {receipt.get('revisions')}번   "
              f"멈춘 이유 {finish}{mark}")
        usage = receipt.get("usage") or {}
        print(f"토큰  프롬프트 {usage.get('prompt_tokens'):,}  "
              f"완성 {usage.get('completion_tokens'):,}")

    if FINAL.exists():
        final = FINAL.read_text(encoding="utf-8")
        ta, tb = tight(final), tight(draft)
        glyphs = difflib.SequenceMatcher(None, ta, tb).ratio() * 100
        words = difflib.SequenceMatcher(None, final.split(), draft.split()).ratio() * 100
        print(f"확정된 글과  글자 {glyphs:.1f}%   낱말 {words:.1f}%   "
              f"({len(tb):,}자 / {len(ta):,}자)")

    gate_path = draft_path.with_name(draft_path.stem + ".gate.json")
    if not gate_path.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "check_numbers.py"),
                        "--report", str(draft_path), "--json-out", str(gate_path)],
                       check=False, capture_output=True)
    if gate_path.exists():
        graded = json.loads(gate_path.read_text(encoding="utf-8"))
        verdict = graded.get("verdict") or {}
        failed = [k for k, v in verdict.items() if v is False and k != "passed"]
        print()
        print(f"게이트 {len(verdict)}개 가운데 {len(failed)}개 걸림")
        for key in failed:
            print(f"   - {key}")

        sections = graded.get("sections") or {}
        rows = sections.get("out_of_length_range") or []
        if rows:
            print()
            print("글자 수가 범위 밖인 절")
            for row in rows:
                print(f"   {row['section']:32} {row['chars']:5}자  "
                      f"({row['floor']}~{row['cap']})  {row['어긋남']}")
        rows = sections.get("over_sentence_cap") or []
        if rows:
            print()
            print("문장 수가 상한을 넘은 절")
            for row in rows:
                print(f"   {row['section']:32} {row['sentences']}문장  (상한 {row['cap']})")

        style = graded.get("style") or {}
        if style.get("banned_phrases_found"):
            print()
            print("쓰지 않는 말: " + ", ".join(style["banned_phrases_found"]))

        missing = graded.get("pinned_sentences_missing") or []
        if missing:
            print()
            print(f"못 박았는데 빠진 문장 {len(missing)}개")
            for item in missing[:5]:
                print(f"   {item[:72]}")

    if FINAL.exists():
        print()
        subprocess.run([sys.executable, str(ROOT / "scripts" / "compare_drafts.py"),
                        str(FINAL), str(draft_path)], check=False)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", help="판 이름. 보기: base6")
    ap.add_argument("--grade-only", action="store_true",
                    help="돌리지 않고 이미 있는 판만 읽는다")
    args, extra = ap.parse_known_args()

    draft = REPORTS / f"{args.name}.md"
    if not args.grade_only:
        if draft.exists():
            print(f"{draft.name} 이 이미 있다. 같은 자리에 두 생성을 겹쳐 돌리지 "
                  f"않는다. 다른 이름을 주거나 --grade-only 로 읽어라")
            return 1
        code = run_one(args.name, extra)
        if code != 0:
            print(f"생성이 {code} 로 끝났다. 로그를 봐라")
    return show(args.name)


if __name__ == "__main__":
    raise SystemExit(main())
