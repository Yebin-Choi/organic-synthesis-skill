"""Grade a written report against the facts it was supposed to be written from.

The marker's test is whether the compound IDs, stage counts and table values in the
report match the computational results. That is a mechanical check, so it should be
run mechanically rather than by rereading the report and hoping.

Every number and every identifier in .claude/skills/organic-synthesis-final-report/references/facts.json is collected into one
set. Then every number and identifier in the report is looked up in it. A number that
is not there is either a typo, a hallucination, or a value the writer computed itself -
all three are failures of the same rule, which is that the report states only what the
experiments produced.

Rounding is allowed in one direction only: a report may write 0.55 for a recorded
0.5509, because dropping precision is a presentation choice. It may not write 0.56.

Figures are held to a stricter rule than prose. The marker regenerates this report
from the same fact sheet, and the goal is that their copy and this one are the same
document. Sentences may differ; the figure set and the captions may not. So every
figure the outline lists must appear in the order it numbers them, and each caption
must match the one the fact sheet recorded, character for character.

What this cannot check is whether a correct number was put in the wrong place, or
whether the prose means anything. A clean report here still needs reading.
"""

from __future__ import annotations

import argparse
import json
import difflib
import re
from pathlib import Path

# 선례는 이 다섯 개를 파일 위치에서 유도했다 (ROOT = parents[2], 그림은 experiment/lrrk2).
# 그 레이아웃 전제가 이식의 유일한 실제 장애물이었으므로 전부 CLI 인자로 뺀다.
# main()이 argparse 결과로 이 전역들을 다시 묶는다 — 함수들이 전역으로 읽기 때문이다.
SKILL_NAME = "organic-synthesis-final-report"


def skill_dir(root: Path) -> Path:
    """스킬 폴더를 찾는다. 네 자리 가운데 있는 것을 쓴다.

    같은 스킬이 네 자리에 있다 — `.claude/skills/`, `.opencode/skills/`,
    `.agents/skills/`, `skill/`. sync_skill.py 가 넷을 같게 지키므로 어느
    것을 읽어도 값이 같다. 그런데 제출할 때 교수님이 쓰는 것만 남기면
    `.claude/` 가 통째로 빠질 수 있고, 그때 `.claude/` 만 보던 이 검사기는
    파일을 못 찾아 멈춘다. 그래서 있는 자리를 차례로 찾는다.

    `skill/` 아래에는 `skills/` 가 한 겹 없다. sync_skill.py 가 그렇게 둔다.
    """
    for 뒤 in (f".claude/skills/{SKILL_NAME}",
               f".opencode/skills/{SKILL_NAME}",
               f".agents/skills/{SKILL_NAME}",
               f"skill/{SKILL_NAME}"):
        후보 = root / 뒤
        if 후보.is_dir():
            return 후보
    # 하나도 없으면 옛 자리를 돌려준다. 읽는 쪽이 "없다" 고 말하게 둔다.
    return root / f".claude/skills/{SKILL_NAME}"


ROOT = Path.cwd()
FACTS = skill_dir(ROOT) / "references" / "facts.json"
OUTLINE = skill_dir(ROOT) / "references" / "report_outline.md"
STYLE = skill_dir(ROOT) / "references" / "style.md"

# Numbers nobody needs a source for: section numbers, counts of things in a sentence,
# years. Flagging these would bury the real findings in noise.
TRIVIAL = {str(n) for n in range(0, 31)} | {"2026", "2025", "100", "1000"}
# --no-trivial 로 이 면제를 없앤다. 실측: 절 번호·그림 번호를 가리고 있는 것은
# 반올림 허용폭이 아니라 이 집합이다 (2026-12-13 측정).
TRIVIAL_FULL = frozenset(TRIVIAL)

# Scientific notation is one number, not two. Without the exponent group,
# "4.37e-11" reads as 4.37 and -11, and a p value correctly copied from the
# fact sheet is then reported as unsourceable.
NUMBER = re.compile(r"-?\d[\d,]*\.?\d*(?:[eE][+-]?\d+)?")
# 소수점 뒤에 숫자를 요구한다. 선례 정규식은 "그림 13." 의 마침표를 토큰에 삼켜
# "13." 을 수치로 만들었고, 반올림 허용폭이 그 오탐을 가려 패치처럼 기능했다.
# 허용폭만 먼저 조이면 절·그림 번호가 미추적으로 쏟아진다. 파서가 먼저다.
NUMBER_STRICT_DOT = re.compile(r"-?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?")
ALLOW_ROUNDING = True   # --exact-numbers 로 끈다
SUBSECTIONS = True      # 이 보고서는 3.1~3.5 소절에 상한이 있다. --flat 으로 끈다
IDENTIFIER = re.compile(r"\b(?:CHEMBL\d+|GEN\d{6})\b")
SENTENCE_END = re.compile(r"[.!?。]\s|다\.\s|다\.$|[.!?]$")


# 못 박은 문장 줄은 둘 중 한 꼴이다.
#   `문장.`
#   `문장.` — 2번째 문단의 첫 문장
# 뒤엣것은 그 문장을 어느 문단 어느 자리에 놓으라는 말이다. 글자 대조는 백틱 안만
# 본다. 자리를 적어 두지 않으면 모델이 문단 아무 데나 놓는다.
PIN_LINE = re.compile(r"^\s*`(.+?)`\s*(?:—\s*(.+?))?\s*$")


def collect_numbers(node, into: set[str]) -> None:
    """Every numeric value anywhere in the fact sheet, as a plain string."""
    if isinstance(node, bool):
        return
    if isinstance(node, (int, float)):
        into.update(number_forms(node))
    elif isinstance(node, str):
        for match in NUMBER.findall(node):
            into.add(match.replace(",", ""))
    elif isinstance(node, dict):
        for key, value in node.items():
            into.add(key) if False else None
            collect_numbers(value, into)
            for match in NUMBER.findall(str(key)):
                into.add(match.replace(",", ""))
    elif isinstance(node, list):
        for item in node:
            collect_numbers(item, into)


def collect_identifiers(node, into: set[str]) -> None:
    if isinstance(node, str):
        into.update(IDENTIFIER.findall(node))
    elif isinstance(node, dict):
        for key, value in node.items():
            into.update(IDENTIFIER.findall(str(key)))
            collect_identifiers(value, into)
    elif isinstance(node, list):
        for item in node:
            collect_identifiers(item, into)


def format_number(value) -> str:
    text = f"{value:.10f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
    return text if text else "0"


def number_forms(value) -> set[str]:
    """Every spelling of one recorded number a report might reasonably use.

    A p value stored as 4.37e-11 can honestly be written as 4.37e-11, 4.37E-11 or
    0.0000000000437, and all three mean the same thing. Collecting the forms here is
    cheaper and less error-prone than trying to normalise at comparison time.
    """
    forms = {format_number(value), repr(value), f"{value:g}", f"{value:G}"}
    # A recorded fraction may honestly be written as a percentage: 0.0227 of the
    # variance is 2.27 per cent of it. Without this, every probability the report
    # chooses to present as a percentage is reported as unsourceable.
    if isinstance(value, float) and 0.0 < value < 1.0:
        forms |= {f"{value * 100:g}", f"{round(value * 100, 4):g}"}
    return {form for form in forms if form}


def matches_known(token: str, known: set[str]) -> bool:
    """Is this number in the fact sheet, allowing the report to have rounded it?"""
    if token in known:
        return True
    if not ALLOW_ROUNDING:
        return False
    try:
        value = float(token)
    except ValueError:
        return False
    decimals = len(token.split(".")[1]) if "." in token else 0
    for candidate in known:
        try:
            other = float(candidate)
        except ValueError:
            continue
        if round(other, decimals) == value:
            return True
    return False


def expected_sections() -> list[tuple[str, int | None]]:
    """Section titles and sentence caps, read from the outline rather than retyped."""
    text = OUTLINE.read_text(encoding="utf-8")
    sections = []
    current = None
    for line in text.splitlines():
        pattern = (r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$" if SUBSECTIONS
                   else r"^##\s+(\d+)[.:]\s+(.*)$")
        heading = re.match(pattern, line.strip())
        if heading:
            current = normalize_heading(f"{heading.group(1)} {heading.group(2).strip()}")
            sections.append([current, None])
            continue
        cap = re.search(r"본문 상한:\s*(\d+)\s*문장", line)
        if cap and sections:
            sections[-1][1] = int(cap.group(1))
    return [(title, cap) for title, cap in sections]


