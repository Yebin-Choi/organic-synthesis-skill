"""메모가 달린 판과 고친 판을 맞대어 `변경 내용 추적` 이 든 워드 파일을 만든다.

사용자가 워드에서 메모 20개를 달아 보냈고, 그 메모마다 무엇을 어떻게 고쳤는지
답글로 적어 돌려주어야 한다. 그래서 이 스크립트는 셋을 한 파일에 담는다.

  1. 고친 본문        report/report.final.md 로 만든 워드 문서
  2. 변경 내용 추적    옛 판과 낱말 단위로 맞대어 w:ins / w:del 로 넣는다
  3. 메모와 답글      사용자의 메모를 그 자리에 되살리고 바로 옆에 답글을 단다

`to_docx.py` 가 마크다운 한 줄을 문단 하나로 옮기므로, 줄 목록끼리 맞대면
문단끼리 맞댄 것과 같다. 그래서 맞대기는 마크다운에서 하고, 그 결과를 만들어
둔 워드 문서에 넣는다.

답글은 사용자 메모의 답글 기능(commentsExtended)으로 엮지 않고 같은 자리에
메모 하나를 더 다는 방식이다. 워드가 둘을 나란히 보여 주고, XML 이 한 자리라도
어긋나면 워드가 파일을 아예 열지 못하므로 안전한 쪽을 골랐다.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import to_docx  # noqa: E402

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
AUTHOR = "Claude"
STAMP = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------ 블록
def blocks(md: str) -> list[tuple[str, str]]:
    """마크다운을 `to_docx.py` 가 문단을 만드는 것과 똑같은 차례로 쪼갠다.

    돌려주는 것은 (갈래, 글) 이고, 갈래는 to_docx 가 만드는 요소와 1:1 이다.
    표는 여러 줄이 한 요소이므로 한 블록으로 묶는다.
    """
    out: list[tuple[str, str]] = []
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        i += 1
        if not line.strip():
            continue
        if line.startswith("#"):
            out.append(("head", line.lstrip("#").strip()))
        elif re.match(r"!\[.*?\]\((.+?)\)", line.strip()):
            out.append(("image", line.strip()))
        elif (line.lstrip().startswith(("Figure ", "Table ", "그림 ", "표 "))
              and len(line) < 400):
            out.append(("caption", line.strip()))
        elif line.strip().startswith("|"):
            rows = [line]
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(("table", "\n".join(rows)))
        elif line.lstrip().startswith(("- ", "* ")):
            out.append(("bullet", line.lstrip()[2:]))
        else:
            out.append(("body", line.strip()))
    return out


# ------------------------------------------------------------- 추적 XML
_uid = [1000]


def _nid() -> str:
    _uid[0] += 1
    return str(_uid[0])


def _run(text: str, deleted: bool, template) -> ET.Element:
    """글 한 토막을 담은 w:r. 지운 글은 w:t 가 아니라 w:delText 로 담는다."""
    r = template.makeelement(qn("w:r"), {})
    rpr = template.find(qn("w:rPr"))
    if rpr is not None:
        import copy
        r.append(copy.deepcopy(rpr))
    t = template.makeelement(qn("w:delText" if deleted else "w:t"), {})
    t.set(qn("xml:space"), "preserve")
    t.text = text
    r.append(t)
    return r


def _wrap(kind: str, child, template):
    el = template.makeelement(qn(f"w:{kind}"), {})
    el.set(qn("w:id"), _nid())
    el.set(qn("w:author"), AUTHOR)
    el.set(qn("w:date"), STAMP)
    el.append(child)
    return el


def mark_paragraph(par, old: str, new: str) -> None:
    """한 문단 안에서 옛 글과 새 글을 낱말 단위로 맞대어 추적을 넣는다."""
    runs = par.runs
    if not runs:
        return
    template = runs[0]._r
    import copy
    keep = copy.deepcopy(template)
    for r in list(par._p.findall(qn("w:r"))):
        par._p.remove(r)

    a = re.findall(r"\S+\s*", old)
    b = re.findall(r"\S+\s*", new)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag in ("equal",):
            par._p.append(_run("".join(a[i1:i2]), False, keep))
        else:
            if i1 != i2:
                par._p.append(_wrap("del", _run("".join(a[i1:i2]), True, keep), keep))
            if j1 != j2:
                par._p.append(_wrap("ins", _run("".join(b[j1:j2]), False, keep), keep))


def mark_whole(par, inserted: bool) -> None:
    """문단을 통째로 넣은 것 / 지운 것으로 표시한다."""
    import copy
    rs = list(par._p.findall(qn("w:r")))
    if not rs:
        return
    keep = copy.deepcopy(rs[0])
    for r in rs:
        text = "".join(t.text or "" for t in r.findall(qn("w:t")))
        par._p.remove(r)
        if not text:
            continue
        par._p.append(_wrap("ins" if inserted else "del",
                            _run(text, not inserted, keep), keep))
    # 문단 기호 자체도 지운 것으로 표시해야 워드가 문단을 합쳐 보여 준다
    if not inserted:
        ppr = par._p.get_or_add_pPr()
        rpr = ppr.find(qn("w:rPr"))
        if rpr is None:
            rpr = ppr.makeelement(qn("w:rPr"), {})
            ppr.insert(0, rpr)
        d = rpr.makeelement(qn("w:del"), {})
        d.set(qn("w:id"), _nid())
        d.set(qn("w:author"), AUTHOR)
        d.set(qn("w:date"), STAMP)
        rpr.append(d)


# -------------------------------------------------------------- 메모와 답글
# (사용자 메모가 달렸던 글, 사용자가 쓴 메모, 내가 단 답글)
# 달린 글은 고친 판에서 다시 찾아야 하므로, 고쳐도 남는 토막으로 적는다.
MEMOS: list[tuple[str, str, str]] = [
    ("고른 기준은 셋이다",
     "물질 선정 이유에 대한 설명이 좀 더 길어져야 할 것 같음",
     "기준을 셋으로 나눠 까닭까지 적었다. 승인된 의약품인 까닭은 알려진 합성법과 "
     "견줄 수 있어서, 적용 범위 안으로 고른 까닭은 경로가 나빠도 모델의 한계인지 "
     "물질의 성질인지 가리려고, 크기를 흩은 까닭은 그 어려움이 어디서부터 "
     "나타나는지 보려고다. 3문장에서 7문장으로 늘었다."),
    ("역합성 모델이 한 물질에 내놓는 경로는 수천 개",
     "굳이 필요 없음 특히 '모두 이 컴퓨터에서 돌아' 라는 표현들",
     "그 문단을 통째로 지우고 Figure 2 아래에 3문장으로 다시 썼다. 어느 컴퓨터에서 "
     "돌았는지, 컨테이너로 돌았는지는 다 뺐다."),
    ("그 뒤에 반응 조건을 예측하고",
     "한두문장으로 줄여서 합치기 (순서만 간단히 설명), 제발 이 설명 좀 figure "
     "아래로 내려서 간단하게 과정 정리하는 식의 서술만 한 문단으로 작성 바람",
     "Figure 2 뒤로 내리고 12문장을 3문장 한 문단으로 줄였다. 차례만 적고 까닭은 "
     "3절로 넘겼다."),
    ("Figure 2: 경로를 거르는 선별",
     "아직도 figure에 캡션이 들어가있음 심지어 겹쳐있음 / 심각한 문제 제발 빨리 좀 "
     "수정 바람 / 그리고 그림이 너무 못생김 / 글씨 다 bold 설정하고 간격 좀 "
     "통일하고 모양 좀 예쁘게 만들어줘",
     "그림 안에 박혀 있던 설명글을 뺐다. 이제 캡션은 워드 쪽 하나뿐이라 겹치지 "
     "않는다. 글씨는 전부 굵게 바꿨고, 칸 높이와 칸 사이 간격을 줄 수로만 정하게 "
     "고쳐 자리마다 다르던 여백을 없앴다. 색은 알파로 섞던 것을 옅은 바탕에 같은 "
     "계열 진한 테두리로 바꿨다. 그리고 DPI 가 2000 이라 그림 한 장이 1억 픽셀이었다 "
     "— 300 으로 내렸다. 10 MB 짜리가 124 KB 가 됐고, 워드가 큰 그림을 줄여 그리느라 "
     "글씨가 뭉개지던 것도 같이 풀렸다."),
    ("AiZynthFinder는 경로 탐색에 썼고",
     "각 툴마다 밑으로 줄내림(shift+enter) 적용해야 할 듯 함. 너무 읽기가 불편함",
     "도구 8개를 각각 한 줄로 떼고 `AiZynthFinder:` 처럼 이름을 앞에 달았다. "
     "한 문단 17문장이던 것이다."),
    ("RandomForest의 R2는 0.1241이고 XGBoost는 0.1101이라",
     "굳이 필요없음",
     "뒤에 붙어 있던 `개발자는 USPTO 자료에서 R2 0.1243과 0.1977을 두 결과에서 "
     "보고했다` 를 지웠다."),
    ("언어모델에게 분자를 어디서 끊을지",
     "LLM을 사용한다는 게 가장 중요한데 해당 부분이 누락됨",
     "첫 문장 맨 앞으로 올렸고, 그것이 템플릿만 쓰는 AiZynthFinder 와 다른 점이라는 "
     "문장을 하나 더 두었다."),
    ("최소 82개에서 최대 4,882개의 경로를 제시한 반면",
     "서술이 어색함. AiZynFinder는 최소82개에서 최대 4,882개의 경로를 제시한 반면, "
     "SynthEx는 1~3개의 경로만을 제시하였다. 이정도로 문장 수정 바람.",
     "주신 문장을 거의 그대로 넣었다."),
    ("Table 2: 경로를 자르지 않고 비교한 축 3개",
     "이거 그냥 표로 딱 세 줄 정도로 정리할 수 있는 거 아냐? 너무 길고 주절주절 "
     "분량 너무 많음 / 그리고 탐색 상한 올린거랑 문단 분리해야함",
     "비교 축 셋을 Table 2 로 뽑았다 — 딱 세 줄이다. 탐색 상한 이야기는 문단을 "
     "따로 뗐고, 한 문단 14문장이던 것이 세 문단과 표 하나로 갈렸다. 표가 하나 "
     "늘어 뒤 번호가 Table 2~6 에서 3~7 로 밀렸다."),
    ("ASKCOS와 Parrot은 반응 하나를 처리하는 데",
     "굳이 설명 필요 없음",
     "`선별마다 들어간 경로 수와 나온 경로 수는 다음과 같다...` 로 이어지던 세 "
     "문장을 지웠다. 같은 수가 바로 아래 Figure 5 에 있다."),
    ("Figure 5: 선별마다 들어간 경로 수",
     "캡션 안빠짐 / 그림 못생김 / 화살표 옆에 ~개가 걸렸다 표현도 이상하고 네모랑 "
     "겹쳐짐 그냥 -nnnn개 정도로 간격 점 두가 만들어 / 그리고 저 recommended…. "
     "얘네 랑 경로랑 좌우로 배치하면 높이 확 줄어서 분량 아낄 수 있을 듯",
     "넷 다 했다. 그림 안 설명글을 뺐고, `5,148개가 걸렸다` 를 `-5,148개` 로 줄여 "
     "화살표에서 떼어 놓아 겹침을 없앴다. 말씀대로 깔때기와 용매 등급을 좌우로 "
     "놓으니 세로가 11,180 px 에서 799 px 로 줄었다. 칸 이름이 좁은 칸에서 "
     "테두리를 넘던 것도 이름을 짧게 해 고쳤다."),
    ("dibutyltin oxide는 유기주석 화합물이라",
     "문장 합치기. ~가 있는데, ~~ / 이미 밑에 합성 경로 result 설명할 때 관련된 "
     "내용 다 나와서 그냥 물과 반응 어쩌구 이 문장들 통으로 날려도 될 것 같아",
     "네 문장을 한 문장으로 합쳤다. 통으로 날리지는 않았다 — 이 시약들이 왜 "
     "걸렸는지가 3절 선별의 근거라서, 지우면 왜 뺐는지가 본문에서 사라진다. "
     "날리는 쪽이 낫다고 보시면 말씀해 달라."),
    ("질소 3개가 이어진 아자이드기를 가져",
     "아자이드가 뭔데",
     "`아자이드라` 를 `질소 3개가 이어진 아자이드기를 가져` 로 풀었다."),
    ("hydrogen cyanide를 낸다",
     "화학명으로 서술",
     "염화수소를 hydrogen chloride, 일산화탄소를 carbon monoxide, 사이안화수소를 "
     "hydrogen cyanide 로 바꿨다."),
    ("수율은 경로를 가르는 근거로 쓰지 않았다",
     "좀 더 다듬은 표현으로 수정 / 하나도 걸러 내지 못했다 = 나는 병신이다 같음",
     "`수율은 하나도 걸러 내지 못했다` 를 `수율은 경로를 가르는 근거로 쓰지 "
     "않았다` 로 바꿨다. 붙어 있던 `절반을 넘어` 도 `65%를 차지해` 로 맞췄다 — "
     "다른 자리는 모두 65% 라 같은 수가 두 가지로 읽히고 있었다."),
    ("Figure 6: 물질 5종의 경로 15개가 갈린 자리",
     "내가 이 그림 너무 못생겼다고 다시 그리라고 분명 말했는데 / 화합물 명 이름 더 "
     "키우고 변이원성이랑 단계 텍스트 두 줄 들어갔는데 가운데정렬 위아래 여백 안맞는 거 "
     "너무 보기싫어 / 그리고 컬러 너무 칙칙해",
     "화합물 이름을 10 pt 에서 12.5 pt 굵게, 단계 글씨를 11 pt 에서 12.5 pt 굵게 "
     "키웠다. 두 줄이 위로 쏠려 있던 것은 두 줄의 가운데가 칸 가운데에서 0.07 만큼 "
     "올라가 있어서였다 — 위아래로 똑같이 0.15 씩 벌렸다. 색은 #1b5e20, #b71c1c "
     "처럼 어둡던 것을 흰 글씨가 읽히는 선에서 한 단계씩 밝게 올렸다."),
    ("수율을 경로를 가르는 근거로 쓰지 못한 것도",
     "수율 위에서는 실패했다매 / 위에랑 서술이 반대됨 / 그리고 분량 지금의 "
     "2/3~1/2 수준으로 줄이기 text분량 / 필요하다면 그림 다시 그리기",
     "맞다. `수율 축은 성공했다` 라고 써 놓고 바로 아래에서 못 쓴다고 하고 있었다. "
     "`경로를 가르는 데 쓰지 못했다` 로 고쳤다. 5절 글은 2/3 쯤으로 줄였고, 한 "
     "문단 안에서 `r2` 와 `R2` 로 섞여 있던 철자도 `R2` 로 맞췄다."),
    ("모델이 답을 내지 못한 자리가 5군데 있다",
     "Table에 대한 서술 없음 5.1 안으로 table이 들어와야 하는게 아닌지?",
     "Table 4 를 5.1 안으로 옮겼다. 표만 받으려고 두었던 겉도는 문장(`Table 3에서 "
     "Yield-BERT가 학습 범위 밖인 이유는...`)은 빼고, 표를 받는 문장을 5.1 첫 "
     "문장으로 다시 썼다."),
    ("수율 모델은 배운 반응과 많이 다른 반응을 받으면",
     "전반적인 설명이 너무 어려움",
     "5.1 을 두 문단으로 가르고, `학습 범위 밖` 이 무슨 뜻인지를 먼저 한 문장으로 "
     "풀어 놓은 뒤 모델 이야기로 들어가게 바꿨다. fingerprint, Tanimoto 같은 말은 "
     "꼭 필요한 자리에만 남겼다."),
    ("세 번 모두 받아들여지지 않았다",
     "해당 표현 이상함",
     "`퇴짜를 맞았다` 를 `받아들여지지 않았다` 로 바꿨다."),
    # 메모가 달리지 않았지만 내가 찾아 고친 두 군데. 검수 때 같이 봐 주셔야 한다
    ("출발물질 4개의 단가를 모두 찾아 끝까지 냈다",
     "[Claude 가 찾은 것]",
     "여기 수가 틀려 있었다. `4개 가운데 3개의 단가가 잡혀` 는 독성으로 뺀 후보 1 의 "
     "수이고, 제안한 후보 2 는 4개를 모두 찾았다. 원자료 cost_by_route.json 으로 "
     "확인했다. 같은 까닭으로 Abstract 의 `합성 비용은 2종에서 끝까지 냈다` 도 "
     "3종(acetaminophen, celecoxib, valsartan)으로 고쳤다. 뿌리인 "
     "collect_results.py 도 제안한 경로 행을 읽도록 고쳐 두었다."),
    ("반응 중심에 결합으로 붙어 있는 이웃은 셋이고",
     "[Claude 가 찾은 것]",
     "`결합이 없는 C4가 1.43 Å` 이 화학적으로 불가능한 말이었다. 아마이드 질소는 "
     "결합이 셋(H14, C10, C4)이고 RDKit 으로 확인했다. 결합이 없는 C-N 접촉은 "
     "van der Waals 반지름 합이 3.25 Å 이라 1.43 Å 에 있을 수 없다. 셋 모두 "
     "결합이라고 고쳤다."),
]


# ------------------------------------------------------------------ 본체
def body_elements(document):
    """본문 요소를 차례대로. sectPr 은 뺀다."""
    out = []
    for child in document.element.body:
        if child.tag in (qn("w:p"), qn("w:tbl")):
            out.append(child)
    return out


def anchor_run(par):
    """메모를 걸 run. 바뀐 문단은 w:r 이 w:ins / w:del 안에 들어가 있어,
    맨 바깥에 걸 run 이 없으면 하나 만들어 끝에 붙인다."""
    from docx.text.run import Run
    top = par._p.findall(qn("w:r"))
    if not top:
        par.add_run(" ")
        top = par._p.findall(qn("w:r"))
    return Run(top[0], par), Run(top[-1], par)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--old", type=Path, default=ROOT / "report/report.new.md")
    ap.add_argument("--new", type=Path, default=ROOT / "report/report.final.md")
    ap.add_argument("--out", type=Path,
                    default=ROOT / "report/Organic_Synthesis_report_검토.docx")
    a = ap.parse_args()

    info = to_docx.build(a.new, a.out)
    print(f"  만들었다: 그림 {info['figures']}장, 표 {info['tables']}개, "
          f"{info['estimated_pages']}쪽 추정")

    old = blocks(a.old.read_text(encoding="utf-8"))
    new = blocks(a.new.read_text(encoding="utf-8"))
    document = Document(str(a.out))
    els = body_elements(document)
    if len(els) != len(new):
        print(f"  [멈춤] 문단 {len(els)}개와 블록 {len(new)}개가 안 맞는다")
        return 1

    from docx.text.paragraph import Paragraph
    import copy
    changed = inserted = deleted = 0
    sm = difflib.SequenceMatcher(None, [b[1] for b in old], [b[1] for b in new])
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        for j in range(j1, j2):
            if new[j][0] in ("table", "image"):
                continue
            par = Paragraph(els[j], document)
            k = j - j1
            if tag == "replace" and i1 + k < i2 and old[i1 + k][0] == new[j][0] \
                    and new[j][0] not in ("table", "image"):
                mark_paragraph(par, old[i1 + k][1], new[j][1])
                changed += 1
            else:
                mark_whole(par, inserted=True)
                inserted += 1
        # 짝이 없어 사라진 옛 문단은 지운 문단으로 되살려 그 자리에 둔다
        start = i1 + (j2 - j1) if tag == "replace" else i1
        for i in range(start, i2):
            if old[i][0] in ("table", "image"):
                continue
            at = els[j2 - 1] if j2 > 0 else els[0]
            ghost = copy.deepcopy(els[min(j2, len(els) - 1)])
            if ghost.tag != qn("w:p"):
                continue
            at.addnext(ghost)
            gp = Paragraph(ghost, document)
            for r in list(ghost.findall(qn("w:r"))):
                ghost.remove(r)
            gp.add_run(old[i][1])
            mark_whole(gp, inserted=False)
            deleted += 1
    print(f"  추적: 고친 문단 {changed}, 넣은 문단 {inserted}, 지운 문단 {deleted}")

    # ---- 메모와 답글 ----
    # 바뀐 문단은 지운 글과 새 글이 번갈아 들어 있어, 둘을 한데 이으면 새 글의
    # 한 토막도 끊겨 보인다. 그래서 새 글만 이은 것을 먼저 뒤지고, 거기서 못
    # 찾으면 지운 글까지 이은 것을 뒤진다.
    fresh, whole = {}, {}
    for el in body_elements(document):
        if el.tag != qn("w:p"):
            continue
        fresh[el] = "".join(x.text or "" for x in el.iter()
                            if x.tag == qn("w:t"))
        whole[el] = "".join(x.text or "" for x in el.iter()
                            if x.tag in (qn("w:t"), qn("w:delText")))
    hit = miss = 0
    for key, memo, reply in MEMOS:
        target = next((el for el, t in fresh.items() if key in t), None)
        if target is None:
            target = next((el for el, t in whole.items() if key in t), None)
        if target is None:
            print(f"  [못 걺] {key[:30]}")
            miss += 1
            continue
        par = Paragraph(target, document)
        first, last = anchor_run(par)
        who = "예빈 최" if not memo.startswith("[Claude") else "Claude"
        document.add_comment([first, last], text=memo, author=who,
                             initials="YC" if who != "Claude" else "C")
        document.add_comment([first, last], text="답글: " + reply,
                             author="Claude", initials="C")
        hit += 1
    print(f"  메모 {hit}개 되살리고 답글 {hit}개 달았다 (못 건 것 {miss})")

    document.save(str(a.out))
    print(f"  저장: {a.out.relative_to(ROOT)}  "
          f"{a.out.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
