"""스킬 자체를 검사한다. 보고서가 아니라 스킬이 대상이다.

보고서를 아무리 고쳐도 같은 결함이 돌아오는 까닭은 대개 스킬 안에 있다.
파일 둘이 서로 다른 말을 하거나, 뽑아 만든 파일이 원본보다 오래됐거나,
네 자리 복사본이 어긋났거나, 못 박은 문장이 금지어를 품은 경우다.
`check_numbers.py` 가 보고서를 보는 자리에서 이 파일은 스킬을 본다.

    python scripts/check_skill.py
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude/skills/organic-synthesis-final-report"
REFS = SKILL / "references"
COPIES = [ROOT / p / "organic-synthesis-final-report"
          for p in (".opencode/skills", ".agents/skills", "skill")]
# 뽑아 만드는 파일과 그 원본. 원본이 더 새것이면 뽑은 것이 옛말을 하고 있다.
# 원본 이름에 `/` 가 있으면 저장소 뿌리에서, 없으면 references/ 에서 찾는다.
# report_template.md 의 원본은 확정된 보고서라 references/ 밖에 있다.
GENERATED = {
    "writing_checklist.md": ["report_outline.md", "facts.json"],
    "keywords.md": ["facts.json"],
    "predicates.md": ["facts.json"],
    "report_template.md": ["report/report.final.md"],
}


# 못 박은 문장 줄은 둘 중 한 꼴이다.
#   `문장.`
#   `문장.` — 2번째 문단의 첫 문장
# 뒤엣것은 그 문장을 어느 문단 어느 자리에 놓으라는 말이다. 글자 대조는 백틱 안만
# 본다. 자리를 적어 두지 않으면 모델이 문단 아무 데나 놓는다.
PIN_LINE = re.compile(r"^\s*`(.+?)`\s*(?:—\s*(.+?))?\s*$")


def read(name: str) -> str:
    return (REFS / name).read_text(encoding="utf-8")


def pinned_sentences() -> list[tuple[int, str]]:
    """`그대로 옮겨 적는다` 바로 뒤의 백틱 문장과 그 줄 번호."""
    lines = read("report_outline.md").splitlines()
    out, armed = [], 0
    for no, line in enumerate(lines, 1):
        if "그대로 옮겨 적는다" in line:
            armed = no
            continue
        if not armed:
            continue
        hit = re.match(PIN_LINE, line)
        if hit:
            out.append((armed, hit.group(1).strip()))
        elif line.strip():
            armed = 0
    return out


def declared_but_not_pinned() -> list[dict]:
    """못 박겠다고 적어 놓고 백틱 문장을 안 붙인 자리.

    장치가 조용히 새는 자리다. 백틱 줄이 바로 다음에 오지 않으면 검사기가
    그 자리를 아예 못 보고, 쓰는 쪽은 박힌 줄 안다.
    """
    lines = read("report_outline.md").splitlines()
    bad = []
    for no, line in enumerate(lines, 1):
        if "그대로 옮겨 적는다" not in line:
            continue
        tail = [x for x in lines[no:no + 4] if x.strip()][:1]
        if tail and re.match(PIN_LINE, tail[0]):
            continue
        # 다른 파일이나 다른 블록을 가리키는 꼴은 그 자리에 문장이 없는 것이 맞다.
        if re.search(r"(그림 목록|블록|아래를|아래 \d+개|facts\.json|캡션)", line):
            continue
        bad.append({"줄": no, "적힌 말": line.strip()[:70],
                    "왜": "못 박겠다고 했는데 바로 다음 줄에 백틱 문장이 없다"})
    return bad


def pins_that_break_the_style_guide() -> list[dict]:
    """못 박은 문장이 style.md 의 금지어를 품은 자리.

    지키면 금지어 게이트에 걸리고 안 지키면 고정 문장 게이트에 걸린다.
    어느 쪽으로도 통과할 수 없어 모델이 같은 자리를 끝없이 고쳐 쓴다.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_numbers as cn
    bans = cn.banned_phrases()
    bad = []
    for no, pin in pinned_sentences():
        for ban in bans:
            frags = [f for f in ban if f]
            if frags and all(f in pin for f in frags):
                bad.append({"줄": no, "금지어": " ~ ".join(frags),
                            "고정 문장": pin[:60]})
    return bad


def pins_with_a_number_not_in_the_sheet() -> list[dict]:
    """못 박은 문장이 시트에 없는 수를 품은 자리."""
    facts = (REFS / "facts.json").read_text(encoding="utf-8")
    bad = []
    for no, pin in pinned_sentences():
        for num in re.findall(r"\d[\d,.]*", pin):
            bare = num.rstrip(".,")
            if len(bare) < 2:
                continue
            if bare in facts or bare.replace(",", "") in facts:
                continue
            bad.append({"줄": no, "수": bare, "고정 문장": pin[:50],
                        "왜": "시트에 없는 수를 못 박았다"})
    return bad


def sheets_older_than_their_source() -> list[dict]:
    """뽑아 만든 파일이 원본보다 오래된 자리."""
    bad = []
    for made, sources in GENERATED.items():
        target = REFS / made
        if not target.exists():
            bad.append({"파일": made, "왜": "없다"})
            continue
        mine = target.stat().st_mtime
        for src in sources:
            other = (ROOT / src) if "/" in src else (REFS / src)
            if other.exists() and other.stat().st_mtime > mine + 1:
                bad.append({"파일": made, "원본": src,
                            "왜": "원본이 더 새것이다. "
                                  "make_reference_sheets.py 를 다시 돌려야 한다"})
    return bad


def files_skill_names_but_does_not_have() -> list[dict]:
    """SKILL.md 가 부르는 파일과 references/ 에 있는 파일이 어긋난 자리."""
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    named = set(re.findall(r"references/([A-Za-z_]+\.(?:md|json))", skill))
    have = {p.name for p in REFS.iterdir() if p.is_file()}
    bad = []
    for name in sorted(named - have):
        bad.append({"파일": name, "왜": "SKILL.md 가 부르는데 없다"})
    for name in sorted(have - named):
        bad.append({"파일": name, "왜": "있는데 SKILL.md 가 부르지 않는다. "
                                       "모델이 열어 볼 까닭이 없다"})
    return bad


def copies_that_drifted() -> list[dict]:
    """네 자리 복사본이 원본과 어긋난 자리."""
    bad = []
    for src in sorted(SKILL.rglob("*")):
        if not src.is_file() or ".omc" in src.parts:
            continue
        rel = src.relative_to(SKILL)
        for copy_root in COPIES:
            other = copy_root / rel
            if not other.exists():
                bad.append({"파일": str(rel), "자리": copy_root.name,
                            "왜": "복사본에 없다"})
            elif other.read_bytes() != src.read_bytes():
                bad.append({"파일": str(rel), "자리": str(copy_root),
                            "왜": "원본과 다르다. sync_skill.py 를 돌려야 한다"})
    return bad