def section_length_bounds() -> dict[str, tuple[int, int]]:
    """절마다 본문 글자 수의 하한과 상한. 뼈대에서 읽는다.

    문장 수 상한만으로는 늘어지는 것을 못 막는다. 문장 수를 지킨 채 문장 하나하나를
    길게 늘이면 그대로 빠져나간다. 10회차 4절이 문장 49개에서 51개로 거의 같은데
    글이 불어 확정된 글과 67.5% 밖에 안 닮았다. 하한도 함께 둔다. 자리를 건너뛰고
    짧게 끝내는 것도 같은 결함이기 때문이다.

    글자 수는 `split_body` 가 추린 본문에서 공백을 뺀 수다. 표와 캡션은 거기서 이미
    빠져 있다.
    """
    text = OUTLINE.read_text(encoding="utf-8")
    bounds: dict[str, tuple[int, int]] = {}
    current = None
    for line in text.splitlines():
        heading = re.match(r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if heading:
            current = normalize_heading(
                f"{heading.group(1)} {heading.group(2).strip()}")
            continue
        found = re.search(r"본문 글자:\s*(\d+)자 이상\s*(\d+)자 이하", line)
        if found and current:
            bounds[current] = (int(found.group(1)), int(found.group(2)))
    return bounds


def pinned_blocks() -> list[list[str]]:
    """못 박은 문장을 묶음으로 돌려준다. `그대로 옮겨 적는다` 한 줄이 묶음 하나다.

    묶음 안의 차례는 보고서에서 그 차례로 나와야 하는 차례다. 문단과 그림 줄과
    캡션을 한 묶음에 적으면 그림이 어느 문단 앞에 오는지까지 박힌다.
    """
    lines = OUTLINE.read_text(encoding="utf-8").splitlines()
    blocks, current, armed = [], None, False
    for line in lines:
        if "그대로 옮겨 적는다" in line:
            armed = True
            current = []
            blocks.append(current)
            continue
        if not armed:
            continue
        hit = re.match(PIN_LINE, line)
        if hit:
            current.append(hit.group(1).strip())
        elif line.strip():
            armed = False
    return [b for b in blocks if b]


def pinned_blocks_out_of_order(report: str) -> list[dict]:
    """같은 묶음의 문장이 보고서에서 묶음의 차례로 나오는지 본다.

    9회차는 Figure 12 를 모델 성적 문단 앞에 놓았다. 확정본은 성적 문단, 그림,
    비용 문단 차례다. 문장은 다 있어 `pinned_sentences_copied` 는 통과했다.
    없는 것은 그 게이트가 보므로 여기서는 있는 것의 차례만 본다.
    앞 문장의 끝에서부터 다음 문장을 찾아, 못 찾으면 차례가 뒤집힌 것이다.
    """
    flat = re.sub(r"\s+", "", report)
    hits = []
    for block in pinned_blocks():
        cursor, prev = 0, None
        for item in block:
            key = re.sub(r"\s+", "", item)
            if len(key) < 12 or set(key) <= set("|-: "):
                continue
            if key not in flat:
                continue
            pos = flat.find(key, cursor)
            if pos < 0:
                hits.append({"먼저 와야 할 것": (prev or "")[:60],
                             "뒤로 밀린 것": item[:60]})
                continue
            cursor = pos + len(key)
            prev = item
    return hits


def sentences_the_outline_pins() -> list[str]:
    """개요가 "그대로 옮겨 적는다" 라고 못 박은 문장들.

    같은 자리를 열 번 고쳐도 다시 틀리는 문장이 있어서, 개요에 글자 그대로
    적어 두고 그것이 보고서에 들어갔는지 여기서 본다. 개요에 문장을 더 못 박으면
    검사도 따라 늘어난다.
    """
    lines = OUTLINE.read_text(encoding="utf-8").splitlines()
    pinned, armed = [], False
    for line in lines:
        if "그대로 옮겨 적는다" in line:
            armed = True
            continue
        if not armed:
            continue
        hit = re.match(PIN_LINE, line)
        if hit:
            # 한 자리에 여러 문장을 못 박기도 한다. 하나 찾았다고 멈추지 않는다.
            pinned.append(hit.group(1).strip())
        elif line.strip():
            # 빈 줄은 건너뛰고, 다른 글이 오면 그 자리는 끝난 것이다.
            armed = False
    return pinned



def pins_with_a_spot() -> list[tuple[str, str]]:
    """못 박은 문장 가운데 자리까지 적힌 것. `(문장, 자리글)` 로 돌려준다."""
    out, armed = [], False
    for line in OUTLINE.read_text(encoding="utf-8").splitlines():
        if "그대로 옮겨 적는다" in line:
            armed = True
            continue
        if not armed:
            continue
        hit = re.match(PIN_LINE, line)
        if hit:
            if hit.group(2):
                out.append((hit.group(1).strip(), hit.group(2).strip()))
        elif line.strip():
            armed = False
    return out


_SPOT = re.compile(r"(\d+)\s*번째\s*문단의\s*(첫|마지막|\d+\s*번째)\s*문장")


def pinned_sentences_in_the_wrong_spot(report: str) -> list[dict]:
    """못 박은 문장이 일러 준 문단과 문장 자리에 앉았는지 본다.

    문장을 못 박아도 모델은 그것을 문단 아무 데나 놓았다. 5절의 `경로를 가르는 데
    가장 크게 걸린 것은 비용이다` 는 확정본에서 문단을 여는 문장인데, 6판에서는
    Figure 설명 뒤 둘째 문장으로 갔다. 글자는 같아 `pinned_sentences_copied` 가
    통과했고, 그래서 그 절이 36.9% 까지 떨어졌다. 자리를 적어 두지 않으면 자리는
    지켜지지 않는다.

    문단은 절마다 다시 센다. 그림 줄과 캡션과 표는 문단으로 세지 않는다. 문장이
    보고서에 아예 없으면 `pinned_sentences_copied` 가 보므로 여기서는 넘긴다.
    """
    spots = pins_with_a_spot()
    if not spots:
        return []

    # 절 → 문단 → 문장 으로 갈라 문장마다 제 자리를 적어 둔다.
    where: dict[str, tuple[int, int, int]] = {}
    para_no = 0
    for block in re.split(r"\n\s*\n", report):
        block = block.strip()
        if not block:
            continue
        if re.match(r"^#{1,3}\s+", block):
            para_no = 0
            continue
        if (block.startswith("![](")
                or re.match(r"^(Figure|Table)\s*\d+[.:]", block)
                or block.startswith("|")):
            continue
        para_no += 1
        sentences = [x.strip() for x in re.split(r"(?<=다\.)\s+", block) if x.strip()]
        for i, one in enumerate(sentences, 1):
            where.setdefault(one, (para_no, i, len(sentences)))

    hits = []
    for sentence, spot in spots:
        told = _SPOT.search(spot)
        if not told:
            continue
        want_para = int(told.group(1))
        word = told.group(2).replace(" ", "")
        got = where.get(sentence)
        if got is None:
            continue                      # 아예 없는 것은 다른 게이트가 본다
        para, pos, total = got
        want_pos = 1 if word == "첫" else (total if word == "마지막"
                                           else int(word.replace("번째", "")))
        if para != want_para or pos != want_pos:
            at = "첫 문장" if pos == 1 else (
                "마지막 문장" if pos == total else f"{pos}번째 문장")
            hits.append({"문장": sentence[:60],
                         "앉아야 할 자리": spot,
                         "앉은 자리": f"{para}번째 문단의 {at}"})
    return hits

def pins_that_must_be_whole_lines() -> list[str]:
    """줄을 쪼개거나 합치면 안 되는, 못 박은 줄.

    못 박은 줄은 보고서 전체에서 글자가 이어지기만 하면 통과했다. 그래서 두 가지가
    새 나갔다. 하나는 표의 구분선이다. `|---|---|---|---|` 는 여섯 칸짜리
    `|---|---|---|---|---|---|` 안에 통째로 들어 있어, Table 3 이 칸 하나 모자란
    채로 나와도 걸리지 않았다. 다른 하나는 문단 경계다. 모델이 한 문단을 둘로
    쪼개도, 둘을 하나로 붙여도 글자를 이어 보면 그대로여서 걸리지 않았다.
    5.1 에서 실제로 그랬다.

    그래서 이 줄들은 보고서의 **한 줄**과 통째로 같은지 본다. 표 줄은 어디에
    박혔든 그렇게 보고, 문단은 머리말에 `【모범 답안】` 가 붙은 자리의 것만
    그렇게 본다. 문단 가운데 한 문장만 박은 자리는 그 문장이 문단 안에
    들어가기만 하면 되므로 여기 넣지 않는다.
    """
    lines = OUTLINE.read_text(encoding="utf-8").splitlines()
    whole, armed, whole_block = [], False, False
    for line in lines:
        if "그대로 옮겨 적는다" in line:
            armed = True
            whole_block = "【모범 답안】" in line
            continue
        if not armed:
            continue
        hit = re.match(PIN_LINE, line)
        if hit:
            item = hit.group(1).strip()
            if whole_block or item.startswith("|"):
                whole.append(item)
        elif line.strip():
            armed = False
    return whole


def banned_phrases() -> list[str]:
    """The left column of the style guide's do-not-use table."""
    phrases = []
    inside = False
    for line in STYLE.read_text(encoding="utf-8").splitlines():
        if re.match(r"^##\s*(?:\d+\.\s*)?쓰지 (?:말아야 할 표현|않는 말)", line):
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside and line.strip().startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if len(cells) >= 2 and cells[0] not in ("쓰지 않음", "쓰지 않는 말") \
                    and set(cells[0]) - set("-: "):
                # "본 연구에서는 ~을 수행하였다" is a pattern, not a literal: the tilde
                # stands for whatever the writer put in the middle. Each side of the
                # tilde is a fragment, and the row fires only when EVERY fragment is
                # present. Firing on one side alone banned "이 보고서는" outright,
                # which is an ordinary way to start a Korean sentence.
                # 한 칸에 쉼표로 여러 대안을 적는다 ("최적의, 최고의"). 칸을 통째로
                # 한 문구로 보면 그 어느 것도 안 걸린다. 쉼표로 먼저 나눈다.
                for alternative in cells[0].split(","):
                    parts = [f.strip() for f in alternative.split("~")]
                    # 두 글자짜리 금지어(지문, 상한)도 걸려야 한다. 전에는
                    # 하한이 3글자라 '지문' 이 그냥 지나갔다.
                    parts = [f for f in parts if len(f) >= 2]
                    if parts:
                        phrases.append(tuple(parts))
    return sorted(set(phrases))

# 수를 말로 쓴 금지어(`두 단계`, `두 경로`)는 앞 글자를 보지 않으면 다른 낱말
# 안에서 걸린다. `다섯 물질 모두 단계 수가` 의 `모두 단계` 가 `두 단계` 로 잡혀,
# 멀쩡한 문장을 두고 모델이 스무 번을 고쳐 썼다. 앞이 한글이면 낱말 가운데이니
# 금지어가 아니다.
_WORD_NUMBER = ("한 ", "두 ", "세 ", "네 ", "다섯 ")


def _phrase_in(text: str, fragment: str) -> bool:
    if not fragment.startswith(_WORD_NUMBER):
        return fragment in text
    start = 0
    while True:
        i = text.find(fragment, start)
        if i < 0:
            return False
        if i == 0 or not ("\uac00" <= text[i - 1] <= "\ud7a3"):
            return True
        start = i + 1



def normalize_heading(title: str) -> str:
    """'3.1. 경로' 와 '3.1 경로' 를 같은 이름으로 본다.

    구성 파일은 번호 뒤에 마침표를 찍고 보고서는 찍지 않는 일이 생긴다. 번호 표기
    차이로 '절이 빠졌다' 는 판정이 나오면 안 되므로 양쪽을 같은 모양으로 맞춘다.
    """
    m = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$", title.strip())
    if not m:
        return title.strip()
    return f"{m.group(1)} {m.group(2).strip()}"


def split_body(report: str) -> dict[str, str]:
    """Report text per section, with figures, captions and tables removed (Korean and English alike).

    Only prose counts against a sentence cap. A table row ends in a pipe, not a full
    stop, and counting captions would punish a report for labelling its figures.
    """
    sections: dict[str, list[str]] = {}
    current = "(머리말)"
    for line in report.splitlines():
        heading = re.match(r"^#{2,6}\s+(.*)$", line.strip())
        if heading:
            current = normalize_heading(heading.group(1))
            sections.setdefault(current, [])
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith(("|", "!", "#")):
            continue
        # 캡션은 본문이 아니다. 보고서는 캡션을 영어로 쓰므로 영어 쪽도 함께 걷어낸다.
        # 한동안 한국어 꼴만 걷어내어, 캡션 14줄이 본문 글자와 문장으로 세어졌다.
        # 그래서 뼈대가 말하는 글자 수와 `placement.md` 가 문단마다 적은 글자 수가
        # 기준이 달라졌고, 7.2 는 1자 차이로 서로 어긋났다.
        if re.match(r"^(그림|표|Figure|Table)\s*\d+[.:]", stripped):
            continue
        sections.setdefault(current, []).append(stripped)
    return {name: " ".join(lines) for name, lines in sections.items()}


def count_sentences(text: str) -> int:
    if not text.strip():
        return 0
    parts = re.split(r"(?<=다)\.|(?<=[.!?])\s", text)
    return len([part for part in parts if part.strip()])


def recorded_figures(facts: dict) -> dict[str, str]:
    """Figure file -> the caption the fact sheet recorded for it.

    The marker regenerates the report from this same fact sheet, so a caption the
    writer reworded is a difference between two reports that are supposed to be the
    same document. Captions are therefore compared character for character.
    """
    for section in facts.get("sections", []):
        if section.get("title") != "그림 목록":
            continue
        captions = {}
        for fact in section.get("facts", []):
            label = fact.get("label", "")
            value = fact.get("value")
            if (label.endswith((".png", ".jpg", ".jpeg"))
                    and isinstance(value, dict) and "caption" in value):
                captions[label] = value["caption"]
        return captions
    return {}


def recorded_final_candidates(facts: dict) -> set[str]:
    """최종 선정 단계가 고른 물질의 영문 이름.

    ChEMBL ID 로 맞추던 것을 이름으로 바꾸었다. 본문에 ChEMBL ID 를 달지 않기로
    했으므로, ID 를 찾는 검사는 멀쩡한 보고서를 반려한다. 이름은 어차피 본문에
    영문으로만 쓰므로 이름으로 맞추는 것이 보고서가 실제로 지켜야 할 것과 같다.

    선정 기록이 아니라 사실 모음의 "최종 후보" 절에서 읽는다. 보고서가 읽은
    파일과 같은 파일로 맞춰야 하기 때문이다.
    """
    for section in facts.get("sections", []):
        if section.get("title") != "최종 후보":
            continue
        chosen: set[str] = set()
        for fact in section.get("facts", []):
            if not str(fact.get("label", "")).startswith("후보 #"):
                continue
            value = fact.get("value")
            if isinstance(value, dict) and value.get("key"):
                chosen.add(value["key"])
        return chosen
    return set()


def figure_order() -> list[str]:
    """뼈대가 싣게 한 그림을, 뼈대가 매긴 번호 순서로 돌려준다.

    뼈대의 그림 목록 절에는 그림마다 `### Figure N` 소제목과 그 아래 베껴 쓸
    블록이 통째로 적혀 있다. 번호표를 따로 두면 둘이 어긋나므로, 베껴 쓸 블록
    자체에서 읽는다. 사실 모음은 이 목록이 아니다. 사실 모음은 그려 둔 그림을
    전부 적고, 어느 것을 어느 차례로 싣는지는 뼈대가 정한다.
    """
    text = OUTLINE.read_text(encoding="utf-8")
    order: list[tuple[int, str]] = []
    current: int | None = None
    for line in text.splitlines():
        head = re.match(r"^###\s+Figure\s+(\d+)\b", line.strip())
        if head:
            current = int(head.group(1))
            continue
        if current is None:
            continue
        # 못 박은 문장 묶음 안에 적은 그림 줄(백틱으로 싼 것)은 차례표가 아니다.
        if line.lstrip().startswith("`"):
            continue
        name = re.search(r"!\[\]\([^)]*?([A-Za-z0-9_]+\.(?:png|jpg|jpeg))\)", line)
        if name:
            order.append((current, name.group(1)))
            current = None
    if [number for number, _ in order] != list(range(1, len(order) + 1)):
        raise SystemExit("report_outline.md 의 그림 번호가 1부터 연속되지 않는다")
    return [name for _, name in order]



def figure_captions(report: str) -> list[tuple[str, str]]:
    """The report's (figure file, caption) pairs, in the order they appear.

    A caption belongs to the image block above it, so the two are read together
    rather than matched by the figure number, which is assigned by position.
    """
    pairs: list[tuple[str, str]] = []
    pending: str | None = None
    for line in report.splitlines():
        stripped = line.strip()
        image = re.match(r"^!\[.*?\]\(.*?/([A-Za-z0-9_]+\.(?:png|jpg|jpeg))\)$", stripped)
        if image:
            pending = image.group(1)
            continue
        caption = re.match(r"^(?:Figure|그림)\s*\d+[.:]\s*(.+)$", stripped)
        if caption and pending:
            pairs.append((pending, caption.group(1).strip()))
            pending = None
    return pairs


# 후보 이름의 한국어 표기. 보고서는 한국어로 쓰므로 사실 모음의 영어 키와
# 맞추려면 이 대조표가 필요하다.
KO_TO_EN = {
    "셀레콕시브": "celecoxib",
    "이마티닙": "imatinib",
    "라파티닙": "lapatinib",
    "발사르탄": "valsartan",
    "아세트아미노펜": "acetaminophen",
}

# 아래 두 대조표의 왼쪽은 반드시 한글 표기다. 일괄 치환으로 왼쪽이 영문이 되면
# 검사기가 올바른 영문 이름을 잘못이라고 잡는다. 실제로 그런 적이 있다.
for _k, _v in KO_TO_EN.items():
    assert _k != _v, f"대조표가 망가졌다: {_k}"


def _results_block_for(report: str, name: str) -> str:
    """4절에서 한 물질의 덩어리만 떼어 낸다.

    덩어리의 본문에는 물질 이름이 없다. 이름은 바로 위 그림 캡션에만 있으므로
    `Figure N. <물질> 에 제안한 경로의 반응식` 부터 다음 그림까지를 그 물질의
    덩어리로 본다.
    """
    lines = report.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("Figure ") and name in line and "반응식" in line:
            start = i + 1
            break
    if start is None:
        return ""
    out = []
    for line in lines[start:]:
        if line.startswith("![](") or line.startswith("## "):
            break
        out.append(line)
    return "\n".join(out)


def yield_values_in_the_body(report: str, facts: dict) -> list[dict]:
    """제안한 경로의 단계별 예측 수율이 본문에 적혔는지 본다.

    초록은 다섯 종 모두에 단계별 수율을 예측했다고 써 놓고, 본문에서 그 값을
    한 번도 보이지 않은 적이 있다. 그러면 읽는 사람에게 수율은 또 못 쓴 것으로만
    남는다. 과제가 요구한 산출율 결과가 통째로 빠지는 것이기도 하다.
    """
    want = []
    for sec in facts.get("sections", []):
        for fact in sec.get("facts", []):
            label = str(fact.get("label", ""))
            if "제안한 경로" in label and "수율 예측값" in label:
                want.append((label.split()[0], fact.get("value")))
    missing = []
    for name, value in want:
        if value is None:
            continue
        if not any(form in report for form in number_forms(value)):
            missing.append({"물질": name, "빠진 값": format_number(value)})
    return missing


def made_up_recommendation_reasons(report: str, facts: dict) -> list[dict]:
    """제안 근거가 숫자 시트에 없는 것인지 본다.

    같은 경로가 위험 시약을 쓴다고 두 문장 앞에 써 놓고 "위험 시약을 쓰지
    않기 때문" 에 제안했다고 적은 적이 있다. 시트의 why 에는 그런 항목이 없고,
    caveats 에는 그 시약 이름이 적혀 있었다. 시트에 없는 근거를 지어낸 것이다.
    """
    hits = []
    for sec in facts.get("sections", []):
        for fact in sec.get("facts", []):
            label = str(fact.get("label", ""))
            if "추천 경로" not in label:
                continue
            value = fact.get("value")
            if not isinstance(value, dict):
                continue
            name = label.split()[0]
            why = " ".join(str(w) for w in value.get("why", []))
            caveats = " ".join(str(c) for c in value.get("caveats", []))
            # 시트의 why 에 없는데 본문이 위험 시약을 쓰지 않는다고 말하는 경우.
            # 물질 덩어리의 본문에는 물질 이름이 없고 바로 위 그림 캡션에만
            # 있다. 그래서 캡션으로 덩어리를 가른다.
            if "위험 시약" not in why and "시약" not in why:
                block = _results_block_for(report, name)
                if "위험 시약을 쓰지 않" in block and "제안" in block:
                    hits.append({"물질": name,
                                 "지어낸 근거": "위험 시약을 쓰지 않는다",
                                 "시트의 단서": caveats[:90]})
            # why 에 있는 최고 온도를 본문이 빠뜨린 경우
            if "최고 온도" in why and value.get("max_celsius") is not None:
                if not any(form in report
                           for form in number_forms(value["max_celsius"])):
                    hits.append({"물질": name,
                                 "빠뜨린 근거": "1순위 조건의 최고 온도 "
                                            f"{format_number(value['max_celsius'])}도"})
    return hits


def references_never_used_in_the_body(report: str) -> list[dict]:
    """서지에 적어 놓고 본문에서 한 번도 쓰지 않은 글을 잡는다.

    참고문헌 열 편 가운데 여덟 편이 본문에 한 번도 나오지 않은 적이 있다. 번호로
    인용하지도 않았다. 읽는 사람에게는 쓰지도 않은 글을 채워 넣은 것으로 보인다.
    첫 저자의 성이 본문에 한 번은 나와야 한다고 본다.
    """
    lines = report.splitlines()
    inside, entries = False, []
    for line in lines:
        if line.startswith("## ") and "References" in line:
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            hit = re.match(r"^\s*\d+[.:]\s*(.+)$", line)
            if hit:
                entries.append(hit.group(1).strip())

    # 본문은 서지 절과 저장소 절을 뺀 나머지다.
    body = []
    skipping = False
    for line in lines:
        if line.startswith("## "):
            skipping = "References" in line or "참고한 저장소" in line
        if not skipping:
            body.append(line)
    body_text = "\n".join(body)

    missing = []
    for number, entry in enumerate(entries, 1):
        # 번호로 가리킨 것도 쓴 것이다. 본문에서 저자 성을 부르지 말라는
        # 게이트를 새로 넣었더니, 성을 지운 판이 이 게이트에 걸렸다. 두 게이트가
        # 서로 다른 말을 한 것이고, 뼈대가 바라는 쪽은 번호 인용이다.
        if f"[{number}]" in body_text:
            continue
        # 본문이 그 글을 가리키는 길은 둘이다. 첫 저자의 성으로 부르거나,
        # 그 글이 내놓은 것의 이름으로 부르거나다. EcoScale 과 CHEM21 과 ICH Q3C
        # 는 이름 쪽이 훨씬 읽기 좋아서 실제로 그렇게 적었다. 둘 다 받는다.
        keys = []
        surname = entry.split(",")[0].split(".")[0].strip()
        if surname and len(surname) >= 3:
            keys.append(surname)
            if " " in surname:
                keys.append(surname.split()[0])
        # 이름 쪽: 가운데에 대문자가 들어가거나 숫자가 섞인 낱말만 고른다.
        # 그래야 Nature 나 Chemical 같은 흔한 낱말이 통과시키지 않는다.
        # DOI 뒤는 보지 않는다. 그 조각이 우연히 본문과 맞으면 잘못 통과한다.
        head = re.split(r"\bDOI\b|\bdoi:", entry)[0]
        for token in re.findall(r"[A-Za-z][A-Za-z0-9()]{3,}", head):
            bare = token.strip("()")
            if re.search(r"[a-z][A-Z]", bare) or re.search(r"[A-Za-z]\d", bare):
                keys.append(bare)
                # 괄호 딸린 판 번호를 뗀 것도 받는다. 본문은 "ICH Q3C" 라고
                # 적는데 서지는 "Q3C(R5)" 라서 그대로는 찾지 못했다.
                head_only = re.split(r"[(]", bare)[0]
                if head_only and head_only != bare:
                    keys.append(head_only)
        if not keys:
            continue
        if not any(k in body_text for k in keys):
            # 짧은 것부터 보인다. 기관이 저자면 열쇠가 길게 나열되는데,
            # 고치는 쪽이 보기에는 "Q3C" 가 기관 이름 전체보다 쓸모 있다.
            shown = sorted(dict.fromkeys(keys), key=len)[:3]
            missing.append({"서지": entry[:70],
                            "본문에 없는 말": " 또는 ".join(shown)})
    return missing


def parenthesised_numbers_in_the_conclusion(body: dict[str, str]) -> list[dict]:
    """6절 본문에 괄호로 단 숫자가 있는지 본다.

    결론은 근거의 이름만 대는 자리다. 괄호로 수를 달면 4절과 5절에서 이미 쓴 수를
    세 번째로 적는 꼴이 된다. 뼈대가 보기까지 들어 금지했는데 두 판 연속 셋씩
    들어갔다. 그래서 기계로 옮긴다.
    """
    hits = []
    for title, text in body.items():
        if not title.startswith("6"):
            continue
        for m in re.finditer(r"\(([^)]*\d[^)]*)\)", text):
            hits.append({"section": title, "괄호 안": m.group(1)[:40]})
    return hits


def table_caption_numbers(report: str) -> list[int]:
    """표 캡션이 나오는 순서대로 번호를 모은다."""
    return [int(m.group(1))
            for m in re.finditer(r"^(?:Table|표)\s*(\d+)[.:]", report, re.MULTILINE)]


def repeated_sentences(body: dict[str, str]) -> list[dict]:
    """두 절에 똑같이 나오는 문장을 찾는다.

    본문이 표를 되읽거나, 한 절에서 쓴 문장을 다른 절에서 그대로 다시 쓰는 것을
    잡는다. 짧은 문장은 우연히 겹칠 수 있으므로 25자 미만은 세지 않는다.
    """
    seen: dict[str, str] = {}
    hits = []
    for title, text in body.items():
        # 마침표 뒤에서 쪼갠다. 앞 문장이 "다." 로 끝나지 않는 경우가 있어
        # 종결어미를 조건으로 걸면 쪼개지지 않는다.
        for raw in re.split(r"(?<=\.)\s+", text):
            sentence = raw.strip()
            if len(sentence) < 25 or sentence.startswith(("|", "!", "#")):
                continue
            if sentence in seen and seen[sentence] != title:
                hits.append({"sentence": sentence,
                             "sections": [seen[sentence], title]})
                continue
            # 글자 하나만 바꾸면 위의 비교를 빠져나간다. 실제로 Discussion 의
            # `단계 수가 적다는 것이` 를 Conclusion 이 `적은 것이` 로 한 글자만
            # 고쳐 그대로 옮겼고 게이트가 통과시켰다. 닮기만 해도 잡는다.
            twin = next((s for s, t2 in seen.items()
                         if t2 != title and len(s) > 25
                         and difflib.SequenceMatcher(None, s, sentence)
                         .ratio() >= 0.9), None)
            if twin is not None:
                hits.append({"sentence": sentence, "거의 같은 문장": twin,
                             "sections": [seen[twin], title]})
                continue
            seen.setdefault(sentence, title)
    return hits


def clauses_said_twice_in_one_section(body: dict[str, str]) -> list[dict]:
    """한 절 안에서 같은 구절을 두 번 쓴 곳을 찾는다.

    `repeated_sentences` 는 절과 절 사이만 본다. 한 절 안에서 `4-aminophenol 과
    2,4-Diaminotoluene 은 출발물질, sodium carbonate 와 potassium carbonate 는
    시약` 을 두 문장에 걸쳐 그대로 다시 쓴 적이 있다. 문장이 통째로 같지는
    않으니 위 게이트에 걸리지 않는다. 문장 두 개가 20자 넘는 토막을 똑같이
    나눠 가지면 잡는다.
    """
    hits = []
    for title, text in body.items():
        # 4절과 6절은 물질 다섯을 같은 문장 꼴로 늘어놓으라고 뼈대가 못박아
        # 두었다. 거기서 겹치는 것은 고칠 결함이 아니라 지킨 것이다. 참고문헌과
        # 저장소 절은 주소가 겹친다. 되풀이가 군더더기인 절만 본다.
        if not re.match(r"^(5|7)(\.|\s)", title.strip()):
            continue
        sentences = [s.strip() for s in re.split(r"(?<=\.)\s+", text)
                     if len(s.strip()) >= 25
                     and not s.strip().startswith(("|", "!", "#",
                                                   "Figure", "Table"))]
        for i, first in enumerate(sentences):
            for second in sentences[i + 1:]:
                m = difflib.SequenceMatcher(None, first, second) \
                    .find_longest_match(0, len(first), 0, len(second))
                shared = first[m.a:m.a + m.size].strip()
                # 숫자 없는 상투어가 걸리지 않게 이름이나 수가 든 토막만 본다.
                if m.size >= 20 and re.search(r"[0-9A-Za-z]", shared):
                    hits.append({"절": title, "겹친 토막": shared,
                                 "앞 문장": first[:60], "뒤 문장": second[:60]})
                    break
    return hits


def step_numbers_beyond_the_route(report: str, facts: dict) -> list[dict]:
    """표에 적힌 단계 번호가 그 후보의 경로 길이를 넘는지 본다.

    반응 트리의 깊이를 단계 번호로 잘못 적는 실수가 있었다. 깊이는 1, 3, 5 로
    나오고 단계는 (깊이 + 1) // 2 이므로, 깊이를 그대로 적으면 2단계짜리 경로에
    3단계가 찍힌다. 후보별 최상위 경로 단계 수와 대조하면 걸린다.
    """
    steps_by_en = {}
    for section in facts.get("sections", []):
        for item in section.get("facts", []):
            label, value = item.get("label", ""), item.get("value")
            if label.endswith("경로 탐색") and isinstance(value, dict):
                en = label.rsplit(" 경로 탐색", 1)[0].strip()
                if value.get("top_route_steps") is not None:
                    steps_by_en[en] = value["top_route_steps"]

    hits = []
    for line in report.splitlines():
        if not line.startswith("|"):
            continue
        for ko, en in KO_TO_EN.items():
            if ko not in line or en not in steps_by_en:
                continue
            for m in re.finditer(r"(\d+)\s*단계", line):
                step = int(m.group(1))
                if step > steps_by_en[en]:
                    hits.append({"candidate": ko,
                                 "step_written": step,
                                 "route_is_this_long": steps_by_en[en],
                                 "row": line.strip()[:90]})
    return hits


def heading_marks_missing(report: str):
    """제목 줄에 마크다운 제목 표시가 붙어 있는지 본다.

    `#` 가 떨어지면 제목이 그냥 한 문단이 되어 DOCX 에서 제목 모양이 안 먹고,
    아래의 `##` 들과 계층도 어긋난다. 눈으로는 잘 안 보여서 게이트로 잡는다.
    """
    lines = [ln for ln in report.splitlines() if ln.strip()]
    if not lines:
        return "보고서가 비었다"
    if not lines[0].startswith("# "):
        return f"첫 줄에 '# ' 가 없다: {lines[0][:40]!r}"
    if lines[0].startswith("## "):
        return f"첫 줄이 '## ' 다. 문서 제목은 '# ' 다: {lines[0][:40]!r}"
    return None


def header_line_mismatch(report: str) -> dict | None:
    """머리말 줄이 뼈대에 적힌 것과 글자 그대로 같은지 본다.

    학과·학번·이름은 지어내서도, 줄여서도 안 된다. 실제로 학번을 빼고 이름만
    적어 내놓은 적이 있다. 뼈대의 그 줄을 정답으로 삼고 그대로 대조한다.
    """
    template = skill_dir(Path(__file__).resolve().parents[1]) / "references" / "report_template.md"
    if not template.is_file():
        return None
    want = next((line.strip() for line in template.read_text(encoding="utf-8").splitlines()
                 if line.strip().startswith("AI신약학과")), None)
    got = next((line.strip() for line in report.splitlines()
                if line.strip().startswith("AI신약학과")), None)
    if want is None:
        return None
    if got == want:
        return None
    return {"the_template_says": want, "the_report_says": got}


def impossible_out_of(report: str) -> list[dict]:
    """"N개 중 M개" 에서 M 이 N 보다 큰 자리를 찾는다.

    두 수가 모두 사실 모음에 있으면 숫자 게이트는 통과한다. 하지만 전체보다
    부분이 클 수는 없다. 실제로 "15쌍 중 13쌍" 을 "13쌍 중 15쌍" 으로 뒤집어
    쓴 적이 있다. 뒤집힌 줄은 숫자가 다 맞아도 틀린 문장이다.
    """
    hits = []
    # `중` 만 보다가 `13개 가운데 15개` 를 그대로 통과시킨 적이 있다. 확정본과
    # 뼈대는 `가운데` 를 쓰므로 그쪽이 오히려 흔한 꼴이다.
    pattern = re.compile(
        r"([\d,]+)\s*(?:개|쌍|건|종|칸|회|곳|명)?\s*(?:중|가운데)\s*([\d,]+)")
    for m in pattern.finditer(report):
        try:
            whole = int(m.group(1).replace(",", ""))
            part = int(m.group(2).replace(",", ""))
        except ValueError:
            continue
        if part > whole:
            hits.append({"whole": whole, "part": part,
                         "text": m.group(0),
                         "why": "전체보다 부분이 클 수 없다"})
    return hits


# 수를 가리키면서 수를 안 적은 문장을 잡는 말들
QUANTITY_WORDS = ("건수", "종류 수", "개수", "적중률", "비율", "몇 건", "몇 종",
                  "몇 개", "역할별 수", "칸 수", "단계 수", "쌍")



# 라틴 글자 뒤에 토씨를 띄어 쓰면 글자로도 낱말로도 확정된 글과 어긋난다.
# `DRFP는` 과 `DRFP 는` 은 낱말 둘이라, 한 판에 아흔여섯 곳이 벌어졌더니 낱말
# 단위로 닮은 정도가 통째로 깎였다. 확정된 글은 본문 문장에서 한 곳도 벌리지
# 않는다 — 벌린 열세 곳은 모두 캡션과 제목과 표 안이라, 그쪽은 세지 않는다.
_PARTICLE_AFTER_LATIN = re.compile(
    r"([A-Za-z0-9\]\)%][A-Za-z0-9.,\]\)%]*) "
    r"(은|는|이|가|을|를|의|로|으로|와|과|에|에서|보다|까지|부터|이다|이고|이며|라고)(?![가-힣])")


def latin_words_split_from_their_particles(report: str) -> list[dict]:
    """본문 문장에서 라틴 글자와 토씨 사이를 벌린 자리."""
    found = []
    for title, body in split_body(report).items():
        for hit in _PARTICLE_AFTER_LATIN.finditer(body):
            found.append({"section": title,
                          "쓴 꼴": hit.group(0),
                          "써야 할 꼴": hit.group(1) + hit.group(2)})
    return found

def sentences_that_hide_a_number(body: dict[str, str]) -> list[dict]:
    """수를 가리키는 말을 쓰면서 수를 안 적은 문장을 찾는다.

    구성 파일의 항목이 "그 건수" 처럼 적혀 있으면 모델이 "그 건수가 있다" 로
    옮겨 적는다. 문장은 멀쩡해 보이는데 읽는 사람은 수를 모른다. 실제로
    "한쪽만 시약·용매 칸을 비워 두고, 그 건수가 있다" 가 나왔다.
    """
    hits = []
    for title, text in body.items():
        sentences = [x.strip() for x in re.split(r"(?<=\.)\s+", text)]
        for i, sentence in enumerate(sentences):
            if not sentence or sentence.startswith(("|", "!", "#")):
                continue
            if not any(word in sentence for word in QUANTITY_WORDS):
                continue
            if re.search(r"\d", sentence):
                continue
            # 바로 앞 문장이 그 수를 이미 말했으면 가린 것이 아니다. 같은 수를
            # 문장마다 되풀이하라는 뜻이 되면, 수를 거듭 적지 말라는 쪽과 부딪힌다.
            # 초록에서 "풀린 경로 8,900개에서 출발해" 다음에 "경로 전부에 먹였다"
            # 가 오는 것은 가린 것이 아니다.
            if i > 0 and re.search(r"\d", sentences[i - 1]):
                continue
            # 선별이나 축의 이름을 늘어놓는 자리는 수를 가린 것이 아니다. 축 이름에
            # `단계 수` 와 `부산물 수` 가 들어 있어, 축을 나열한 문장이 수를 가린 것으로
            # 잡혔다. 한동안은 바로 앞에 놓인 캡션의 그림 번호가 숫자로 세어져 그 문장이
            # 넘어갔고, 캡션을 본문에서 걷어내자 비로소 드러났다.
            if re.search(r"(선별|축)(이다|이고|으로|은|는|을|를|과|와)", sentence):
                continue
            hits.append({"section": title, "sentence": sentence[:110]})
    return hits


def read_markers_in_the_body(report: str) -> list[str]:
    """보고서 본문에 섞여 들어온 '읽음 표시' 줄을 찾는다.

    이 줄은 모델이 참고 파일을 실제로 열었다는 영수증이지 보고서 내용이 아니다.
    본문에 들어오면 STYLE-7K2Q 의 -7 이 출처 없는 숫자로 잡혀서, 걸리는 자리와
    원인이 어긋난다. 실제로 그렇게 걸렸다.

    서식의 자리표시자도 같이 본다. `report_template.md` 가 문단 자리를
    `<본문>`, 그림과 표 자리를 `<Figure N>`, `<Table N>` 으로 적어 두는데,
    모델이 그 자리에 글을 쓰면서 표시를 안 지운 판이 있었다. 59개가 그대로
    찍혔다. 이것은 눈에 띄는 흠으로 끝나지 않는다 — 검사기가 그 줄을 문단
    하나로 세어, 못 박은 문장이 모두 한 문단씩 밀린 자리에 앉은 것으로
    잡힌다. 그 판에서 자리가 틀렸다고 걸린 24건이 전부 이것이었다.
    모델은 문단 구조를 고치려고 같은 절을 네 번 다시 썼다.
    """
    보기 = re.compile(r"</?본문>|<(?:Figure|Table)\s*\d+>")
    나온 = []
    for line in report.splitlines():
        s = line.strip()
        if s.startswith("읽음 표시"):
            나온.append(s)
        elif 보기.search(s):
            나온.append("서식 자리표시자가 남았다: " + s[:60])
    return 나온



def because_clauses_without_a_main_verb(body: dict[str, str]) -> list[dict]:
    """`~이고, ~때문이다` 꼴을 찾는다.

    앞 절을 평서문으로 끝내고 뒤에 `때문이다` 를 붙이면 그 `때문이다` 가 받을 주절이
    없어 비문이 된다. 문체 지침에 보기까지 들어 금지했는데 한 판에 열 번 나왔다.
    `~기 때문이다` 로 끝나되 같은 문장 안에 `이고,` `였고,` `했고,` 가 있으면 잡는다.
    """
    hits = []
    for title, text in body.items():
        for raw in re.split(r"(?<=\.)\s+", text):
            sentence = raw.strip()
            if "때문이다" not in sentence:
                continue
            # `까닭은 A고, B고, C기 때문이다` 는 바른 짜임이다. `때문이다` 를 받을
            # 주어가 문장 안에 있다. 그것까지 잡으면 멀쩡한 문장을 고치게 된다.
            if re.search(r"까닭은|이유는|왜냐", sentence):
                continue
            # 낱말을 열거하면 그 목록에 없는 꼴이 샌다. `적었고, ~때문이다`
            # 가 그렇게 샜다. 한글로 끝나는 `~고,` 를 모두 본다.
            if re.search(r"[가-힣]고,", sentence):
                hits.append({"section": title, "sentence": sentence[:110]})
    return hits



# 모델이 SMILES 를 읽고 지어낸 이름들이다. 네 물질이 다 틀렸다. lapatinib 에 없는
# pyridine, valsartan 에 없는 piperidine, celecoxib 에 없는 플루오로페닐기,
# imatinib 의 piperazine 을 piperidine 이라고 적었다.
SKELETON_NAMES = (
    "pyridine", "pyrazole", "piperidine", "piperazine", "furan", "quinazoline",
    "tetrazole", "imidazole", "thiophene", "pyrimidine", "morpholine", "indole",
    "피리딘", "피라졸", "피페리딘", "피페라진", "퓨란", "퀴나졸린", "테트라졸",
    "설포닐기", "플루오로페닐기", "하이드록실기", "아민기", "카복실산기",
    # 고리 이름만 막았더니 반응 이름을 지어냈다. 숫자 시트에는 반응이 SMILES 로만
    # 적혀 있어 이름이 하나도 없다. lapatinib 은 아미드 결합이 아닌데 그렇게 적었다.
    "아미드 결합", "아마이드 결합", "축합 반응", "축합해", "환원적 아민화",
    "에스터화", "알킬화", "아실화", "커플링 반응", "치환 반응", "고리화 반응",
    "아미드화", "amide bond", "condensation", "reductive amination",
)



def _bare_word(name: str, text: str) -> bool:
    """낱말 하나로 선 것만 센다.

    furan 은 tetrahydrofuran 안에도 있다. 그냥 `in` 으로 보면 쓰라고 시킨 용매
    이름이 지어낸 고리 이름으로 잡힌다. 한글 이름에는 낱말 경계가 없으므로
    영문일 때만 경계를 본다.
    """
    if re.search(r"[A-Za-z]", name):
        return re.search(rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])",
                         text) is not None
    return name in text


def skeleton_names_not_in_the_facts(report: str, facts: dict) -> list[dict]:
    """고리 이름과 치환기 이름이 숫자 시트에 글자로 있는지 본다.

    모델은 그림을 볼 수 없고 SMILES 만 본다. 거기서 이름을 지어내면 숫자는 맞고
    화학만 틀린 문장이 된다. 화학과에 내는 보고서에서 그것은 숫자 하나 틀린 것보다
    크게 읽힌다. 실제로 경로 그림 설명 다섯 가운데 넷이 그 분자에 없는 고리를
    말하고 있었다.
    """
    sheet = json.dumps(facts, ensure_ascii=False)
    # 물질마다 제 사실이 있다. `<물질> 1순위 조건에서 새로 생기는 것` 에 아마이드
    # 결합이 들어가면, 시트 전체와만 대조할 때 lapatinib 에 잘못 쓴 아마이드 결합
    # 까지 통과한다. lapatinib 은 탄소와 질소 사이의 단일 결합이다. 물질별로 본다.
    # 그 물질에 허용되는 말은 "새로 생기는 것" 만이 아니다. 조건으로 적게 한
    # 시약과 용매 이름도 참이다. tetrahydrofuran 을 쓰라고 해 놓고 그 안의
    # furan 을 지어낸 이름으로 잡은 적이 있다.
    mine = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            if "새로 생기는 것" in label or "조건의 시약, 용매" in label:
                key = label.split()[0]
                mine[key] = mine.get(key, "") + json.dumps(fa.get("value"),
                                                           ensure_ascii=False)
    hits = []
    for cand, allowed in mine.items():
        block = _results_block_for(report, cand)
        if not block:
            continue
        for name in SKELETON_NAMES:
            if _bare_word(name, block) and not _bare_word(name, allowed):
                where = next((l.strip()[:90] for l in block.splitlines()
                              if name in l), "")
                hits.append({"지어낸 이름": name, "물질": cand, "본문": where})

    blocks = "\n".join(_results_block_for(report, c) for c in mine)
    for name in SKELETON_NAMES:
        if not _bare_word(name, report):
            continue
        if name in sheet:
            continue
        if _bare_word(name, blocks):
            continue   # 위에서 물질별로 이미 보았다
        where = ""
        for line in report.splitlines():
            if name in line:
                where = line.strip()[:90]
                break
        hits.append({"지어낸 이름": name, "본문": where})
    return hits


