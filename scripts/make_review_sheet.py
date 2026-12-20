"""생성한 보고서를 사람이 눈으로 검수할 수 있게 한 장으로 펴 준다.

게이트는 통과/반려만 말한다. 사람이 읽어야 할 것은 그것 말고 셋이다.

1. 빠진 것이 없는가 — 절, 그림 14개, 표 7개, 평가 기준이 요구한 내용
2. 늘 틀리던 자리를 또 틀렸는가 — 금지어, 못 박은 문장, 그림·표 자리
3. 확정된 보고서보다 길어지지 않았는가 — 절마다 문장·문단·글자

모델을 부르지 않는다. 곧바로 끝난다.

    python scripts/make_review_sheet.py --report report/run7.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_numbers as C  # noqa: E402

CONFIRMED = ROOT / "report" / "report.final.md"


def shape(text: str) -> list[tuple[str, str, str]]:
    """(절, 무엇, 몇 글자) 차례로 편다."""
    out = []
    sec = "(머리말)"
    for line in text.splitlines():
        t = line.strip()
        if not t:
            continue
        if t.startswith("#"):
            sec = re.sub(r"^#+\s*", "", t)
            continue
        if t.startswith("!["):
            out.append((sec, "그림", ""))
        elif re.match(r"^(Figure|Table)\s*\d+\s*[.:]", t):
            out.append((sec, "캡션", t[:46]))
        elif t.startswith("|"):
            out.append((sec, "표 줄", ""))
        elif re.match(r"^\d+\.\s", t):
            out.append((sec, "목록", ""))
        else:
            out.append((sec, "문단", f"{len(t)}자"))
    return out


def per_section(text: str) -> dict:
    """절마다 문단 수, 문장 수, 글자 수."""
    lines = text.splitlines()
    marks = [(i, m.group(1), m.group(2).strip())
             for i, line in enumerate(lines)
             if (m := re.match(r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$",
                               line.strip()))]
    out = {}
    for n, (i, num, title) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else len(lines)
        body = C._paragraphs_of("\n".join(lines[i + 1:end]))
        sents = [x for p in body
                 for x in re.split(r"(?<=다)\.\s*", p) if x.strip()]
        out[num] = {"제목": title, "문단": len(body), "문장": len(sents),
                    "글자": sum(len(x) for x in body)}
    return out


def write_sheet(report_path: Path, out_path: Path) -> None:
    text = report_path.read_text(encoding="utf-8")
    # 게이트는 제 스크립트로 돌리고 판정 json 만 읽는다. 함수를 끌어다 쓰면
    # check_numbers 의 속을 하나 고칠 때마다 여기가 같이 깨진다.
    with tempfile.TemporaryDirectory() as tmp:
        jpath = Path(tmp) / "gate.json"
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "check_numbers.py"),
                        "--report", str(report_path), "--json-out", str(jpath)],
                       cwd=ROOT, env=env, capture_output=True)
        graded = json.loads(jpath.read_text(encoding="utf-8"))
    verdict = graded["verdict"]
    bad = [k for k, v in verdict.items()
           if isinstance(v, bool) and not v and k != "passed"]

    mine = per_section(text)
    theirs = per_section(CONFIRMED.read_text(encoding="utf-8")) \
        if CONFIRMED.exists() else {}

    w = []
    a = w.append
    a(f"# 검수표 — {report_path.name}")
    a("")
    a("게이트가 보지 못하는 것까지 사람이 눈으로 보라고 편 장이다. "
      "위에서부터 차례로 읽으면 된다.")
    a("")

    # --- 1. 한눈에
    a("## 0. 한눈에")
    a("")
    letters = sum(v["글자"] for v in mine.values())
    want = sum(v["글자"] for v in theirs.values()) or C._BODY_LETTERS_OF_THE_CONFIRMED_BODY
    a(f"- 게이트: **{'통과' if verdict.get('passed') else '반려'}**"
      f" (걸린 것 {len(bad)}개)")
    a(f"- 본문 글자: **{letters:,}자** / 확정본 {want:,}자 "
      f"({letters - want:+,}자, 상한 {C._BODY_LETTER_CEILING:,}자)")
    a(f"- 문단: **{sum(v['문단'] for v in mine.values())}개** / 확정본 "
      f"{sum(v['문단'] for v in theirs.values())}개")
    a(f"- 그림 {len(re.findall(r'^!\[', text, re.M))}개 / 캡션 "
      f"{len(re.findall(r'^Figure *[0-9]+ *[.:]', text, re.M))}개 / 표 캡션 "
      f"{len(re.findall(r'^Table *[0-9]+ *[.:]', text, re.M))}개")
    if bad:
        a("")
        a("걸린 것:")
        for k in bad:
            a(f"  - `{k}`")
    a("")

    # --- 2. 분량
    a("## 1. 분량 — 확정본과 절마다 맞대어 본다")
    a("")
    a("`확정본` 보다 많이 불어난 절이 길어진 자리다. 분량이 문제일 때 여기부터 본다.")
    a("")
    a("| 절 | 문단 | 확정본 | 문장 | 확정본 | 글자 | 확정본 | 글자 차 |")
    a("|---|---|---|---|---|---|---|---|")
    for num, v in mine.items():
        t = theirs.get(num, {})
        d = v["글자"] - t.get("글자", 0)
        mark = " ⚠" if d > 150 else ""
        a(f"| {num} {v['제목'][:20]} | {v['문단']} | {t.get('문단','-')} "
          f"| {v['문장']} | {t.get('문장','-')} | {v['글자']} "
          f"| {t.get('글자','-')} | {d:+}{mark} |")
    a("")
    gone = [n for n in theirs if n not in mine]
    if gone:
        a(f"**절이 통째로 빠졌다: {', '.join(gone)}**")
        a("")

    # --- 3. 그림·표 자리
    a("## 2. 그림과 표의 자리")
    a("")
    a("차례가 `그림 → 캡션 → 그 그림을 읽는 문단` 이어야 한다. "
      "아래에서 `캡션` 바로 밑이 `문단` 이 아닌 자리가 틀린 자리다.")
    a("")
    cur = None
    for sec, kind, note in shape(text):
        if sec != cur:
            cur = sec
            a(f"- **{sec}**")
        if kind in ("표 줄", "목록"):
            continue
        a(f"    - {kind} {note}")
    a("")
    unreceived = graded.get("figures_without_a_receiving_paragraph", [])
    if unreceived:
        a("**받는 문단을 잃은 그림:**")
        for x in unreceived:
            a(f"  - {x['캡션']} — {x['왜']}")
    else:
        a("그림 열넷 모두 받는 문단이 있다.")
    a("")

    # --- 4. 늘 틀리던 자리
    a("## 3. 늘 틀리던 자리")
    a("")
    spots = [
        ("금지어", graded.get("style", {}).get("banned_phrase_places", []),
         lambda x: f"`{x['phrase']}` — \"{x['sentence'][:80]}\""),
        ("못 박았는데 안 옮긴 문장", graded.get("pinned_sentences_missing", []),
         lambda x: f"\"{str(x)[:90]}\""),
        ("본문이 확정본보다 길어진 것",
         graded.get("body_longer_than_the_confirmed_report", []),
         lambda x: f"{x['본문 글자']}자 / 상한 {x['상한']}자"),
        ("문단을 뭉친 절",
         graded.get("sections_with_their_paragraphs_merged", []),
         lambda x: f"{x['절']}절 — {x['문단']}문단, {x['있어야 할 문단']}문단이어야 한다"),
        ("시트에 없는 숫자", graded.get("numbers", {}).get("unverified", []),
         lambda x: f"{str(x)[:90]}"),
        ("캡션이 시트와 다른 자리", graded.get("captions", {}).get("reworded", []),
         lambda x: f"{str(x)[:90]}"),
    ]
    for name, items, fmt in spots:
        if items:
            a(f"### {name} — {len(items)}자리")
            a("")
            for x in items[:12]:
                a(f"- {fmt(x)}")
            a("")
        else:
            a(f"- {name}: 없음")
    a("")

    # --- 5. 빠진 내용
    a("## 4. 평가 기준이 요구한 것")
    a("")
    need = [
        ("합성 경로", r"Figure *[7-9]|Figure *1[01]"),
        ("반응 조건", r"Table *3"),
        ("산출율(수율)", r"수율"),
        ("구조 이미지", r"Figure *1\b"),
        ("물질을 고른 이유", r"## *1\."),
        ("모델 성능과 한계", r"## *5\."),
        ("답하지 못한 곳", r"5\.1"),
        ("추가 분석", r"## *7\."),
        ("참고한 저장소", r"참고한 저장소"),
    ]
    for name, pat in need:
        a(f"- {'있다' if re.search(pat, text) else '**없다**'} — {name}")
    a("")
    for repo in ("AiZynthFinder", "SynthEx", "ASKCOS", "Parrot",
                 "Yield-BERT", "DRFP", "ReRx"):
        if repo not in text:
            a(f"- **저장소 `{repo}` 가 본문에 없다**")
    a("")
    a("---")
    a("")
    a("이 장은 `scripts/make_review_sheet.py` 가 모델을 부르지 않고 만든다.")

    out_path.write_text("\n".join(w) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="report/report.final.md")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    rp = (ROOT / args.report).resolve()
    out = Path(args.out).resolve() if args.out \
        else rp.with_name(rp.stem + ".검수표.md")
    write_sheet(rp, out)
    print(f"{out.relative_to(ROOT)} 를 썼다")


if __name__ == "__main__":
    main()