def caps_the_gate_and_the_outline_disagree_on() -> list[dict]:
    """게이트가 센 문장 수와 뼈대가 쓰라고 한 문장 수를 맞대어 본다.

    뼈대의 7.4 를 3문장에서 4문장으로 올리고 `check_numbers.py` 의
    `_SUBSECTION_SENTENCE_CAP` 을 그대로 두었더니, 뼈대는 4문장을 쓰라고 하고
    게이트는 4문장째를 반려했다. 모델은 어느 쪽으로도 갈 수 없다. 이런 어긋남은
    보고서를 아무리 고쳐도 사라지지 않으므로 여기서 잡는다.
    """
    outline = read("report_outline.md")
    gate = (ROOT / "scripts" / "check_numbers.py").read_text(encoding="utf-8")
    hit = re.search(r"_SUBSECTION_SENTENCE_CAP = \{([^}]*)\}", gate)
    if not hit:
        return [{"어디": "check_numbers.py", "무엇": "_SUBSECTION_SENTENCE_CAP",
                 "왜": "게이트에서 소절 상한 사전을 못 찾았다. 이름이 바뀌었으면 "
                       "이 검사도 같이 고쳐야 한다"}]
    gate_caps = {m.group(1): int(m.group(2))
                 for m in re.finditer(r'"([\d.]+)":\s*(\d+)', hit.group(1))}

    # 뼈대는 `### 7.4 ...` 아래 `**본문 N문장` 또는 `**본문 N문장, 많아도 M문장`
    # 으로 적는다. 상한은 `많아도` 가 있으면 그 수다.
    outline_caps: dict[str, int] = {}
    sub = None
    for line in outline.splitlines():
        head = re.match(r"###\s+(\d+\.\d+)\s", line)
        if head:
            sub = head.group(1)
            continue
        if sub is None:
            continue
        cap = re.match(r"\*\*본문 (\d+)문장(?:, 많아도 (\d+)문장)?", line)
        if cap:
            outline_caps[sub] = int(cap.group(2) or cap.group(1))
            sub = None

    bad = []
    for sub, want in sorted(outline_caps.items()):
        got = gate_caps.get(sub)
        if got is None:
            bad.append({"어디": f"check_numbers.py 의 {sub}", "무엇": f"뼈대는 {want}문장",
                        "왜": "게이트가 이 소절을 아예 세지 않는다. 상한이 글로만 "
                              "남아 아무도 지키지 않는다"})
        elif got != want:
            bad.append({"어디": f"{sub} 상한", "무엇": f"뼈대 {want}문장 / 게이트 {got}문장",
                        "왜": "두 쪽이 다른 수를 말한다. 모델은 어느 쪽으로도 "
                              "갈 수 없다"})
    for sub in sorted(set(gate_caps) - set(outline_caps)):
        bad.append({"어디": f"뼈대의 {sub}", "무엇": f"게이트는 {gate_caps[sub]}문장",
                    "왜": "게이트가 세는데 뼈대가 문장 수를 적지 않았다. 모델은 "
                          "상한을 모른 채 쓰고 반려를 받는다"})
    return bad


def banned_words_the_skill_itself_teaches() -> list[dict]:
    """`style.md` 가 막은 말을 뼈대가 제 본문에 쓰고 있는지 본다.

    모델은 뼈대의 말씨를 베낀다. 뼈대가 `두 경로` 라고 여섯 번 쓰면서 금지어 표는
    그것을 막고 있으면, 모델은 어느 쪽으로도 갈 수 없다. 13회차가 20판을 다 쓰고도
    `두 경로` 하나를 못 빠져나간 것이 그래서였다. 고정 문장만 보던 둘째 검사로는
    안 걸린다. 뼈대 본문 전체를 본다.

    백틱 안은 보지 않는다. 뼈대는 `3개 경로 라고 쓴 적이 있다` 처럼 **나쁜 꼴을
    인용해서** 가르치는 자리가 많고, 그것은 누수가 아니다. 백틱이 줄을 넘어가는
    자리가 있어 문서를 통째로 지운 뒤 줄로 나눈다.

    **수를 말로 세는 부류만 본다.** 처음에는 금지어 전부를 봤는데, 뼈대가
    `이 까닭을 본문에 적지 마라` 처럼 모델에게 말을 거는 자리마다 걸려 아홉
    자리가 헛으로 나왔다. `까닭` 이나 `견준` 은 뼈대가 말을 하려면 써야 하는
    말이고, 모델이 그것을 본문에 옮기지는 않는다. 옮기는 것은 `남은 두 경로의
    금액을 적는다` 처럼 **무엇을 쓸지 일러 주는 말투에 섞인 수**다. 그래서
    `한/두/세/네/다섯` 으로 시작하는 금지어만 본다.
    """
    import re as _re
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_numbers as cn

    def 센다(fragments: list[str]) -> bool:
        return bool(_re.match(r"(한|두|세|네|다섯)\s", fragments[0]))

    outline = read("report_outline.md")
    # 백틱 안을 같은 길이의 빈칸으로 바꾼다. 줄 수가 그대로여야 줄 번호가 맞는다.
    hollow = _re.sub(r"`[^`]*`",
                     lambda m: _re.sub(r"[^\n]", " ", m.group(0)),
                     outline, flags=_re.S)
    banned = [[f for f in ban if f] for ban in cn.banned_phrases()]
    banned = [b for b in banned if b and 센다(b)]
    bad = []
    for num, line in enumerate(hollow.splitlines(), 1):
        bare = _re.sub(r"\*\*", "", line)
        for fragments in banned:
            if not all(f in bare for f in fragments):
                continue
            bad.append({"어디": f"report_outline.md:{num}",
                        "무엇": " ~ ".join(fragments),
                        "왜": "수를 말로 센 금지어인데 뼈대가 제 본문에 쓴다. "
                              "모델은 뼈대를 베끼므로 이 말이 보고서에 들어가고 "
                              "게이트가 반려한다"})
    return bad