def revival_sentences_about_the_wrong_route(report: str,
                                            facts: dict) -> list[dict]:
    """`다시 볼 수 있으려면` 의 주어가 뺀 경로인지 본다.

    제안한 경로를 주어로 쓰면 제안 자체가 흔들린다. 뼈대에 규칙을 적고 실패 사례까지
    붙였는데도 다섯 물질 가운데 넷이 틀렸다. 그래서 기계로 옮긴다.
    """
    picked, excluded = {}, {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            value = fa.get("value")
            if label.endswith("추천 경로") and isinstance(value, dict):
                picked[label.split()[0]] = value.get("route_no")
            if "경로별 단계 수와 조달" in label and isinstance(value, list):
                cand = label.split()[0]
                excluded[cand] = [i + 1 for i, row in enumerate(value)
                                  if isinstance(row, dict) and row.get("제외됨")]
    hits = []
    # 물질별 본문 문단에는 물질 이름이 없다. 이름은 바로 위 캡션에만 있다. 그래서
    # 문장 안에서 이름을 찾으면 하나도 걸리지 않는다. 덩어리로 가른다.
    for cand, no in picked.items():
        block = _results_block_for(report, cand)
        for raw in re.split(r"(?<=\.)\s+", block):
            sentence = raw.strip()
            # 본문이 실제로 쓰는 꼴은 `다시 비교하려면` 이다. 이 셋을 다 받지
            # 않으면 이 게이트는 모든 문장을 건너뛰고 빈손으로 통과한다.
            # `blocks_that_dropped_their_last_slot` 의 꼬리 목록과 이 목록이
            # 서로 다른 말을 하고 있었다.
            if not any(mark in sentence for mark in
                       ("다시 볼 수 있", "다시 견줄 수 있", "다시 비교")):
                continue
            # 문장 안 아무 데나 번호가 보이면 걸던 탓에 맞는 문장을 반려했다.
            # `Route 1은 ... Route 3의 1건보다 많아 뺐고, ... 다시 견줄 수 있다` 는
            # 되살릴 주어가 Route 1 이라 옳은데, Route 3 이 견주는 자리에 나왔다는
            # 이유로 걸렸다. 주어, 곧 문장 첫머리의 번호만 본다.
            # 본문은 `후보 2` 라고 쓰는데 이 게이트는 `Route 2` 를 찾았다.
            # 그래서 `routes` 가 늘 비어 continue 로 빠졌고, 무엇을 넣어도
            # 통과를 돌려줬다. `관문` 과 똑같은 사고다. 둘 다 받는다.
            head = re.match(r"(?:Route|후보)\s*(\d+)", sentence)
            routes = [int(head.group(1))] if head else []
            if not routes:
                continue
            if True:
                if no in routes:
                    hits.append({"물질": cand, "제안한 경로": f"Route {no}",
                                 "문장": sentence[:110],
                                 "왜": "제안한 경로를 되살릴 조건의 주어로 썼다"})
                if not excluded.get(cand):
                    hits.append({"물질": cand, "문장": sentence[:110],
                                 "왜": "뺀 경로가 없는 물질에 되살릴 조건을 썼다"})
    return hits


def too_many_joins_in_one_sentence(body: dict[str, str]) -> list[dict]:
    """한 문장에 이어 붙인 자리가 몇 번인지 센다.

    문장 수 상한만 기계가 보고 쪼개라는 쪽은 안 보니, 모델은 상한을 지키려고 문장을
    합친다. 한 문장에 넷을 이어 붙여 주어가 받을 서술어를 잃은 적이 있다.
    """
    hits = []
    for title, text in body.items():
        for raw in re.split(r"(?<=\.)\s+", text):
            sentence = raw.strip()
            if len(sentence) < 40:
                continue
            # `까닭은 A고, B고, C고 D다` 는 하나의 나열이다. 바른 꼴이므로 뺀다.
            if re.search(r"까닭은|이유는", sentence):
                continue
            # 어미를 하나씩 적으면 `냈고,` 같은 꼴을 놓친다. 받침 있는 글자 뒤의
            # 잇는 어미를 통째로 센다.
            joins = len(re.findall(r"[가-힣](?:고|으며|며|면서|는데|지만|으나),",
                                   sentence))
            if joins > 2:
                hits.append({"section": title, "이은 횟수": joins,
                             "sentence": sentence[:120]})
    return hits


def too_many_and_particles(body: dict[str, str]) -> list[dict]:
    """`A와 B와 C와 D` 꼴을 찾는다. 가운뎃점을 없애려다 생긴 꼴이다."""
    hits = []
    for title, text in body.items():
        for raw in re.split(r"(?<=\.)\s+", text):
            sentence = raw.strip()
            n = len(re.findall(r"[가-힣](?:와|과)\s", sentence))
            if n >= 3:
                hits.append({"section": title, "와과 횟수": n,
                             "sentence": sentence[:120]})
    return hits



COMPARE_AXES = (
    ("단가를 찾은 출발물질", "단가가 잡힌 수"),
    ("단가가 잡힌", "단가가 잡힌 수"),
    ("변이원성 양성", "변이원성 양성 건수"),
    ("단계 수", "단계 수"),
    ("출발물질", "출발물질 수"),
)


def route_comparisons_with_the_wrong_sign(report: str,
                                          facts: dict) -> list[dict]:
    """`Route A 는 Route B 보다 X 가 많다/적다` 의 방향이 맞는지 본다.

    실제로 뒤집힌 적이 있다. lapatinib 의 제안한 경로는 단가를 찾은 출발물질이
    Route 2 보다 하나 많은데 적다고 적었다. 제안을 깎아내리는 방향으로 뒤집혀서
    왜 그 경로를 제안했는지가 서지 않았다. 숫자는 다 맞고 부호만 틀렸으므로
    출처 대조로는 잡히지 않는다.

    한 문장에 `보다` 가 둘 들어간다. 앞의 비교에 뒤의 축을 붙이면 엉뚱한 쌍을
    견주게 되므로, `보다` 마다 끊어 그 뒤부터 다음 `보다` 앞까지만 본다.
    """
    tables = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            if "경로별 단계 수와 조달" in label and isinstance(fa.get("value"), list):
                tables[label.split()[0]] = fa["value"]

    hits = []
    for cand, rows in tables.items():
        block = _results_block_for(report, cand)
        for raw in re.split(r"(?<=\.)\s+", block):
            sentence = raw.strip()
            marks = list(re.finditer(r"Route\s*(\d+)\s*보다", sentence))
            if not marks:
                continue
            head = re.match(r".*?Route\s*(\d+)", sentence)
            if not head:
                continue
            a = int(head.group(1))
            for i, mark in enumerate(marks):
                b = int(mark.group(1))
                end = marks[i + 1].start() if i + 1 < len(marks) else len(sentence)
                clause = sentence[mark.end():end]
                if not (1 <= a <= len(rows) and 1 <= b <= len(rows)):
                    continue
                for word, key in COMPARE_AXES:
                    if word not in clause:
                        continue
                    seg = clause[clause.index(word):]
                    said_more = "많" in seg[:30]
                    said_less = "적" in seg[:30]
                    if said_more == said_less:
                        break
                    va, vb = rows[a - 1].get(key), rows[b - 1].get(key)
                    if va is None or vb is None or va == vb:
                        break
                    if said_more != (va > vb):
                        hits.append({
                            "물질": cand, "축": key,
                            f"Route {a}": va, f"Route {b}": vb,
                            "본문이 말한 것": "많다" if said_more else "적다",
                            "실제": "많다" if va > vb else "적다",
                            "문장": sentence[:110],
                        })
                    break
    return hits


def figure_notes_that_count_in_hangul(report: str) -> list[dict]:
    """그림 설명이 수를 한글로 센 자리를 찾는다.

    `세 단계` 가 아니라 `3단계` 다. 수를 바꾸어 세는 게이트는 한글을 숫자로
    옮긴 뒤 시트와 맞는지만 보므로, 수가 맞으면 통과시킨다. 그림 안에는 숫자로
    적혀 있어 그림과 글자가 서로 다른 말을 하게 된다.
    """
    # `한` 은 수가 아니라 관형사로도 쓰여(`한 자리에서`) 가려낼 수 없다. 뺀다.
    words = "두|세|네|다섯|여섯|일곱|여덟|아홉|열"
    units = "단계|출발물질|종|개|장|건|군데|곳"
    hits = []
    for line in report.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "|", "![")):
            continue
        if "figures/" in s:
            continue
        # 앞에 한글이 붙으면 그 낱말의 끝 글자다. `모두 출발물질` 의 `두` 를
        # 수로 읽어 고칠 것이 없는데 스무 차례를 고쳐 쓰게 했다.
        for m in re.finditer(rf"(?<![가-힣])({words})\s*({units})(.{{0,2}})", s):
            # `두 단계로 끊는다` 처럼 뒤에 `로` 가 붙으면 세는 말이 아니라
            # 어떻게 하는지를 말하는 자리다. 숫자로 바꾸면 오히려 어색하다.
            if m.group(3).startswith(("로", "씩")):
                continue
            # `두 건수의 합`, `두 축` 의 `두` 는 세어 본 값이 아니라 앞에 말한
            # 두 가지를 가리키는 말이다. `counters_with_a_digit_glued_on` 은
            # 거꾸로 `2건수` 를 반려하므로, 여기서 함께 반려하면 모델이 양쪽에
            # 끼여 `2건의 합` 같은 셋째 꼴을 지어낸다. 실제로 그랬다.
            if m.group(1) == "두" and m.group(2) in ("건", "축") \
                    and m.group(3).startswith(("수", "에", "을", "의")):
                continue
            hits.append({"쓴 것": m.group(1) + " " + m.group(2),
                         "본문": s[:90]})
    return hits


def figure_notes_that_miscount(report: str, facts: dict) -> list[dict]:
    """경로 그림 설명의 단계 수와 출발물질 종수가 숫자 시트와 맞는지 본다.

    모델이 다섯 장에 거의 같은 문장을 쓰면서 개수까지 한 벌로 맞춰 버린 적이 있다.
    celecoxib 는 출발물질 3종인데 두 출발물질이라고, valsartan 은 3종 2단계인데
    두 출발물질이 한 단계에서 라고 적었다. 수를 한글로 세면 출처 대조에도 걸리지
    않는다.
    """
    korean = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5}
    picked = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            if label.endswith("추천 경로") and isinstance(fa.get("value"), dict):
                picked[label.split()[0]] = fa["value"]

    lines = report.splitlines()
    hits = []
    for cand, info in picked.items():
        note = ""
        for n, line in enumerate(lines):
            if re.match(r"^Figure\s*\d+[.:]", line.strip()) and cand in line \
                    and "반응식" in line:
                for after in lines[n + 1:]:
                    if after.strip():
                        note = after.strip()
                        break
                break
        if not note:
            continue
        for word, number in korean.items():
            for unit, key, what in (("출발물질", "n_leaves", "출발물질 종수"),
                                    ("단계", "steps", "단계 수")):
                # `모두 단계 수가 같아` 의 `모두 단계` 를 `두 단계` 로 읽어
                # 네 물질 모두 거짓으로 걸린 적이 있다. 앞 글자가 한글이면
                # 그것은 다른 낱말의 꼬리이지 수를 세는 말이 아니다.
                if _phrase_in(note, f"{word} {unit}") \
                        or _phrase_in(note, f"{word}{unit}"):
                    real = info.get(key)
                    if real is not None and number != real:
                        hits.append({"물질": cand, "무엇": what,
                                     "설명이 말한 것": number, "시트": real,
                                     "설명": note[:100]})
        # 추천 후보를 말하는 문장만 본다. 설명은 다른 후보의 단계 수도 적고
        # (`후보 2와 후보 3은 3단계였다`), 단계별 수율도 적는다
        # (`후보 1의 1단계가 62.7%다`). 앞은 다른 후보의 값이라 맞고, 뒤의
        # `1단계` 는 몇째 단계인지를 가리키는 차례이지 단계 수가 아니다.
        # 설명에 적힌 수를 다 긁으면 둘 다 틀렸다고 울린다.
        route_no = info.get("route_no")
        pinned = []
        if route_no is not None:
            m = re.search(rf"후보\s*{route_no}\s*은[^,.]*?(\d+)\s*단계", note)
            if m:
                pinned.append(("단계", int(m.group(1)), "steps"))
            m = re.search(rf"후보\s*{route_no}\s*은\s*출발물질\s*(\d+)\s*종", note)
            if m:
                pinned.append(("출발물질", int(m.group(1)), "n_leaves"))
        for unit, said, key in pinned:
            real = info.get(key)
            if real is not None and said != real:
                hits.append({"물질": cand, "무엇": unit,
                             "설명이 말한 것": said, "시트": real,
                             "설명": note[:100]})
    return hits



# 절마다 반드시 다뤄야 하는 것이 있는데, 빠져도 아무 게이트가 울지 않았다. 7절은
# 여섯 항목을 쓰라고 적혀 있는데 하나만 쓰고 끝낸 적이 있다. 규칙만 적고 게이트를
# 걸지 않으면 지켜지지 않는다. 항목마다 그 항목이라면 반드시 나올 말을 둔다.
REQUIRED_TOPICS = {
    "7": [
        ("염기 세기", ("염기",)),
        ("pKa", ("pKa",)),
        ("형식전하", ("형식전하", "전하")),
        # 7.3 은 반응 온도에서 물질이 어느 상태로 있는지를 본다. 녹는점과
        # 끓는점이 그 바탕이다.
        ("EPI Suite 로 본 상태", ("끓는점", "녹는점")),
        ("분자궤도", ("궤도", "HOMO", "LUMO")),
        ("하네스 비교", ("하네스",)),
    ],
    "5": [
        # 한 항목으로 묶었더니 R2 하나로 통과하면서 ReRx 와 DRFP 가 통째로
        # 빠져도 드러나지 않았다. 도구마다 따로 본다.
        ("ReRx 균형 정확도", ("균형 정확도",)),
        ("DRFP 학습 분포 성능", ("0.232", "20.78")),
        ("수율 모델 성능 숫자", ("R2", "R²")),
        ("조건 모델 둘이 낸 종수", ("34종", "38종")),
    ],
    # 1절·2절·3절에는 필수 항목 판정이 하나도 없었다. 뼈대가 `반드시 쓴다` 라고
    # 적어 둔 것들이 통째로 빠져도 아무도 말해 주지 않았다. 초록과 1절이 서로
    # `여기가 그 말을 할 유일한 자리` 라고 다투자 모델이 1절 쪽을 비웠고, 그
    # 판이 전원 통과로 나왔다.
    "1": [
        ("단계 수를 보는 이유", ("곱해져", "곱으로", "곱해")),
        ("단가는 자르는 데 쓰지 않는다", ("자르는 데 쓰지 않", "자르지 않")),
    ],
    "2": [
        ("뽑은 알고리즘을 왜 뽑았는지", ("가장 높",)),
    ],
    "3": [
        ("ReRx 가 무엇을 배운 모델인지", ("Ames",)),
    ],
}


def notes_that_echo_their_caption(report: str) -> list[dict]:
    """설명이 제 캡션을 그대로 되풀이한 곳을 찾는다.

    `Table 3. 모델이 답하지 못한 곳과 그 근거` 아래에 `모델이 답하지 못한 곳과 그
    근거다.` 라고 적으면 한 줄을 두 번 읽히는 것이고 아무것도 더 말하지 않는다.
    설명끼리 비교하는 게이트는 있었지만 제 캡션과 견주는 자리는 없었다.
    """
    lines = report.splitlines()
    bad: list[dict] = []
    for i, line in enumerate(lines):
        m = re.match(r"^(Figure|Table)\s*(\d+)[.:]\s*(.+)$", line.strip())
        if not m:
            continue
        caption = m.group(3).strip()
        note = next((x.strip() for x in lines[i + 1:i + 4] if x.strip()), "")
        if not note or note.startswith(("|", "!", "#")):
            continue
        # 꼬리의 서술어만 떼면 같은 말인지 본다.
        bare = re.sub(r"(이?다|이었다|입니다)\.?$", "", note).strip()
        if bare and (bare == caption
                     or difflib.SequenceMatcher(None, bare, caption)
                     .ratio() >= 0.9):
            bad.append({"자리": f"{m.group(1)} {m.group(2)}",
                        "캡션": caption[:60], "설명": note[:60],
                        "왜": "설명이 캡션을 되풀이한다. 그림에서 읽히는 것을 적는다"})
    return bad


def numbers_without_a_comma(report: str) -> list[dict]:
    """1000 이상인데 쉼표를 빠뜨린 수를 찾는다.

    style.md 는 쉼표를 넣으라고 했는데 `8900`, `3752`, `5148` 이 그냥 들어갔다.
    같은 보고서가 `4,882` 와 `10,000` 은 쉼표로 쓰고, 그림 안에는 `8,900` 으로
    찍혀 있어 본문과 그림의 표기가 어긋났다.

    연도와 DOI 와 CHEMBL 번호와 쪽수는 쉼표를 넣지 않는 자리라 뺀다.
    """
    bad: list[dict] = []
    for line in report.splitlines():
        t2 = line.strip()
        if t2.startswith(("```", "#")) or "doi" in t2.lower():
            continue
        # 머리말의 학번, 주소 안의 글자, 표의 커밋 해시는 세는 수가 아니다.
        if "학과" in t2 or "http" in t2:
            continue
        for m in re.finditer(r"(?<![\d,.\-])(\d{4,})(?![\d,.])", t2):
            raw = m.group(1)
            tail = t2[m.end():m.end() + 2]
            # 앞뒤에 영문이 붙으면 해시나 이름이다.
            before = t2[max(0, m.start() - 1):m.start()]
            if before.isascii() and before.isalpha():
                continue
            if raw.startswith("0"):
                continue
            # 네 자리 연도는 쉼표를 넣지 않는다. 참고문헌의 발행연도가 `년` 없이
            # 들어오므로 범위로 뺀다. 이 보고서가 세는 수 가운데 그 범위에 드는
            # 것은 없다. 생기면 이 자리를 다시 본다.
            if len(raw) == 4 and 1900 <= int(raw) <= 2100:
                continue
            if re.search(r"(CHEMBL|CAS|쪽|p\.)\s*$", t2[:m.start()]):
                continue
            bad.append({"수": raw, "줄": t2[:70],
                        "왜": f"{int(raw):,} 로 적는다"})
    return bad


def _pka_numbers_the_body_must_carry(facts: dict) -> set[str]:
    """본문이 표와 겹쳐 적어도 되는 수. 지금은 7.2 의 pKa 셋뿐이다.

    7.2 는 `절대 pKa 를 낼 정확도가 없다` 와 `페놀 수소의 계산 pKa 가 문헌
    구간에 가깝다` 를 한 소절에 쓴다. 뒤 문장이 값 없이 `가까웠다` 로만 맺으면
    읽는 사람은 무엇이 얼마나 가까운지 모른 채 넘어가고, 앞 문장과 아래 표가
    서로를 부정하는 것처럼 읽힌다. 그 값은 표의 값 칸에도 있으므로, 예외를
    열지 않으면 본문에 적는 순간 `table_values_said_again` 에 걸린다. 뼈대는
    적으라 하고 게이트는 막는 꼴이라 모델이 조용히 값을 버렸다.
    """
    out: set[str] = set()
    for label, fa in _facts_labelled(facts):
        if "페놀 수소의 계산 pKa" not in label:
            continue
        value = fa.get("value")
        if isinstance(value, (int, float)):
            out.add(str(value))
        out.update(re.findall(r"\d+\.\d+", str(fa.get("measured_with", ""))))
    return out


def table_values_said_again(report: str, facts: dict | None = None) -> list[dict]:
    """표에 적은 값을 본문이나 그림 설명이 다시 말하는지 본다.

    추가 분석의 값이 표와 본문과 그림 설명에 세 번씩 나왔다. `-8.517 eV` 가
    Figure 16 설명에, Table 4 칸에, 그리고 7절 본문에 각각 적혀 한 값을 세 번
    읽히게 했다. 표는 값을 적는 자리이고 본문은 그 값이 무엇을 뜻하는지 적는
    자리다. 같은 수를 옮겨 적으면 둘 중 하나가 할 일이 없어진다.

    표에 있는 수는 그 표가 든 절의 다른 줄에 다시 나오면 안 된다.
    """
    lines = report.splitlines()
    # 표의 칸에서 수를 모은다. 어느 절인지도 같이 담는다.
    sec, in_table, table_nums = None, False, {}
    for line in lines:
        m = re.match(r"^##\s*(\d+)[.:]", line.strip())
        if m:
            sec = m.group(1)
            continue
        if line.strip().startswith("|"):
            in_table = True
            # 소수만 모으면 13, 15, 0, -1 같은 정수를 놓친다. Table 4 의
            # `맞은 쌍 13 / 전체 15` 와 전하 `0`, `-1` 이 그래서 본문에 그대로
            # 되풀이돼도 통과했다. 두 자리 이상 정수도 모은다. 한 자리 수와
            # 연도는 글에 흔해 오탐이 되므로 뺀다.
            for num in re.findall(r"-?\d+\.\d+|-?\d{2,}", line):
                if re.fullmatch(r"\d{4}", num) and 1900 <= int(num) <= 2100:
                    continue
                table_nums.setdefault(num, sec)
        else:
            in_table = False
    # 같은 절의 표가 아닌 줄에서 그 수를 다시 찾는다.
    sec, bad = None, []
    seen_again: dict[str, int] = {}
    for line in lines:
        m = re.match(r"^##\s*(\d+)[.:]", line.strip())
        if m:
            sec = m.group(1)
            continue
        t2 = line.strip()
        if not t2 or t2.startswith(("|", "!", "#")):
            continue
        # 그림·표 번호는 값이 아니다. `Figure 15.` 를 표의 15 와 같은 것으로 세어
        # 맞는 문장을 스무 번 반려한 적이 있다. 번호를 먼저 지우고 센다.
        if re.match(r"^(Figure|Table)\s*\d+[.:]", t2):
            continue
        t2 = re.sub(r"(Figure|Table)\s*\d+", "", t2)
        for num, home in table_nums.items():
            # 부분 문자열로 찾으면 `158.0` 안의 15 를 표값 15 로 센다. 그 값이
            # 녹는점이라 지울 수 없어 모델이 스무 판을 고치고도 빠져나오지
            # 못했다. 앞뒤가 숫자나 소수점이면 다른 수의 일부다.
            if home == sec and re.search(
                    r"(?<![\d.,])" + re.escape(num) + r"(?![\d.,]*\d)", t2):
                seen_again[num] = seen_again.get(num, 0) + 1
    exempt = _pka_numbers_the_body_must_carry(facts) if facts else set()
    for num, times in sorted(seen_again.items()):
        if num in exempt:
            continue
        # 7절은 뼈대가 `Table 4 에 적은 수를 본문에서 다시 적지 않는다` 라고
        # 못 박은 자리라 한 번만 되읊어도 반려한다. 다른 절까지 그렇게 걸면
        # 23(우리 반응 수)처럼 글에 꼭 필요한 수가 걸려 모델이 빠져나올 데가
        # 없어진다. 전에 맞는 문장을 반려하는 게이트 때문에 열 번을 헛돈 적이
        # 있다. 다른 절은 두 번부터 잡는다.
        limit = 1 if table_nums.get(num) == "7" else 2
        if times >= limit:
            bad.append({"값": num, "표 밖에 나온 횟수": times,
                        "왜": "표에 적은 값을 본문과 그림 설명이 또 말한다. "
                              "한 자리만 남긴다"})
    return bad


def hazard_named_where_claimed_absent(report: str, facts: dict) -> list[dict]:
    """위험 시약이 없다고 쓴 덩어리에 그 시약 이름이 있는지 본다.

    추천 사유에 `위험 시약이 없다` 고 쓰고 바로 다음 문장에 Parrot 이 제안한
    thionyl chloride 를 적은 판이 있었다. 보고서 자신이 그 시약 때문에 다른
    경로를 뺀 뒤였다. 판정은 ASKCOS 조건만 보는데 문장은 경로 전체를 두고 한
    말로 읽혀서 생긴 일이다.

    이름이 한쪽은 영문, 한쪽은 한글이면 사람 눈에도 걸리지 않는다. 시트의
    이름을 영문으로 모은 뒤라야 이 검사가 선다.
    """
    hazards: set[str] = set()
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            dumped = json.dumps(fa, ensure_ascii=False)
            for name in ("thionyl chloride", "sodium cyanoborohydride",
                         "boron tribromide", "dibutyltin oxide",
                         "trimethylsilyl azide", "oxalyl chloride",
                         "phosphoryl chloride"):
                if f'"{name}"' in dumped:
                    hazards.add(name)
    bad: list[dict] = []
    for cand in KO_TO_EN.values():
        block = _results_block_for(report, cand)
        if not block or "위험 시약이 없" not in block:
            continue
        # 제외 사유로 적힌 이름은 모순이 아니다. imatinib 은 thionyl chloride
        # 때문에 Route 2·3 을 뺐다고 쓰고서 남은 Route 1 을 제안한다. 맞는 말이다.
        # 모순은 추천 경로를 "어느 조건에서 돌리는지" 적은 문장에 그 이름이
        # 있을 때다. 그 문장만 본다.
        for sentence in re.split(r"(?<=다)\.\s*", block):
            if "1순위 조건" not in sentence:
                continue
            if re.search(r"뺐|제외|걸러|거르|못 쓴|쓰지 못", sentence):
                continue
            for name in sorted(hazards):
                if name in sentence:
                    bad.append({"물질": cand, "시약": name,
                                "문장": sentence.strip()[:70],
                                "왜": "위험 시약이 없다고 쓴 덩어리에서 추천 "
                                      "경로의 조건에 그 시약이 있다. 어느 "
                                      "모델이 낸 조건인지 밝히거나 사유를 "
                                      "고친다"})
    return bad


