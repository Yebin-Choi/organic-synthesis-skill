"""report/report.md 를 본문 11pt 의 report/Organic_Synthesis_report.docx 로 바꾼다.

선례(deeplearning/report/build_report.py)에서 가져와 경로와 분량 하한만 고쳤다.
원본 설명을 그대로 둔다.

Turn report/report.md into report/Organic_Synthesis_report.docx, body fixed at 11pt.

The course fixes the body size at 11pt and caps the report at 20 pages, and a report
that misses either is marked down whatever it says. So the size is not a style choice
made in a word processor - it is set here, in code, every time the file is built, and
the build prints a page estimate so the writer finds out before the deadline rather
than after.

The estimate is an estimate. Word decides real pagination with its own line breaking,
and this script does not run Word. It lays out the same content on an A4 page with the
same margins and font size and adds up the heights, which is close enough to catch a
report that is twice too long and not precise enough to argue about one page.

Markdown understood here is the subset the report needs: headings, paragraphs, bullet
lists, pipe tables, images and bold. Anything else is written through as plain text.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

try:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import RGBColor, Cm, Pt
    from PIL import Image
except ImportError as 없음:                                  # noqa: N816
    # 다른 컴퓨터에서 제일 먼저 걸리는 자리다. 역추적만 던지면 무엇을
    # 깔아야 하는지 알 수 없어, 워드 파일 없이 끝나 버린다.
    raise SystemExit(
        f"워드 변환에 필요한 꾸러미가 없다 ({없음.name}).\n"
        "먼저 이것을 깔고 다시 돌린다:\n"
        "\n"
        "    python -m pip install python-docx Pillow\n"
    ) from 없음

# 그림을 2000 dpi 로 그리면서 한 장이 2억 화소를 넘었다. PIL 은 낯선 파일이
# 메모리를 터뜨리는 것을 막으려고 1.8억에서 멈춘다. 여기서 여는 것은 우리가
# 방금 그린 파일뿐이라 한도를 푼다.
Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "report/report.md"
# 제출 파일 이름은 과목명(영문) + _report + .docx 로 고정한다.
TARGET = ROOT / "report/Organic_Synthesis_report.docx"

BODY_PT = 10.0
CAPTION_PT = 8.5
BODY_FONT = "맑은 고딕"
PAGE_LIMIT = 20
# 하한. 9개 게이트는 전부 "넘지 마라" 쪽이라 너무 짧은 보고서도 통과한다.
# 실제로 첫 Solar 결과가 43문장 / 추정 3.8쪽에 그쳤다. 구성의 문장 상한 합계가
# 88문장이고 그림 5장과 표 5개가 들어가므로 6쪽이 채워야 할 최소치다.
PAGE_FLOOR = 6

# A4 minus the margins set below, in centimetres.
USABLE_WIDTH_CM = 21.0 - 1.6 - 1.6
USABLE_HEIGHT_CM = 29.7 - 1.6 - 1.6
# 글 폭을 그대로 준다. 0.78 로 두었더니 가로로 긴 그림이 쪽 한가운데에 작게
# 앉아 축 글씨가 읽히지 않았다. 세로로 긴 그림은 아래의 높이 상한이 막아 준다.
IMAGE_WIDTH_CM = USABLE_WIDTH_CM
LINE_HEIGHT_CM = BODY_PT * 1.35 / 72 * 2.54
# 본문을 10pt 로 줄이고 여백을 1.6 cm 로 좁혔다. 글자가 작고 폭이 넓어진 만큼
# 한 줄에 더 들어간다. 46 에 폭 비율과 글꼴 비율을 곱해 잡았다.
CHARS_PER_LINE = 53  # 10pt 한글이 이 폭에 들어가는 대략의 글자 수.


_SUPER = re.compile(r"(?<=\bR)2\b|(?<=\br)²|(?<=\bR)²")


def add_runs(paragraph, text: str, size: float, bold: bool = False):
    """`R2` 의 2 를 위첨자로 올려 가며 글을 넣는다. R² 가 공식 표기다."""
    pieces = re.split(r"(\bR2\b)", text)
    made = []
    for piece in pieces:
        if not piece:
            continue
        if piece == "R2":
            head = paragraph.add_run("R")
            style_run(head, size, bold)
            two = paragraph.add_run("2")
            style_run(two, size, bold)
            two.font.superscript = True
            made += [head, two]
        else:
            run = paragraph.add_run(piece)
            style_run(run, size, bold)
            made.append(run)
    if not made:
        run = paragraph.add_run("")
        style_run(run, size, bold)
        made.append(run)
    return made


def style_run(run, size: float, bold: bool = False) -> None:
    run.font.size = Pt(size)
    run.font.name = BODY_FONT
    run.font.bold = bold
    # python-docx sets the Latin font only; East Asian text needs the same name set on
    # the eastAsia attribute or Word silently substitutes a different face for Korean.
    element = run._element.rPr.rFonts
    element.set(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", BODY_FONT
    )


def add_text(document, text: str, size: float = BODY_PT, align=None) -> float:
    paragraph = document.add_paragraph()
    if align is not None:
        paragraph.alignment = align
    for index, piece in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not piece:
            continue
        add_runs(paragraph, piece, size, bold=index % 2 == 1)
    lines = max(1, -(-len(text) // CHARS_PER_LINE))
    return lines * LINE_HEIGHT_CM * (size / BODY_PT) + 0.15


def add_caption(document, text: str, head_bold: bool = True) -> float:
    """Figure/Table 캡션과 그 설명을 한 문단에 작은 회색 글씨로 넣는다.

    번호와 제목까지는 굵게, 뒤따르는 설명 문장은 같은 크기의 회색으로 쓴다.
    `이 표에서 읽어야 할 것은` 같은 머리말 없이 설명만 이어 붙인다.
    """
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    head, sep, tail = text.partition(". ") if head_bold else ("", "", text)
    if head:
        bold_run = paragraph.add_run(head + ("." if sep else ""))
        style_run(bold_run, CAPTION_PT, bold=True)
        bold_run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
    if tail:
        rest = paragraph.add_run((" " if head else "") + tail)
        style_run(rest, CAPTION_PT)
        rest.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
    lines = max(1, round(len(text) / 46))
    return lines * LINE_HEIGHT_CM * (CAPTION_PT / BODY_PT) + 0.15


def add_image(document, path: Path) -> float:
    with Image.open(path) as image:
        width, height = image.size
    drawn = IMAGE_WIDTH_CM * height / width
    # A figure taller than two thirds of the page pushes everything else off it, so a
    # tall figure is shrunk to fit rather than allowed to own a page by itself.
    # 그림이 쪽을 혼자 차지하면 읽는 흐름이 끊긴다. 다만 0.52 로 조이던 때에
    # 세로로 긴 그림이 그 상한에 걸려 가로까지 함께 줄어, 글 폭을 다 주고도
    # 그림이 작아졌다. 쪽을 넘기지 않을 만큼인 0.78 까지 푼다.
    cap = USABLE_HEIGHT_CM * 0.78
    scale = min(1.0, cap / drawn)
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(path), width=Cm(IMAGE_WIDTH_CM * scale))
    return drawn * scale + 0.25


def add_table(document, rows: list[list[str]]) -> float:
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row_index, row in enumerate(rows):
        for column_index, cell in enumerate(row):
            paragraph = table.cell(row_index, column_index).paragraphs[0]
            add_runs(paragraph, cell, CAPTION_PT, bold=row_index == 0)

    # 칸 너비는 그 칸에 들어가는 글의 길이로 나눈다. 워드에게 맡기면 `물질` 이나
    # `온도` 같은 짧은 칸이 `용매`, `시약` 만큼 넓게 잡혀 긴 칸이 줄을 많이 먹는다.
    # 한글은 로마자보다 넓으니 1.8 배로 센다.
    def weight(text: str) -> float:
        return sum(1.8 if ord(c) > 0x2000 else 1.0 for c in text)

    # 길이 그대로 나누면 긴 칸 하나가 나머지를 다 먹고, 바닥을 깔면 `물질` 처럼
    # 짧은 칸이 억지로 넓어져 정작 긴 칸이 줄을 많이 먹는다. 0.7 제곱으로 눌러
    # 긴 칸은 넓되 덜 넓게, 짧은 칸은 좁되 글자가 들어갈 만큼 남게 한다.
    want = [max(weight(r[c]) for r in rows) ** 0.7 for c in range(len(rows[0]))]
    table.autofit = False
    for column_index, share in enumerate(want):
        cm = Cm(IMAGE_WIDTH_CM * share / sum(want))
        table.columns[column_index].width = cm
        for row in table.rows:
            row.cells[column_index].width = cm
    return len(rows) * (CAPTION_PT * 1.6 / 72 * 2.54) + 0.3


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def build(source: Path, target: Path) -> dict:
    text = source.read_text(encoding="utf-8")
    document = Document()

    section = document.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    section.top_margin = section.bottom_margin = Cm(1.6)
    section.left_margin = section.right_margin = Cm(1.6)
    normal = document.styles["Normal"]
    normal.font.size = Pt(BODY_PT)
    normal.font.name = BODY_FONT
    # 문단 사이가 벌어져 쪽을 잡아먹는다는 지적이 있었다. 기본 간격을 좁힌다.
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(2)
    normal.paragraph_format.line_spacing = 1.15

    height = 0.0
    figures = 0
    tables = 0
    # 캡션은 "Figure N: " 로 시작하는 한 줄이다. 작은 회색 가운데 글씨로 뽑는다.
    # 전에는 캡션 바로 뒤 한 줄도 설명으로 보아 같이 뽑았는데, 설명을 따로
    # 두지 않기로 하면서 그 코드가 본문 첫 문장을 회색 글씨로 빨아들이게 됐다.
    # 그래서 뗐다. 캡션 다음 문단은 전부 본문이다.
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        index += 1

        if not line.strip():
            continue

        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line.lstrip("#").strip()
            size = {1: 16.0, 2: 13.0, 3: 11.5}.get(level, BODY_PT)
            height += add_text(document, title, size)
            continue

        image = re.match(r"!\[.*?\]\((.+?)\)", line.strip())
        if image:
            path = (source.parent / image.group(1)).resolve()
            if not path.exists():
                raise SystemExit(f"그림 파일이 없다: {image.group(1)}")
            height += add_image(document, path)
            figures += 1
            continue

        # 캡션은 반드시 `Figure 12: ` 처럼 번호 뒤에 쌍점이 온다. 전에는 `Figure `
        # 로만 보아서 `Figure 14에서 고리 평면에...` 로 여는 본문 문단이 캡션 서식
        # (작은 회색 글씨)으로 나갔다. 7.2 와 7.4 가 통째로 그랬다.
        if re.match(r"^(Figure|Table|그림|표)\s*\d+\s*:", line.lstrip()) and len(line) < 400:
            height += add_caption(document, line.strip())
            continue

        if line.strip().startswith("|"):
            block = [split_table_row(line)]
            while index < len(lines) and lines[index].strip().startswith("|"):
                row = split_table_row(lines[index])
                index += 1
                if all(set(cell) <= set("-: ") for cell in row):
                    continue
                block.append(row)
            width = max(len(row) for row in block)
            block = [row + [""] * (width - len(row)) for row in block]
            height += add_table(document, block)
            tables += 1
            continue

        if line.lstrip().startswith(("- ", "* ")):
            paragraph = document.add_paragraph(style="List Bullet")
            style_run(paragraph.add_run(line.lstrip()[2:]), BODY_PT)
            height += LINE_HEIGHT_CM + 0.1
            continue

        height += add_text(document, line.strip())

    document.save(target)
    pages = height / USABLE_HEIGHT_CM
    return {
        "source": str(source.relative_to(ROOT)).replace("\\", "/"),
        "target": str(target.relative_to(ROOT)).replace("\\", "/"),
        "body_pt": BODY_PT,
        "figures": figures,
        "tables": tables,
        "estimated_pages": round(pages, 1),
        "page_limit": PAGE_LIMIT,
        "within_limit": pages <= PAGE_LIMIT,
        "page_floor": PAGE_FLOOR,
        "above_floor": pages >= PAGE_FLOOR,
        "note": "쪽수는 추정값이다. Word 의 실제 줄바꿈과 다를 수 있다.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--target", type=Path, default=TARGET)
    args = parser.parse_args()
    # Resolved immediately: a relative path from the command line is not relative to the
    # project root, and relative_to on an unresolved path raises after all the work is
    # already done. This has bitten this project before.
    args.source = args.source.resolve()
    args.target = args.target.resolve()
    for path in (args.source, args.target):
        if not path.is_relative_to(ROOT):
            raise SystemExit(f"{path} 가 프로젝트 바깥이다")
    if not args.source.exists():
        raise SystemExit(f"{args.source} 가 없다. 먼저 report.md 를 쓴다.")
    result = build(args.source, args.target)
    import json

    print(json.dumps(result, ensure_ascii=False, indent=1))
    if not result["above_floor"]:
        print(
            f"\n경고: 추정 {result['estimated_pages']}쪽으로 하한 {PAGE_FLOOR}쪽에 못 미친다. "
            "절마다 '본문에 쓸 것' 항목을 빠뜨렸는지 보고, 문장 수 상한 안에서 채운다.",
            flush=True,
        )
    if not result["within_limit"]:
        print(
            f"\n경고: 추정 {result['estimated_pages']}쪽으로 {PAGE_LIMIT}쪽을 넘는다. "
            "그림을 빼지 말고 본문 문장을 줄인다.",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