# 제출 파일의 이름과 확장자. 과제가 docx/pdf 를 받고, 우리는 워드로 낸다.
# 과목명(영문) + _report + .docx 다. 이 이름을 말하는 자리가 네 군데라
# 하나만 바뀌면 조용히 어긋난다. 여기가 유일한 기준이다.
def places_where_the_placement_sheet_fights_the_outline() -> list[dict]:
    """`placement.md` 가 문단마다 적은 글자 수의 합과, 뼈대가 절마다 정한 글자 범위.

    두 파일이 같은 것을 다르게 말하면 모델은 판마다 다른 쪽을 고른다. 자리표가
    문단 글자 수를 적고 뼈대가 절 글자 범위를 적는데, 합이 범위 밖이면 어느 쪽을
    지켜도 다른 쪽이 깨진다. 실제로 7.2 는 자리표 합이 295자인데 뼈대 하한이
    296자였다. 캡션을 세느냐 마느냐가 달라서 생긴 1자였다.

    문단마다 \u00b120% 를 허용하니 합이 범위를 아예 벗어난 자리만 흠으로 본다.
    """
    sheet = read("placement.md")
    outline = read("report_outline.md")

    sums: dict[str, int] = {}
    current = None
    for line in sheet.splitlines():
        # 소절은 `###` 세 개다. `##` 만 읽던 때에는 `placement.md` 의 소절을
        # 통째로 놓쳐, 그 절은 자리표에 문단이 없다고 잡혔다.
        head = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if head:
            current = head.group(1)
            continue
        found = re.match(r"^\d+\.\s*\((\d+)\uc790\)", line.strip())
        if found and current:
            sums[current] = sums.get(current, 0) + int(found.group(1))

    bounds: dict[str, tuple[int, int]] = {}
    current = None
    for line in outline.splitlines():
        head = re.match(r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if head:
            current = head.group(1)
            continue
        found = re.search(r"\ubcf8\ubb38 \uae00\uc790:\s*(\d+)\uc790 \uc774\uc0c1\s*(\d+)\uc790 \uc774\ud558", line)
        if found and current:
            bounds[current] = (int(found.group(1)), int(found.group(2)))

    hits = []
    for key, total in sorted(sums.items()):
        if key not in bounds:
            hits.append({"\uc808": key, "\uc65c": f"\uc790\ub9ac\ud45c\ub294 \ubb38\ub2e8 \uae00\uc790 \ud569 {total}\uc790\ub97c \uc801\ub294\ub370 \ub5bc\ub300\uc5d0 \uadf8 \uc808\uc758 \uae00\uc790 \ubc94\uc704\uac00 \uc5c6\ub2e4"})
            continue
        low, high = bounds[key]
        if total < low or total > high:
            hits.append({"\uc808": key, "\uc65c": f"\uc790\ub9ac\ud45c \ud569 {total}\uc790\uac00 \ub5bc\ub300\uc758 {low}~{high}\uc790 \ubc16\uc774\ub2e4"})
    for key in sorted(bounds):
        if key not in sums:
            hits.append({"\uc808": key, "\uc65c": "\ub5bc\ub300\ub294 \uae00\uc790 \ubc94\uc704\ub97c \uc815\ud588\ub294\ub370 \uc790\ub9ac\ud45c\uc5d0 \uadf8 \uc808\uc758 \ubb38\ub2e8\uc774 \uc5c6\ub2e4"})
    return hits


# ë³´ê³ ìë¡ ìì´ ëì¨ ì  ìë ê¸ì§ì´. ì¤í¬ì´ ì  ë³¸ë¬¸ì ì°ë©´ ëª¨ë¸ì´ ë² ëë¤.
# ê¸ì§ì´ ì ë¶ë¥¼ ë³´ë©´ ë¼ëê° ëª¨ë¸ìê² ë§ì ê±°ë ìë¦¬ë§ë¤ ê±¸ë ¤ í í ì´ ììì§ë¯ë¡,
# ì¤ì ë¡ ë³´ê³ ìì ëíë ê²ë§ ì¬ê¸° ìëë¤. ìë¡ ìë©´ í ì¤ ëíë¤.
WORDS_THAT_LEAKED = ["까닭", "보인다"]


def leaked_words_the_skill_still_writes() -> list[dict]:
    """ì¤í¬ì´ ì  ì¤ëªë¬¸ì ì°ë ê¸ì§ì´ ê°ì´ë°, ì´ë¯¸ ë³´ê³ ìë¡ ìì´ ëì¨ ê².

    `placement.md` ì `까닭` ì ë ë² ì ìëë ê·¸ ë§ì´ ê·¸ëë¡ ë³¸ë¬¸ì ëìë¤.
    ëª¨ë¸ì ê·ì¹ë§ ì½ë ê²ì´ ìëë¼ ê·ì¹ì´ ì°ì¸ ë§ì¨ë¥¼ ë² ëë¤. ê¸ì§ì´ë¥¼ ì°ë
    ìë¦¬ë ê·ì¹ì ì´ë»ê² ì ë  ëª¨ë¸ìê² ê·¸ ë§ì ì¨ë ëë¤ê³  ê°ë¥´ì¹ë¤.
    """
    hits = []
    for path in sorted(REFS.glob("*.md")):
        if path.name == "style.md":
            continue  # ê¸ì§ì´ í ìì²´ë¼ ê·¸ ë§ì´ ì í ìë ê²ì´ ë¹ì°íë¤
        text = path.read_text(encoding="utf-8")
        for word in WORDS_THAT_LEAKED:
            count = text.count(word)
            if count:
                hits.append({"파일": path.name, "말": word,
                             "몇 곳": count,
                             "왜": "이 말은 전에 보고서로 새어 나갔다. 스킬이 제 본문에 쓰면 또 베낀다"})
    return hits


def numbers_the_pin_and_the_placement_sheet_both_say() -> list[dict]:
    """못 박은 문장이 말하는 수를 자리표도 말하는 자리.

    같은 것을 두 군데서 말하면 모델은 지시를 따라 제 문장을 하나 쓰고 못 박은
    문장도 써서, 같은 말이 한 절에 두 번 난다. 자리표는 수를 직접 말하지 말고
    그 문단에 어느 문장이 오는지만 가리켜야 한다. 수의 주인은 못 박은 문장 하나다.

    실제로 자리표 3절 셋째 문단에 `1차에서 3,752개` 를 적어 두었고, 박으려는
    문장이 같은 수를 말했다.
    """
    if not (REFS / "placement.md").exists():
        return []
    sheet = read("placement.md")

    # 자리표에서 백틱으로 싼 데는 못 박은 문장을 가리키는 자리라 제외한다.
    plain = re.sub(r"`[^`]*`", "", sheet)
    # 자리표가 제 일로 세는 수(문단 수, 문장 수)는 사실의 수가 아니다.
    plain = re.sub(r"(문단|문장|소절)\s*\d+\s*개", "", plain)
    plain_by_section: dict[str, str] = {}
    current = None
    for line in plain.splitlines():
        # 소절은 `###` 세 개다. `##` 만 읽던 때에는 `placement.md` 의 소절을
        # 통째로 놓쳐, 그 절은 자리표에 문단이 없다고 잡혔다.
        head = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if head:
            current = head.group(1)
            plain_by_section[current] = ""
            continue
        if current:
            plain_by_section[current] += " " + line

    pins_by_section: dict[str, list[str]] = {}
    current = None
    armed = False
    for line in read("report_outline.md").splitlines():
        head = re.match(r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if head:
            current = head.group(1)
            armed = False
            continue
        if "그대로 옮겨 적는다" in line:
            armed = True
            continue
        hit = re.match(PIN_LINE, line)
        if armed and hit and current:
            pins_by_section.setdefault(current, []).append(hit.group(1))
        elif line.strip():
            armed = False

    hits = []
    for section, pins in sorted(pins_by_section.items()):
        prose = plain_by_section.get(section, "")
        if not prose:
            continue
        for pin in pins:
            for token in set(re.findall(r"\d[\d,]*(?:\.\d+)?(?:개|건|종|%p|%|원|도)?", pin)):
                if len(token) < 2:
                    continue
                if token in prose:
                    hits.append({"절": section, "수": token,
                                 "왜": "못 박은 문장이 이 수를 말하는데 자리표도 말한다. "
                                       "자리표에서 뺀다"})
    return hits


# 생성기를 어떻게 돌리는지는 스킬이 할 말이 아니다. 우리는 아홉 덩이를 한 번에
# 다섯씩 보내지만, 그것은 이 컴퓨터의 사정이다. 교수님 컴퓨터가 어떤지 모르는데
# 스킬이 그렇게 하라고 적으면 그대로 따라 하시다 탈이 난다. 스킬은 보고서를 어떻게
# 쓰는지만 적는다.
HOW_WE_RUN_IT = (
    "--at-once", "at_once", "ThreadPool", "concurrent.futures", "--mode sections",
    "병렬로 돌", "병렬 처리하", "병렬로 보내", "동시에 돌", "동시에 보내",
    "한꺼번에 보내", "한꺼번에 돌", "워커", "스레드", "프로세스를 여러",
)


def places_where_the_skill_tells_how_to_run_it() -> list[dict]:
    """스킬이 생성기를 돌리는 법을 말하는 자리."""
    hits = []
    for path in sorted(SKILL.glob("**/*")):
        if not path.is_file() or path.suffix not in (".md", ".json"):
            continue
        if path.name == "facts.json":
            # 숫자 시트는 실제로 무엇을 어떻게 돌려 잰 값인지를 적는다. 그것은
            # 보고서에 들어갈 사실이지 돌리는 법을 이르는 말이 아니다.
            continue
        text = path.read_text(encoding="utf-8")
        for word in HOW_WE_RUN_IT:
            if word in text:
                hits.append({"파일": path.name, "말": word,
                             "몇 곳": text.count(word),
                             "왜": "생성기를 돌리는 법은 스킬이 할 말이 아니다. "
                                   "읽는 쪽 컴퓨터 사정을 모른다"})
    return hits

SUBMISSION_NAME = "Organic_Synthesis_report.docx"

# (파일, 그 파일에서 이름이 나와야 하는 까닭)
NAME_MUST_MATCH = [
    ("scripts/to_docx.py", "워드 파일을 이 이름으로 만든다"),
    ("scripts/make_final.py", "제출 폴더에 이 이름을 넣는다"),
    ("scripts/check_submission.py", "이 이름이 있는지 본다"),
    (".claude/skills/organic-synthesis-final-report/SKILL.md",
     "모델에게 이 이름으로 내라고 이른다"),
]


def the_submission_file_name_four_places_say() -> list[dict]:
    """네 파일이 제출 파일 이름을 똑같이 말하는지 본다.

    이름과 확장자는 과제가 정한 것이라 바뀌면 안 된다. 그런데 이름을 적은 자리가
    넷이고 서로를 보지 않는다. 한동안 to_docx.py 가 report.docx 를 만들던 때의
    찌꺼기가 저장소에 남아 있었고, 제출 폴더에는 워드 파일이 아예 없었다.
    적어 두기만 하고 지키는지 보지 않으면 적지 않은 것과 같다.
    """
    bad = []
    for rel, why in NAME_MUST_MATCH:
        q = ROOT / rel
        if not q.exists():
            bad.append({"어디": rel, "무엇": "파일이 없다", "왜": why})
            continue
        text = q.read_text(encoding="utf-8", errors="replace")
        if SUBMISSION_NAME not in text:
            bad.append({"어디": rel, "무엇": f"`{SUBMISSION_NAME}` 가 없다",
                        "왜": f"{why}. 이름이 어긋나면 제출물에 워드 파일이 "
                              f"빠지거나 다른 이름으로 들어간다"})
        # 옛 이름이 남아 있으면 그것도 잡는다.
        for 옛 in ("report.docx", "organic-synthesis-report.docx"):
            if 옛 in text and SUBMISSION_NAME.replace("_", "") not in 옛:
                line = next((i for i, ln in enumerate(text.splitlines(), 1)
                             if 옛 in ln and SUBMISSION_NAME not in ln), 0)
                if line:
                    bad.append({"어디": f"{rel}:{line}", "무엇": f"옛 이름 `{옛}`",
                                "왜": "제출 이름은 하나뿐이다. 옛 이름이 남아 "
                                      "있으면 어느 것이 제출물인지 흐려진다"})
    return bad



def the_same_sentence_in_two_files() -> list[dict]:
    """스킬 파일 둘이 같은 문장을 되풀이하는 자리.

    모델은 절마다 `references/` 를 다시 연다. 두 파일이 같은 말을 하면 같은 지시를
    두 번 읽고, 토큰도 두 번 쓴다. 그보다 나쁜 것은 둘 중 하나만 고쳤을 때다. 그때는
    두 파일이 서로 다른 말을 하고, 어느 쪽을 따르는지는 아무 데도 없다. 12판의
    CRITICAL 열둘 가운데 아홉이 그 모양이었다.

    못 박은 문장은 뺀다. 뼈대에 있는 것이 당연하고, 자리표가 그것을 가리켜야 하기
    때문이다. 제목 줄, 표 줄, 목록 머리표, 짧은 줄도 뺀다.
    """
    pins = {re.sub(r"\s+", "", t) for _, t in pinned_sentences()}
    seen: dict[str, str] = {}
    hits = []
    for path in sorted(REFS.glob("*.md")) + [SKILL / "SKILL.md"]:
        name = path.name
        for line in path.read_text(encoding="utf-8").splitlines():
            one = line.strip()
            if (len(one) < 30 or one.startswith(("#", "|", ">", "```", "-", "*", "![")) 
                    or one.startswith("`")):
                continue
            key = re.sub(r"\s+", "", one)
            if key in pins:
                continue
            if key in seen and seen[key] != name:
                hits.append({"문장": one[:70], "먼저 쓴 파일": seen[key],
                             "또 쓴 파일": name})
            else:
                seen.setdefault(key, name)
    return hits


_RANGE = re.compile(r"(\d[\d,]*)\s*(?:에서|~|-|–)\s*(\d[\d,]*)\s*(자|문장|개|종|단계)")


def ranges_two_files_say_differently() -> list[dict]:
    """같은 것을 두고 파일마다 다른 범위를 말하는 자리.

    `3에서 5문장` 과 `4에서 6문장` 이 다른 파일에 있으면 모델은 가까운 쪽을 따른다.
    범위를 앞말과 함께 모아, 같은 앞말에 다른 범위가 붙은 자리를 센다. 앞말은 범위
    바로 앞의 두 어절로 본다.
    """
    said: dict[str, list[tuple[str, str]]] = {}
    for path in sorted(REFS.glob("*.md")) + [SKILL / "SKILL.md"]:
        for line in path.read_text(encoding="utf-8").splitlines():
            for m in _RANGE.finditer(line):
                before = line[:m.start()].strip().split()
                topic = " ".join(before[-2:]) if len(before) >= 2 else ""
                if len(topic) < 4:
                    continue
                band = f"{m.group(1)}~{m.group(2)}{m.group(3)}"
                said.setdefault(topic, []).append((band, path.name))
    hits = []
    for topic, items in said.items():
        bands = {b for b, _ in items}
        if len(bands) > 1:
            hits.append({"무엇을": topic,
                         "말이 갈린 범위": ", ".join(
                             f"{b} ({n})" for b, n in sorted(set(items)))})
    return hits



def sections_whose_shape_fights_their_cap() -> list[dict]:
    """절마다 적은 문단 구성이 그 절의 본문 상한과 부딪히는 자리.

    상한은 확정된 보고서가 쓴 문장 수에 한두 개를 더한 값이라 여유가 거의 없다.
    그래서 문단 구성을 함께 적어 과녁을 보여 준다. 둘이 어긋나면 모델은 어느 쪽도
    지킬 수 없다. 문단 구성의 합이 상한보다 크면 지킬 수 없는 요구이고, 상한을
    적어 두고 문단 구성을 안 적으면 과녁이 없는 것이다.

    9판 가운데 8판에서 `within_sentence_caps` 가 걸렸고, 교수님 자리 조건에서도
    다섯 절이 같은 자리였다. 상한만 적고 문단 구성을 안 적은 것이 그 뿌리였다.
    """
    text = (REFS / "report_outline.md").read_text(encoding="utf-8")
    hits, section, cap, shape = [], None, None, None
    for line in text.splitlines():
        head = re.match(r"^#{2,3}\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if head:
            if section and cap is not None and shape is None:
                hits.append({"절": section, "흠": f"본문 상한 {cap}문장만 적고 "
                                                  "문단 구성을 안 적었다"})
            section, cap, shape = f"{head.group(1)} {head.group(2).strip()}", None, None
            continue
        got_cap = re.search(r"본문 상한:\s*(\d+)\s*문장", line)
        if got_cap:
            cap = int(got_cap.group(1))
        got_shape = re.search(r"모두\s*(\d+)\s*문장이다", line)
        if got_shape:
            shape = int(got_shape.group(1))
            if cap is not None and shape > cap:
                hits.append({"절": section,
                             "흠": f"문단 구성의 합 {shape}문장이 본문 상한 "
                                   f"{cap}문장을 넘는다"})
    if section and cap is not None and shape is None:
        hits.append({"절": section,
                     "흠": f"본문 상한 {cap}문장만 적고 문단 구성을 안 적었다"})
    return hits


def lines_cut_in_half() -> list[dict]:
    """글이 한가운데서 잘린 자리.

    `본문 글자: N자 이상` 블록을 문장 한가운데에 끼워 넣으면서 뼈대 세 자리가
    끊겼다. 앞부분은 `...두세` 에서 멈추고 뒷부분은 열세 줄 뒤에 `문장이 들고,`
    로 혼자 서 있었다. 모델은 반쪽만 읽고도 다 읽은 줄 안다.

    **문단 단위로 본다.** 굵게 표시는 줄을 넘어 걸치는 것이 이 뼈대의 문체라,
    줄 단위로 세면 멀쩡한 자리가 백 군데 넘게 걸린다. 한 문단(빈 줄 사이)을
    통째로 보아 굵게 표시가 짝이 안 맞거나, 문단이 문장으로 끝나지 않으면
    끊긴 것이다.
    """
    hits = []
    문장끝 = (".", "!", "?", ":", "|", ">", ")", "`", "*", "다", "」", '"', "…")
    for name in ("report_outline.md", "placement.md", "writing_checklist.md",
                 "style.md", "endings.md", "predicates.md", "keywords.md",
                 "report_template.md", "final_review.md", "pipeline.md"):
        text = read(name)
        if not text:
            continue
        line_no, block, start = 0, [], 1
        for raw in text.splitlines() + [""]:
            line_no += 1
            if raw.strip():
                if not block:
                    start = line_no
                block.append(raw)
                continue
            if not block:
                continue
            body = "\n".join(block)
            flat = " ".join(x.strip() for x in block).strip()
            block = []
            # 제목, 표, 목록, 코드는 문장으로 끝나지 않아도 된다.
            if flat.startswith(("#", "|", "-", "*", ">", "`", "[")) or "###" in flat:
                continue
            if body.count("**") % 2:
                hits.append({"파일": name, "줄": start,
                             "흠": "굵게 표시가 짝이 안 맞는다",
                             "글": flat[:70]})
            elif len(flat) > 20 and not flat.endswith(문장끝):
                hits.append({"파일": name, "줄": start,
                             "흠": "문장이 끝나지 않았는데 문단이 멈춘다",
                             "글": "..." + flat[-56:]})
    return hits


_HOW_MANY = re.compile(r"아래\s*(두|세|네|다섯|여섯|일곱|여덟|아홉|열|\d+)\s*(가지|자리|개)")
_WORD_NUM = {"두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6,
             "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}


def promises_more_items_than_it_lists() -> list[dict]:
    """`아래 N 가지` 라고 해 놓고 항목이 그만큼 없는 자리.

    7.2 는 `아래 여섯 가지가` 라고 적고 그 목록을 통째로 잃었고, 0절은 자리
    다섯을 약속하고 넷만 적었다. 0절은 그 탓에 한 판에서 본문을 아예 내지
    못했다 — 다섯째 자리를 채울 길이 없으니 모델이 멈춘 것이다.

    약속한 수를 읽고, 그 아래 마흔 줄 안에서 번호나 글머리로 선 항목을 센다.
    """
    hits = []
    for name in ("report_outline.md", "placement.md", "writing_checklist.md"):
        text = read(name)
        if not text:
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            m = _HOW_MANY.search(line)
            if not m:
                continue
            want = _WORD_NUM.get(m.group(1)) or int(m.group(1)) if m.group(1).isdigit() \
                else _WORD_NUM.get(m.group(1), 0)
            if not want:
                continue
            seen, numbered = 0, set()
            for nxt in lines[i + 1:i + 41]:
                s = nxt.strip()
                if s.startswith("## "):
                    break
                mn = re.match(r"^(\d+)\.\s", s)
                if mn:
                    numbered.add(int(mn.group(1)))
                elif s.startswith(("- ", "### ", "`")) or re.match(r"^(Figure|Table) \d", s):
                    seen += 1
            got = max(len(numbered), seen)
            if got and got < want:
                missing = sorted(set(range(1, want + 1)) - numbered) if numbered else []
                hits.append({"파일": name, "줄": i + 1,
                             "약속": f"{want}{m.group(2)}", "실제": got,
                             "빠진 번호": missing or "-",
                             "글": line.strip()[:60]})
    return hits


def pins_the_prose_rewrites() -> list[dict]:
    """고정 문장을 지시문이 되풀이하면서 글자를 바꾼 자리.

    7.3 의 고정 문장은 `출발물질, 시약과 용매다` 인데 바로 아래 지시문이
    `출발물질과 시약과 용매다` 로 되풀이한다. `A와 B와 C` 는 점검표가 반려로
    못 박은 꼴이다. 굵게 쓴 쪽이 지시처럼 보여 모델이 그쪽을 베끼면 바로 반려다.

    고정 문장과 여든 자 이상 닮았는데 글자가 다른 줄을 찾는다.
    """
    pins = pinned_sentences()
    if not pins:
        return []
    bare = [(n, re.sub(r"\s+", "", s)) for n, s in pins]
    hits = []
    text = read("report_outline.md")
    for i, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        # 굵게 쓴 자리만 본다. 모델은 굵은 쪽을 지시로 읽고 그것을 베낀다.
        # 설명문이 고정 문장을 풀어 되풀이하는 것은 흠이 아니다.
        if len(s) < 24 or s.startswith(("`", "|", "#")) or "**" not in s:
            continue
        tight = re.sub(r"\s+|\*\*", "", s)
        for pin_line, pin in bare:
            if pin_line == i or len(pin) < 24:
                continue
            ratio = difflib.SequenceMatcher(None, pin, tight).ratio()
            if 0.85 <= ratio < 1.0:
                hits.append({"줄": i, "고정 문장 줄": pin_line,
                             "닮은 정도": f"{ratio * 100:.0f}%",
                             "지시문": s[:58], "고정 문장": pin[:58]})
                break
    return hits


def settings_the_skill_and_the_json_disagree_on() -> list:
    """`SKILL.md` 와 `generation_settings.json` 이 같은 설정을 다르게 말하는 자리.

    실제로 `generation_settings.json` 이 `high` 인데 `SKILL.md` 는 `max` 로
    켜라고 적어 네 판을 `high` 로 돌렸다. 아무도 안 보는 사이에 어긋났다.
    수(맥락·출력 한도)도 본다 — `128K` 를 10진수 128,000 으로 읽어 3,072 토큰을
    버리고 있었다.
    """
    import json as _json
    sk = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    jf = REFS / "generation_settings.json"
    if not jf.exists():
        return [{"왜": "generation_settings.json 이 없다"}]
    g = _json.loads(jf.read_text(encoding="utf-8"))
    hits = []

    # 추론 세기
    말한값 = set(re.findall(r"`reasoning_effort` 를 `(\w+)` 로", sk))
    말한값 |= set(re.findall(r"reasoning_effort[^\n]{0,24}?`(none|minimal|low|medium|high|xhigh|max)`", sk))
    적힌값 = g.get("reasoning_effort")
    if 말한값 and 적힌값 not in 말한값:
        hits.append({"설정": "reasoning_effort",
                     "SKILL.md": ", ".join(sorted(말한값)),
                     "generation_settings.json": 적힌값,
                     "왜": "둘이 다르다. 돌릴 때는 json 이 이기므로 SKILL.md 가 헛말을 한다"})

    # 맥락·출력 한도. SKILL.md 가 수를 적었으면 json 과 같아야 한다
    수 = {int(x.replace(",", "")) for x in re.findall(r"\b(\d{3},\d{3})\b", sk)}
    for 키, 이름 in (("context_limit_tokens", "맥락"), ("output_limit_tokens", "출력"),
                     ("max_tokens", "max_tokens")):
        값 = g.get(키)
        if 값 is None:
            continue
        # 10진수로 잘못 읽은 꼴(512,000 / 128,000)이 SKILL.md 에만 있으면 잡는다
        잘못 = {512000: 524288, 128000: 131072}
        for 쓴수, 맞는수 in 잘못.items():
            if 쓴수 in 수 and 값 == 맞는수 and f"{쓴수:,} 으로 읽기" not in sk \
               and f"{쓴수:,}·" not in sk and f"·{쓴수:,}" not in sk:
                hits.append({"설정": f"{이름} 한도",
                             "SKILL.md": f"{쓴수:,}",
                             "generation_settings.json": f"{값:,}",
                             "왜": "SKILL.md 가 1024 단위를 10진수로 적었다"})
    # 모델 이름
    적힌모델 = g.get("model", "")
    if 적힌모델 and 적힌모델 not in sk and 적힌모델.replace("-", "") not in sk.replace("-", ""):
        hits.append({"설정": "model", "SKILL.md": "적지 않았다",
                     "generation_settings.json": 적힌모델,
                     "왜": "어느 모델로 쓰는지 SKILL.md 가 말하지 않는다"})
    return hits


def places_the_gate_rejects_the_confirmed_report() -> list:
    """확정본을 게이트에 돌려 걸리는 자리. 걸리면 스킬이 닿을 수 없는 목표다.

    게이트가 확정된 글 자체를 반려하면, 모델이 글자까지 똑같이 써도 통과하지
    못한다. 고쳐쓰기는 끝없이 돌고, 어느 판도 쓸 수 없다. 실제로 그랬다 —
    뼈대가 문단 자리를 한 칸 밀려 적은 네 자리와, 문장을 박을 때마다 블록 끝에
    붙여 차례가 뒤집힌 예순여덟 자리를 게이트가 걸고 있었다. 확정본은 잣대이지
    고칠 것이 아니므로, 걸리면 스킬 쪽이 틀린 것이다.

    `check_numbers.py` 를 따로 부른다. 그 파일은 보고서를 재는 쪽이고 스킬을
    고칠 때마다 함께 보지는 않아서, 어긋나도 아무도 모른 채 판이 돌았다.
    """
    import json as _json
    import subprocess
    import sys as _sys
    확정본 = ROOT / "report/report.final.md"
    검사기 = ROOT / "scripts/check_numbers.py"
    if not 확정본.exists() or not 검사기.exists():
        return []
    try:
        r = subprocess.run(
            [_sys.executable, str(검사기), "--report", str(확정본)],
            capture_output=True, text=True, encoding="utf-8", timeout=300,
            cwd=str(ROOT))
    except Exception as e:                      # noqa: BLE001
        return [{"게이트를 돌리지 못했다": str(e)[:120]}]
    s = r.stdout or ""
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j <= i:
        return [{"게이트가 판정을 내지 않았다": (r.stderr or s)[:120]}]
    try:
        d = _json.loads(s[i:j + 1])
    except Exception:                           # noqa: BLE001
        return [{"게이트 판정을 읽지 못했다": s[i:i + 120]}]
    흠 = []
    for k, v in d.items():
        if isinstance(v, list) and v:
            첫 = v[0]
            말 = (" / ".join(f"{a} {b}" for a, b in 첫.items())
                  if isinstance(첫, dict) else str(첫))
            흠.append({"판정": k, "건수": len(v), "첫 자리": 말[:110]})
    return 흠


def settings_the_readme_and_opencode_disagree_on() -> list:
    """`README.md` 와 `opencode.json` 이 같은 설정을 다르게 말하는 자리.

    교수님은 리드미를 읽고 `opencode.json` 을 그대로 쓰신다. 둘이 다른 말을
    하면 어느 쪽이 맞는지 알 수 없다. 실제로 리드미가 `토큰 상한은 적지
    않았습니다` 라고 적은 채 `opencode.json` 에는 `limit` 이 들어 있었다.
    리드미 안에 붙여 둔 설정 보기도 실제 파일과 맞는지 함께 본다.
    """
    import json as _json
    rd = ROOT / "README.md"
    oc = ROOT / "opencode.json"
    if not rd.exists() or not oc.exists():
        return []
    글 = rd.read_text(encoding="utf-8")
    try:
        d = _json.loads(oc.read_text(encoding="utf-8"))
        m = d["providers"]["upstage"]["models"]["solar-pro4"]
    except Exception as e:                       # noqa: BLE001
        return [{"opencode.json 을 읽지 못했다": str(e)[:100]}]
    흠 = []
    세기 = (m.get("settings") or {}).get("reasoningEffort")
    if 세기 and f'"reasoningEffort": "{세기}"' not in 글:
        흠.append({"리드미가 말하지 않는 값": f"reasoningEffort {세기}"})
    한도 = m.get("limit") or {}
    if 한도 and "토큰 상한은 적지 않았" in 글:
        흠.append({"리드미는 안 적었다는데 파일에는 있다":
                   f"limit {한도}"})
    for 키, 값 in 한도.items():
        if str(값) not in 글 and f"{값:,}" not in 글:
            흠.append({"리드미에 없는 한도": f"{키} {값}"})
    if not 한도 and "limit" in 글 and '"limit": {' in 글:
        흠.append({"리드미는 limit 을 보여 주는데 파일에는 없다": "limit"})
    return 흠


def a_pin_said_twice_in_two_shapes() -> list[dict]:
    """못 박은 문장과 거의 같은데 다르게 적힌 비핀 줄을 찾는다.

    한 글자도 바꾸지 말라고 해 놓고, 같은 파일 안에 그 문장을 다른 어순,
    다른 띄어쓰기, 다른 수로 한 번 더 적어 둔 자리가 있었다. 모델은 둘
    가운데 가까운 쪽을 고르므로 판마다 다른 쪽이 나온다.

    실제로 걸린 것들이다. 수율 오차를 핀은 `65%` 라 하고 설명은 `절반` 이라
    했고, 7.3 의 `허용` 보기가 핀의 앞쪽 반만 적어 두어 모델이 짧은 쪽을
    썼다. 2절 AiZynthFinder 문장은 어순이 아예 달랐다.

    목록에 적힌 설명문(`- 부산물 수 — ...` 꼴)은 핀 바로 위에서 무엇을 쓸지
    이르는 말이라 뺀다. 그것까지 세면 뼈대가 말을 할 수 없다.
    """
    import difflib
    핀 = [s for _, s in pinned_sentences()]
    out = []
    for 이름 in ("report_outline.md", "placement.md", "style.md"):
        try:
            줄들 = read(이름).split("\n")
        except Exception:
            continue
        for i, 줄 in enumerate(줄들, 1):
            if re.match(r"^\s*`", 줄):
                continue                      # 핀 줄 자신
            s = re.sub(r"\s+", " ", 줄).strip()
            if len(s) < 30 or s.lstrip().startswith(("- ", "* ", "| ")):
                continue                      # 목록은 쓸 것을 이르는 말이다
            s납 = s.replace(" ", "")
            for 핀문 in 핀:
                핀납 = re.sub(r"\s+", "", 핀문)
                if 핀납 in s납:
                    continue                  # 글자 그대로면 문제가 아니다
                if difflib.SequenceMatcher(None, 핀납, s납).ratio() >= 0.80:
                    out.append({"파일": 이름, "줄": i,
                                "핀": 핀문[:40], "뼈대": s[:48]})
                    break
    return out


def a_pin_spot_nobody_can_read() -> list[dict]:
    """자리 안내를 검사기가 해석하지 못하는 핀을 찾는다.

    핀 뒤에 붙는 자리글은 `— 1번째 문단의 3번째 문장` 꼴이어야
    `check_numbers.py` 의 `_SPOT` 이 읽는다. 그 꼴이 아니면 그 검사기는
    `if not told: continue` 로 조용히 넘어간다. 자리를 안 적어 둔 것과 같은데,
    적은 쪽은 적었다고 안다.

    실제로 7.2 의 핀 셋이 `— 뼈대가 적은 자리` 라고 적혀 몇 판을 그냥 지나갔다.
    """
    out = []
    armed = False
    for i, 줄 in enumerate(read("report_outline.md").split("\n"), 1):
        if "그대로 옮겨 적는다" in 줄:
            armed = True
            continue
        if not armed:
            continue
        m = re.match(r"^\s*`(.+?)`(.*)$", 줄)
        if not m:
            if 줄.strip():
                armed = False
            continue
        꼬리 = (m.group(2) or "").strip()
        if not 꼬리:
            continue                      # 자리를 아예 안 적은 것은 다른 검사 몫
        if not re.search(r"\d+\s*번째\s*문단", 꼬리):
            out.append({"줄": i, "핀": m.group(1)[:40], "자리글": 꼬리[:40]})
    return out


def the_outline_miscounts_its_own_pins() -> list[dict]:
    """몇 개를 박았다고 말해 놓고 다른 수를 박은 자리를 찾는다.

    7.2 가 `다섯째와 여섯째는 글자로 박아 두었다` 라고 했는데 실제로는 첫째,
    셋째, 다섯째, 여섯째 넷이 박혀 있었다. 그 말을 읽은 모델은 첫째와 셋째를
    제 문장으로 짓고, 박힌 핀 둘이 그대로 사라진다.

    `N문장` 선언과 그 절의 핀 수도 함께 본다. 7.3 이 `본문 5문장` 이라 해 놓고
    6개를 박아, 모델이 핀 하나를 반드시 버려야 했다.
    """
    차례 = {"첫": 1, "첫째": 1, "둘째": 2, "셋째": 3, "넷째": 4,
            "다섯째": 5, "여섯째": 6, "일곱째": 7, "여덟째": 8}
    줄들 = read("report_outline.md").split("\n")
    out = []

    # 소절마다 핀 수와 선언을 모은다
    절, 말, 핀수 = None, {}, {}
    armed = False
    for 줄 in 줄들:
        m = re.match(r"^#+\s*(\d+(?:\.\d+)?)\.?\s", 줄)
        if m:
            절 = m.group(1)
        if 절 and "글자로 박아 두었다" in 줄:
            말[절] = 줄
        if "그대로 옮겨 적는다" in 줄:
            armed = True
            continue
        if armed:
            if re.match(r"^\s*`", 줄):
                핀수[절] = 핀수.get(절, 0) + 1
                continue
            if 줄.strip():
                armed = False

    for 절, 줄 in 말.items():
        센 = {v for k, v in 차례.items() if re.search(rf"(?<![가-힣]){k}(?=[,와은는 ])", 줄)}
        if 센 and 핀수.get(절) and len(센) != 핀수[절]:
            out.append({"절": 절, "말한 수": len(센), "박힌 수": 핀수[절],
                        "말": 줄.strip()[:54]})
    return out


def skill_md_miscounts_the_pins() -> list[dict]:
    """`SKILL.md` 가 말하는 핀 개수가 실제와 다른 자리를 찾는다.

    모델이 맨 처음 읽는 파일이 개수를 틀리게 알려 주면, 개수를 가늠자로 쓰는
    모델은 그 언저리에서 다 했다고 본다. 한동안 `일흔다섯 개` 라고 적힌 채
    여든일곱 개가 돌았고, 그 뒤 `여든 가까이` 라고 적힌 채 119개가 돌았다.
    """
    실제 = len(pinned_sentences())
    out = []
    for i, 줄 in enumerate((REFS.parent / "SKILL.md").read_text(encoding="utf-8").split("\n"), 1):
        if "박혀 있다" not in 줄:
            continue
        for m in re.finditer(r"(\d[\d,]*)\s*개", 줄):
            적힌 = int(m.group(1).replace(",", ""))
            if 적힌 != 실제:
                out.append({"줄": i, "적힌 수": 적힌, "실제": 실제,
                            "글": 줄.strip()[:50]})
    return out


def heading_levels_that_fight_the_confirmed_report() -> list[dict]:
    """스킬 파일이 적은 제목 급수가 확정된 보고서와 다른 자리를 찾는다.

    소절(`5.1`, `7.1`~`7.4`)은 `###` 세 개다. `placement.md` 가 그 다섯을
    모두 `##` 두 개로 적어 둔 적이 있다. 뼈대는 7절 넷을 `###` 로 적어
    두어서 거기서는 뼈대가 이겼지만, 5.1 은 뼈대에도 자리가 멀어 모델이
    `## 5.1` 로 썼다.

    급수 하나가 틀리면 그 소절이 위 절과 같은 급수가 된다. 검사기는 위 절의
    본문을 거기서 끊어 세므로 5절이 861자로 잡혔다 — 확정본은 2,151자다.
    그리고 그 소절의 못 박은 문장 일곱 개가 전부 다른 절 것으로 세어졌다.
    제목 글자 세 개가 한 판을 통째로 버리게 만든다.
    """
    확정 = (ROOT / "report/report.final.md").read_text(encoding="utf-8")
    참 = {}
    for line in 확정.splitlines():
        m = re.match(r"^(#{2,4})\s+(.+?)\s*$", line)
        if m:
            참[m.group(2)] = len(m.group(1))
    흠 = []
    for f in sorted(REFS.glob("*.md")) + [REFS.parent / "SKILL.md"]:
        글 = f.read_text(encoding="utf-8")
        for i, line in enumerate(글.splitlines(), 1):
            m = re.match(r"^(#{2,4})\s+(.+?)\s*$", line)
            if not m:
                continue
            제목 = m.group(2)
            참급수 = 참.get(제목)
            if 참급수:
                if len(m.group(1)) != 참급수:
                    흠.append({
                        "파일": f.name, "줄": i, "제목": 제목,
                        "적힌 급수": "#" * len(m.group(1)),
                        "확정본 급수": "#" * 참급수,
                    })
    return 흠


CHECKS = {
    "제목 급수가 확정본과 다른 자리": heading_levels_that_fight_the_confirmed_report,
    "자리 안내를 검사기가 못 읽는 핀": a_pin_spot_nobody_can_read,
    "박았다고 말한 수와 실제 핀 수가 다른 절": the_outline_miscounts_its_own_pins,
    "SKILL.md 가 말하는 핀 개수": skill_md_miscounts_the_pins,

    "못 박은 문장을 두 꼴로 적어 둔 자리": a_pin_said_twice_in_two_shapes,
    "못 박겠다고 하고 안 박은 자리": declared_but_not_pinned,
    "고정 문장이 금지어를 품은 자리": pins_that_break_the_style_guide,
    "고정 문장이 시트에 없는 수를 쓴 자리": pins_with_a_number_not_in_the_sheet,
    "뽑은 파일이 원본보다 오래된 자리": sheets_older_than_their_source,
    "SKILL.md 와 references/ 가 어긋난 자리": files_skill_names_but_does_not_have,
    "게이트와 뼈대가 문장 수를 다르게 말한 자리": caps_the_gate_and_the_outline_disagree_on,
    "뼈대가 제 본문에 금지어를 쓰는 자리": banned_words_the_skill_itself_teaches,
    "제출 파일 이름을 네 파일이 다르게 말한 자리": the_submission_file_name_four_places_say,
    "네 자리 복사본이 어긋난 자리": copies_that_drifted,
    "자리표와 뼈대가 글자 수를 두고 다투는 자리": places_where_the_placement_sheet_fights_the_outline,
    "스킬이 제 본문에 쓴 금지어 가운데 새어 나간 자리": leaked_words_the_skill_still_writes,
    "못 박은 문장과 자리표가 같은 수를 두 번 말하는 자리": numbers_the_pin_and_the_placement_sheet_both_say,
    "스킬이 생성기 돌리는 법을 말하는 자리": places_where_the_skill_tells_how_to_run_it,
    "파일 둘이 같은 문장을 되풀이하는 자리": the_same_sentence_in_two_files,
    "파일마다 범위를 다르게 말하는 자리": ranges_two_files_say_differently,
    "상한과 문단 구성이 부딪히는 자리": sections_whose_shape_fights_their_cap,
    "스킬과 설정 파일이 설정을 다르게 말하는 자리": settings_the_skill_and_the_json_disagree_on,
    "게이트가 확정본을 거부하는 자리": places_the_gate_rejects_the_confirmed_report,
    "리드미와 opencode.json 이 설정을 다르게 말하는 자리": settings_the_readme_and_opencode_disagree_on,
}

# 아래 셋은 새로 넣은 검사라 아직 거칠다. 뼈대가 글머리 없는 나열을 줄바꿈으로
# 잇는 자리를 "끊겼다" 고 잘못 부른다. 흠으로 세지 않고 경고로만 낸다 — 글이
# 실제로 잘린 자리(0절 넷째 자리, 7.2 여섯 가지 목록, 7.4 비문)는 이것으로
# 찾아내 고쳤고, 다시 생기면 여기 눈에 띈다.
WARNINGS = {
    "글이 한가운데서 잘렸을 수 있는 자리": lines_cut_in_half,
    "말한 수만큼 항목이 없을 수 있는 자리": promises_more_items_than_it_lists,
    "고정 문장을 지시문이 바꿔 썼을 수 있는 자리": pins_the_prose_rewrites,
}


def main() -> int:
    found = 0
    for title, fn in CHECKS.items():
        hits = fn()
        mark = "OK  " if not hits else "흠  "
        print(f"{mark}{title}: {len(hits)}")
        for hit in hits[:6]:
            print("      " + " / ".join(f"{k} {v}" for k, v in hit.items()))
        if len(hits) > 6:
            print(f"      ... {len(hits) - 6} 자리 더")
        found += len(hits)
    print()
    for title, fn in WARNINGS.items():
        hits = fn()
        print(f"{'--  ' if not hits else '경고 '}{title}: {len(hits)}")
        for hit in hits[:4]:
            print("      " + " / ".join(f"{k} {v}" for k, v in hit.items()))
        if len(hits) > 4:
            print(f"      ... {len(hits) - 4} 자리 더")
    print()
    print(f"고정 문장 {len(pinned_sentences())}개")
    print("흠 없음" if not found else f"흠 {found} 자리")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