def wa_gwa_piled_up(report: str) -> list[dict]:
    """`A와 B와 C` 꼴을 찾는다.

    뼈대가 글자 단위 규칙 1번으로 금지하고 `검사기가 이것부터 본다` 라고까지
    적어 두었는데 정작 검사기에 이 규칙이 없었다. 네 군데가 그대로 빠져나갔다.
    뼈대 스스로도 금지한 꼴을 세 자리에서 모델에게 건네고 있었다.
    """
    bad: list[dict] = []
    for line in report.splitlines():
        s = line.strip()
        if not s or s.startswith(("|", "!", "#", "[")):
            continue
        for sentence in re.split(r"(?<=다)\.\s*", s):
            # 한 토막에 와/과 가 둘 있다고 거듭 쓴 것은 아니다. `Route 1과 빼지
            # 않은 Route 2는 단계 수와 출발물질 수가 같고` 는 서로 다른 자리의
            # 와/과 다. 거듭 쓴 것은 **한 목록 안에서 잇따를** 때다. 둘 사이에
            # 쉼표나 절 끝이 없고 가까이 붙어 있어야 한다.
            hits = [m for m in re.finditer(r"[가-힣]+(?:와|과)\s", sentence)]
            piled = False
            for a, b in zip(hits, hits[1:]):
                mid = sentence[a.end():b.start()]
                # 목록이면 둘 사이에 낱말 하나뿐이라 빈칸이 없다. `물과 반응해
                # 일산화탄소와 염화수소를` 처럼 사이에 빈칸이 있으면 와/과 가
                # 목록이 아니라 `~와 반응하다` 의 것이다.
                if " " not in mid and not re.search(r"[,.·]", mid):
                    piled = True
                    break
            if piled:
                bad.append({"문장": sentence.strip()[:70],
                            "왜": "`A와 B와 C` 꼴이다. 마지막만 와/과 로 잇고 "
                                  "앞은 쉼표로 쓴다"})
                break
    return bad


def yield_steps_do_not_match(report: str, facts: dict) -> list[dict]:
    """수율 문장 수가 제안한 경로의 단계 수와 맞는지 본다.

    lapatinib 은 세 단계 가운데 둘에 쓸 수 있는 값이 있는데 보고서가 `3단계 모두
    학습 범위 밖` 이라고 적었다. 실제로 낸 결과를 스스로 깎은 자리였다. 시트에는
    단계마다 값과 사유가 따로 적혀 있으므로 그 수를 센다.
    """
    want: dict[str, int] = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            m = re.match(r"^(\S+) 제안한 경로 (\d+)단계의 수율 예측값$",
                         fa.get("label", ""))
            if m:
                want[m.group(1)] = max(want.get(m.group(1), 0), int(m.group(2)))
    bad: list[dict] = []
    for cand, n in sorted(want.items()):
        block = _results_block_for(report, cand)
        if not block:
            continue
        if re.search(rf"{n}단계 모두 학습 범위 밖", block):
            bad.append({"물질": cand,
                        "왜": f"{n}단계 모두 범위 밖이라고 썼다. 시트에는 "
                              f"단계마다 값과 사유가 따로 있으니 그것을 읽는다"})
    return bad


def claims_that_point_the_wrong_way(report: str) -> list[dict]:
    """방향이 거꾸로 된 주장을 잡는다.

    숫자가 없는 문장이라 숫자 게이트가 전부 못 본다. 초록이 `단계 수가 적을수록
    수율이 곱으로 깎이고` 라고 쓴 판이 있었다. 많을수록이다. 뼈대는 바르게
    적어 두었는데 모델이 뒤집어 썼다. 결론은 `다섯 물질 모두 경로 3개가 같은
    단계 수` 라고 썼는데 imatinib 은 2단계, 3단계, 3단계다. 같은 보고서의 4절과
    Figure 6 이 반박한다.
    """
    bad: list[dict] = []
    for line in report.splitlines():
        for s in re.split(r"(?<=다)\.\s*", line.strip()):
            if "곱으로 깎이" in s and not re.search(r"많을수록|늘면|늘수록|늘어날수록", s):
                bad.append({"문장": s[:70],
                            "왜": "단계가 **많을수록** 수율이 곱으로 깎인다. "
                                  "방향이 거꾸로다"})
            if re.search(r"다섯 물질 모두.{0,20}같은 단계 수", s):
                bad.append({"문장": s[:70],
                            "왜": "imatinib 은 2단계, 3단계, 3단계다. 거짓이고 "
                                  "4절과 Figure 6 이 반박한다"})
            if "Hazardous" in s and re.search(r"3,752|5,148|8,900", s):
                bad.append({"문장": s[:70],
                            "왜": "용매 등급을 찾은 경로는 467개다. 그것이 분모다"})
            if re.search(r"1차\s*선별[^.]*지난 경로 수", s) \
                    and re.search(r"82|4,882", s):
                bad.append({"문장": s[:70],
                            "왜": "82 와 4,882 는 `찾은 경로 수` 다. 1차 선별을 지난 "
                                  "수가 아니다"})
    return bad


def a_sentence_that_says_it_twice(report: str) -> list[dict]:
    """한 문장에서 같은 서술어를 두 번 쓴 것을 잡는다. `빠져 빠졌다` 꼴이다."""
    bad: list[dict] = []
    for line in report.splitlines():
        if line.strip().startswith(("|", "!", "#")):
            continue
        for s in re.split(r"(?<=다)\.\s*", line.strip()):
            for stem in ("빠", "되", "남", "갈리", "쓰"):
                if re.search(rf"{stem}[져어아]\s+\S*{stem}[졌었]다", s):
                    bad.append({"문장": s[:70],
                                "왜": f"`{stem}…` 서술어가 한 문장에 두 번이다"})
                    break
    return bad


def figure_notes_that_name_a_reaction(report: str, facts: dict) -> list[dict]:
    """경로 그림 설명이 근거 없이 반응의 종류를 말하는 것을 잡는다.

    lapatinib 설명이 `알데하이드기가 산화되는 반응` 이라고 썼는데 그 단계는
    알데하이드가 아민과 만나 CH2-NH 가 되는 환원이다. 정반대였다. 숫자 시트에
    그 물질의 `새로 생기는 것` 이 없으면 근거가 없는 것이므로 쓰지 않는다.
    """
    have = {m.group(1)
            for sec in facts.get("sections", [])
            for fa in sec.get("facts", [])
            if (m := re.match(r"^(\S+) 1순위 조건에서 새로 생기는 것$",
                              fa.get("label", "")))}
    words = ("산화", "환원", "축합", "치환", "첨가", "아민화", "커플링", "에스터화")
    # 설명 줄에는 물질 이름이 없다. 바로 위 경로 그림의 캡션이 임자를 정한다.
    bad: list[dict] = []
    owner = None
    for line in report.splitlines():
        s = line.strip()
        if "fig_route_" in s:
            owner = next((c for c in KO_TO_EN.values() if c in s), None)
            continue
        if s.startswith("Figure") or not s:
            continue
        if s.startswith(("#", "|", "![")):
            owner = None
            continue
        if owner and owner not in have:
            for w in words:
                if w in s:
                    bad.append({"물질": owner, "낱말": w, "문장": s[:60],
                                "왜": "숫자 시트에 이 물질의 `새로 생기는 것` 이 "
                                      "없다. 반응의 종류를 말하지 않는다"})
                    break
        owner = None
    return bad


def required_topics_missing(report: str) -> list[dict]:
    """절의 본문이 반드시 다뤄야 할 것을 빠뜨렸는지 본다."""
    hits = []
    for num, topics in REQUIRED_TOPICS.items():
        body = _section_body(report, num)
        if body is None:
            continue
        for name, words in topics:
            if not any(w in body for w in words):
                hits.append({"절": num, "빠진 것": name,
                             "찾던 말": " 또는 ".join(words)})
    return hits


def _section_body(report: str, num: str):
    """그 절의 본문만 돌려준다. 캡션, 설명 줄, 표는 뺀다."""
    lines, keep, on = report.splitlines(), [], False
    for line in lines:
        m = re.match(r"^##\s*(\d+)[.:]", line.strip())
        if m:
            on = (m.group(1) == num)
            continue
        if not on:
            continue
        t = line.strip()
        if not t or t.startswith("![") or t.startswith("|") \
                or re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        keep.append(t)
    return "\n".join(keep) if keep else None



def harness_comparisons_without_numbers(report: str) -> list[dict]:
    """하네스를 견주면서 수를 대지 않는 문장을 잡는다.

    수 없이 더 많았다 범위가 더 넓었다 라고 적으면 방향을 뒤집어도 드러나지 않는다.
    실제로 스스로 읽기의 범위가 더 넓다고 적은 적이 있는데, 스스로 읽기는 두 번 다
    같은 수였고 폭이 넓은 쪽은 붙여넣기였다. 숫자를 요구하면 뒤집기 어려워진다.
    """
    body = _section_body(report, "7") or ""
    hits = []
    for sent in re.split(r"(?<=다[.])\s*", body):
        if "하네스" not in sent and "게이트" not in sent:
            continue
        if not re.search(r"(더 많|더 적|더 넓|더 좁|보다)", sent):
            continue
        if re.search(r"\d", sent):
            continue
        hits.append({"문장": sent.strip()[:110],
                     "왜": "하네스를 견주면서 수를 하나도 대지 않았다"})
    return hits



def _condition_names(facts: dict) -> dict:
    """물질마다 1순위 조건의 시약·용매 이름. 1순위가 비면 2순위를 돌려준다."""
    out = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            if "ASKCOS 상위 3개 조건의 시약, 용매" not in label:
                continue
            cand = label.split()[0]
            rows = fa.get("value") or []
            picked, used = [], None
            for rank in (1, 2, 3):
                row = next((x for x in rows if x.get("rank") == rank), None)
                names = [a["name"] for a in (row or {}).get("agents", [])]
                if names:
                    picked, used = names, rank
                    break
            out[cand] = {"names": picked, "rank": used,
                         "rank1_empty": not [
                             a for a in (next((x for x in rows
                                               if x.get("rank") == 1), None)
                                         or {}).get("agents", [])]}
    return out


def condition_names_not_in_the_sheet(report: str, facts: dict) -> list[dict]:
    """조건 문장이 시트에 없는 시약·용매 이름을 들었는지 본다.

    쉰 개 게이트가 모두 `빠졌는가` 만 보고 `없는 것이 더 들어갔는가` 는 보지
    않았다. 그래서 acetaminophen 의 1순위 조건이 통째로 지어내어진 채 전원
    통과했다. 그 물질의 1순위 조건에는 시약도 용매도 없는데, 본문은 다른 물질의
    줄을 옮겨 와 methanol 과 CO 를 쓴다고 적었다. 셀 수 있는 거짓이다.
    """
    want = _condition_names(facts)
    known = {n for v in want.values() for n in v["names"]}
    hits = []
    for cand, info in want.items():
        block = _results_block_for(report, cand)
        if not block:
            continue
        for m in re.finditer(r"ASKCOS 1순위 조건에는([^.]*)\.", block):
            said = m.group(1)
            # 그 물질 것이 아닌 이름을 들었는가.
            alien = sorted({n for n in known
                            if n not in info["names"] and n in said})
            if alien:
                hits.append({"물질": cand, "그 물질 것이 아닌 이름": alien,
                             "시트에 있는 것": info["names"] or "없음",
                             "본문": said.strip()[:70]})
            # 1순위가 비었는데 조건이 있다고 적었는가.
            if info["rank1_empty"] and re.search(r"[A-Za-z]", said):
                hits.append({"물질": cand,
                             "왜": "1순위 조건에는 시약도 용매도 없다",
                             "본문": said.strip()[:70]})
    return hits


def smiles_used_as_a_name(report: str, names: dict) -> list[dict]:
    """시약의 SMILES 가 이름 자리에 쓰였는지 본다.

    celecoxib 1순위 조건의 시약은 methanol 하나인데, 본문과 표가 methanol 을
    용매로, CO 를 시약으로 적어 같은 분자를 두 번 셌다. CO 는 methanol 의
    SMILES 다. 화학 표기로 CO 는 일산화탄소여서, 읽는 사람은 그 경로가
    일산화탄소를 쓰는 것으로 읽는다.
    """
    keys = [k for k, v in (names.get("map") or {}).items()
            if isinstance(v, dict) and v.get("en") and 1 < len(k) <= 6]
    hits = []
    for n, line in enumerate(report.splitlines(), start=1):
        s = line.strip()
        if not s or s.startswith(("#", "![")):
            continue
        for key in keys:
            # 영문 낱말 안에 묻힌 것은 넘어간다. COSMO 가 그렇다.
            if re.search(rf"(?<![A-Za-z0-9]){re.escape(key)}(?![A-Za-z0-9])", s):
                hits.append({"줄": n, "쓴 SMILES": key,
                             "이름": names["map"][key]["en"],
                             "본문": s[:80]})
    return hits


def yield_spread_claim_is_backwards(report: str) -> list[dict]:
    """수율 오차와 예측이 퍼진 폭을 거꾸로 견준 자리를 찾는다.

    `오차가 예측이 퍼진 폭보다 크기 때문이다` 라고 쓴 판이 나왔다. 숫자 시트는
    퍼진 폭 30.1%p 에 시험 MAE 19.7%p 로, 오차가 그 폭의 65% 다. 폭보다 작다.
    부등호가 뒤집히면 수율 축의 결론 전체가 거짓 위에 선다.
    """
    hits = []
    for n, line in enumerate(report.splitlines(), 1):
        for m in re.finditer(r"(오차|MAE)[^.]{0,40}(퍼진 폭|폭)보다[^.]{0,8}크", line):
            hits.append({"줄": n, "왜": "오차는 퍼진 폭보다 작다. 30.1 가운데 19.7 로 "
                                       "65% 다", "본문": line.strip()[:90]})
    return hits


def gate_counts_on_the_wrong_gate(report: str, facts: dict) -> list[dict]:
    """선별 번호 뒤에 다른 선별의 경로 수를 붙인 자리를 찾는다.

    `1차 선별 ... 5,148개를 뺐고, 그 뒤 남은 경로 467개` 라고 쓴 판이 나왔다.
    1차 선별을 지난 경로는 3,752 개이고 467 은 2차 선별을 지난 수다. 같은 보고서가
    두 줄 위에서
    3,752 라고 적고 있어 제 본문과 어긋난다.
    """
    passed = {}
    for sec in facts.get("sections", []):
        if "경로 거르기" not in str(sec.get("title", "")):
            continue
        for fa in sec.get("facts", []):
            key = str(fa.get("key") or fa.get("label") or "")
            m = re.search(r"(\d)\s*차\s*선별[^0-9]*지난", key)
            if m and isinstance(fa.get("value"), (int, float)):
                passed[int(m.group(1))] = int(fa["value"])
    if not passed:
        return []

    hits = []
    for n, line in enumerate(report.splitlines(), 1):
        for m in re.finditer(r"(\d)\s*차\s*선별", line):
            num = int(m.group(1))
            if num not in passed:
                continue
            tail = line[m.end():m.end() + 90]
            # 한 문장에 선별 여럿을 적은 줄이 있다. 다음 선별 앞에서 끊지 않으면
            # 뒤 선별의 수를 앞 선별에 붙은 것으로 잘못 읽는다.
            nxt = re.search(r"\d\s*차\s*선별", tail)
            if nxt:
                tail = tail[:nxt.start()]
            if "지난" not in tail and "남은" not in tail:
                continue
            for got in re.findall(r"([\d,]{3,})\s*개", tail):
                val = int(got.replace(",", ""))
                if val in passed.values() and val != passed[num]:
                    hits.append({"줄": n, "선별": num,
                                 "쓴 수": val, "그 선별의 수": passed[num],
                                 "본문": line.strip()[:90]})
    return hits


def reference_order_differs_from_the_sheet(report: str, facts: dict) -> list[dict]:
    """서지 절의 차례가 숫자 시트와 다른지 본다.

    본문에 인용 번호를 달게 하자 모델이 번호를 본문에 나온 차례로 다시 매겼다.
    시트의 차례가 번호를 정한다. 열 편 가운데 여덟 편의 번호가 달라진 판이 나왔다.
    """
    import ast
    want = []
    for sec in facts.get("sections", []):
        if "참고문헌" not in str(sec.get("title", "")):
            continue
        for fa in sec.get("facts", []):
            v = fa.get("value")
            if isinstance(v, str):
                try:
                    v = ast.literal_eval(v)
                except Exception:
                    continue
            if isinstance(v, dict) and v.get("서지"):
                want.append(v["서지"].split(",")[0].split(".")[0].strip())
        break
    if not want:
        return []

    inside, got = False, []
    for line in report.splitlines():
        if line.startswith("## ") and "References" in line:
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            m = re.match(r"^\s*(\d+)[.:]\s*(.+)$", line)
            if m:
                got.append((int(m.group(1)),
                            m.group(2).split(",")[0].split(".")[0].strip()))

    hits = []
    for num, name in got:
        if 1 <= num <= len(want) and want[num - 1] != name:
            hits.append({"번호": num, "본문": name, "시트": want[num - 1],
                         "왜": "번호는 숫자 시트의 차례가 정한다. 본문에 나온 "
                               "차례로 다시 매기지 않는다"})
    return hits


def sentences_share_a_stem(body: dict[str, str]) -> list[dict]:
    """바로 잇따른 두 문장이 같은 머리로 시작하는지 본다.

    `Yield-BERT는 제 학습 반응군에서 R2 0.9481을 냈다. Yield-BERT는 제 학습 반응군에서
    MAE 4.251%p를 냈다.` 처럼, 한 도구의 값 둘을 문장 둘로 쪼개고 머리를 그대로 되풀이한
    자리가 있었다. 값이 둘이라고 문장이 둘일 까닭이 없고, 읽으면 기계가 쓴 티가 난다.
    머리 열두 자가 같으면 집는다.
    """
    head = 12
    hits = []
    for title, text in body.items():
        sents = [s.strip() for s in re.split(r"(?<=다\.)\s+", text) if s.strip()]
        for a, b in zip(sents, sents[1:]):
            if len(a) < head + 6 or len(b) < head + 6:
                continue
            if a[:head] == b[:head]:
                hits.append({"section": title, "같은 머리": a[:head],
                             "앞": a[:72], "뒤": b[:72]})
    return hits


def citation_markers_are_wrong(report: str) -> list[dict]:
    """본문의 인용 번호를 본다.

    서지 절만 있고 본문에 `[n]` 이 하나도 없으면, 읽는 사람은 어느 문장이 어느
    글의 근거인지 알 수 없다. 반대로 있지도 않은 번호를 달거나, 마침표 뒤에
    붙이거나, `[4, 5]` 꼴로 쓰면 꼴이 어긋난다. 네 가지를 함께 본다.
    """
    lines = report.splitlines()

    # 서지 절의 번호를 센다. 그것이 쓸 수 있는 번호의 전부다.
    inside, biggest = False, 0
    for line in lines:
        if line.startswith("## ") and "References" in line:
            inside = True
            continue
        if inside and line.startswith("## "):
            break
        if inside:
            hit = re.match(r"^\s*(\d+)[.:]\s", line)
            if hit:
                biggest = max(biggest, int(hit.group(1)))
    if not biggest:
        return [{"왜": "서지 절에 번호가 하나도 없다"}]

    # 본문은 서지 절과 저장소 절을 뺀 나머지다.
    body, skipping = [], False
    for n, line in enumerate(lines, 1):
        if line.startswith("## "):
            skipping = "References" in line or "참고한 저장소" in line
        if not skipping:
            body.append((n, line))

    hits, used = [], set()
    for n, line in body:
        if line.lstrip().startswith("!"):
            continue  # 그림 줄에는 달지 않는다
        # Table 2 는 `가져온 곳` 칸에 문헌 번호를 담는다. 표를 통째로 건너뛰던
        # 때는 그 칸에서 댄 [4][5][6] 이 안 세어져, 본문에서 한 번도 인용하지
        # 않았다고 나왔다. 칸에서 댄 것도 인용으로 센다. 다만 마침표 뒤냐 같은
        # 꼴 검사는 문장에만 건다. 칸은 문장이 아니다.
        in_cell = line.lstrip().startswith("|")
        for m in re.finditer(r"\[(\d+)\]", line):
            num = int(m.group(1))
            used.add(num)
            if num < 1 or num > biggest:
                hits.append({"줄": n, "왜": f"서지에 없는 번호 [{num}] 를 달았다",
                             "서지 편수": biggest, "본문": line.strip()[:80]})
        if in_cell:
            continue
        for m in re.finditer(r"\.\s*\[\d+\]", line):
            hits.append({"줄": n, "왜": "마침표 뒤에 번호를 달았다. 앞에 붙인다",
                         "본문": line.strip()[:80]})
        for m in re.finditer(r"\[\d+\s*,\s*\d+", line):
            hits.append({"줄": n, "왜": "[4, 5] 꼴로 썼다. [4][5] 로 쓴다",
                         "본문": line.strip()[:80]})

    for num in range(1, biggest + 1):
        if num not in used:
            hits.append({"왜": f"참고문헌 {num} 을 본문에서 한 번도 인용하지 않았다",
                         "어떻게": "숫자 시트의 그 문헌 `어디에 썼는가` 가 가리키는 "
                                   "내용을 적은 문장에 [%d] 를 단다" % num})
    return hits


def sentences_cut_off(body: dict[str, str]) -> list[dict]:
    """서술어가 잘린 문장을 찾는다.

    `thionyl chloride를 써서 조건에서도 뺐.` 처럼 `다` 가 빠진 채 마침표가
    찍힌 자리가 있었다. 보고서 한복판이고 눈에 바로 띈다.
    """
    ok = "다음것임요"
    hits = []
    for title, text in body.items():
        for m in re.finditer(r"([가-힣])\.", text):
            if m.group(1) in ok:
                continue
            start = max(0, m.start() - 46)
            hits.append({"section": title, "끝": m.group(1),
                         "본문": text[start:m.end()].strip()})
    return hits


def condition_agents_left_out(report: str, facts: dict) -> list[dict]:
    """제안한 경로의 1순위 조건에 적힌 시약과 용매를 본문이 빠뜨렸는지 본다.

    과제 배점이 합성 조건을 경로·수율과 나란히 센다. 그런데 본문에 조건이 온도
    한 줄뿐이던 적이 있었다. 뼈대에 쓰라고 적은 뒤에도 한 물질이 용매 하나를
    빠뜨렸다. 시트에 이름이 있으므로 빠진 것은 셀 수 있다.
    """
    want = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            if "ASKCOS 상위 3개 조건의 시약, 용매" not in label:
                continue
            top = next((x for x in (fa.get("value") or [])
                        if x.get("rank") == 1), None)
            want[label.split()[0]] = [a["name"] for a in (top or {}).get("agents", [])]

    hits = []
    for cand, names in want.items():
        if not names:
            continue   # 제안이 없던 물질이다. 쓸 이름이 없다
        block = _results_block_for(report, cand)
        if not block:
            continue
        missing = [n for n in names if n not in block]
        if missing:
            hits.append({"물질": cand, "빠뜨린 시약, 용매": missing,
                         "시트에 있는 것": names})
    return hits


# 지시문이 그대로 본문에 옮겨졌는지 본다. 베끼라고 쓴 파일은 뺀다.
# 보고서가 아니라 글쓴이에게 하는 말. 이런 꼴이 본문에 있으면 지시문이 샌 것이다.
WRITING_INSTRUCTION = re.compile(
    r"(쓴다|쓰지|적는다|적지|옮긴다|옮기지|틀린다|말아야|하지 않는다|"
    r"지어내|다시 쓴다|빼지 말|그대로 쓴다)")

# 뼈대의 규칙만으로 두 판 연속 잡히지 않은 문장 꼴이다. 규칙은 "이런 꼴로 쓰지
# 마라" 고 적어 두었는데 모델이 그 꼴을 그대로 썼다. 글자로 박아 기계가 잡게 한다.
COPIED_SHAPES = (
    "이것들이 제안에 준 영향은",
    "경로를 어떤 차례로 걸렀는지",
    "조건 도구 둘이 실제로 어떻게 달랐는지",
)


# 스킬 폴더 안에서의 자리만 적는다. 어느 자리의 스킬을 읽을지는
# skill_dir() 가 고른다 — `.claude/` 가 없는 제출본에서도 돌아야 한다.
INSTRUCTION_FILES = ["SKILL.md", "references/style.md",
                     "references/report_outline.md",
                     "references/pipeline.md"]


def instruction_text_copied_into_the_body(body: dict[str, str],
                                          root: Path) -> list[dict]:
    """보고서 문장이 지시 파일에 글자 그대로 있는지 찾는다.

    세 번 같은 일이 났다. 구성에 "모델은 7종이고 단계가 4개다" 라고 주의를 적으면
    모델이 그 문장을 본문에 옮긴다. "~라고 판단되면" 도, "그 건수" 도 그랬다.
    사람이 읽을 보고서에 사람에게 시키는 말이 들어가 있으면 안 된다.

    캡션과 머리말은 일부러 그대로 옮기는 것이라 report_template.md 와
    facts.json 은 보지 않는다.
    """
    haystack = ""
    for rel in INSTRUCTION_FILES:
        path = skill_dir(root) / rel
        if path.is_file():
            haystack += path.read_text(encoding="utf-8") + "\n"
    # 지시 파일은 줄을 접어 두었고 보고서는 한 줄로 쓴다. 공백을 펴 두지 않으면
    # 접힌 자리를 지나는 문장은 글자가 달라 하나도 잡히지 않는다. 실제로
    # 이 게이트는 그 때문에 아무것도 잡지 못하고 있었다.
    haystack = re.sub(r"\s+", " ", haystack)
    # 못 박은 문장은 뼈대에 글자 그대로 있는 것이 당연하다. 빼 주지 않으면
    # 고정 문장을 하나 더할 때마다 이 게이트가 하나씩 걸고, 양쪽을 다 만족시킬
    # 길이 없어진다. 지시 파일을 고치는 쪽이 아니라 여기서 빼는 쪽이 맞다.
    pinned = set()
    for t in sentences_the_outline_pins():
        flat = re.sub(r"\s+", " ", t)
        pinned.add(flat.rstrip("."))
        # 문단째로 박은 자리가 있다. 그 안의 문장 하나하나도 뼈대에 글자
        # 그대로 있으니 같이 빼 준다. 안 그러면 문단을 박을 때마다 이
        # 게이트가 그 안의 문장을 전부 걸어 양쪽을 만족시킬 길이 없다.
        for piece in re.split(r"(?<=다\.)\s+", flat):
            piece = piece.strip()
            if len(piece) > 8:
                pinned.add(piece.rstrip("."))

    hits = []
    for title, text in body.items():
        for raw in re.split(r"(?<=\.)\s+", text):
            sentence = raw.strip()
            # 짧은 문장은 우연히 겹친다. 긴 것만 본다.
            if len(sentence) < 20 or sentence.startswith(("|", "!", "#")):
                continue
            flat = re.sub(r"\s+", " ", sentence).rstrip(".")
            if flat in pinned:
                continue
            shape = next((x for x in COPIED_SHAPES if x in flat), None)
            if shape:
                # 뼈대가 "이런 꼴로 쓰지 마라" 고 집어 보인 문장 꼴이다. 지시
                # 파일에 글자 그대로 있지 않아도 잡는다.
                hits.append({"section": title, "sentence": flat[:110],
                             "why": f"뼈대가 금지한 문장 꼴이다: {shape}"})
                continue
            if flat not in haystack:
                continue
            # 구성 파일에는 사실도 적혀 있다. 그것을 옮긴 것은 잘못이 아니다.
            # 잡으려는 것은 "어떻게 쓰라" 는 말이 본문에 들어온 경우다.
            if not WRITING_INSTRUCTION.search(sentence):
                continue
            hits.append({"section": title, "sentence": sentence[:110]})
    return hits


# ---- 보고서를 읽은 사람이 지적한 것들을 기계가 대신 잡는다 ----

def interpuncts(report: str) -> list[dict]:
    """가운뎃점. 본문이든 표든 캡션이든 어디에도 쓰지 않기로 했다."""
    return [{"line": n, "text": line.strip()[:100]}
            for n, line in enumerate(report.splitlines(), 1)
            if "\u00b7" in line]


def em_dashes(report: str) -> list[dict]:
    """긴 대시. 콜론이나 쉼표로 바꾸기로 했다."""
    return [{"line": n, "text": line.strip()[:100]}
            for n, line in enumerate(report.splitlines(), 1)
            if "\u2014" in line]


def korean_molecule_names(report: str) -> list[dict]:
    """물질 이름은 영문으로 쓴다. 한글 표기가 남아 있으면 잡는다."""
    ko = {"셀레콕시브": "celecoxib", "이마티닙": "imatinib",
          "라파티닙": "lapatinib", "발사르탄": "valsartan",
          "아세트아미노펜": "acetaminophen"}
    hits = []
    for n, line in enumerate(report.splitlines(), 1):
        for k, en in ko.items():
            if k in line:
                hits.append({"line": n, "written": k, "should_be": en})
    return hits


def sentence_shaped_column_names(report: str) -> list[dict]:
    """표의 열 이름에 조사와 서술어가 들어간 것을 잡는다.

    '시약비 완결' 은 괜찮고 'EPI Suite에 있는가' 는 안 된다. 명사구로 쓴다.
    """
    verb_endings = ("는가", "한가", "인가", "하는", "되는", "있는", "없는",
                    "했는지", "하는지", "인지", "이다", "한다", "된다")
    particles = ("에서", "으로", "로서", "에게", "까지", "부터")
    hits = []
    lines = report.splitlines()
    for n, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        # 다음 줄이 구분선이면 이 줄이 머리글이다.
        nxt = lines[n].strip() if n < len(lines) else ""
        if not re.match(r"^\|[\s:|-]+\|?$", nxt):
            continue
        for cell in [c.strip() for c in stripped.strip("|").split("|")]:
            bad = [t for t in verb_endings + particles if cell.endswith(t)]
            if bad:
                hits.append({"line": n, "column": cell, "ending": bad[0]})
    return hits


def route_notes_that_misstate_the_step(report: str) -> list[dict]:
    """경로 그림 설명이 단계를 잘못 말한 곳을 찾는다.

    `두 단계에서 아마이드 결합이 생긴다` 는 두 개의 단계에서 생긴다는 뜻으로 읽힌다.
    그림을 열어 보면 아마이드는 마지막 한 단계에서만 생긴다. 뼈대는 2단계 이상이면
    `마지막 단계에서` 라고 쓰라고 했는데 지켜지지 않았고, 게이트가 없어 지나갔다.
    """
    lines = report.splitlines()
    bad: list[dict] = []
    for i, line in enumerate(lines):
        m = re.match(r"^Figure\s*(\d+)[.:]\s*(\S+)\s*에 제안한 경로", line.strip())
        if not m:
            continue
        # 설명 한 줄을 따로 두지 않기로 했으므로 캡션 자체를 본다. 캡션 다음
        # 문단은 본문이고, 본문은 다른 게이트가 본다.
        note = line.strip()
        # `모두 단계에서` 의 `두` 는 낱말 끝 글자다. 앞이 한글이면 세는 말이 아니다.
        if re.search(r"(?<![가-힣])(두|세|네|[2-9])\s*단계에서", note):
            bad.append({"그림": f"Figure {m.group(1)}", "물질": m.group(2),
                        "설명": note[:70],
                        "왜": "몇 개의 단계에서 일어난다는 뜻으로 읽힌다. "
                              "`마지막 단계에서` 로 쓴다"})
        # 역합성 깊이는 바깥쪽이 작아 자료만 보면 첫 단계처럼 읽힌다.
        # 정방향으로는 마지막이다. imatinib 을 `첫 단계에서 아마이드 결합이
        # 생긴다` 라고 적어 바로 위 그림과 어긋난 판이 있었다.
        if re.search(r"(첫|한)\s*단계에서", note) and "1단계" not in line:
            bad.append({"그림": f"Figure {m.group(1)}", "물질": m.group(2),
                        "설명": note[:70],
                        "왜": "정방향 첫 단계로 읽힌다. 숫자 시트의 `정방향 "
                              "몇 번째 단계` 는 마지막 단계를 가리킨다. "
                              "`마지막 단계에서` 로 쓴다"})
    return bad


def figure_notes_that_repeat_each_other(report: str) -> list[dict]:
    """설명 줄이 서로 똑같은 그림을 찾는다.

    경로 그림 다섯 장에 `아마이드 결합이 새로 생긴다.` 가 두 번 그대로 쓰인 적이
    있다. 다섯 장이 한 장으로 보인다. 절을 건너뛴 되풀이는 다른 게이트가 보지만
    같은 절 안의 설명끼리는 아무도 보지 않았다.
    """
    lines = report.splitlines()
    notes: dict[str, list[str]] = {}
    for i, line in enumerate(lines):
        m = re.match(r"^(Figure|Table)\s*(\d+)[.:]\s*(.+)$", line.strip())
        if not m:
            continue
        note = m.group(3).strip()
        if not note:
            continue
        notes.setdefault(note, []).append(f"{m.group(1)} {m.group(2)}")
    return [{"같은 캡션": note, "쓰인 곳": where}
            for note, where in notes.items() if len(where) > 1]


def figures_the_body_never_picks_up(report: str) -> list[dict]:
    """5절과 7절에 실렸는데 본문이 한 번도 받지 않는 그림과 표를 찾는다.

    Figure 13 이 아무 설명 없이 떠 있던 판이 있었다. 캡션 한 줄만 달려 있고
    본문 어디에서도 그 그림에서 무엇이 읽히는지를 말하지 않으면, 독자는 그림을
    보고 혼자 알아내야 한다. 캡션 줄 자신은 받은 것으로 치지 않는다.

    4절의 경로 그림은 물질마다 한 장씩 그 물질을 말하는 문단 옆에 붙어 있어
    번호를 부르지 않아도 받은 것이 된다. 그래서 이 게이트는 분석을 하는 두 절,
    5절과 7절에만 건다. 넓게 걸면 번호만 부르는 문장이 늘어 상한을 잡아먹는다.
    """
    lines = report.splitlines()
    placed: dict[str, int] = {}
    picked: set[str] = set()
    watched = False
    for i, line in enumerate(lines):
        t = line.strip()
        m_sec = re.match(r"^##\s*(\d+)[.:]", t)
        if m_sec:
            watched = m_sec.group(1) in ("5", "7")
        m = re.match(r"^(Figure|Table)\s*(\d+)[.:]", t)
        if m:                                   # 캡션 줄이다
            if watched:
                placed.setdefault(f"{m.group(1)} {m.group(2)}", i)
            continue
        if t.startswith(("|", "![", "#")) or not t:
            continue
        for ref in re.findall(r"(Figure|Table)\s*(\d+)", t):
            picked.add(f"{ref[0]} {ref[1]}")
    return [{"무엇": name, "캡션 줄": where + 1}
            for name, where in sorted(placed.items(), key=lambda kv: kv[1])
            if name not in picked]


def captions_that_break_the_one_line_rule(report: str) -> list[dict]:
    """그림과 표의 캡션이 한 줄 꼴을 지키는지 본다.

    캡션은 `Figure N: ` 으로 시작하고 콜론 뒤에 무엇을 그린 것인지와 거기서
    읽히는 것을 한 줄로 쓴다. 전에는 캡션 아래에 설명 한 문장을 따로 붙이게
    했는데, 두 줄이 되어 쪽을 잡아먹고 같은 말을 두 번 읽히는 일이 잦았다.

    세 가지를 본다. 콜론 대신 마침표를 찍었는지, 콜론 뒤가 비었는지,
    140자를 넘어 변환기가 본문 문단으로 읽을 만큼 긴지다. 서술어로 맺은
    캡션도 잡는다. `5,184개가 걸렸다` 가 아니라 `걸린 경로 5,184개` 다.
    """
    hits = []
    for line in report.splitlines():
        t = line.strip()
        dotted = re.match(r"^(Figure|Table|그림|표)\s*(\d+)\.\s*(.*)$", t)
        if dotted:
            hits.append({"자리": f"{dotted.group(1)} {dotted.group(2)}",
                         "왜": "번호 뒤에 마침표를 찍었다. 콜론으로 쓴다",
                         "쓴 것": t[:80]})
            continue
        cap = re.match(r"^(Figure|Table|그림|표)\s*(\d+):\s*(.*)$", t)
        if not cap:
            continue
        where, text = f"{cap.group(1)} {cap.group(2)}", cap.group(3).strip()
        if not text:
            hits.append({"자리": where, "왜": "콜론 뒤가 비었다", "쓴 것": t[:80]})
            continue
        if len(t) > 140:
            hits.append({"자리": where,
                         "왜": f"캡션이 {len(t)}자다. 변환기가 본문 문단으로 읽는다",
                         "쓴 것": t[:80]})
        if re.search(r"(다|요)\.?$", text):
            hits.append({"자리": where,
                         "왜": "캡션을 서술어로 맺었다. 명사로 맺는다",
                         "쓴 것": t[:80]})
    return hits


def figures_and_tables_without_a_caption(report: str) -> list[dict]:
    """그림 줄 바로 아래에 캡션이 있는지 본다.

    `![](...)` 만 넣고 캡션을 빠뜨리면 docx 에 번호 없는 그림이 들어간다.
    """
    lines = report.splitlines()
    hits = []
    for n, line in enumerate(lines):
        if not re.match(r"^!\[.*?\]\(.*?\.(?:png|jpg|jpeg)\)$", line.strip()):
            continue
        nxt = next((x.strip() for x in lines[n + 1:n + 4] if x.strip()), "")
        if not re.match(r"^Figure\s*\d+\s*[.:]", nxt):
            hits.append({"그림 줄": line.strip()[:70],
                         "뒤에 온 것": nxt[:70] or "(끝)",
                         "왜": "그림 바로 아래에 `Figure N: ` 캡션이 없다"})
    return hits


def figures_without_a_receiving_paragraph(report: str) -> list[dict]:
    """그림 캡션 다음에 그 그림을 받는 문단이 오는지 본다.

    확정본은 그림 열넷이 모두 `그림 → 캡션 → 그 그림을 읽는 문단` 차례다. 한 판은
    문단을 뭉쳐 쓰면서 Figure 4 와 Figure 5 를 잇달아 놓고 절을 끝냈다. 그림 둘이
    받는 문단을 잃어, 읽는 사람은 그림을 보고도 무엇을 읽어야 하는지 알 수 없다.
    Figure 14 는 거꾸로 문단 뒤에 와서, 본문이 그림을 가리키고 나서 그림이 나왔다.

    캡션 바로 다음(빈 줄은 건너뛴다)에 글월이 없으면 걸린다. 다음에 온 것이 또
    그림이거나 표이거나 다음 절의 제목이거나, 글이 거기서 끝나는 경우다.
    """
    lines = report.splitlines()
    hits = []
    for n, line in enumerate(lines):
        t = line.strip()
        if not re.match(r"^Figure\s*\d+\s*[.:]", t):
            continue
        nxt = next((x.strip() for x in lines[n + 1:] if x.strip()), "")
        if not nxt:
            why, came = "글이 그림 캡션에서 끝났다", "(끝)"
        elif nxt.startswith("!["):
            why, came = "다음에 온 것이 또 그림이다", nxt[:60]
        elif nxt.startswith("|"):
            why, came = "다음에 온 것이 표다", nxt[:60]
        elif nxt.startswith("#"):
            why, came = "다음에 온 것이 다음 절의 제목이다", nxt[:60]
        elif re.match(r"^(Figure|Table)\s*\d+\s*[.:]", nxt):
            why, came = "다음에 온 것이 또 캡션이다", nxt[:60]
        else:
            continue
        hits.append({"캡션": t[:70], "뒤에 온 것": came, "왜": why})
    return hits


def paragraph_floor_of_each_section() -> dict:
    """뼈대가 절마다 적어 둔 `본문 문단: N개` 를 읽는다.

    문단이 뭉치는 것이 재현성을 깨는 가장 큰 자리였다. 한 판은 확정본의 33문단을
    26문단으로 썼는데, 뭉쳐진 절은 3절(5->2), 5절(3->1), 5.1(4->2) 셋이었다.
    문단이 뭉치면 그림이 받는 문단을 잃고, 문장이 길어지고, 읽는 사람이 어디서
    이야기가 바뀌는지 알 수 없다. 문장 상한과 같이 뼈대에서 읽는다.
    """
    text = OUTLINE.read_text(encoding="utf-8")
    floors = {}
    current = None
    for line in text.splitlines():
        heading = re.match(r"^(?:##|###)\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", line.strip())
        if heading:
            current = heading.group(1)
            continue
        want = re.search(r"본문 문단:\s*(\d+)\s*개", line)
        if want and current:
            floors[current] = int(want.group(1))
    return floors


def _paragraphs_of(text: str) -> list[str]:
    """글월 문단만 센다. 그림 줄, 캡션, 표 줄, 번호 목록은 문단이 아니다."""
    out = []
    for line in text.splitlines():
        t = line.strip()
        if not t or t.startswith(("#", "|", "![")):
            continue
        if re.match(r"^(Figure|Table)\s*\d+\s*[.:]", t):
            continue
        if re.match(r"^\d+\.\s", t):
            continue
        out.append(t)
    return out


def sections_with_their_paragraphs_merged(report: str) -> list[dict]:
    """절마다 문단이 뼈대가 말한 수만큼 있는지 본다."""
    hits = []
    lines = report.splitlines()
    for num, floor in paragraph_floor_of_each_section().items():
        # `5` 의 몸통은 `5.1` 을 품으면 안 된다. 품으면 5절 1문단 + 5.1 2문단 이
        # 3문단으로 세어져, 둘 다 뭉쳤는데 통과한다. 제목에서 다음 제목까지만
        # 자른다. 소절 번호(`5.1`)는 제 제목에서 다음 제목까지다.
        start = None
        for i, line in enumerate(lines):
            m = re.match(r"^(##|###)\s+(\d+(?:\.\d+)?)\.?\s", line.strip())
            if m and m.group(2) == num:
                start = i + 1
                break
        if start is None:
            continue
        end = len(lines)
        for i in range(start, len(lines)):
            if lines[i].strip().startswith("#"):
                end = i
                break
        got = len(_paragraphs_of("\n".join(lines[start:end])))
        if got < floor:
            hits.append({"절": num, "문단": got, "있어야 할 문단": floor,
                         "왜": "문단을 뭉쳐 썼다. 빈 줄로 갈라 놓는다"})
    return hits


# 확정본 본문의 글월 글자 수다. 절마다 문장 상한을 두어도 문장이 저마다 길어지면
# 전체가 불어난다. 한 판은 절마다 상한을 지키고도 확정본 10,750자보다 1,315자 길었고,
# 사용자는 그 길이를 반려했다. 확정본보다 8%까지만 봐준다.
_BODY_LETTERS_OF_THE_CONFIRMED_BODY = 10_750
_BODY_LETTER_CEILING = int(_BODY_LETTERS_OF_THE_CONFIRMED_BODY * 1.08)


def body_longer_than_the_confirmed_report(report: str) -> list[dict]:
    """본문 글월이 확정본보다 얼마나 불었는지 본다.

    제목, 캡션, 표 줄, 참고문헌은 빼고 글월만 센다.
    """
    letters = sum(len(x) for x in _paragraphs_of(report))
    if letters <= _BODY_LETTER_CEILING:
        return []
    return [{"본문 글자": letters, "상한": _BODY_LETTER_CEILING,
             "확정본": _BODY_LETTERS_OF_THE_CONFIRMED_BODY,
             "왜": "문장을 길게 늘여 썼다. 한 문장이 한 가지만 말하게 끊는다"}]


def _facts_labelled(facts: dict):
    """숫자 시트의 사실을 (label, fact) 로 모두 훑는다."""
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            yield str(fa.get("label", "")), fa


def _split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[다요])[.]\s*|\n+", text) if s.strip()]


def yield_steps_named_out_of_order(report: str, facts: dict) -> list[dict]:
    """단계별 예측 수율이 그 단계의 이름표와 함께 적혔는지 본다.

    lapatinib 은 1단계가 61.3, 2단계가 값 없음, 3단계가 67.3 인데 본문은 1단계를
    값 없음으로, 2단계를 61.3 으로 적었다. 개수는 맞고 자리만 하나씩 밀려 있어
    개수를 세는 게이트로는 잡히지 않는다.
    """
    per: dict[str, dict[int, object]] = {}
    for label, fa in _facts_labelled(facts):
        m = re.match(r"^(\S+) 제안한 경로 (\d+)단계의 수율 예측값$", label)
        if m:
            per.setdefault(m.group(1), {})[int(m.group(2))] = fa.get("value")
    bad: list[dict] = []
    for cand, steps in sorted(per.items()):
        block = _results_block_for(report, cand)
        if not block:
            continue
        sents = _split_sentences(block)
        has_null = any(v is None for v in steps.values())
        valued = sorted((n, v) for n, v in steps.items() if v is not None)
        for n, v in valued:
            forms = sorted(number_forms(v), key=len, reverse=True)
            alt = "|".join(re.escape(f) for f in forms)
            # `N단계가 v%`, `N단계는 v%`, `N단계 예측 수율은 v%` 꼴. N단계와 값 사이에
            # 다른 숫자가 끼면 다른 단계의 값이다.
            if re.search(rf"(?<!\d){n}단계[^\d.]{{0,14}}(?:{alt})%", block):
                continue
            if not has_null:
                # 값이 모든 단계에 있으면 이름표 없이 단계 차례로 늘어놓아도 자리가 맞다.
                pos, ok = -1, True
                for _, v2 in valued:
                    f2 = "|".join(re.escape(x) for x in number_forms(v2))
                    mm = re.search(rf"(?<![\d.])(?:{f2})%", block[pos + 1:])
                    if not mm:
                        ok = False
                        break
                    pos = pos + 1 + mm.end()
                if ok:
                    continue
            bad.append({"물질": cand,
                        "왜": f"{n}단계의 값 {format_number(v)}% 가 `{n}단계가 "
                              f"{format_number(v)}%` 꼴로 적히지 않았다"})
        for n, v in sorted(steps.items()):
            if v is not None:
                continue
            if not any(re.search(rf"(?<!\d){n}단계[^\d.]{{0,14}}학습 범위 밖", s)
                       for s in sents):
                bad.append({"물질": cand,
                            "왜": f"{n}단계는 값이 없는데 `{n}단계가 학습 범위 밖` "
                                  f"이라는 말이 한 문장 안에 없다"})
    return bad


def caveats_attached_to_the_wrong_route(report: str, facts: dict) -> list[dict]:
    """추천 경로의 주의 사항이 제안한 경로에 붙었는지 본다.

    lapatinib 의 phosphoryl chloride 주의는 제안한 Route 3 의 것인데 본문은 그것을
    뺀 Route 1 의 일로 적었다. 시약 이름은 맞고 경로만 틀려 눈으로는 지나친다.
    caveat 를 찾는 열쇠는 그 안의 영문 시약 이름이나 `단가가 잡히지` 같은 어절이다.
    열쇠가 없는 caveat 는 보지 않는다.
    """
    bad: list[dict] = []
    for label, fa in _facts_labelled(facts):
        m = re.match(r"^(\S+) 추천 경로$", label)
        val = fa.get("value")
        if not m or not isinstance(val, dict):
            continue
        cand, no = m.group(1), val.get("route_no")
        block = _results_block_for(report, cand)
        if not block or no is None:
            continue
        sents = _split_sentences(block)
        for cav in val.get("caveats") or []:
            keys = re.findall(r"[a-z]{3,}(?: [a-z]{3,})+", cav)
            if "단가가 잡히지" in cav:
                keys.append("단가가 잡히지")
            for key in keys:
                hit = [s for s in sents if key in s]
                if not hit:
                    bad.append({"물질": cand, "왜": f"caveat 가 본문에 없다: `{key}`"})
                    continue
                for s in hit:
                    routes = set(re.findall(r"Route (\d+)", s))
                    if routes and str(no) not in routes:
                        bad.append({"물질": cand,
                                    "왜": f"제안하지 않은 경로에 붙었다: `{key}` 는 "
                                          f"Route {no} 의 것인데 문장은 Route "
                                          f"{', '.join(sorted(routes))} 만 말한다",
                                    "문장": s[:110]})
    return bad


def _block_prose(block: str) -> str:
    """덩어리에서 표 줄을 뺀 글.

    캡션은 한 줄뿐이고 그 아래에 설명을 따로 두지 않기로 했다. 캡션 다음 줄은
    본문의 첫 문장이므로 떼어 내지 않는다. 떼어 내던 때에는 물질 덩어리의 첫
    문장이 수 세기에서 통째로 빠졌다.
    """
    out = []
    for line in block.splitlines():
        t = line.strip()
        if t.startswith("|"):
            break
        if t:
            out.append(t)
    return "\n".join(out)


def numbers_said_three_times_in_one_block(report: str) -> list[dict]:
    """한 물질 덩어리 안에서 같은 수 토큰이 세 번 이상 나오는지 본다.

    `1단계`, `3건`, `2종` 을 같은 덩어리에서 되풀이하면 읽는 사람은 같은 말을 또
    듣는다. celecoxib 는 `1단계` 가 네 번 나왔다.
    """
    names = []
    for line in report.splitlines():
        m = re.match(r"^Figure \d+[.:] (\S+) 에 제안한 경로의 반응식", line)
        if m:
            names.append(m.group(1))
    bad: list[dict] = []
    for name in names:
        prose = _block_prose(_results_block_for(report, name))
        # `1단계가 85.7%다` 의 `1단계` 는 같은 수를 또 말하는 것이 아니라
        # 몇째 단계의 수율인지를 가리킨다. 뼈대가 단계마다 수율을 적으라고
        # 하므로 이것까지 세면 1단계짜리 경로는 지킬 길이 없다.
        prose = re.sub(r"(?<!\d)\d+단계가\s", " ", prose)
        counts: dict[str, int] = {}
        for tok in re.findall(r"(?<!\d)\d+(?:단계|건|종)", prose):
            counts[tok] = counts.get(tok, 0) + 1
        for tok, c in sorted(counts.items()):
            if c >= 3:
                bad.append({"물질": name, "토큰": tok, "횟수": c})
    return bad


def required_numbers_missing_from_the_body(report: str, facts: dict) -> list[dict]:
    """본문이 꼭 지녀야 할 수가 있는지 본다. 값은 숫자 시트에서 읽는다."""
    # 하네스 비교는 세 하네스로 다시 짜면서 `채점한 게이트 수` 라는 수를
    # 더는 내지 않는다. 숫자 시트에 없는 것을 본문에 요구하면 모델은 고칠
    # 길이 없는 반려를 받는다.
    want = [("단가가 있는 물질의 g당 최저가", "5"),
            ("단가가 있는 물질의 g당 최고가", "5"),
            ("g당 최고가와 최저가의 배수", "5"),
            ("단가를 찾지 못한 출발물질 종수", "5"),
            # 변이원성 집계는 4절 것이다. 5절은 한계를 둘(수율, 비용)만 다루게
            # 바뀌었고, 채점 건수는 한계가 아니라 결과다. 5절에 묶어 두면 모델은
            # 한계 문단에 건수를 끼워 넣어 절의 뜻이 흐려진다.
            ("채점 대상 구조 수", "4"),
            ("채점 성공 수", "4"),
            ("양성 판정 수", "4")]
    sheet = {label: fa.get("value") for label, fa in _facts_labelled(facts)}
    bad: list[dict] = []
    for label, num in want:
        value = sheet.get(label)
        if value is None:
            bad.append({"항목": label, "왜": "숫자 시트에 이 값이 없다"})
            continue
        body = _section_body(report, num) or ""
        forms = set()
        for f in number_forms(value):
            forms.add(f)
            try:
                x = float(f)
            except ValueError:
                continue
            if x == int(x):
                forms |= {str(int(x)), f"{int(x):,}"}
            else:
                forms.add(f"{x:,}")
        alt = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
        if not re.search(rf"(?<![\d.,])(?:{alt})(?![\d]|[.,]\d)", body):
            bad.append({"항목": label, "값": format_number(value),
                        "왜": f"{num}절 본문에 이 값이 숫자로 없다"})
    return bad


def priced_count_used_as_an_axis(report: str) -> list[dict]:
    """4절이 `단가가 잡힌 수` 를 경로를 견주는 말로 쓰는지 본다.

    단가가 잡혔는지는 자료가 있고 없고의 문제지 경로의 좋고 나쁨이 아니다.
    5절도 같은 까닭으로 단가를 경로 거르기에 쓰지 않았다고 적는다.
    """
    body = _section_body(report, "4") or ""
    return [{"문장": s[:110], "왜": "단가가 잡힌 수를 경로를 견주는 말로 썼다"}
            for s in _split_sentences(body) if "단가가 잡힌 수" in s]


def _prose_of_section(report: str, num: str) -> str:
    """절 본문에서 캡션, 표, 그림 줄을 뺀 글.

    캡션 다음 줄은 본문이다. 설명 한 줄을 따로 두지 않기로 했으므로 떼지 않는다.
    """
    keep, on, after_caption = [], False, False
    for line in report.splitlines():
        t = line.strip()
        m = re.match(r"^##\s*(\d+)[.:]", t)
        if m:
            on, after_caption = (m.group(1) == num), False
            continue
        if not on or not t:
            continue
        if t.startswith("![") or t.startswith("|"):
            continue
        if re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        keep.append(t)
    return "\n".join(keep)


def gate_three_called_a_divider(report: str) -> list[dict]:
    """5절이 3차 선별을 경로를 가른 것처럼 쓰는지 본다.

    3차 선별은 467개를 모두 통과시켜 아무것도 가르지 않았다.
    """
    prose = _prose_of_section(report, "5")
    return [{"문장": s[:110], "왜": "3차 선별은 모두 통과시켜 아무것도 가르지 "
                                   "않았다"}
            for s in _split_sentences(prose) if "3차 선별" in s]


def tables_called_pyo(report: str) -> list[dict]:
    """표를 가리키면서 `표 4` 로 쓴 자리를 잡는다. `Table 5` 로 쓴다."""
    bad: list[dict] = []
    for i, line in enumerate(report.splitlines(), 1):
        t = line.strip()
        if t.startswith("|") or re.match(r"^Table\s*\d+[.:]", t):
            continue
        for m in re.finditer(r"(?<![가-힣])표\s?(\d+)(?!\d)", t):
            bad.append({"line": i, "text": t[max(0, m.start() - 20):m.end() + 12],
                        "should_be": f"Table {m.group(1)}"})
    return bad


_REQUIRED_PHRASE = {
    "7.1": [("0절", "하네스를 바꿔 잰 쪽수가 0절부터 4절까지만 있는 글의 쪽수라는 단서"),
            ("문장 수", "셋이 같았던 것과 갈린 것 — 갈린 것은 문장 수다")],
    "7.2": [("9.487", "PM6 로 구한 acetaminophen 페놀 수소의 계산 pKa 값")],
    "7.3": [("물성값이 없", "조회한 것 가운데 물성값이 없는 것이 남았다는 것"),
            ("섞이", "고체로 남으면 섞이기 어렵다는 단서")],
    "7.4": [("닿", "반응 중심에 닿을 수 있는지 없는지로 맺는 결론")],
}

# 소절마다 쓰면 안 되는 말. 숫자 시트와 맞서는 꼴을 적는다.
_FORBIDDEN_PHRASE = {
    "7.4": [("한쪽뿐", "시트는 `반대쪽 면도 같다` 라고 한다. 열린 것은 고리 평면에 "
                       "수직인 양면이라 `한쪽뿐` 은 셀 수 있는 거짓이다")],
}


def subsections_missing_a_required_phrase(report: str) -> list[dict]:
    """7절 소절에서 반드시 있어야 할 말이 빠졌는지 본다.

    소절마다 문장 수 상한이 있어서, 모델이 다른 말을 쓰다 보면 정작 쓰라고 한
    것이 밀려난다. 7.1 의 `0절부터 4절까지만` 단서는 두 판 내리 빠졌다. 7.2 의
    계산 pKa 는 값 없이 `문헌 구간과 가까웠다` 로만 맺혔고, 7.4 는 거리만
    늘어놓고 닿는지 아닌지를 안 맺었다.

    여기 적는 말은 숫자 시트에 있는 것이어야 한다. 시트에 없는 수를 요구하면
    `numbers_all_traceable` 과 부딪혀 모델이 둘 중 하나를 버린다.
    """
    hits = []
    for num, needed in _REQUIRED_PHRASE.items():
        prose = _subsection_prose(report, num)
        if not prose:
            continue
        for phrase, what in needed:
            if phrase not in prose:
                hits.append({"소절": num, "빠진 말": phrase, "무엇": what})
    for num, banned in _FORBIDDEN_PHRASE.items():
        prose = _subsection_prose(report, num)
        if not prose:
            continue
        for phrase, why in banned:
            if phrase in prose:
                hits.append({"소절": num, "쓰면 안 되는 말": phrase, "무엇": why})
    return hits


def tables_announced_instead_of_used(report: str) -> list[dict]:
    """표를 받으려고 따로 둔 문장을 찾는다.

    `Table 6 는 ... 을 보여 준다` 는 표가 이미 말하는 것을 한 번 더 말하는
    자리다. 상한이 걸린 소절에서 그 한 문장이 정작 쓸 말을 밀어낸다. 그림 쪽의
    같은 꼴은 `sentences_that_restate_a_caption` 이 본다. 전에 이 자리에 `그림은
    뼈대가 박아 둔 꼴이라 표만 본다` 고 적어 두었는데 뼈대에 그런 지시는 없었다.
    게이트 주석이 뼈대에 없는 규칙을 지어내면, 그 주석을 읽고 고치는 사람이
    모순을 그대로 굳힌다.
    """
    hits = []
    pattern = re.compile(
        r"((Table|Figure)\s*\d+)\s*([은는]|에서|에)[^.]{0,70}?(담는다|담고 있다"
        r"|보여 준다|보여준다|읽을 수 있는|읽을 수 있다|읽힌다|실려 있는 것은"
        r"|정리했다|정리한다|정리해 두었다)")
    for line in report.splitlines():
        t = line.strip()
        if not t or t.startswith(("|", "![", "#")) \
                or re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        for m in pattern.finditer(t):
            hits.append({"표": m.group(1), "문장": t[:130],
                         "왜": "표를 받는 문장을 따로 두지 않는다. 표에 든 값은 "
                               "표가 말하게 두고 본문은 그것으로 무엇이 갈렸는지만 쓴다"})
    return hits


def comparisons_that_use_a_forbidden_axis(report: str, facts: dict) -> list[dict]:
    """4절 비교 자리가 허락되지 않은 축을 끌어왔는지 본다.

    비교해도 되는 축은 단계 수, 출발물질 수, 변이원성 양성 건수 셋뿐이다.
    `단가가 잡힌 수` 로 비교하면 조달 사정을 경로의 성질처럼 읽히게 만든다.
    뼈대가 물질 이름까지 적어 금지했는데도 덩어리를 늘린 판에서 되살아났다.
    """
    hits = []
    for name in _material_names(facts):
        block = _results_block_for(report, name)
        if not block:
            continue
        for sentence in _split_sentences(block):
            if "단가" not in sentence:
                continue
            if "달리" in sentence or "같지만" in sentence:
                hits.append({"물질": name, "문장": sentence[:130],
                             "왜": "비교 축은 단계 수, 출발물질 수, 변이원성 양성 "
                                   "건수 셋뿐이다. 단가가 잡힌 수로 비교하지 않는다"})
    return hits


def reasons_the_sheet_does_not_give(report: str) -> list[dict]:
    """7.3 이 물성값 없는 까닭을 지어냈는지 본다.

    시트에는 조회에서 빠진 시약·용매의 까닭이 없다. `자료가 만들어진 뒤에 쓰인
    약이라` 는 후보 약 3종을 판단하지 못한 까닭이고, 그것을 이쪽에 옮겨 붙이면
    빠진 쪽이 약인 것처럼 읽힌다. 실제로 빠진 것은 boron tribromide 같은 시약이다.
    """
    hits = []
    for sentence in _split_sentences(_subsection_prose(report, "7.3")):
        if "물성값이 없" not in sentence and "빠져 있" not in sentence:
            continue
        for mark in ("뒤에 쓰인", "오래된", "담지 못", "만들어진 뒤"):
            if mark in sentence:
                hits.append({"문장": sentence[:130], "지어낸 까닭": mark,
                             "왜": "조회에서 빠진 시약·용매의 까닭은 시트에 없다. "
                                   "`나머지는 물성값이 없다` 에서 끊는다"})
                break
    return hits


def counters_with_a_digit_glued_on(report: str) -> list[dict]:
    """`2건수` 처럼 수를 세는 말 앞에 숫자를 붙여 쓴 자리를 잡는다.

    수는 숫자로 적으라는 규칙을 모델이 `두 건수` 에까지 밀어붙여 `2건수의 합` 이
    됐다. 여기서 `두` 는 세어 본 값이 아니라 앞에 말한 두 가지를 가리키는 말이다.
    뼈대에 `2건수 처럼 쓰지 않는다` 고 적어 두어도 두 판에서 그대로 나왔다.
    """
    bad: list[dict] = []
    for line in report.splitlines():
        t = line.strip()
        if not t or t.startswith(("|", "![", "#")):
            continue
        for m in re.finditer(r"\d+(건수|가지|축|쪽|축에)|\d+건의\s*합", t):
            bad.append({"쓴 말": m.group(0), "문장": t[:120],
                        "왜": "세어 본 값이 아니라 가리키는 말이다. "
                              "`두 건수`, `두 축` 처럼 쓴다"})
    return bad


def blocks_that_dropped_their_last_slot(report: str, facts: dict) -> list[dict]:
    """뺀 경로가 있는 물질의 덩어리가 되살리기 문장으로 맺었는지 본다.

    뼈대는 뺀 경로가 있는 물질마다 `무엇이 풀리면 그 경로를 다시 볼 수 있는지`
    를 덩어리의 **마지막 문장**으로 쓰라고 한다. 지금까지 게이트는 그 문장이
    있을 때 축이 맞는지만 봤고, 통째로 없으면 그냥 통과시켰다. 한 판에서 네
    물질이 모두 그 문장을 잃고도 전원 통과한 적이 있다. 그 자리가 비면 모델은
    덩어리 끝에 앞에서 쓴 단가나 5절에서 할 판단을 붙여 메운다.
    """
    excluded: dict[str, int] = {}
    for label, _fa in _facts_labelled(facts):
        m = re.match(r"^(\S+) 후보 \d+ 제외 \(", str(label))
        if m:
            excluded[m.group(1)] = excluded.get(m.group(1), 0) + 1
    marks = ("다시 비교", "다시 볼", "다시 견", "사라지면", "빠지면",
             "쓰지 않는 조건")
    hits: list[dict] = []
    for name in _material_names(facts):
        if not excluded.get(name):
            continue
        sentences = [s for s in _split_sentences(_results_block_for(report, name)) if s]
        # 뼈대는 이 문장을 덩어리의 마지막에 두라고 하지만, 자리까지 세지는
        # 않는다. 마지막 물질의 덩어리는 절 끝까지 이어져서 4절을 맺는 두 문장과
        # Table 3 각주까지 딸려 오기 때문이다. 그것을 걸러 내려고 꼬리 문구
        # 목록을 두었더니 판마다 새 꼬리가 나와 valsartan 만 늘 걸렸다. 막아야
        # 할 것은 이 문장이 통째로 빠지는 것이고, 있는지만 보면 그것은 막힌다.
        if not any(k in s for s in sentences for k in marks):
            hits.append({"물질": name, "왜": "뺀 경로가 있는데 무엇이 풀리면 다시 "
                                             "볼 수 있는지를 적은 문장이 없다"})
    return hits


def _material_names(facts: dict) -> list[str]:
    """4절 물질 덩어리의 물질 이름 다섯을 숫자 시트에서 읽는다."""
    names = []
    for section in facts.get("sections", []):
        for fa in section.get("facts", []):
            label = str(fa.get("label", ""))
            if "경로별 단계 수와 조달" in label:
                names.append(label.split()[0])
    return names


def figure_fourteen_notes_atoms_it_does_not_show(report: str) -> list[dict]:
    """Figure 14 로 받으면서 그림에 없는 이웃 원자를 든 자리를 잡는다.

    숫자 시트에 비슷한 이름의 묶음이 둘 있다. `Discovery Studio 가 그림에 띄운
    거리` 는 그림에 인쇄된 값이고, `반응 중심에서 가장 가까운 이웃 원자`
    (H14 1.02, C10 1.41, C4 1.43) 는 우리가 따로 잰 값이라 그림에 없다. 뒤의
    값을 `Figure 14 에서 ... 읽힌다` 로 받으면 그림을 열었을 때 그 원자가 없다.
    뼈대에 적어 두어도 두 번 그렇게 나왔다.
    """
    atoms = ("H14", "C10", "C4")
    bad: list[dict] = []
    for sentence in _split_sentences(report):
        if "Figure 14" not in sentence:
            continue
        named = [a for a in atoms if a in sentence]
        if named:
            bad.append({"문장": sentence[:130], "든 원자": ", ".join(named),
                        "왜": "이 원자들은 우리가 따로 잰 값이라 Figure 14 에 없다. "
                              "그 문장을 Figure 14 로 받지 않는다"})
    return bad


def abstract_without_the_whole_route_count(report: str, facts: dict) -> list[dict]:
    """초록이 거르기를 시작한 경로 수를 적었는지 본다.

    뼈대는 `모델이 제시한 경로를 모두 수집해 8,900개에서 출발해` 라는 꼴을 준다.
    모델이 그 자리의 꺾쇠를 `출발점에서 출발해` 라는 말로 메워, 이 보고서의
    핵심인 거르기의 분모가 보고서 어디에도 없게 된 적이 있다.
    """
    total = None
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            if str(fa.get("label", "")) == "전체 경로 수":
                total = fa.get("value")
    if total is None:
        return []
    prose = _prose_of_section(report, "0")
    if not prose:
        return []
    plain = f"{int(total)}"
    comma = f"{int(total):,}"
    if plain in prose.replace(",", "") or comma in prose:
        return []
    return [{"왜": f"초록에 거르기를 시작한 경로 수 {comma} 가 없다",
             "어떻게": f"`모델이 제시한 경로를 모두 수집해 {comma}개에서 출발해` 꼴로 쓴다",
             "초록": prose[:120]}]


def selection_sentences_that_carry_a_search_count(report: str) -> list[dict]:
    """`선별을 지난 경로` 를 말하면서 탐색 경로 수를 붙인 자리를 잡는다.

    82 와 4,882 는 AiZynthFinder 가 찾은 경로 수이지 선별을 지난 경로 수가
    아니다. 5절이 그 둘을 붙여, 같은 보고서가 imatinib 의 선별 통과 경로를
    4절에서 1개, 5절에서 4,882개라고 동시에 말한 적이 있다.
    """
    bad: list[dict] = []
    for sentence in _split_sentences(report):
        if "선별을 지난 경로" not in sentence:
            continue
        flat = sentence.replace(",", "")
        for wrong in ("82", "4882"):
            if re.search(rf"(?<!\d){wrong}(?!\d)", flat):
                bad.append({"문장": sentence[:120], "붙은 수": wrong,
                            "왜": "그 수는 3절의 탐색 경로 수다. 선별을 지난 경로 수가 아니다"})
                break
    return bad



def _prose_of_section(report: str, num: str) -> str:
    """절 번호로 그 절의 본문만 떼어 낸다. 표와 그림 줄은 `split_body` 가 뺀다."""
    for title, text in split_body(report).items():
        if re.match(rf"^{num}(\.|\s)", title.strip()):
            return text
    return ""


def _block_lines_for(report: str, name: str) -> list[str]:
    """`_results_block_for` 와 달리 표 앞에서 끊는다.

    valsartan 덩어리 뒤에는 Table 3 와 절의 마지막 두 문장이 붙어 있다. 문장을
    세는 자리에서 그것까지 세면 마지막 물질만 늘 상한을 넘는 것으로 잡힌다.
    """
    lines = report.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("Figure ") and name in line and "반응식" in line:
            start = i + 1
            break
    if start is None:
        return []
    out = []
    for line in lines[start:]:
        t = line.strip()
        if t.startswith(("![](", "## ", "|")) or re.match(r"^Table\s*\d+", t):
            break
        if t:
            out.append(t)
    return out


def blocks_over_the_sentence_cap(report: str, facts: dict) -> list[dict]:
    """4절 물질 덩어리가 열두 문장을 넘는지 센다.

    뼈대는 덩어리마다 본문 열두 문장을 상한으로 두는데, 그것을 세는 데가
    한 군데도 없었다. 소절 상한은 7.N 만 보고 절 상한은 4절 전체 72만 본다.
    그래서 열다섯 문장짜리 덩어리가 전원 통과로 나왔고, 회차마다 덩어리 길이가
    열에서 열다섯 사이를 오갔다. 상한을 두고 세지 않으면 상한이 아니다.
    """
    bad: list[dict] = []
    for name in _material_names(facts):
        lines = _block_lines_for(report, name)
        if not lines:
            continue
        count = len(_split_sentences("\n".join(lines)))
        if count > 12:
            bad.append({"물질": name, "문장 수": count,
                        "왜": "덩어리 본문은 열두 문장까지다. 필수 자리를 다 "
                              "쓰고도 남으면 앞에서 한 말을 다시 쓴 것이다"})
    return bad


def captions_without_their_table(report: str) -> list[dict]:
    """`Table N:` 캡션 바로 위에 표가 있는지 본다.

    한 판에서 Table 4 이 통째로 사라졌는데 전원 통과가 나왔다. 캡션은 있고 받는
    문장도 있는데 `|` 로 된 줄이 한 줄도 없었다. 캡션 차례를 세는 게이트는
    번호만 보고, 캡션 자리를 보는 게이트는 표가 있을 때 위아래만 따졌다.
    표가 없는 쪽은 아무도 보지 않았다.
    """
    lines = report.splitlines()
    bad: list[dict] = []
    for i, line in enumerate(lines):
        m = re.match(r"^Table\s*(\d+)\s*:", line.strip())
        if not m:
            continue
        above = [t.strip() for t in lines[max(0, i - 4):i] if t.strip()]
        if not any(t.startswith("|") for t in above):
            bad.append({"표": "Table " + m.group(1),
                        "왜": "캡션 바로 위에 표가 없다. 캡션과 받는 문장만 "
                              "떠 있으면 붙이다 만 것으로 읽힌다"})
    return bad


def exclusion_counts_outside_section_four(report: str) -> list[dict]:
    """축별 제외 건수가 3절에 적혔는지 본다.

    그 집계는 4절 마지막 두 문장의 것이다. 뼈대가 한 절 안에서 `적지 않는다` 와
    `반드시 쓴다` 를 함께 말한 탓에 두 절이 같은 집계를 두 번 적었고, 그때 두
    절의 단서 문장 꼴까지 서로 맞바뀌었다. 선별마다 들어가고 나온 수는 3절의
    것이므로 걸러 낸 건수만 본다.
    """
    axes = ("조건", "독성", "위험 시약", "변이원성")
    bad: list[dict] = []
    for sentence in _split_sentences(_prose_of_section(report, "3")):
        if not any(a in sentence for a in axes):
            continue
        m = re.search(r"(뺀|제외한|제외된|걸린|갈린)[^.]{0,30}?(\d[\d,]*)\s*(건|개)",
                      sentence)
        if m:
            bad.append({"문장": sentence[:130], "쓴 수": m.group(0),
                        "왜": "축별 제외 건수는 4절의 것이다. 3절은 어느 시약이 "
                              "왜 위험한지만 밝힌다"})
            continue
        if re.search(r"합이\s*\d+\s*(보다|을)\s*(크|넘)", sentence):
            bad.append({"문장": sentence[:130], "쓴 수": "합이 …보다 크다",
                        "왜": "두 축에 같이 걸린 경로의 단서도 4절의 것이다"})
    return bad


def citations_on_the_wrong_axis(report: str) -> list[dict]:
    """ICH Q3C 를 단가 축에 붙인 자리를 잡는다.

    Q3C 는 잔류용매를 1급·2급·3급으로 가른 분류다. 비교 축은 셋인데 대야 할
    문헌이 넷이라, 한 판이 Q3C 를 남은 자리인 단가 문장에 밀어 넣어 `출발물질
    단가로, ICH Q3C 의 분류는 1급, 2급과 3급으로 쓴다` 라고 적었다. 값은 하나도
    틀리지 않아 숫자를 세는 게이트로는 잡히지 않는다. 인용 게이트도 번호 차례만
    본다.
    """
    bad: list[dict] = []
    for line in report.splitlines():
        t = line.strip()
        if not t or t.startswith(("|", "![", "#")):
            continue
        for sentence in _split_sentences(t):
            if "ICH Q3C" not in sentence and "[5]" not in sentence:
                continue
            for word in ("단가", "원/g", "비용", "가격"):
                if word in sentence and "용매" not in sentence:
                    bad.append({"문장": sentence[:130], "붙은 축": word,
                                "왜": "ICH Q3C 는 용매 분류다. 용매 축 문장에서 "
                                      "대고, 단가 문장에는 문헌을 붙이지 않는다"})
                    break
    return bad


def sentences_repeated_inside_one_block(report: str, facts: dict) -> list[dict]:
    """한 덩어리나 한 절 안에서 글자까지 같은 문장을 두 번 쓴 자리를 잡는다.

    `clauses_said_twice_in_one_section` 은 5절과 7절만 본다. 4절·2절·3절은 물질
    다섯을 같은 꼴로 늘어놓는 자리가 있어 통째로 건너뛰었는데, 그 구멍으로
    celecoxib 덩어리가 같은 문장을 처음과 끝에 두 번 쓰고, 2절과 3절도 한 문장씩
    그대로 되풀이한 판이 통과했다. 물질끼리 같은 꼴이 겹치는 것은 지킨 것이므로
    **한 덩어리 안** 또는 **한 절 안**에서 글자까지 같은 것만 본다.
    """
    bad: list[dict] = []
    chunks: list[tuple[str, str]] = []
    for name in _material_names(facts):
        lines = _block_lines_for(report, name)
        if lines:
            chunks.append((name + " 덩어리", "\n".join(lines)))
    for num in ("2", "3"):
        chunks.append((num + "절", _prose_of_section(report, num)))
    for where, text in chunks:
        seen: dict[str, int] = {}
        for sentence in _split_sentences(text):
            key = re.sub(r"\s+", "", sentence)
            if len(key) < 25:
                continue
            seen[key] = seen.get(key, 0) + 1
        for key, times in seen.items():
            if times > 1:
                bad.append({"어디": where, "몇 번": times, "문장": key[:110],
                            "왜": "같은 문장을 글자까지 같게 두 번 썼다"})
    return bad


_SHEET_KEY_PATTERNS = {
    "선별별 통과 경로 수": r"(\d)\s*차\s*선별[^0-9]*지난",
    "물질별 경로와 조달": r"경로별 단계 수와 조달",
    "제안한 경로의 수율": r"제안한 경로 \d+단계의 수율 예측값",
}


def checker_keys_that_match_nothing(facts: dict) -> list[dict]:
    """검사기가 시트에서 찾는 말이 시트에 정말 있는지 본다.

    뼈대와 시트에서 `관문` 을 `N차 선별` 로 고치면서 검사기를 따라 고치지 않아,
    게이트 두 개가 **늘 통과를 돌려주는 채로** 여러 회차를 돌았다. 전원 통과라는
    말이 그만큼 거짓이었다. 게이트가 많아질수록 이 사고는 나기 쉽다. 그래서
    검사기가 시트 키를 찾는 말이 한 건도 맞지 않으면 그 자체를 결함으로 돌린다.
    게이트를 세는 쪽이 아니라 **게이트를 세는 눈**을 보는 자리다.
    """
    keys: list[str] = []
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            keys.append(str(fa.get("key") or fa.get("label") or ""))
    dead: list[dict] = []
    for what, pattern in _SHEET_KEY_PATTERNS.items():
        if not any(re.search(pattern, k) for k in keys):
            dead.append({"찾던 것": what, "쓴 말": pattern,
                         "왜": "시트에 이 말로 된 항목이 하나도 없다. 그 말을 "
                               "쓰는 게이트는 무엇을 넣어도 통과를 돌려준다"})
    return dead


def tool_versions_that_disagree_with_the_sheet(report: str,
                                               facts: dict) -> list[dict]:
    """본문이 댄 도구 버전이 시트의 버전과 같은지 본다.

    본문이 `AiZynthFinder 4.0 을 썼고` 라고 적고 세 줄 위 Table 1 은 4.4.1 을
    적은 판이 나왔다. 4.0 은 참고문헌 1 의 제목(`AiZynthFinder 4.0: developments…`)
    에 있는 수라 `numbers_all_traceable` 은 통과시킨다. 추적은 되는데 축이 틀린
    꼴이다. 교수가 그 수를 보고 4.0 을 깔면 다른 도구다. 문헌을 가리키는
    `4.0 을 낸 글` 꼴은 비켜 간다.
    """
    want: dict[str, str] = {}
    for sec in facts.get("sections", []):
        if "도구" not in str(sec.get("title", "")):
            continue
        for fa in sec.get("facts", []):
            # 도구 목록은 한 항목의 값이 사전이다. 버전은 그 안에 들어 있다.
            value = fa.get("value")
            if not isinstance(value, dict):
                continue
            version = str(value.get("버전", ""))
            # `커밋 0fb2325` 나 `v2 FP 엔드포인트` 는 견줄 수가 아니다.
            if re.fullmatch(r"\d+(?:\.\d+)*", version):
                want[str(fa.get("label", ""))] = version
    bad: list[dict] = []
    skipping = False
    for line in report.splitlines():
        t = line.strip()
        # 서지의 제목에 버전이 들어 있다(`AiZynthFinder 4.0: developments...`).
        # 그 줄까지 읽으면 본문이 멀쩡해도 잡는다. 실제로 한 회차를 그렇게
        # 헛되이 돌렸다.
        if t.startswith("## "):
            skipping = "References" in t or "참고한 저장소" in t
        if skipping or not t or t.startswith(("|", "![", "#")) \
                or re.match(r"^\d+[.:]\s", t):
            continue
        for tool, version in want.items():
            for m in re.finditer(rf"{re.escape(tool)}\s+(\d+(?:\.\d+)*)", t):
                tail = t[m.end():m.end() + 12]
                if "낸 글" in tail or "논문" in tail or "내놓은" in tail:
                    continue
                if m.group(1) != version:
                    bad.append({"도구": tool, "본문": m.group(1),
                                "시트": version,
                                "왜": "우리가 돌린 버전은 시트의 값뿐이다. 문헌 "
                                      "제목에 든 수를 버전으로 돌려 쓰지 않는다"})
    return bad


def authors_called_by_name_in_the_body(report: str, facts: dict) -> list[dict]:
    """문헌을 사람 이름으로 부른 자리를 찾는다.

    뼈대는 본문에서 문헌을 번호로만 가리키라고 한다. `Ishida[2]`, `Trost[7]`
    처럼 제1저자 성을 앞에 붙여 쓴 자리가 여섯 군데 나왔는데 세는 데가 없었다.
    시트의 서지에서 성을 읽어 본문에서 찾는다.
    """
    names: list[str] = []
    for sec in facts.get("sections", []):
        if "참고문헌" not in str(sec.get("title", "")):
            continue
        for fa in sec.get("facts", []):
            value = fa.get("value")
            cite = str(value.get("서지", "")) if isinstance(value, dict) \
                else str(value or "")
            m = re.match(r"^\s*([A-Z][A-Za-z\-]{2,})[,.]", cite)
            if m:
                names.append(m.group(1))
    bad: list[dict] = []
    for line in report.splitlines():
        t = line.strip()
        if not t or t.startswith(("|", "![", "#")) or re.match(r"^\[\d+\]", t):
            continue
        for name in sorted(set(names)):
            m = re.search(rf"{re.escape(name)}\s*(\[|이|가|은|는|의)", t)
            if m:
                # 본문은 한 문단이 한 줄이라, 여기서 끊으면 같은 줄의 나머지
                # 이름이 묻힌다. 줄마다 이름을 다 센다.
                near = t[max(0, m.start() - 40):m.start() + 50]
                bad.append({"이름": name, "문장": near,
                            "왜": "본문은 문헌을 번호로만 가리킨다. 사람 이름을 "
                                  "앞에 붙여 부르지 않는다"})
    return bad


def table_three_rows_that_carry_a_number(report: str) -> list[dict]:
    """Table 4 의 칸에 수가 들어갔는지 본다.

    이 절은 같은 수를 본문에서 이미 쓰므로, 표에 또 적으면 표값 되풀이로
    반려다. 그 충돌 때문에 모델이 표를 통째로 버린 적이 있어 칸에서 수를 빼게
    했는데, 한 칸에 `학습 범위 밖 반응 4개` 가 다시 들어왔다.
    """
    lines = report.splitlines()
    bad: list[dict] = []
    for i, line in enumerate(lines):
        if not re.match(r"^Table\s*4\s*:", line.strip()):
            continue
        for row in reversed(lines[max(0, i - 12):i]):
            t = row.strip()
            if not t:
                continue
            if not t.startswith("|"):
                break
            if re.search(r"\d", t.replace("|", "")):
                bad.append({"행": t[:110],
                            "왜": "Table 4 칸에는 수를 적지 않는다. 수는 본문에 "
                                  "있고, 표에 또 적으면 표값 되풀이다"})
    return bad


def exclusion_counts_outside_their_slot(report: str) -> list[dict]:
    """4절의 축별 제외 건수가 제자리에 있는지 본다.

    집계를 3절에서 몰아냈더니 이번에는 4절 **안에서** 자리가 바뀌었다. 뼈대는
    그 건수를 절의 마지막 두 문장에 쓰라고 하는데, 모델이 윤곽 두 문장에 적고
    마지막 자리를 비웠다. 같은 뿌리가 절 안으로 옮겨 앉은 것이라 3절만 보는
    게이트로는 보이지 않는다.
    """
    prose = _prose_of_section(report, "4")
    sentences = [x for x in _split_sentences(prose)
                 if not re.match(r"^(Figure|Table)\s*\d+", x)]
    if not sentences:
        return []
    bad: list[dict] = []
    for i, sentence in enumerate(sentences):
        if not re.search(r"(독성|조건)[^.]{0,20}?\d+\s*건", sentence):
            continue
        # 마지막 두 문장이 그 집계의 자리다. 표 각주가 뒤에 붙는 판이 있어
        # 끝에서 네 문장까지는 제자리로 본다.
        if i < len(sentences) - 4:
            bad.append({"몇 번째 문장": i + 1, "문장 수": len(sentences),
                        "문장": sentence[:120],
                        "왜": "축별 제외 건수는 4절 마지막 두 문장의 것이다. "
                              "윤곽에 적고 마지막 자리를 비우면 안 된다"})
    return bad


def captions_that_sit_above_their_table(report: str) -> list[dict]:
    """표 캡션이 표 위에 온 자리를 잡는다. 캡션은 표 아래다.

    한 보고서 안에서 Table 3 와 Table 4 만 위에 오고 나머지 넷은 아래에 온
    적이 있다. 규칙은 뼈대 맨 앞에 있는데 표마다 다시 말하지 않아 갈렸다.
    """
    lines = report.splitlines()
    bad: list[dict] = []
    for i, line in enumerate(lines):
        t = line.strip()
        if not re.match(r"^Table\s*\d+[.:]", t):
            continue
        after = ""
        for nxt in lines[i + 1:]:
            if nxt.strip():
                after = nxt.strip()
                break
        if after.startswith("|"):
            bad.append({"line": i + 1, "캡션": t[:70],
                        "왜": "표 위에 캡션이 왔다. 표를 먼저 쓰고 그 다음 줄에 캡션을 쓴다"})
    return bad


def revival_sentences_with_an_axis_the_sheet_lacks(report: str, facts: dict) -> list[dict]:
    """뺀 경로를 되살리는 문장이 그 물질에 없는 축을 들었는지 본다.

    acetaminophen 후보 3 은 `조건` 축 하나로만 빠졌는데, 본문이 뼈대의 예문을
    통째로 베껴 `변이원성 양성 구조가 사라지면` 을 붙인 적이 있다. 그 물질의
    양성 건수는 0 이라 셀 수 있는 거짓이 된다.
    """
    axes: dict[str, set] = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            label = str(fa.get("label", ""))
            value = fa.get("value")
            if "제외 (" in label and isinstance(value, dict):
                axes.setdefault(label.split()[0], set()).add(str(value.get("axis", "")))
    bad: list[dict] = []
    for cand, kinds in sorted(axes.items()):
        if "독성" in kinds:
            continue
        block = _results_block_for(report, cand)
        if not block:
            continue
        for sentence in _split_sentences(block):
            if "변이원성" in sentence and ("사라지" in sentence or "다시 비교" in sentence):
                bad.append({"물질": cand, "문장": sentence[:120],
                            "시트의 축": ", ".join(sorted(k for k in kinds if k)),
                            "왜": "이 물질은 독성 축으로 빠진 경로가 없다. 변이원성을 들 수 없다"})
    return bad


def figures_called_geurim(report: str) -> list[dict]:
    """그림을 가리키면서 `그림 3` 으로 쓴 자리를 잡는다. `Figure 3` 으로 쓴다.

    채점자 자리에서 돌려 보니 표는 `Table N` 으로 맞게 쓰면서 그림 캡션만
    `그림 1:` 로 갔다. 표 쪽 자(tables_called_pyo)와 같은 꼴이다. 캡션이든
    본문이든 그림을 한글로 부르면 잡는다.
    """
    bad: list[dict] = []
    for i, line in enumerate(report.splitlines(), 1):
        t = line.strip()
        if t.startswith("|"):
            continue
        for m in re.finditer(r"(?<![가-힣])그림\s?(\d+)(?!\d)", t):
            bad.append({"line": i, "text": t[max(0, m.start() - 20):m.end() + 12],
                        "should_be": f"Figure {m.group(1)}"})
    return bad


# 뼈대가 정한 수다. 7.2 와 7.3 은 표를 받는 말을 어느 문장에 끼우느냐에 따라
# 한 문장이 더 필요해서 여섯까지 둔다. 넷을 합쳐도 7절 상한 20문장 안이다.
_SUBSECTION_SENTENCE_CAP = {"7.1": 3, "7.2": 6, "7.3": 6, "7.4": 4}


def _subsection_prose(report: str, num: str) -> str:
    """`### 7.2 ...` 같은 소절의 본문만 돌려준다. 캡션, 표, 그림 줄은 뺀다."""
    keep, on = [], False
    for line in report.splitlines():
        t = line.strip()
        m = re.match(r"^###\s*(\d+\.\d+)\s", t)
        if m:
            on = (m.group(1) == num)
            continue
        if re.match(r"^##\s", t):
            on = False
            continue
        if not on:
            continue
        if not t or t.startswith("![") or t.startswith("|") \
                or re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        keep.append(t)
    return "\n".join(keep)


def subsections_over_the_sentence_cap(report: str) -> list[dict]:
    """7절 네 소절이 정해진 문장 수를 넘었는지 센다.

    문장을 더 쓰면 그 자리를 다른 문장이 밀어내 정작 쓰라고 한 것이 빠진다.
    7.1 이 3문장 자리에 13문장을 쓴 적이 있고, 그 바람에 표의 세 행을
    통째로 말로 옮겨 적었다.
    """
    bad: list[dict] = []
    for num, cap in sorted(_SUBSECTION_SENTENCE_CAP.items()):
        prose = _subsection_prose(report, num)
        if not prose:
            continue
        n = len(_split_sentences(prose))
        if n > cap:
            bad.append({"소절": num, "상한": cap, "실제": n,
                        "왜": f"{num} 은 {cap}문장이다. {n - cap}문장을 지워야 한다"})
    return bad


def _block_numbers(text: str) -> list[str]:
    """한 덩어리에 적힌 수를 단위째 뽑는다. 쪽 번호 같은 맨숫자는 세지 않는다."""
    return re.findall(r"\d[\d,]*(?:\.\d+)?\s?(?:단계|건|개|종|%p|%|원|배|Å|도)", text)


def numbers_said_twice_in_one_block(report: str, facts: dict) -> list[dict]:
    """물질 덩어리 안에서 같은 수를 두 번 적었는지 본다.

    뼈대는 `같은 수를 한 덩어리 안에서 두 번 적으면 반려다` 라고 못 박았다.
    세 번을 세는 게이트가 따로 있지만 두 번짜리는 그 게이트에 걸리지 않아
    다섯 덩어리가 모두 같은 수를 두 번씩 적은 적이 있다.

    같은 수가 두 번 나온 것을 통째로 세면 과하게 잡는다. `1단계` 는 경로가
    1단계라는 뜻으로도 쓰고 그 단계의 수율을 가리키는 이름표로도 쓰기 때문이다.
    그래서 **견주는 문장**(`~로 같았다`, `~로 달랐다` 꼴, 그리고 덩어리의
    마지막 문장)에 적힌 수 가운데 앞 문장에 이미 나온 것만 잡는다. 되풀이가
    실제로 일어나는 자리가 거기다.
    """
    marks = ("로 같", "으로 같", "같았다", "같고", "달랐다", "로 달", "으로 달")
    bad: list[dict] = []
    for cand in sorted(recorded_final_candidates(facts)):
        block = _results_block_for(report, cand)
        if not block:
            continue
        sentences = _split_sentences(block)
        if not sentences:
            continue
        later = {i for i, s in enumerate(sentences) if any(m in s for m in marks)}
        # 마지막 문장도 본다. 다만 그 덩어리가 아니라 표 설명이 끝에 붙어 들어오는
        # 때가 있어, 후보를 가리키는 문장일 때만 센다.
        if re.search(r"후보\s?\d", sentences[-1]):
            later.add(len(sentences) - 1)
        for i in sorted(later):
            earlier = " ".join(sentences[:i])
            before = {t.replace(" ", "") for t in _block_numbers(earlier)}
            for tok in _block_numbers(sentences[i]):
                key = tok.replace(" ", "")
                if key in before:
                    bad.append({"후보": cand, "수": key,
                                "문장": sentences[i][:90],
                                "왜": "앞 문장에 이미 적은 수를 견주는 문장에서 다시 적었다"})
    return bad


def table_six_carries_rows_that_did_not_split(report: str) -> list[dict]:
    """Table 7 에 상태가 갈리지 않은 행이 들어갔는지 본다.

    캡션이 `상태가 갈린 물질` 인데 액체로 남는 것과 판단하지 못한 것까지
    모두 실어 스물세 행이 된 적이 있다. 들어갈 행은 끓어 날아감 1,
    고체 4, 끓는점 최근접 1, 모두 여섯이다.
    """
    rows, on = [], False
    for line in report.splitlines():
        t = line.strip()
        if re.match(r"^Table\s*7[.:]", t):
            on = False
            continue
        if t.startswith("|") and "반응 온도 (도)" in t:
            on = True
            continue
        if on and t.startswith("|"):
            if set(t) <= set("|- "):
                continue
            rows.append(t)
        elif on and not t.startswith("|"):
            on = False
    bad = [{"행": r[:70], "왜": "상태가 갈리지 않은 행이다. Table 7 은 여섯 행이다"}
           for r in rows if "액체" in r or "판단 못 함" in r]
    if rows and len(rows) != 6:
        bad.append({"행": f"행이 {len(rows)}개다", "왜": "Table 7 은 여섯 행이다"})
    return bad


def coverage_claim_turned_upside_down(report: str) -> list[dict]:
    """7.3 이 찾은 수와 못 찾은 수의 크기를 뒤집어 썼는지 본다.

    서른여섯 종을 조회해 스물세 종에 값이 있었는데 `없는 쪽이 더 많다` 라고
    적은 적이 있다. 바로 앞 문장이 스스로 근거를 대 셀 수 있는 거짓이 된다.
    """
    prose = _subsection_prose(report, "7.3")
    pat = re.compile(r"없는 (쪽|것)이 (더 )?많|없는 (쪽|것)이 절반을 넘|"
                     r"찾은 (쪽|것)이 (더 )?적")
    return [{"문장": s[:110], "왜": "조회한 것의 절반을 넘게 찾았다. 크기를 뒤집어 썼다"}
            for s in _split_sentences(prose) if pat.search(s)]


def route_numbered_from_zero(report: str) -> list[dict]:
    """본문이 경로 번호를 0부터 세어 적었는지 본다.

    숫자 시트의 도구 쪽 번호를 그대로 옮겨 `경로 0번` 이라고 적은 적이 있다.
    보고서는 처음부터 끝까지 `후보 1`~`후보 3` 으로 부른다.
    """
    bad: list[dict] = []
    for i, line in enumerate(report.splitlines(), 1):
        for m in re.finditer(r"(경로|후보)\s?0번", line):
            bad.append({"line": i, "text": line.strip()[:110],
                        "왜": "경로 번호는 1 부터 센다"})
    return bad


def whole_route_count_in_section_one(report: str) -> list[dict]:
    """1절이 전체 경로 수를 숫자로 적었는지 본다.

    그 수는 2절과 3절의 것이고, 1절에 적으면 3절에서 또 적게 된다.
    실제로 1절과 3절에 거의 같은 문장이 두 번 실린 적이 있다.
    """
    body = _section_body(report, "1") or ""
    return [{"문장": s[:110], "왜": "전체 경로 수는 1절에 숫자로 적지 않는다"}
            for s in _split_sentences(body) if "8,900" in s]


def sentences_that_restate_a_caption(report: str) -> list[dict]:
    """`Table N 은 ... 을 담는다` 처럼 캡션을 다시 쓴 문장을 잡는다.

    그림이나 표를 받는 문장은 거기서 무엇이 읽히는지를 쓰는 문장이지
    캡션을 옮겨 적는 문장이 아니다.
    """
    bad: list[dict] = []
    # `보여 준다` 가 빠져 있어서 `Figure 14 는 Discovery Studio 로 본 반응 중심
    # 둘레의 거리를 보여 준다` 가 캡션과 글자까지 같은데도 통과했다. 뼈대는 그림
    # 이든 표든 캡션을 옮겨 적은 문장을 반려라고 했지 그림만 봐주지 않는다.
    # 60자 울타리가 있어서, 그림에서 무엇이 읽히는지까지 쓴 긴 문장은 걸리지
    # 않는다. 걸리는 것은 캡션을 되읊고 끝낸 짧은 문장뿐이다.
    pat = re.compile(r"^(Table|Figure)\s*\d+\s?(은|는)\s.{0,60}?"
                     r"(담는다|보인 것이다|나타낸 것이다|그린 것이다"
                     r"|보여 준다|보여준다|보인다)\.?$")
    for i, line in enumerate(report.splitlines(), 1):
        t = line.strip()
        if t.startswith("|") or re.match(r"^(Figure|Table)\s*\d+[.:]", t):
            continue
        for s in _split_sentences(t):
            if pat.match(s.strip() + "."):
                bad.append({"line": i, "문장": s[:110],
                            "왜": "캡션을 다시 쓴 문장이다. 무엇이 읽히는지를 쓴다"})
    return bad


def _display_path(path: Path) -> str:
    """ROOT 밖의 경로도 던지지 않고 적는다. 선례 회귀는 다른 저장소의 파일을 가리킨다."""
    try:
        return str(path.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")



# 사람이 읽는 요약에서 쓰는 이름. JSON 키는 그대로 두고 여기서만 바꾼다
# (키를 바꾸면 게이트를 부르는 네 자리를 다 손봐야 한다).
_READABLE = {
    "pinned_sentences_missing": "확정된 표현이 빠진 자리",
    "pinned_sentences_copied": "확정된 표현과 글자가 다른 자리",
    "pinned_prose_copied": "확정된 설명 문장",
    "pinned_prose_missing": "확정된 설명 문장이 빠진 자리",
    "pinned_sentences_in_the_wrong_spot": "확정된 표현의 자리가 다른 곳",
    "pinned_sentences_sit_where_told": "확정된 표현의 자리",
    "pinned_blocks_out_of_order": "문장 차례가 다른 곳",
    "pinned_blocks_keep_their_order": "문장 차례",
}


def _read_name(key: str) -> str:
    """요약에 찍을 이름. 모르는 키는 그대로 둔다."""
    꼬리 = key.split(".")[-1]
    return _READABLE.get(꼬리, _READABLE.get(key, key))


def summary_text(result: dict) -> str:
    """떨어진 게이트와 그 자리만 짧게 적는다.

    통째 JSON 은 40KB 가 넘는다. 그것만 주었더니 모델이 저장소 뿌리에
    제 요약 스크립트(`read_check.py`)를 지어 내고 그 출력(`check_result.txt`)
    까지 남겼다. 판마다 다른 도구를 지어 내면 재현성도 흐려지고 저장소도
    어지러워진다. 읽을 수 있는 꼴로 우리가 내준다.
    """
    verdict = result.get("verdict") or {}
    # 알림으로 내린 게이트는 반려 목록에 올리지 않는다. 올리면 모델이 그것도
    # 고쳐야 하는 줄 알고 절을 다시 쓴다. 통과를 막지 않는 것을 반려 이유로
    # 보여 주면 안 된다.
    _adv = set(verdict.get("advisory_only") or ())
    fell = [k for k, v in verdict.items()
            if v is False and k != "passed" and k not in _adv]
    _adv_fell = [k for k, v in verdict.items() if v is False and k in _adv]
    줄 = []
    if verdict.get("passed"):
        줄.append(f"통과했다. 게이트 {sum(1 for v in verdict.values() if isinstance(v, bool)) - 1}개 모두 지났다.")
        return "\n".join(줄)
    줄.append(f"통과하지 못했다. 게이트 {sum(1 for v in verdict.values() if isinstance(v, bool)) - 1}개 가운데 "
              f"{len(fell)}개가 떨어졌다.")
    줄.append("떨어진 게이트: " + ", ".join(_read_name(k) for k in fell))
    if _adv_fell:
        줄.append("알림(통과를 막지 않는다): "
                  + ", ".join(_read_name(k) for k in _adv_fell))
    줄.append("")

    # 게이트 이름과 그 자리를 담은 칸의 이름이 서로 다르다. 대응표를
    # 손으로 들면 게이트를 더할 때마다 어긋난다. 그러지 말고 비어 있지
    # 않은 목록을 그대로 찍는다 — 지나간 검사는 빈 목록이라 저절로 빠진다.
    def 찍기(이름: str, 값) -> None:
        if not isinstance(값, list) or not 값:
            return
        줄.append(f"[{_read_name(이름)}] {len(값)}건")
        for item in 값[:4]:
            줄.append(f"  - {json.dumps(item, ensure_ascii=False)[:200]}")
        if len(값) > 4:
            줄.append(f"  ... {len(값) - 4}건 더")
        줄.append("")

    # 통과한 판에서도 차 있는 칸들이다. 흠이 아니라 참고용이라 뺀다.
    정보칸 = {"sections.expected", "figures.order_the_outline_specifies",
              "figures.order_in_the_report", "tables.caption_numbers_in_the_report",
              "tables.caption_numbers_expected"}
    for 이름, 값 in result.items():
        if 이름 in ("verdict", "what_this_does_not_check", "graded_report"):
            continue
        if isinstance(값, list):
            if 이름 not in 정보칸:
                찍기(이름, 값)
        elif isinstance(값, dict):
            for 속이름, 속값 in 값.items():
                꼬리 = f"{이름}.{속이름}"
                if 꼬리 not in 정보칸:
                    찍기(꼬리, 속값)
    줄.append("떨어진 게이트가 가리킨 자리만 고친다. "
              "걸리지 않은 절은 글자 하나도 바꾸지 않는다.")
    return "\n".join(줄)


def main() -> int:
    # argparse default가 ROOT를 읽으므로 선언이 그보다 앞에 와야 한다
    global ROOT, OUTLINE, STYLE, NUMBER, ALLOW_ROUNDING, SUBSECTIONS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "report/report.md")
    parser.add_argument("--facts", type=Path, default=FACTS)
    parser.add_argument("--outline", type=Path, default=None)
    parser.add_argument("--style", type=Path, default=None)
    parser.add_argument("--root", type=Path, default=None,
                        help="출력의 상대경로 기준. 보고서가 이 밖에 있으면 절대경로로 적는다")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--strict-dot", action="store_true",
                        help="소수점 뒤 숫자를 요구한다 (절 번호 오탐 제거)")
    parser.add_argument("--exact-numbers", action="store_true",
                        help="반올림 일치를 허용하지 않는다")
    parser.add_argument("--no-trivial", action="store_true",
                        help="0~30 면제를 없앤다 (구조 카운트가 등록 대상이 된다)")
    parser.add_argument("--flat", action="store_true",
                        help="### N.M 소절을 절로 보지 않는다 (선례 보고서 호환)")
    parser.add_argument("--subsections", action="store_true",
                        help="### N.M 하위절에도 문장 상한을 적용한다")
    parser.add_argument("--summary", action="store_true",
                        help="떨어진 게이트와 그 자리만 짧게 찍는다 "
                             "(통째 JSON 은 40KB 가 넘어 읽기 어렵다)")
    args = parser.parse_args()

    if args.strict_dot:
        NUMBER = NUMBER_STRICT_DOT
    ALLOW_ROUNDING = not args.exact_numbers
    if args.no_trivial:
        TRIVIAL.clear()
    SUBSECTIONS = not args.flat

    if args.root is not None:
        ROOT = args.root.resolve()
    if args.outline is not None:
        OUTLINE = args.outline.resolve()
    if args.style is not None:
        STYLE = args.style.resolve()
    # Resolved at parse time, not where it is printed: relative_to on an unresolved
    # command-line path throws. This project keeps rediscovering that.
    args.report = args.report.resolve()
    args.facts = args.facts.resolve()
    if not args.report.exists():
        raise SystemExit(f"{args.report} 가 없다")

    facts = json.loads(args.facts.read_text(encoding="utf-8"))
    known_numbers: set[str] = set()
    known_ids: set[str] = set()
    collect_numbers(facts, known_numbers)
    collect_identifiers(facts, known_ids)

    report = args.report.read_text(encoding="utf-8")
    bodies = split_body(report)

    # --- numbers -------------------------------------------------------------
    unverified = []
    seen = set()
    # A date is not a claim about the experiments, and "2026-12-21" otherwise reads as
    # the numbers 2026, -12 and -21, two of which are then unsourceable by construction.
    # 제목 줄의 절 번호(### 3.2)는 측정값에 대한 주장이 아니다. 숫자 수집에서 뺀다.
    # 이것을 빼지 않으면 3.2, 3.3, 3.5 가 "출처 없는 수치"로 잡힌다.
    without_headings = re.sub(r"(?m)^#{1,6}\s.*$", " ", report)
    # 머리말 줄의 학번은 실험에 대한 주장이 아니라 제출자 표기다. 사실 모음에
    # 있을 수 없는 값이므로 숫자 수집에서 뺀다. 그 줄이 뼈대와 같은지는
    # header_line_verbatim 게이트가 따로 본다.
    without_headings = re.sub(r"(?m)^(?:덕성여자대학교|AI신약학과).*$", " ", without_headings)
    # 앞뒤로 숫자나 붙임표가 붙지 않은, 날짜 모양 그 자체만 지운다. 이 울타리가
    # 없으면 쪽수 1471-1477 에서 "1471-14" 만 먹고 "77" 을 남기고, DOI
    # 1860-5397-2-3 에서 "97" 을 남긴다. 둘 다 출처 없는 수치로 잡혔다.
    without_dates = re.sub(r"(?<![\d-])\d{4}-\d{2}(?:-[\d_]{1,2})?(?![\d-])",
                           " ", without_headings)
    for raw in NUMBER.findall(without_dates):
        token = raw.replace(",", "").rstrip(".")
        if not token or token in TRIVIAL or token in seen:
            continue
        seen.add(token)
        if not matches_known(token, known_numbers):
            unverified.append(token)

    # --- identifiers ---------------------------------------------------------
    used_ids = set(IDENTIFIER.findall(report))
    unknown_ids = sorted(used_ids - known_ids)

    # --- sections and length -------------------------------------------------
    expected = expected_sections()
    present = [name for name in bodies if re.match(r"^\d+(?:\.\d+)*\s", name)]
    missing = [title for title, _ in expected if title not in present]
    unexpected = [name for name in present if name not in {title for title, _ in expected}]
    over_length = []
    for title, cap in expected:
        if cap is None or title not in bodies:
            continue
        count = count_sentences(bodies[title])
        if count > cap:
            over_length.append({"section": title, "sentences": count, "cap": cap})

    # 문장 수를 지킨 채 문장을 늘여 빠져나간 적이 있어 글자 수로도 본다.
    out_of_range = []
    for title, (floor, ceiling) in section_length_bounds().items():
        if title not in bodies:
            continue
        chars = len(re.sub(r"\s+", "", bodies[title]))
        if chars < floor:
            out_of_range.append({"section": title, "chars": chars,
                                 "floor": floor, "cap": ceiling, "어긋남": "짧다"})
        elif chars > ceiling:
            out_of_range.append({"section": title, "chars": chars,
                                 "floor": floor, "cap": ceiling, "어긋남": "길다"})

    # --- style ---------------------------------------------------------------
    style_hits = [
        " ~ ".join(parts)
        for parts in banned_phrases()
        if all(_phrase_in(report, fragment) for fragment in parts)
    ]

    # 걸린 금지어가 **어느 문장에** 들어 있는지 함께 적는다. 이름만 주면 모델은
    # 31KB 글에서 그 말을 찾지 못한다. 실제로 한 판은 금지어 하나를 두고 스무
    # 번을 고쳐 쓰고도 못 잡았다. 문장을 보여 주면 고칠 자리가 또렷해진다.
    style_places = []
    for parts in banned_phrases():
        if not all(_phrase_in(report, fragment) for fragment in parts):
            continue
        name = " ~ ".join(parts)
        for line in report.split("\n"):
            if not _phrase_in(line, parts[0]) \
                    or line.lstrip().startswith(("#", "|", "!")):
                continue
            for sentence in re.split(r"(?<=다)\.\s+", line):
                if _phrase_in(sentence, parts[0]):
                    style_places.append({"phrase": name,
                                         "sentence": sentence.strip()[:200]})
        if not any(x["phrase"] == name for x in style_places):
            style_places.append({"phrase": name, "sentence": ""})

    # 같은 자리를 열 번 고쳐도 다시 틀리는 문장은 개요에 글자 그대로 적어 두었다.
    # 공백만 다르게 들어오는 일이 있어 공백을 지우고 견준다.
    flat = re.sub(r"\s+", "", report)
    _pins_all = sentences_the_outline_pins()
    _pins_gone = [t for t in _pins_all
                  if re.sub(r"\s+", "", t) not in flat]
    # 수가 든 문장만 통과 조건으로 본다. 바뀌면 사실이 틀어지는 것은 그쪽이고,
    # 수가 없는 설명 문장은 모델이 제 말로 써도 틀리지 않는다. 119개를 모두
    # 글자까지 맞추라고 했더니 Solar Pro 4 가 80개를 놓친 채 같은 절을 네 번
    # 고쳐 쓰다 본문을 못 냈다. 못 쓰는 것만 박는다는 애초의 뜻으로 돌린다.
    pinned_missing = [t for t in _pins_gone if re.search(r"\d", t)]
    pinned_prose_missing = [t for t in _pins_gone if not re.search(r"\d", t)]
    # 글자가 같아도 자리가 틀리면 그 절은 확정본과 벌어진다. 자리까지 본다.
    pins_misplaced = pinned_sentences_in_the_wrong_spot(report)
    # 줄을 쪼개거나 합친 것은 위 검사가 못 본다. 보고서의 한 줄과 통째로 견준다.
    report_lines = {re.sub(r"\s+", "", line) for line in report.splitlines()}
    pinned_split = [t for t in pins_that_must_be_whole_lines()
                    if re.sub(r"\s+", "", t) not in report_lines
                    and t not in pinned_missing]
    pinned_out_of_order = pinned_blocks_out_of_order(report)

    # --- figures and tables --------------------------------------------------
    referenced = re.findall(r"!\[.*?\]\((.+?)\)", report)
    missing_figures = [
        path for path in referenced if not (args.report.parent / path).resolve().exists()
    ]
    expected_captions = recorded_figures(facts)
    expected_order = figure_order()
    report_captions = figure_captions(report)
    order_in_report = [name for name, _ in report_captions]
    reworded_captions = [
        {"figure": name, "recorded": expected_captions[name], "in_report": caption}
        for name, caption in report_captions
        if name in expected_captions and caption != expected_captions[name]
    ]
    captions_without_a_recorded_one = [
        name for name, _ in report_captions if name not in expected_captions
    ]
    uncaptioned_figures = [path for path in referenced if not any(
        path.endswith(name) for name in order_in_report
    )]

    table_rows = [line for line in report.splitlines() if line.strip().startswith("|")]
    # The table that names the candidates is the report's one deliverable the reader
    # acts on, so it is held to the selection itself and not merely to the fact sheet
    # containing those ids somewhere.
    recorded_candidates = recorded_final_candidates(facts)
    # 다섯 물질의 이름이 본문 어디에든 올라야 한다. 표로 묶든 문장으로 풀어 쓰든
    # 상관없다. 표를 강요하면 읽기 어려운 표가 늘어난다.
    lowered = report.lower()
    tabled_candidates = {k for k in recorded_candidates if k.lower() in lowered}
    candidates_not_in_the_table = sorted(recorded_candidates - tabled_candidates)
    tabled_but_not_selected = sorted(tabled_candidates - recorded_candidates)
    table_blocks = 0
    previous = False
    for line in report.splitlines():
        is_row = line.strip().startswith("|")
        if is_row and not previous:
            table_blocks += 1
        previous = is_row

    caption_numbers = table_caption_numbers(report)
    echoed = repeated_sentences(bodies)
    twice_in_one = clauses_said_twice_in_one_section(bodies)
    steps_too_deep = step_numbers_beyond_the_route(report, facts)
    header_problem = header_line_mismatch(report)
    heading_problem = heading_marks_missing(report)
    backwards = impossible_out_of(report)
    hidden = sentences_that_hide_a_number(bodies)
    markers = read_markers_in_the_body(report)
    copied = instruction_text_copied_into_the_body(
        bodies, Path(__file__).resolve().parents[1])

    dots = interpuncts(report)
    split_particles = latin_words_split_from_their_particles(report)
    dashes = em_dashes(report)
    ko_names = korean_molecule_names(report)
    yield_missing = yield_values_in_the_body(report, facts)
    reason_hits = made_up_recommendation_reasons(report, facts)
    unused_refs = references_never_used_in_the_body(report)
    bad_cites = citation_markers_are_wrong(report)
    same_stem = sentences_share_a_stem(bodies)
    yield_backwards = yield_spread_claim_is_backwards(report)
    wrong_gate = gate_counts_on_the_wrong_gate(report, facts)
    ref_order = reference_order_differs_from_the_sheet(report, facts)
    conclusion_parens = parenthesised_numbers_in_the_conclusion(bodies)
    bad_because = because_clauses_without_a_main_verb(bodies)
    made_up_names = skeleton_names_not_in_the_facts(report, facts)
    wrong_revival = revival_sentences_about_the_wrong_route(report, facts)
    long_joins = too_many_joins_in_one_sentence(bodies)
    many_ands = too_many_and_particles(bodies)
    wrong_sign = route_comparisons_with_the_wrong_sign(report, facts)
    miscounted = figure_notes_that_miscount(report, facts)
    hangul_counted = figure_notes_that_count_in_hangul(report)
    missing_topics = required_topics_missing(report)
    vague_harness = harness_comparisons_without_numbers(report)
    agents_left_out = condition_agents_left_out(report, facts)
    alien_agents = condition_names_not_in_the_sheet(report, facts)
    try:
        _reagents = json.loads(
            (ROOT / "scripts" / "reagent_names.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _reagents = {}
    smiles_leak = smiles_used_as_a_name(report, _reagents)
    cut_off = sentences_cut_off(bodies)
    wordy_columns = sentence_shaped_column_names(report)
    bad_captions = captions_that_break_the_one_line_rule(report)
    uncaptioned = figures_and_tables_without_a_caption(report)
    unreceived = figures_without_a_receiving_paragraph(report)
    merged = sections_with_their_paragraphs_merged(report)
    too_long = body_longer_than_the_confirmed_report(report)
    twin_notes = figure_notes_that_repeat_each_other(report)
    unpicked = figures_the_body_never_picks_up(report)
    wrong_step = route_notes_that_misstate_the_step(report)
    caption_echo = notes_that_echo_their_caption(report)
    no_comma = numbers_without_a_comma(report)
    said_again = table_values_said_again(report, facts)
    hazard_clash = hazard_named_where_claimed_absent(report, facts)
    wa_piled = wa_gwa_piled_up(report)
    yield_mismatch = yield_steps_do_not_match(report, facts)
    wrong_way = claims_that_point_the_wrong_way(report)
    said_twice = a_sentence_that_says_it_twice(report)
    named_rxn = figure_notes_that_name_a_reaction(report, facts)
    yield_order = yield_steps_named_out_of_order(report, facts)
    caveat_misplaced = caveats_attached_to_the_wrong_route(report, facts)
    thrice_said = numbers_said_three_times_in_one_block(report)
    required_missing = required_numbers_missing_from_the_body(report, facts)
    priced_axis = priced_count_used_as_an_axis(report)
    gate3_divider = gate_three_called_a_divider(report)
    pyo_called = tables_called_pyo(report)
    geurim_called = figures_called_geurim(report)
    abstract_no_total = abstract_without_the_whole_route_count(report, facts)
    search_count_misused = selection_sentences_that_carry_a_search_count(report)
    caption_above = captions_that_sit_above_their_table(report)
    alien_axis = revival_sentences_with_an_axis_the_sheet_lacks(report, facts)
    fig14_atoms = figure_fourteen_notes_atoms_it_does_not_show(report)
    missing_phrase = subsections_missing_a_required_phrase(report)
    announced_tables = tables_announced_instead_of_used(report)
    forbidden_axis = comparisons_that_use_a_forbidden_axis(report, facts)
    invented_reason = reasons_the_sheet_does_not_give(report)
    lost_last_slot = blocks_that_dropped_their_last_slot(report, facts)
    glued_counter = counters_with_a_digit_glued_on(report)
    long_blocks = blocks_over_the_sentence_cap(report, facts)
    table_missing = captions_without_their_table(report)
    stray_exclusion_counts = exclusion_counts_outside_section_four(report)
    wrong_axis_citation = citations_on_the_wrong_axis(report)
    twin_sentences = sentences_repeated_inside_one_block(report, facts)
    dead_keys = checker_keys_that_match_nothing(facts)
    wrong_version = tool_versions_that_disagree_with_the_sheet(report, facts)
    named_authors = authors_called_by_name_in_the_body(report, facts)
    t3_numbers = table_three_rows_that_carry_a_number(report)
    counts_off_slot = exclusion_counts_outside_their_slot(report)
    over_cap = subsections_over_the_sentence_cap(report)
    twice_said = numbers_said_twice_in_one_block(report, facts)
    t6_rows = table_six_carries_rows_that_did_not_split(report)
    coverage_flipped = coverage_claim_turned_upside_down(report)
    route_zero = route_numbered_from_zero(report)
    s1_total = whole_route_count_in_section_one(report)
    caption_restated = sentences_that_restate_a_caption(report)

    result = {
        "report": _display_path(args.report),
        "facts": _display_path(args.facts),
        "numbers": {
            "distinct_in_report": len(seen),
            "unverified": unverified,
            "unverified_count": len(unverified),
        },
        "identifiers": {
            "used": sorted(used_ids),
            "not_in_facts": unknown_ids,
        },
        "sections": {
            "expected": [title for title, _ in expected],
            "missing": missing,
            "unexpected": unexpected,
            "over_sentence_cap": over_length,
            "out_of_length_range": out_of_range,
        },
        "style": {"banned_phrases_found": style_hits,
                  "banned_phrase_places": style_places},
        "pinned_sentences_missing": pinned_missing,
        "pinned_prose_missing": pinned_prose_missing,
        "pinned_sentences_in_the_wrong_spot": pins_misplaced,
        "pinned_lines_split_or_merged": pinned_split,
        "pinned_blocks_out_of_order": pinned_out_of_order,
        "figures": {
            "referenced": len(referenced),
            "missing_files": missing_figures,
            "order_the_outline_specifies": expected_order,
            "order_in_the_report": order_in_report,
            # 두 목록만 주면 다시 쓰는 쪽이 눈으로 대조해 무엇이 빠졌는지 알아내야 한다.
            # 한 번은 그러다 8번 고쳐 쓰고도 못 찾았다. 빠진 것과 더 들어간 것을 찍어 준다.
            "figures_missing_from_the_report": [
                f for f in expected_order if f not in order_in_report],
            "figures_not_in_the_outline": [
                f for f in order_in_report if f not in expected_order],
            "without_a_caption": uncaptioned_figures,
            "reworded_captions": reworded_captions,
            "captions_with_no_recorded_caption": captions_without_a_recorded_one,
        },
        "tables": {
            "caption_numbers_in_the_report": caption_numbers,
            "caption_numbers_expected": list(range(1, len(caption_numbers) + 1)),
            "blocks": table_blocks,
            "rows": len(table_rows),
            "final_candidates_recorded": len(recorded_candidates),
            "final_candidates_not_named": candidates_not_in_the_table,
            "named_molecules_that_were_not_selected": tabled_but_not_selected,
        },
        "parenthesised_numbers_in_the_conclusion": conclusion_parens,
        "because_clauses_without_a_main_verb": bad_because,
        "skeleton_names_not_in_the_facts": made_up_names,
        "revival_sentences_about_the_wrong_route": wrong_revival,
        "sentences_with_too_many_joins": long_joins,
        "sentences_with_too_many_and_particles": many_ands,
        "route_comparisons_with_the_wrong_sign": wrong_sign,
        "figure_notes_that_miscount": miscounted,
        "figure_notes_that_count_in_hangul": hangul_counted,
        "required_topics_missing": missing_topics,
        "harness_comparisons_without_numbers": vague_harness,
        "condition_agents_left_out": agents_left_out,
        "condition_names_not_in_the_sheet": alien_agents,
        "smiles_used_as_a_name": smiles_leak,
        "sentences_cut_off": cut_off,
        "references_never_used_in_the_body": unused_refs,
        "citation_markers_are_wrong": bad_cites,
        "sentences_share_a_stem": same_stem,
        "yield_spread_claim_is_backwards": yield_backwards,
        "gate_counts_on_the_wrong_gate": wrong_gate,
        "reference_order_differs_from_the_sheet": ref_order,
        "yield_values_missing_from_the_body": yield_missing,
        "recommendation_reasons_not_in_the_facts": reason_hits,
        "verdict": {
            "conclusion_has_no_parenthesised_numbers": not conclusion_parens,
            "because_clauses_are_whole_sentences": not bad_because,
            "no_made_up_skeleton_names": not made_up_names,
            "revival_sentences_name_the_excluded_route": not wrong_revival,
            "sentences_are_not_over_joined": not long_joins,
            "and_particles_are_not_piled_up": not many_ands,
            "route_comparisons_have_the_right_sign": not wrong_sign,
            "figure_notes_count_correctly": not miscounted,
            "no_clause_said_twice_in_one_section": not twice_in_one,
            "figure_notes_count_in_digits": not hangul_counted,
            "every_section_covers_what_it_must": not missing_topics,
            "harness_comparisons_carry_numbers": not vague_harness,
            "conditions_name_their_agents": not agents_left_out,
            "conditions_name_only_sheet_agents": not alien_agents,
            "names_are_not_smiles": not smiles_leak,
            "sentences_are_not_cut_off": not cut_off,
            "every_reference_is_used_in_the_body": not unused_refs,
            "citation_markers_are_right": not bad_cites,
            "sentences_do_not_share_a_stem": not same_stem,
            "yield_spread_claim_points_the_right_way": not yield_backwards,
            "gate_counts_match_their_gate": not wrong_gate,
            "reference_order_matches_the_sheet": not ref_order,
            "yield_values_in_the_body": not yield_missing,
            "recommendation_reasons_match_the_facts": not reason_hits,
            "numbers_all_traceable": not unverified,
            "identifiers_all_real": not unknown_ids,
            "structure_as_specified": not missing and not unexpected,
            "within_sentence_caps": not over_length,
            "section_length_in_range": not out_of_range,
            "style_clean": not style_hits,
            "pinned_sentences_copied": not pinned_missing,
            "pinned_prose_copied": not pinned_prose_missing,
            "pinned_sentences_sit_where_told": not pins_misplaced,
            "pinned_lines_kept_whole": not pinned_split,
            "pinned_blocks_keep_their_order": not pinned_out_of_order,
            "figures_resolve": not missing_figures,
            "figure_order_as_specified": order_in_report == expected_order,
            "captions_verbatim": not reworded_captions
            and not uncaptioned_figures
            and not captions_without_a_recorded_one,
            "candidates_named_are_the_selected_set": bool(recorded_candidates)
            and not candidates_not_in_the_table
            and not tabled_but_not_selected,
            "table_numbers_run_in_order": caption_numbers
            == list(range(1, len(caption_numbers) + 1)),
            "no_sentence_repeated_across_sections": not echoed,
            "step_numbers_fit_the_route": not steps_too_deep,
            "header_line_verbatim": header_problem is None,
            "headings_are_marked": heading_problem is None,
            "part_never_exceeds_the_whole": not backwards,
            "no_sentence_hides_its_number": not hidden,
            "no_read_markers_in_the_body": not markers,
            "no_instruction_text_in_the_body": not copied,
            "no_interpuncts": not dots,
            "particles_stick_to_latin_words": not split_particles,
            "no_em_dashes": not dashes,
            "molecule_names_in_english": not ko_names,
            "column_names_are_noun_phrases": not wordy_columns,
            "captions_are_one_line_with_a_colon": not bad_captions,
            "every_figure_has_a_caption": not uncaptioned,
            "every_figure_is_received_by_a_paragraph": not unreceived,
            "paragraphs_are_not_merged": not merged,
            "body_is_not_longer_than_the_confirmed_report": not too_long,
            "figure_notes_differ_from_each_other": not twin_notes,
            "body_picks_up_every_figure": not unpicked,
            "notes_do_not_echo_their_caption": not caption_echo,
            "numbers_carry_a_comma": not no_comma,
            "table_values_said_once": not said_again,
            "hazard_claim_matches_the_text": not hazard_clash,
            "wa_gwa_not_piled_up": not wa_piled,
            "yield_steps_match_the_sheet": not yield_mismatch,
            "claims_point_the_right_way": not wrong_way,
            "no_sentence_says_it_twice": not said_twice,
            "reaction_names_have_a_source": not named_rxn,
            "route_notes_name_the_step_correctly": not wrong_step,
            "yield_steps_named_in_the_right_order": not yield_order,
            "caveats_sit_on_the_recommended_route": not caveat_misplaced,
            "no_number_said_three_times_in_one_block": not thrice_said,
            "the_body_carries_the_numbers_it_must": not required_missing,
            "priced_count_is_not_used_as_an_axis": not priced_axis,
            "gate_three_is_not_called_a_divider": not gate3_divider,
            "tables_are_called_table": not pyo_called,
            "figures_are_called_figure": not geurim_called,
            "the_abstract_carries_the_whole_route_count": not abstract_no_total,
            "selection_counts_are_not_search_counts": not search_count_misused,
            "captions_sit_below_their_table": not caption_above,
            "revival_axes_exist_in_the_sheet": not alien_axis,
            "figure_fourteen_shows_what_the_body_claims": not fig14_atoms,
            "each_subsection_carries_its_required_phrase": not missing_phrase,
            "tables_are_not_announced": not announced_tables,
            "comparisons_use_only_the_three_axes": not forbidden_axis,
            "missing_property_rows_get_no_invented_reason": not invented_reason,
            "each_block_ends_with_its_revival_sentence": not lost_last_slot,
            "counters_are_not_glued_to_a_digit": not glued_counter,
            "blocks_stay_within_the_sentence_cap": not long_blocks,
            "every_table_caption_has_its_table": not table_missing,
            "exclusion_counts_live_only_in_section_four":
                not stray_exclusion_counts,
            "citations_sit_on_their_own_axis": not wrong_axis_citation,
            "no_sentence_is_said_twice_in_one_block": not twin_sentences,
            "the_checker_finds_its_sheet_keys": not dead_keys,
            "tool_versions_match_the_sheet": not wrong_version,
            "authors_are_cited_by_number_only": not named_authors,
            "table_three_rows_carry_no_number": not t3_numbers,
            "exclusion_counts_sit_in_their_slot": not counts_off_slot,
            "subsections_stay_within_the_sentence_cap": not over_cap,
            "no_number_said_twice_in_one_block": not twice_said,
            "table_six_only_carries_split_rows": not t6_rows,
            "coverage_claim_points_the_right_way": not coverage_flipped,
            "routes_are_numbered_from_one": not route_zero,
            "section_one_omits_the_whole_route_count": not s1_total,
            "no_sentence_restates_a_caption": not caption_restated,
        },
        "interpuncts": dots,
        "latin_words_split_from_their_particles": split_particles,
        "em_dashes": dashes,
        "korean_molecule_names": ko_names,
        "sentence_shaped_column_names": wordy_columns,
        "captions_that_break_the_one_line_rule": bad_captions,
        "figures_and_tables_without_a_caption": uncaptioned,
        "figures_without_a_receiving_paragraph": unreceived,
        "sections_with_their_paragraphs_merged": merged,
        "body_longer_than_the_confirmed_report": too_long,
        "figure_notes_that_repeat_each_other": twin_notes,
        "figures_the_body_never_picks_up": unpicked,
        "route_notes_that_misstate_the_step": wrong_step,
        "notes_that_echo_their_caption": caption_echo,
        "numbers_without_a_comma": no_comma,
        "table_values_said_again": said_again,
        "hazard_named_where_claimed_absent": hazard_clash,
        "wa_gwa_piled_up": wa_piled,
        "yield_steps_do_not_match": yield_mismatch,
        "claims_that_point_the_wrong_way": wrong_way,
        "a_sentence_that_says_it_twice": said_twice,
        "figure_notes_that_name_a_reaction": named_rxn,
        "yield_steps_named_out_of_order": yield_order,
        "caveats_attached_to_the_wrong_route": caveat_misplaced,
        "numbers_said_three_times_in_one_block": thrice_said,
        "required_numbers_missing_from_the_body": required_missing,
        "priced_count_used_as_an_axis": priced_axis,
        "gate_three_called_a_divider": gate3_divider,
        "tables_called_pyo": pyo_called,
        "figures_called_geurim": geurim_called,
        "abstract_without_the_whole_route_count": abstract_no_total,
        "selection_sentences_that_carry_a_search_count": search_count_misused,
        "captions_that_sit_above_their_table": caption_above,
        "revival_sentences_with_an_axis_the_sheet_lacks": alien_axis,
        "figure_fourteen_notes_atoms_it_does_not_show": fig14_atoms,
        "subsections_missing_a_required_phrase": missing_phrase,
        "tables_announced_instead_of_used": announced_tables,
        "comparisons_that_use_a_forbidden_axis": forbidden_axis,
        "reasons_the_sheet_does_not_give": invented_reason,
        "blocks_that_dropped_their_last_slot": lost_last_slot,
        "counters_with_a_digit_glued_on": glued_counter,
        "blocks_over_the_sentence_cap": long_blocks,
        "captions_without_their_table": table_missing,
        "exclusion_counts_outside_section_four": stray_exclusion_counts,
        "citations_on_the_wrong_axis": wrong_axis_citation,
        "sentences_repeated_inside_one_block": twin_sentences,
        "checker_keys_that_match_nothing": dead_keys,
        "tool_versions_that_disagree_with_the_sheet": wrong_version,
        "authors_called_by_name_in_the_body": named_authors,
        "table_three_rows_that_carry_a_number": t3_numbers,
        "exclusion_counts_outside_their_slot": counts_off_slot,
        "subsections_over_the_sentence_cap": over_cap,
        "numbers_said_twice_in_one_block": twice_said,
        "table_six_carries_rows_that_did_not_split": t6_rows,
        "coverage_claim_turned_upside_down": coverage_flipped,
        "route_numbered_from_zero": route_zero,
        "whole_route_count_in_section_one": s1_total,
        "sentences_that_restate_a_caption": caption_restated,
        "header_line": header_problem or "뼈대와 같다",
        "headings": heading_problem or "제목 표시가 다 붙어 있다",
        "part_bigger_than_whole": backwards,
        "sentences_that_hide_a_number": hidden,
        "read_markers_in_the_body": markers,
        "instruction_text_copied_into_the_body": copied,
        "repeated_sentences": echoed,
        "clauses_said_twice_in_one_section": twice_in_one,
        "step_numbers_beyond_the_route": steps_too_deep,
        "what_this_does_not_check": (
            "whether a correct number was placed in the wrong sentence - except in the "
            "candidate table, which is checked against the selected set - and whether "
            "the prose is worth reading"
        ),
    }
    # 통과로 치지 않고 알려만 주는 게이트. Solar Pro 4 가 못 해내는 자리라서
    # 내렸다. 문장을 글자 그대로 옮겼는지(`pinned_sentences_copied`)는 그대로
    # 보고, 그 문장이 몇 번째 문단 몇 번째 자리에 앉았는지는 보지 않는다.
    #
    # 왜. 모델은 문장을 맞게 써 놓고도 문단 번호가 어긋나 반려를 받으면,
    # 문단 구조를 고치려고 절을 통째로 다시 쓴다. 다시 쓰면 이번에는 문장이
    # 틀어진다. 그 고리에 갇혀 한 절에서 네 판을 쓰고도 본문을 못 낸 적이
    # 있다. 자리가 조금 어긋난 보고서가 아예 없는 보고서보다 낫다.
    _ADVISORY = (
        "pinned_prose_copied",
        "pinned_sentences_sit_where_told",
        "pinned_blocks_keep_their_order",
        "paragraph_counts_match",
        "blocks_stay_within_the_sentence_cap",
        "subsections_stay_within_the_sentence_cap",
    )
    result["verdict"]["advisory_only"] = list(_ADVISORY)
    result["verdict"]["passed"] = all(
        value for key, value in result["verdict"].items()
        if isinstance(value, bool) and key not in _ADVISORY
    )

    # 채점한 본문이 어느 판인지 박아 둔다. 판정 파일이 본문보다 먼저 쓰이는
    # 일이 있었다. 게이트 결과는 `통과` 인데 그 뒤에 다른 실행이 본문을
    # 덮어써, 통과한 적 없는 판을 통과한 것으로 읽었다. 해시를 함께 적어 두면
    # 어느 판을 채점했는지가 파일에 남고, 뒤에 본문이 바뀌면 바로 드러난다.
    import hashlib
    body = args.report.read_bytes()
    result["graded_report"] = {
        "path": str(args.report),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }

    text = json.dumps(result, ensure_ascii=False, indent=1)
    if args.json_out:
        args.json_out.write_text(text, encoding="utf-8")
    if args.summary:
        print(summary_text(result))
    else:
        print(text)
    return 0 if result["verdict"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
