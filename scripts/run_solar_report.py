"""Solar Pro 4 에게 보고서를 쓰게 하고 영수증을 남긴다.

두 가지 방식이 있다.

- `--mode tools` : 모델에 파일 읽기 도구를 주고 스킬 폴더를 **직접 열게** 한다.
  채점자가 저장소를 받아 스킬만 주고 돌리는 상황에 가장 가깝다. 모델이 파일을
  스스로 여는지가 이 과제의 재현성 점수와 직결되므로 이쪽을 먼저 시험한다.
- `--mode paste` : 참고 문서를 요청 본문에 붙여 넣는다. 도구 호출이 안 되는 경우의
  대비책이다. 글쓰기와 표 재현만 검증한다.

API 키는 UPSTAGE_API_KEY 환경변수나 ~/.upstage_key 에서 읽고, 영수증·로그·출력
어디에도 적지 않는다. 영수증에는 모델, 토큰 수, 소요 시간, 입력 파일의 해시만 남는다.

도구 모드에서 모델이 열 수 있는 경로는 화이트리스트로 제한한다. 모델이 그 밖의 경로를
요청하면 거절하고 거절 사실을 영수증에 남긴다.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import pathlib
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as pathlib_Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude/skills/organic-synthesis-final-report"
# 생성 설정은 여기 적지 않는다. 스킬 폴더 안의 한 파일에서 읽는다. 코드에 한 벌,
# 문서에 한 벌 적어 두면 언젠가 둘이 어긋나고, 그때 어느 쪽이 맞는지 알 수 없다.
SETTINGS_PATH = ROOT / ".claude/skills/organic-synthesis-final-report" / "references" / "generation_settings.json"
with SETTINGS_PATH.open(encoding="utf-8") as _fh:
    SETTINGS = json.load(_fh)

ENDPOINT = SETTINGS["endpoint"]
MODEL = SETTINGS["model"]
CONTEXT_LIMIT_TOKENS = SETTINGS["context_limit_tokens"]
OUTPUT_LIMIT_TOKENS = SETTINGS["output_limit_tokens"]
DEFAULT_MAX_TOKENS = SETTINGS["max_tokens"]
DEFAULT_REASONING = SETTINGS["reasoning_effort"]
DEFAULT_TEMPERATURE = SETTINGS["temperature"]

# 추론 수준. solar-pro-4 는 이 값을 안 주면 추론이 꺼진 채로 돈다.
# none/minimal 이 끄는 값이고 low~max 가 켜는 값이다.
REASONING_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

# 모델이 열 수 있는 디렉터리. 이 밖은 거절한다.
# 과제 요구가 "스킬 폴더만 읽어 보고서를 쓴다" 이므로 skill/ 하나로 둔다.
# experiment/ 를 열어주면 raw 기록이 그대로 들어와 문맥 상한을 넘긴다(측정: 565,914 토큰,
# 상한 524,288). 숫자 시트의 source 경로는 출처 기록이고 열어 볼 대상이 아니다.
ALLOWED_DIRS = (".claude/skills/organic-synthesis-final-report",)
ALLOWED_SUFFIXES = (".md", ".json", ".csv", ".txt", ".yaml", ".yml")
MAX_READ_BYTES = 200_000
MAX_TOOL_CALLS = 60
# 누적 입력 문자 상한. 넘으면 더 읽지 못하게 막는다.
MAX_TOTAL_CHARS = 600_000
# 검사기가 잡은 것을 고치게 하는 재요청 횟수. 스킬이 사람에게 시키는 것과 같은 고리다.
MAX_REVISIONS = SETTINGS["max_revisions"]

REFERENCES = (
    ("문체 규칙", SKILL / "references/style.md"),
    # 낱말과 서술어를 따로 둔 까닭. 모델에게 사실을 스스로 만들게 하고 있었다.
    # 인과 방향을 정하게 했더니 뒤집어 썼고, 반응식을 보고 종류를 판단하게
    # 했더니 환원을 산화라고 썼다. 판단할 일을 파일에서 꺼내 쓰게 바꿨다.
    ("절별 점검표", SKILL / "references/writing_checklist.md"),
    ("쓸 낱말", SKILL / "references/keywords.md"),
    ("쓸 서술어", SKILL / "references/predicates.md"),
    ("보고서 구성", SKILL / "references/report_outline.md"),
    ("무엇을 어떤 순서로 돌렸는가", SKILL / "references/pipeline.md"),
    ("숫자 시트", SKILL / "references/facts.json"),
    ("보고서 뼈대", SKILL / "references/report_template.md"),
    # 아래 셋은 뒤에 만든 것이라 한동안 이 목록에서 빠져 있었다. tools 모드는
    # 모델이 제 손으로 열어 괜찮았지만, 참고 문서를 미리 다 넣는 모드에서는
    # 통째로 안 들어갔다. 리드미는 열둘이라 적는데 여기는 여덟이었다.
    ("무엇을 어느 문단에 놓는가", SKILL / "references/placement.md"),
    ("절을 맺는 법", SKILL / "references/endings.md"),
    ("내기 전 마지막 점검", SKILL / "references/final_review.md"),
)

REFERENCE_PATHS = frozenset(
    p.relative_to(ROOT).as_posix() for _, p in REFERENCES
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "저장소 안의 디렉터리 목록을 돌려준다. 경로는 저장소 최상단 기준 상대경로다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "예: .claude/skills/organic-synthesis-final-report, .claude/skills/organic-synthesis-final-report/references"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "저장소 안의 텍스트 파일을 읽어 내용을 돌려준다. 경로는 저장소 최상단 기준 상대경로다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "예: .claude/skills/organic-synthesis-final-report/references/facts.json"}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_report",
            "description": "완성된 보고서 Markdown 전체를 제출한다. 한 번만 호출한다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "read_check": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "참고 파일 여덟 개의 '읽음 표시' 값",
                    },
                    "markdown": {"type": "string", "description": "보고서 Markdown 전체"},
                },
                "required": ["markdown"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_section",
            "description": "보고서의 한 절을 제출한다. 이번 호출에서 맡은 절 하나만 낸다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "markdown": {
                        "type": "string",
                        "description": "그 절의 Markdown. `## ` 제목 줄부터 시작한다.",
                    },
                },
                "required": ["markdown"],
            },
        },
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_in_repo(rel: str) -> Path | None:
    """화이트리스트 안의 경로만 돌려준다. 벗어나면 None."""
    candidate = (ROOT / rel).resolve()
    try:
        inside = candidate.relative_to(ROOT)
    except ValueError:
        return None
    # 화이트리스트 항목은 여러 단계짜리 경로다. 첫 조각만 보면
    # ".claude/skills/<스킬>" 같은 항목이 ".claude" 와 견주어져 전부 거절된다.
    posix = inside.as_posix()
    if not any(posix == d or posix.startswith(d + "/") for d in ALLOWED_DIRS):
        return None
    return candidate


def tool_list_dir(rel: str) -> str:
    # 그림 폴더는 목록만 보여준다. 모델이 그림이 있는지 확인하려 하기 때문이다.
    # 처음에는 이것도 거절했더니 모델이 숫자 시트를 17번 다시 읽는 고리에 빠졌다.
    if rel.strip("/").replace("\\", "/") in ("report/figures", "results"):
        figdir = ROOT / "report" / "figures"
        if rel.strip("/") == "results":
            return "figures/"
        if not figdir.is_dir():
            return "(아직 없음) 그림은 보고서 뼈대에 적힌 경로를 그대로 쓰면 된다."
        names = sorted(p.name for p in figdir.iterdir() if p.is_file())
        return "\n".join(names) if names else "(빈 디렉터리)"
    target = resolve_in_repo(rel)
    if target is None:
        return (f"거절: {rel} 은 읽을 수 있는 경로가 아니다. "
                f"{', '.join(ALLOWED_DIRS)} 안만 된다. 쓸 숫자는 전부 "
                ".claude/skills/organic-synthesis-final-report/references/facts.json 에 있다. 같은 파일을 다시 요청하지 말고 "
                "그 안에서 찾는다.")
    if not target.is_dir():
        return f"오류: {rel} 은 디렉터리가 아니다."
    names = []
    for p in sorted(target.iterdir()):
        names.append(f"{p.name}/" if p.is_dir() else f"{p.name} ({p.stat().st_size} bytes)")
    return "\n".join(names) if names else "(빈 디렉터리)"


def tool_read_file(rel: str) -> str:
    target = resolve_in_repo(rel)
    if target is None:
        return (f"거절: {rel} 은 읽을 수 있는 경로가 아니다. "
                f"{', '.join(ALLOWED_DIRS)} 안만 된다. 쓸 숫자는 전부 "
                ".claude/skills/organic-synthesis-final-report/references/facts.json 에 있다. 같은 파일을 다시 요청하지 말고 "
                "그 안에서 찾는다.")
    if not target.is_file():
        return f"오류: {rel} 파일이 없다."
    if target.suffix.lower() not in ALLOWED_SUFFIXES:
        return f"거절: {target.suffix} 확장자는 읽을 수 없다."
    data = target.read_bytes()
    if len(data) > MAX_READ_BYTES:
        return (f"오류: {rel} 이 너무 크다 ({len(data)} bytes). "
                "필요한 절만 쓰려면 다른 파일을 읽어라.")
    return data.decode("utf-8", errors="replace")


def sentence_caps() -> list[tuple[str, int]]:
    """report_outline.md 에서 절별 문장 수 상한을 읽는다. 손으로 다시 적지 않는다."""
    text = (SKILL / "references/report_outline.md").read_text(encoding="utf-8")
    caps: list[tuple[str, int]] = []
    title: str | None = None
    for line in text.splitlines():
        heading = re.match(r"^###?\s+((?:\d+\.)+\d*\s*.+?)\s*$", line)
        if heading:
            title = heading.group(1)
            continue
        # check_numbers.py:149 와 같은 식으로 읽는다. 전에는 줄이 `문장**` 로
        # 끝나야만 해서, 그 뒤에 한마디를 덧붙이자 상한을 통째로 못 읽었다.
        cap = re.search(r"본문 상한:\s*(\d+)\s*문장", line)
        if cap and title:
            caps.append((title, int(cap.group(1))))
            title = None
    if len(caps) < 2:
        raise SystemExit("report_outline.md 에서 문장 수 상한을 읽지 못했다")
    return caps


def caps_block() -> str:
    return "\n".join(f"- {t}: {c}문장" for t, c in sentence_caps())


def instruction_tail() -> str:
    return (
        "출력 규칙\n"
        "- 보고서는 write_report 도구로 제출한다. 대화 본문에 보고서를 쓰지 않는다.\n"
        "- 그림 경로와 캡션은 뼈대에 있는 것을 그대로 둔다.\n"
        "- 표의 빈 칸을 숫자 시트의 값으로 채운다. 숫자 시트에 없는 숫자는 쓰지 않는다.\n"
        "- 각 절의 문장 수 상한을 지킨다. 절을 하나 쓸 때마다 본문의 마침표를 세고, "
        "상한을 넘었으면 가장 덜 중요한 문장을 통째로 지운 뒤 다시 센다.\n"
        "- 뼈대 안의 주석이나 안내문은 출력에 옮기지 않는다.\n"
        "- '읽음 표시' 줄은 보고서 본문에 쓰지 않는다. write_report 의 read_check 에만 넣는다.\n"
        "\n절별 본문 문장 수 상한:\n" + caps_block() + "\n"
    )


def build_messages_tools() -> list[dict]:
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    user = (
        "이 저장소의 skill 폴더를 읽어 보고서를 써라.\n\n"
        "도구가 셋 있다. list_dir 로 폴더를 보고, read_file 로 파일을 열고, "
        "write_report 로 완성된 보고서를 제출한다. 파일을 열지 않고 내용을 추측하지 마라.\n\n"
        "먼저 .claude/skills/organic-synthesis-final-report 와 그 아래 references 를 훑고, "
        "SKILL.md 가 지시한 순서대로 파일을 읽어라.\n\n"
        + instruction_tail()
    )
    return [
        {"role": "system", "content": skill},
        {"role": "user", "content": user},
    ]


def build_messages_paste() -> list[dict]:
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    parts = ["아래는 보고서를 쓰는 데 필요한 참고 문서 전부다. 이 문서들 바깥의 정보를 쓰지 않는다."]
    for title, path in REFERENCES:
        parts.append(f"\n\n===== {title} ({path.relative_to(ROOT).as_posix()}) =====\n")
        parts.append(path.read_text(encoding="utf-8"))
    parts.append("\n\n===== 지시 =====\n" + instruction_tail().replace(
        "- 보고서는 write_report 도구로 제출한다. 대화 본문에 보고서를 쓰지 않는다.\n",
        "- 출력은 보고서 본문 Markdown 하나뿐이다. 설명, 머리말, 코드 블록 표시를 붙이지 않는다.\n",
    ).replace(
        "- '읽음 표시' 줄은 보고서 본문에 쓰지 않는다. write_report 의 read_check 에만 넣는다.\n",
        "- '읽음 표시' 줄은 보고서에 쓰지 않는다.\n",
    ))
    return [
        {"role": "system", "content": skill},
        {"role": "user", "content": "".join(parts)},
    ]


def call_solar(messages, key, temperature, timeout, tools=None,
               reasoning=None, max_tokens=DEFAULT_MAX_TOKENS, model=None) -> dict:
    body = {"model": model or MODEL, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens}
    # 안 실으면 추론이 꺼진다. 끄고 싶을 때도 "none" 을 실어 명시한다.
    if reasoning:
        body["reasoning_effort"] = reasoning
    if tools:
        body["tools"] = tools
        # 참고 파일을 다 읽은 뒤에는 제출 도구 하나만 남긴다. 그래도 "auto" 로
        # 두면 모델이 아무 도구도 안 부르고 빈 답을 내고 끝나는 경우가 있어,
        # 도구가 하나뿐일 때는 그것을 부르도록 못 박는다.
        if len(tools) == 1:
            body["tool_choice"] = {"type": "function",
                                   "function": {"name": tools[0]["function"]["name"]}}
        else:
            body["tool_choice"] = "auto"
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def read_key() -> str:
    key = os.environ.get("UPSTAGE_API_KEY", "").strip()
    key_file = Path.home() / ".upstage_key"
    if not key and key_file.exists():
        key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"UPSTAGE_API_KEY 가 없다. 환경변수나 {key_file} 에 넣고 다시 실행한다.")
    return key


def strip_fence(text: str) -> tuple[str, bool]:
    if not text.startswith("```"):
        return text, False
    lines = text.splitlines()
    end = -1 if lines and lines[-1].strip().startswith("```") else None
    return "\n".join(lines[1:end]), True



# 게이트를 만들고 모델에게 알리는 자리에 잇는 것을 네 번 빠뜨렸다. 서지, 못 박은
# 문장, 비교 방향, 그리고 새 게이트 셋이다. 그때마다 모델은 무엇이 틀렸는지 모른 채
# 고칠 기회를 다 썼다. 사람이 기억하는 대신 여기서 센다.
_GATE_KEY_FOR = {
    "numbers_all_traceable": "unverified",
    "captions_match_the_facts": "reworded",
    "all_sections_present": "missing_sections",
    "style_clean": "banned",
    "every_figure_is_received_by_a_paragraph": "unreceived",
    "paragraphs_are_not_merged": "merged",
    "body_is_not_longer_than_the_confirmed_report": "too_long",
    "within_sentence_caps": "over_cap",
    "no_part_bigger_than_its_whole": "backwards",
    "pinned_sentences_are_all_there": "missing_pinned",
    "no_made_up_skeleton_names": "made_up_names",
    "revival_sentences_point_at_the_right_route": "wrong_revival",
    "joins_are_not_piled_up": "over_joined",
    "and_particles_are_not_piled_up": "many_ands",
    "route_comparisons_have_the_right_sign": "wrong_sign",
    "figure_notes_count_correctly": "miscounted",
    "no_clause_said_twice_in_one_section": "twice_in_one",
    "every_section_covers_what_it_must": "missing_topics",
    "harness_comparisons_carry_numbers": "vague_harness",
    "conditions_name_their_agents": "agents_left_out",
    "pinned_sentences_copied": "missing_pinned",
    "pinned_sentences_sit_where_told": "pins_misplaced",
    "pinned_blocks_keep_their_order": "out_of_order",
    "pinned_lines_kept_whole": "split_pinned",
    "section_length_in_range": "length_range",
    "identifiers_all_real": "bad_ids",
    "part_never_exceeds_the_whole": "part_whole",
    "conclusion_has_no_parenthesised_numbers": "paren_nums",
    "figures_resolve": "no_figures",
    "candidates_named_are_the_selected_set": "wrong_candidates",
    "figure_order_as_specified": "figure_order",
    "structure_as_specified": "sections_off",
    "every_reference_is_used_in_the_body": "unused_refs",
    "no_sentence_hides_its_number": "hidden",
    "no_instruction_text_in_the_body": "copied",
    "captions_are_one_line_with_a_colon": "bad_captions",
    "every_figure_has_a_caption": "uncaptioned",
    "figure_notes_differ_from_each_other": "twin_notes",
    "body_picks_up_every_figure": "unpicked_figures",
    "route_notes_name_the_step_correctly": "wrong_step",
    "notes_do_not_echo_their_caption": "caption_echo",
    "numbers_carry_a_comma": "no_comma",
    "table_values_said_once": "said_again",
    "no_sentence_repeated_across_sections": "repeated",
    "no_read_markers_in_the_body": "markers",
    "recommendation_reasons_match_the_facts": "bad_reasons",
    "revival_sentences_name_the_excluded_route": "wrong_revival",
    "sentences_are_not_over_joined": "over_joined",
    "yield_values_in_the_body": "missing_yields",
    "captions_verbatim": "reworded",
    "no_interpuncts": "dots",
    "no_em_dashes": "dashes",
    "molecule_names_in_english": "ko_names",
    "step_numbers_fit_the_route": "deep_steps",
    "headings_are_marked": "echoed",
    "table_numbers_run_in_order": "table_numbers",
    "column_names_are_noun_phrases": "wordy_columns",
    "header_line_verbatim": "header",
    "because_clauses_are_whole_sentences": "nonsentences",
    # 아래 다섯은 뒤에 더한 게이트다. 이 표에 없으면 떨어져도 모델에게 까닭을
    # 알려 줄 자리가 없어, 눈을 감은 채 고쳐 쓰기를 되풀이한다. 한 번 그렇게
    # 열아홉 차례를 썼다.
    "wa_gwa_not_piled_up": "wa_gwa",
    "yield_steps_match_the_sheet": "yield_steps",
    "claims_point_the_right_way": "wrong_way",
    "no_sentence_says_it_twice": "twice",
    "reaction_names_have_a_source": "made_up_reaction",
    "figure_notes_count_in_digits": "hangul_counted",
    "conditions_name_only_sheet_agents": "alien_agents",
    "names_are_not_smiles": "smiles_leak",
    "sentences_are_not_cut_off": "cut_off",
    "particles_stick_to_latin_words": "split_particles",
    "citation_markers_are_right": "bad_cites",
    "sentences_do_not_share_a_stem": "same_stem",
    "yield_spread_claim_points_the_right_way": "yield_backwards",
    "gate_counts_match_their_gate": "wrong_gate",
    "reference_order_matches_the_sheet": "ref_order",
    "yield_steps_named_in_the_right_order": "yield_order",
    "caveats_sit_on_the_recommended_route": "caveat_misplaced",
    "no_number_said_three_times_in_one_block": "thrice_said",
    "the_body_carries_the_numbers_it_must": "required_missing",
    "priced_count_is_not_used_as_an_axis": "priced_axis",
    "gate_three_is_not_called_a_divider": "gate3_divider",
    "tables_are_called_table": "pyo_called",
    "figures_are_called_figure": "geurim_called",
    "the_abstract_carries_the_whole_route_count": "abstract_no_total",
    "selection_counts_are_not_search_counts": "search_count_misused",
    "captions_sit_below_their_table": "caption_above",
    "revival_axes_exist_in_the_sheet": "alien_axis",
    "figure_fourteen_shows_what_the_body_claims": "fig14_atoms",
    "each_subsection_carries_its_required_phrase": "missing_phrase",
    "tables_are_not_announced": "announced_tables",
    "comparisons_use_only_the_three_axes": "forbidden_axis",
    "missing_property_rows_get_no_invented_reason": "invented_reason",
    "each_block_ends_with_its_revival_sentence": "lost_last_slot",
    "counters_are_not_glued_to_a_digit": "glued_counter",
    "blocks_stay_within_the_sentence_cap": "long_blocks",
    "every_table_caption_has_its_table": "table_missing",
    "exclusion_counts_live_only_in_section_four": "stray_counts",
    "citations_sit_on_their_own_axis": "wrong_axis_citation",
    "no_sentence_is_said_twice_in_one_block": "twin_sentences",
    "the_checker_finds_its_sheet_keys": "dead_keys",
    "tool_versions_match_the_sheet": "wrong_version",
    "authors_are_cited_by_number_only": "named_authors",
    "table_three_rows_carry_no_number": "t3_numbers",
    "exclusion_counts_sit_in_their_slot": "counts_off_slot",
    "subsections_stay_within_the_sentence_cap": "sub_over_cap",
    "no_number_said_twice_in_one_block": "twice_said",
    "table_six_only_carries_split_rows": "t6_rows",
    "coverage_claim_points_the_right_way": "coverage_flipped",
    "routes_are_numbered_from_one": "route_zero",
    "section_one_omits_the_whole_route_count": "s1_total",
    "no_sentence_restates_a_caption": "caption_restated",
}


def _warn_about_unreported_gates(graded: dict) -> None:
    """떨어진 게이트인데 모델에게 알려 줄 자리가 없는 것을 알린다."""
    unknown = [name for name, ok in (graded.get("verdict") or {}).items()
               if ok is False and name != "passed" and name not in _GATE_KEY_FOR]
    if unknown:
        print("  [경고] 떨어졌는데 모델에게 알려 줄 자리가 없는 게이트: "
              + ", ".join(unknown), flush=True)
        print("  revision_request 에 이 게이트를 적어 주지 않으면 모델은 무엇이 "
              "틀렸는지 모른 채 고칠 기회를 쓴다.", flush=True)


def gate_report(report_path: pathlib_Path, finish: str | None = None) -> dict:
    """검사기를 돌려 판정과 상한 초과 절을 돌려준다.

    `finish` 는 모델이 왜 멈췄는지다. `length` 면 출력 토큰 상한에 걸려 본문이
    중간에서 끊긴 것이라, 검사기가 무엇을 말하든 그 판은 쓸 수 없다. 추론에
    토큰을 많이 쓰는 설정에서 실제로 128,674 토큰까지 가서 끊겼고, 9,636자짜리
    반쪽 보고서가 나왔다.
    """
    import subprocess
    # 문지기(check_submission.py)와 리드미가 보는 이름이다. 밑줄이
    # 아니라 점이어야 한다. 전에 어긋나서 낡은 판정이 남아 있었다.
    out = report_path.with_name(report_path.stem + ".gate.json")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_numbers.py"),
         "--report", str(report_path), "--json-out", str(out)],
        check=False, capture_output=True,
    )
    if not out.exists():
        return {"verdict": {}, "over_cap": [], "missing_pinned": [], "error": "검사기가 결과를 남기지 않았다"}
    graded = json.loads(out.read_text(encoding="utf-8"))
    _warn_about_unreported_gates(graded)
    return {
        "verdict": graded.get("verdict", {}),
        "over_cap": graded.get("sections", {}).get("over_sentence_cap", []),
        # 못 박은 문장이 빠졌는데 그것을 모델에 알려 주지 않아, 다섯 번을
        # 고치고도 같은 문장이 계속 빠졌다. 서지 게이트 때와 같은 실수다.
        "missing_pinned": graded.get("pinned_sentences_missing", []),
        "pins_misplaced": graded.get("pinned_sentences_in_the_wrong_spot", []),
        "out_of_order": graded.get("pinned_blocks_out_of_order", []),
        "split_pinned": graded.get("pinned_lines_split_or_merged", []),
        "draft_cut_off": finish == "length",
        "split_particles": graded.get("latin_words_split_from_their_particles", []),
        "length_range": graded.get("sections", {}).get("out_of_length_range", []),
        "made_up_names": graded.get("skeleton_names_not_in_the_facts", []),
        "wrong_revival": graded.get("revival_sentences_about_the_wrong_route", []),
        "over_joined": graded.get("sentences_with_too_many_joins", []),
        "many_ands": graded.get("sentences_with_too_many_and_particles", []),
        "wrong_sign": graded.get("route_comparisons_with_the_wrong_sign", []),
        "miscounted": graded.get("figure_notes_that_miscount", []),
        "missing_topics": graded.get("required_topics_missing", []),
        "vague_harness": graded.get("harness_comparisons_without_numbers", []),
        "agents_left_out": graded.get("condition_agents_left_out", []),
        # 그림이 빠지거나 자리가 바뀐 것. 알릴 자리가 없어 모델은 스무 번을
        # 고치면서도 무엇이 틀렸는지 듣지 못했다.
        "bad_ids": graded.get("identifiers", {}).get("not_in_facts", []),
        "part_whole": graded.get("part_bigger_than_whole", []),
        "paren_nums": graded.get("parenthesised_numbers_in_the_conclusion", []),
        "no_figures": graded.get("figures", {}).get("missing_files", []),
        "wrong_candidates": ([] if graded.get("verdict", {}).get(
            "candidates_named_are_the_selected_set") else
            graded.get("candidates", graded.get("figures", {}))),
        "figure_order": ([] if graded.get("verdict", {}).get("figure_order_as_specified")
                         else [graded.get("figures", {})]),
        # headings 는 글귀고 sections 는 dict 다. 모양을 보지 않고 .get 을 불러
        # 실행이 통째로 터진 적이 있다.
        "sections_off": ([] if graded.get("verdict", {}).get("structure_as_specified")
                         else (graded.get("sections", {}).get("missing", [])
                               or graded.get("sections", {}).get("unexpected", [])
                               or [str(graded.get("headings", ""))])),
        # 아래 넷은 revision_request 가 쓰는데 여기서 넘기지 않아 늘 비어
        # 있었다. 게이트는 떨어지는데 모델은 그 까닭을 듣지 못했다.
        "bad_captions": graded.get("captions_that_break_the_one_line_rule", []),
        "uncaptioned": graded.get("figures_and_tables_without_a_caption", []),
        "unreceived": graded.get("figures_without_a_receiving_paragraph", []),
        "merged": graded.get("sections_with_their_paragraphs_merged", []),
        "too_long": graded.get("body_longer_than_the_confirmed_report", []),
        "twin_notes": graded.get("figure_notes_that_repeat_each_other", []),
        "unpicked_figures": graded.get("figures_the_body_never_picks_up", []),
        "wrong_step": graded.get("route_notes_that_misstate_the_step", []),
        "caption_echo": graded.get("notes_that_echo_their_caption", []),
        "no_comma": graded.get("numbers_without_a_comma", []),
        "said_again": graded.get("table_values_said_again", []),
        "wa_gwa": graded.get("wa_gwa_piled_up", []),
        "yield_steps": graded.get("yield_steps_do_not_match", []),
        "wrong_way": graded.get("claims_that_point_the_wrong_way", []),
        "twice": graded.get("a_sentence_that_says_it_twice", []),
        "made_up_reaction": graded.get("figure_notes_that_name_a_reaction", []),
        "hangul_counted": graded.get("figure_notes_that_count_in_hangul", []),
        "alien_agents": graded.get("condition_names_not_in_the_sheet", []),
        "smiles_leak": graded.get("smiles_used_as_a_name", []),
        "cut_off": graded.get("sentences_cut_off", []),
        "bad_cites": graded.get("citation_markers_are_wrong", []),
        "same_stem": graded.get("sentences_share_a_stem", []),
        "yield_backwards": graded.get("yield_spread_claim_is_backwards", []),
        "wrong_gate": graded.get("gate_counts_on_the_wrong_gate", []),
        "ref_order": graded.get("reference_order_differs_from_the_sheet", []),
        "yield_order": graded.get("yield_steps_named_out_of_order", []),
        "caveat_misplaced": graded.get("caveats_attached_to_the_wrong_route", []),
        "thrice_said": graded.get("numbers_said_three_times_in_one_block", []),
        "required_missing": graded.get("required_numbers_missing_from_the_body", []),
        "priced_axis": graded.get("priced_count_used_as_an_axis", []),
        "gate3_divider": graded.get("gate_three_called_a_divider", []),
        "pyo_called": graded.get("tables_called_pyo", []),
        "geurim_called": graded.get("figures_called_geurim", []),
        "abstract_no_total": graded.get("abstract_without_the_whole_route_count", []),
        "search_count_misused": graded.get(
            "selection_sentences_that_carry_a_search_count", []),
        "caption_above": graded.get("captions_that_sit_above_their_table", []),
        "alien_axis": graded.get(
            "revival_sentences_with_an_axis_the_sheet_lacks", []),
        "fig14_atoms": graded.get(
            "figure_fourteen_notes_atoms_it_does_not_show", []),
        "missing_phrase": graded.get(
            "subsections_missing_a_required_phrase", []),
        "announced_tables": graded.get(
            "tables_announced_instead_of_used", []),
        "forbidden_axis": graded.get(
            "comparisons_that_use_a_forbidden_axis", []),
        "invented_reason": graded.get(
            "reasons_the_sheet_does_not_give", []),
        "lost_last_slot": graded.get(
            "blocks_that_dropped_their_last_slot", []),
        "glued_counter": graded.get(
            "counters_with_a_digit_glued_on", []),
        "long_blocks": graded.get("blocks_over_the_sentence_cap", []),
        "table_missing": graded.get("captions_without_their_table", []),
        "stray_counts": graded.get(
            "exclusion_counts_outside_section_four", []),
        "wrong_axis_citation": graded.get("citations_on_the_wrong_axis", []),
        "twin_sentences": graded.get(
            "sentences_repeated_inside_one_block", []),
        "dead_keys": graded.get("checker_keys_that_match_nothing", []),
        "wrong_version": graded.get(
            "tool_versions_that_disagree_with_the_sheet", []),
        "named_authors": graded.get("authors_called_by_name_in_the_body", []),
        "t3_numbers": graded.get("table_three_rows_that_carry_a_number", []),
        "counts_off_slot": graded.get(
            "exclusion_counts_outside_their_slot", []),
        "sub_over_cap": graded.get("subsections_over_the_sentence_cap", []),
        "twice_said": graded.get("numbers_said_twice_in_one_block", []),
        "t6_rows": graded.get("table_six_carries_rows_that_did_not_split", []),
        "coverage_flipped": graded.get("coverage_claim_turned_upside_down", []),
        "route_zero": graded.get("route_numbered_from_zero", []),
        "s1_total": graded.get("whole_route_count_in_section_one", []),
        "caption_restated": graded.get("sentences_that_restate_a_caption", []),
        "table_numbers": ([] if graded.get("verdict", {}).get("table_numbers_run_in_order")
                          else graded.get("tables", {}).get("caption_numbers_in_the_report", [])),
        "wordy_columns": graded.get("sentence_shaped_column_names", []),
        # header_line 은 글귀다. 뼈대와 같으면 그 말이 들어 있다.
        "header": ([] if graded.get("verdict", {}).get("header_line_verbatim")
                   else [str(graded.get("header_line", ""))]),
        "repeated": graded.get("repeated_sentences", []),
        "nonsentences": graded.get("because_clauses_without_a_main_verb", []),
        "unverified": graded.get("numbers", {}).get("unverified", []),
        "reworded": graded.get("figures", {}).get("reworded_captions", []),
        "missing_sections": graded.get("sections", {}).get("missing", []),
        "banned": graded.get("style", {}).get("banned_phrases_found", []),
        "banned_places": graded.get("style", {}).get("banned_phrase_places", []),
        "backwards": graded.get("part_bigger_than_whole", []),
        "hidden": graded.get("sentences_that_hide_a_number", []),
        "markers": graded.get("read_markers_in_the_body", []),
        "copied": graded.get("instruction_text_copied_into_the_body", []),
        "header": (graded.get("header_line")
                   if isinstance(graded.get("header_line"), dict) else None),
        "echoed": graded.get("repeated_sentences", []),
        "twice_in_one": graded.get("clauses_said_twice_in_one_section", []),
        "deep_steps": graded.get("step_numbers_beyond_the_route", []),
        "unused_refs": graded.get("references_never_used_in_the_body", []),
        "missing_yields": graded.get("yield_values_missing_from_the_body", []),
        "bad_reasons": graded.get("recommendation_reasons_not_in_the_facts", []),
        "dots": graded.get("interpuncts", []),
        "dashes": graded.get("em_dashes", []),
        "ko_names": graded.get("korean_molecule_names", []),
        "wordy_columns": graded.get("sentence_shaped_column_names", []),
        "bad_captions": graded.get("captions_that_break_the_one_line_rule", []),
        "uncaptioned": graded.get("figures_and_tables_without_a_caption", []),
        "unreceived": graded.get("figures_without_a_receiving_paragraph", []),
        "merged": graded.get("sections_with_their_paragraphs_merged", []),
        "too_long": graded.get("body_longer_than_the_confirmed_report", []),
        "table_numbers": (
            None if graded.get("verdict", {}).get("table_numbers_run_in_order", True)
            else graded.get("tables", {}).get("caption_numbers_in_the_report", [])),
    }


def prune_old_drafts(messages: list) -> int:
    """지난 초안의 본문을 대화에서 비운다. 비운 바이트 수를 돌려준다.

    고쳐 쓸 때마다 write_report 가 보고서 전체를 싣고 가는데, 그 호출이 대화에
    그대로 쌓인다. 다섯 번 고쳐 쓰면 34KB 짜리 초안이 다섯 벌 실려 가고, 모델은
    매 호출마다 그 전부를 다시 읽는다. 쓸모는 없다. 모델에게 필요한 것은 가장
    마지막 초안뿐이고, 그것은 검사기가 짚은 자리와 함께 따로 건넨다. 긴 입력에서
    한 호출이 몇 분씩 걸리던 까닭이 여기였다.

    마지막 초안은 건드리지 않는다. 그것까지 비우면 모델이 무엇을 고치는지 모른다.
    """
    spots = []
    for msg in messages:
        for call in (msg.get("tool_calls") or []):
            fn = call.get("function") or {}
            if fn.get("name") != "write_report":
                continue
            raw = fn.get("arguments") or ""
            if '"markdown"' in raw and len(raw) > 400:
                spots.append(fn)
    freed = 0
    # 마지막 하나는 남긴다.
    for fn in spots[:-1]:
        freed += len(fn["arguments"])
        fn["arguments"] = json.dumps(
            {"markdown": "(앞서 낸 초안이다. 뒤에 고쳐 다시 냈으므로 비웠다.)"},
            ensure_ascii=False)
        freed -= len(fn["arguments"])
    return freed


def likeness_to_final(report: str) -> dict | None:
    """확정본과 얼마나 닮았는지. 판마다 한눈에 보려고 영수증과 화면에 함께 낸다.

    글자 단위와 낱말 단위를 둘 다 낸다. 낱말 단위만 보면 같은 낱말을 다른 차례로
    늘어놓은 판이 실제보다 닮아 보이고, 글자 단위만 보면 토씨 하나 바꾼 것이
    크게 벌어져 보인다. 두 수를 나란히 두어야 어디가 어긋났는지 가늠이 된다.
    """
    final = ROOT / "report" / "report.final.md"
    if not final.exists():
        return None
    target = final.read_text(encoding="utf-8")
    tight_a = re.sub(r"\s+", "", target)
    tight_b = re.sub(r"\s+", "", report)
    return {
        "glyphs": round(difflib.SequenceMatcher(None, tight_a, tight_b).ratio() * 100, 1),
        "words": round(difflib.SequenceMatcher(None, target.split(), report.split()).ratio() * 100, 1),
        "characters_in_final": len(tight_a),
        "characters_in_this_draft": len(tight_b),
    }

def paragraph_targets() -> dict:
    """절마다 문단별 목표 글자를 `placement.md` 에서 읽는다.

    길이가 모자란다고만 일러 주면 모델은 어디를 늘릴지 모른다. 실제로
    opencode 자리에서 1절을 두고 "보강합니다" 를 예닐곱 판 되풀이하다
    "21자 더 필요합니다" 까지 갔다. 절 전체의 하한만 보고 조금씩 더듬은
    것이다. 문단별 목표를 같이 주면 한 번에 어느 문단을 얼마나 늘릴지
    알 수 있다.

    `placement.md` 의 `1. (710자) ...` 꼴을 읽는다. 열두 절의 합은 확정된
    글의 공백 뺀 글자와 글자까지 맞다.
    """
    import check_numbers as _cn
    자리표 = _cn.skill_dir(ROOT) / "references" / "placement.md"
    if not 자리표.exists():
        return {}
    절, 모음 = None, {}
    for raw in 자리표.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        m = re.match(r"^##+\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", s)
        if m:
            절 = f"{m.group(1)} {m.group(2).strip()}"
            continue
        m = re.match(r"^(\d+)\.\s*\((\d[\d,]*)\s*자\)", s)
        if m and 절:
            모음.setdefault(절, []).append(int(m.group(2).replace(",", "")))
    return 모음


def revision_request(gate: dict) -> str:
    """검사기가 잡은 것만 고치라고 이르는 한 차례 지시."""
    parts = ["검사기를 돌렸다. 아래가 걸렸다. 이것만 고쳐 보고서 전체를 "
             "write_report 로 다시 제출하라.\n"]
    if gate["over_cap"]:
        parts.append("문장 수 상한 초과:")
        for item in gate["over_cap"]:
            parts.append(f"- {item['section']}: 본문 {item['sentences']}문장, "
                         f"상한 {item['cap']}문장")
        parts.append("해당 절에서 가장 덜 중요한 문장을 통째로 지운다. 문장을 합치지 않는다.")
    if gate.get("made_up_names"):
        parts.append("숫자 시트에 없는 고리 이름이나 치환기 이름을 썼다. SMILES 를 "
                     "읽어 이름을 지어내면 숫자는 맞고 화학만 틀린 문장이 된다:")
        for item in gate["made_up_names"]:
            parts.append(f"- \"{item['지어낸 이름']}\" -> {item['본문']}")
        parts.append("그 이름을 지우고 반응식에서 셀 수 있는 것만 쓴다. "
                     "예: 출발물질 2종이 한 자리에서 합쳐져 고리가 하나 새로 생긴다.")
    if gate.get("repeated"):
        parts.append("같은 문장이 절을 건너뛰며 되풀이된다. 뒤에 나온 쪽을 그 절에 "
                     "맞게 다시 쓰거나 지운다:")
        for item in gate["repeated"][:6]:
            parts.append(f"- {str(item)[:110]}")
    if gate.get("wa_gwa"):
        parts.append("한 문장에 와/과 를 쌓아 나열했다. 셋 이상을 나열할 때는 "
                     "마지막만 와/과 로 잇고 앞은 쉼표로 가른다. "
                     "`A와 B와 C` 가 아니라 `A, B와 C` 다. "
                     "ICH Q3C 등급은 `1급, 2급과 3급` 으로 쓴다:")
        for item in gate["wa_gwa"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("yield_steps"):
        parts.append("수율을 낸 단계 수가 숫자 시트와 다르다. 어느 단계에 값이 "
                     "있는지는 시트의 그 물질 항목에 적혀 있다. `모두 학습 범위 "
                     "밖` 이라고 적기 전에 시트를 다시 센다:")
        for item in gate["yield_steps"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("wrong_way"):
        parts.append("인과나 비교의 방향이 거꾸로다. 방향이 있는 말은 "
                     "`predicates.md` 의 `방향이 정해진 말` 표에 적힌 쪽으로만 "
                     "쓴다. 단계가 **많을수록** 수율이 곱으로 깎인다:")
        for item in gate["wrong_way"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("twice"):
        parts.append("한 문장이 같은 말을 두 번 한다. 한쪽을 지운다. "
                     "`조건에 빠져 빠졌다` 가 아니라 `조건으로 뺐다` 다:")
        for item in gate["twice"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("made_up_reaction"):
        parts.append("그림 설명에 반응의 종류를 적었는데 숫자 시트에 그 근거가 "
                     "없다. 근거가 없는 물질은 반응의 종류와 방향을 아예 말하지 "
                     "않는다. 셀 수 있는 것만 쓴다:")
        for item in gate["made_up_reaction"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("hangul_counted"):
        parts.append("수를 한글로 셌다. 수는 숫자로 센다. `두 단계` 가 아니라 "
                     "`2단계`, `두 건` 이 아니라 `2건` 이다. 그림 안에는 숫자로 "
                     "적혀 있어 그림과 글자가 서로 다른 말을 하게 된다:")
        for item in gate["hangul_counted"][:6]:
            parts.append(f"- {str(item)[:130]}")
    if gate.get("alien_agents"):
        parts.append("조건 문장이 그 물질 것이 아닌 시약, 용매 이름을 들었다. "
                     "숫자 시트의 `<물질> ASKCOS 상위 3개 조건의 시약, 용매` 에서 "
                     "**그 물질 항목만** 읽는다. 1순위의 agents 가 비면 그 물질은 "
                     "1순위 조건에 제안이 없었다고 쓴다. 다른 물질의 줄을 옮겨 "
                     "오지 않는다:")
        for item in gate["alien_agents"][:6]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("smiles_leak"):
        parts.append("시약의 SMILES 를 이름 자리에 썼다. 시트의 영문 이름을 그대로 "
                     "쓴다. `CO` 는 methanol 의 SMILES 이지 시약이 아니다. 한 항목을 "
                     "용매와 시약 두 자리에 나눠 적어 같은 분자를 두 번 세지 "
                     "않는다:")
        for item in gate["smiles_leak"][:6]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("bad_cites"):
        parts.append("문헌을 근거로 삼은 문장 끝에 `[번호]` 를 단다. 번호는 "
                     "`8. References` 절의 번호와 같다. 어느 문장에 다는지는 "
                     "숫자 시트 \"참고문헌\" 절의 각 문헌에 적힌 `어디에 썼는가` 가 "
                     "정한다. 그 설명이 가리키는 내용을 적은 문장에 그 번호를 단다. "
                     "마침표 앞에 붙이고(`...따랐다[1].`), 둘 이상이면 `[4][5]` 꼴로 "
                     "쓴다. 표와 그림 설명에는 달지 않는다:")
        for item in gate["bad_cites"][:12]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("same_stem"):
        parts.append("바로 잇따른 두 문장을 같은 머리로 시작했다. 값이 둘이라고 "
                     "문장이 둘일 까닭이 없다. 한 도구의 r2 와 MAE 는 한 문장에 "
                     "담는다. `...에서 r2 0.9481, MAE 4.251%p를 냈다.` 꼴로 쓴다. "
                     "경로마다 비용을 적을 때도 경로를 주어로 세우지 말고 물질을 "
                     "주어로 한 문장에 담거나 표로 옮긴다:")
        for item in gate["same_stem"][:6]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("yield_backwards"):
        parts.append("오차와 예측이 퍼진 폭의 부등호가 뒤집혔다. 퍼진 폭은 30.1%p "
                     "이고 시험 MAE 는 19.7%p 여서 오차가 폭보다 작다. 그 폭의 65% 다. "
                     "`오차가 예측이 퍼진 폭의 절반을 넘는다` 로 쓴다:")
        for item in gate["yield_backwards"][:4]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("wrong_gate"):
        parts.append("관문 번호에 다른 관문의 경로 수를 붙였다. 관문 1 은 3,752 개, "
                     "관문 2 는 467 개, 관문 3 은 467 개가 지났다. 관문 하나를 집어 "
                     "말할 때는 그 관문의 수만 붙인다:")
        for item in gate["wrong_gate"][:4]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("ref_order"):
        parts.append("참고문헌 번호를 본문에 나온 차례로 다시 매겼다. 번호는 숫자 "
                     "시트 \"참고문헌\" 절의 차례가 정한다. 시트의 두 번째 문헌은 "
                     "본문 어디에서 처음 인용되든 [2] 다. 본문에 [8] 이 [1] 보다 먼저 "
                     "나와도 된다. 서지 차례를 시트대로 되돌리고 인용 번호도 그에 "
                     "맞춘다:")
        for item in gate["ref_order"][:10]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("cut_off"):
        parts.append("서술어가 잘린 문장이 있다. `뺐.` 이 아니라 `뺐다.` 다. "
                     "문장을 끝까지 쓴다:")
        for item in gate["cut_off"][:6]:
            parts.append(f"- {str(item)[:150]}")
    if gate.get("bad_ids"):
        parts.append("숫자 시트에 없는 식별자를 썼다. 시트에 있는 것만 쓴다: "
                     + ", ".join(str(x) for x in gate["bad_ids"][:8]))
    if gate.get("part_whole"):
        parts.append("부분이 전체보다 큰 수가 있다. 시트를 다시 보고 고친다:")
        for item in gate["part_whole"][:6]:
            parts.append(f"- {str(item)[:110]}")
    if gate.get("paren_nums"):
        parts.append("Conclusion 에 괄호 친 수를 넣지 않는다. 문장 안에 풀어 쓴다:")
        for item in gate["paren_nums"][:6]:
            parts.append(f"- {str(item)[:110]}")
    if gate.get("no_figures"):
        parts.append("본문이 가리키는 그림 파일이 없다: "
                     + ", ".join(str(x) for x in gate["no_figures"][:8])
                     + " — 뼈대에 적힌 경로를 그대로 쓴다.")
    if gate.get("wrong_candidates"):
        parts.append("이름을 댄 물질이 고른 다섯과 다르다. 시트의 후보 다섯만 쓴다.")
    if gate.get("figure_order"):
        f = gate["figure_order"][0] or {}
        want = f.get("order_the_outline_specifies") or []
        got = f.get("order_in_the_report") or f.get("order_in_report") or []
        missing = [x for x in want if x not in got]
        extra = [x for x in got if x not in want]
        parts.append("그림이 뼈대가 정한 차례와 다르다.")
        if missing:
            parts.append("본문에서 빠진 그림: " + ", ".join(missing)
                         + " — 뼈대가 정한 자리에 넣고 설명 줄도 함께 적는다.")
        if extra:
            parts.append("뼈대에 없는 그림: " + ", ".join(extra))
        if not missing and not extra:
            parts.append("장 수는 맞으니 차례만 뼈대대로 바꾼다: "
                         + ", ".join(want))
    if gate.get("sections_off"):
        parts.append("절 구성이 뼈대와 다르다. 제목을 뼈대 그대로 쓴다:")
        for item in gate["sections_off"][:6]:
            parts.append(f"- {str(item)[:110]}")
    if gate.get("nonsentences"):
        parts.append("`때문이다` 로 끝나는데 그것을 받을 주절이 없는 문장이 있다. "
                     "평서문으로 고쳐 쓴다:")
        for item in gate["nonsentences"]:
            parts.append(f"- {item.get('section','')}: {item.get('sentence','')[:110]}")
    if gate.get("said_again"):
        vals = ", ".join(it["값"] for it in gate["said_again"])
        parts.append(f"표에 적은 값을 본문과 그림 설명이 또 말한다: {vals}. "
                     "표에 남기고, 본문에는 그 값이 무엇을 뜻하는지, 그림 설명에는 "
                     "그림에서 읽히는 것을 적는다. 수를 옮겨 적지 않는다.")
    if gate.get("caption_echo"):
        parts.append("설명이 캡션을 그대로 되풀이한다. 캡션은 무엇인지, 설명은 "
                     "거기서 읽히는 것을 적는다:")
        for it in gate["caption_echo"]:
            parts.append(f"- {it.get('자리','')}: {it.get('설명','')}")
    if gate.get("no_comma"):
        nums = sorted({it["수"] for it in gate["no_comma"]}, key=int)
        fixed = ", ".join(f"{n} -> {int(n):,}" for n in nums)
        parts.append(f"1000 이상인 수에 쉼표를 넣는다. 그림 안에는 쉼표로 "
                     f"찍혀 있어 본문과 어긋난다: {fixed}")
    if gate.get("wrong_step"):
        parts.append("경로 그림 설명이 단계를 잘못 말했다. `두 단계에서` 는 두 개의 "
                     "단계에서 일어난다는 뜻이다. `마지막 단계에서` 로 고친다:")
        for it in gate["wrong_step"]:
            parts.append(f"- {it.get('그림','')} ({it.get('물질','')}): {it.get('설명','')}")
    if gate.get("twin_notes"):
        parts.append("설명 줄이 서로 똑같은 그림이 있다. 다섯 장이 한 장으로 보인다. "
                     "단계 수나 출발물질 종수를 함께 적어 가른다:")
        for item in gate["twin_notes"]:
            parts.append(f"- {', '.join(item.get('쓰인 곳', []))}: "
                         f"{item.get('같은 캡션','')[:70]}")
    if gate.get("unpicked_figures"):
        parts.append("실어 놓고 본문이 한 번도 받지 않은 그림이나 표가 있다. "
                     "캡션만 달려 있으면 독자는 그림을 보고 혼자 알아내야 한다. "
                     "그 그림이나 표에서 무엇이 읽히는지를 본문 문장 하나가 "
                     "번호를 불러 가며 받아라. 캡션을 베끼지 말고 캡션이 하지 "
                     "않는 말을 해라:")
        for item in gate["unpicked_figures"]:
            parts.append(f"- {item.get('무엇','')} (캡션 {item.get('캡션 줄','')}번째 줄)")
    if gate.get("bad_captions"):
        parts.append("캡션이 한 줄 꼴을 어겼다. `Figure N: ` 으로 시작하고 콜론 뒤에 "
                     "무엇을 그린 것인지와 거기서 읽히는 것을 한 줄로 쓴다. "
                     "캡션 아래에 설명 문장을 따로 쓰지 않고, 캡션을 서술어로 맺지 않는다:")
        for item in gate["bad_captions"]:
            parts.append(f"- {item.get('자리','')}: {item.get('왜','')} "
                         f"(지금은 \"{item.get('쓴 것','')[:70]}\")")
    if gate.get("uncaptioned"):
        parts.append("그림 줄 바로 아래에 캡션이 없다. `Figure N: ` 한 줄을 넣는다:")
        for item in gate["uncaptioned"]:
            parts.append(f"- {item.get('그림 줄','')}: 뒤에 "
                         f"\"{item.get('뒤에 온 것','')}\" 가 왔다")
    if gate.get("unreceived"):
        parts.append("그림 캡션 다음에 그 그림을 읽는 문단이 없다. 그림은 "
                     "`그림 → 캡션 → 그 그림을 읽는 문단` 차례로 놓는다. "
                     "문단을 그림 앞에 두거나, 그림 둘을 잇달아 놓거나, "
                     "캡션으로 절을 끝내지 않는다:")
        for item in gate["unreceived"]:
            parts.append(f"- {item.get('캡션','')}: {item.get('왜','')} "
                         f"(뒤에 온 것 \"{item.get('뒤에 온 것','')}\")")
    if gate.get("too_long"):
        for item in gate["too_long"]:
            parts.append(f"본문이 너무 길다. 글월이 {item.get('본문 글자','')}자인데 "
                         f"{item.get('상한','')}자까지다. 확정된 보고서는 "
                         f"{item.get('확정본','')}자였다. 문장을 더 쓰지 말고, "
                         "이미 쓴 문장을 짧게 끊는다. 한 문장이 한 가지만 말한다. "
                         "같은 값을 표와 본문에 두 번 적었다면 본문에서 뺀다.")
    if gate.get("merged"):
        parts.append("문단을 뭉쳐 썼다. 아래 절은 빈 줄로 문단을 갈라 놓는다. "
                     "한 문단이 한 가지를 맡고, 이야기가 바뀌면 문단을 바꾼다:")
        목표2 = paragraph_targets()
        for item in gate["merged"]:
            번호 = str(item.get("절", "")).strip()
            줄 = (f"- {번호}절: 지금 {item.get('문단','')}문단, "
                  f"{item.get('있어야 할 문단','')}문단이어야 한다")
            # 몇 문단이어야 하는지만 말하면 어디서 갈라야 할지 모른다.
            # 문단마다 몇 자를 맡는지 함께 준다.
            칸 = next((v for k, v in 목표2.items()
                       if k.split()[0] == 번호), None)
            if 칸:
                몫 = ", ".join(f"{i}문단 {n:,}자" for i, n in enumerate(칸, 1))
                줄 += (f"\n  문단마다 {몫} 를 맡는다 (공백 뺌)."
                       f" `placement.md` 의 이 절이 문단마다 무엇을 맡는지"
                       f" 적어 두었으니, 그 경계에서 빈 줄로 가른다.")
            parts.append(줄)
    if gate.get("agents_left_out"):
        parts.append("제안한 경로의 1순위 조건에 적힌 시약과 용매를 본문에서 "
                     "빠뜨렸다. 숫자 시트의 `<물질> ASKCOS 상위 3개 조건의 시약, "
                     "용매` 에서 rank 1 의 이름을 그대로 적는다:")
        for item in gate["agents_left_out"]:
            parts.append(f"- {item['물질']}: {', '.join(item['빠뜨린 시약, 용매'])}")
    if gate.get("missing_topics"):
        parts.append("절이 반드시 다뤄야 할 것을 빠뜨렸다:")
        for item in gate["missing_topics"]:
            parts.append(f"- {item['절']}절: {item['빠진 것']}")
    if gate.get("vague_harness"):
        parts.append("하네스를 견주면서 수를 하나도 대지 않았다. 수가 없으면 방향이 "
                     "뒤집혀도 드러나지 않는다. 양쪽 수를 다 적고 나서 견준다:")
        for item in gate["vague_harness"]:
            parts.append(f"- {item['문장']}")
    if gate.get("miscounted"):
        parts.append("경로 그림 설명의 개수가 숫자 시트와 다르다:")
        for item in gate["miscounted"]:
            parts.append(f"- {item['물질']} {item['무엇']}: 설명은 "
                         f"{item['설명이 말한 것']} 라고 했는데 시트는 {item['시트']} "
                         f"다 -> {item['설명']}")
        parts.append("다섯 물질의 개수가 저마다 다르다. 한 벌로 맞추지 말고 "
                     "물질마다 시트에서 읽어 숫자로 쓴다.")
    if gate.get("wrong_sign"):
        parts.append("경로끼리 견준 방향이 뒤집혔다. 숫자 시트의 두 줄을 빼 보고 "
                     "많다·적다를 다시 쓴다:")
        for item in gate["wrong_sign"]:
            parts.append(f"- {item['물질']} {item['축']}: 본문은 "
                         f"{item['본문이 말한 것']} 고 했는데 실제로는 {item['실제']} "
                         f"-> {item['문장']}")
    if gate.get("wrong_revival"):
        parts.append("되살릴 조건 문장의 주어가 틀렸다:")
        for item in gate["wrong_revival"]:
            parts.append(f"- {item['물질']}: {item['왜']} -> {item['문장']}")
        parts.append("뺀 경로가 없는 물질은 그 문장을 아예 쓰지 않는다. 있는 물질은 "
                     "숫자 시트에서 제외됨 이 참인 경로 번호를 주어로 쓴다.")
    if gate.get("over_joined"):
        parts.append("한 문장에 이어 붙인 자리가 셋을 넘는다. 문장을 쪼갠다:")
        for item in gate["over_joined"]:
            parts.append(f"- {item['section']} ({item['이은 횟수']}회): {item['sentence']}")
    if gate.get("many_ands"):
        parts.append("한 문장에 와/과 를 셋 넘게 썼다. 마지막 하나만 와/과 로 잇고 "
                     "앞은 쉼표로 둔다:")
        for item in gate["many_ands"]:
            parts.append(f"- {item['section']}: {item['sentence']}")
    if gate.get("pins_misplaced"):
        parts.append("못 박은 문장이 일러 준 자리에 앉지 않았다. 글자는 맞게 옮겼으나 "
                     "문단이나 문단 안 차례가 다르다. 그 문장이 그 자리에 와야 앞뒤가 "
                     "이어진다. 아래대로 옮긴다:")
        for one in gate["pins_misplaced"][:8]:
            parts.append(f"- `{one['문장']}`\n"
                         f"    앉아야 할 자리: {one['앉아야 할 자리']}\n"
                         f"    지금 앉은 자리: {one['앉은 자리']}")
    if gate.get("missing_pinned"):
        parts.append("뼈대가 글자 그대로 옮기라고 못 박은 문장이 본문에 없다. "
                     "아래 문장을 그대로 넣는다. 한 글자도 바꾸지 않는다:")
        for sentence in gate["missing_pinned"]:
            parts.append(f"- {sentence}")
        parts.append("다른 말로 바꿔 쓰거나 둘로 쪼개지 않는다. 그대로 한 문장이다.")
    if gate.get("split_particles"):
        parts.append("라틴 글자 뒤에 토씨를 띄어 썼다. `DRFP 는` 이 아니라 "
                     "`DRFP는` 이다. 영문 이름과 숫자와 단위 뒤에 오는 토씨는 "
                     "모두 붙여 쓴다. 캡션과 제목과 표 안은 띄어도 된다. 본문 "
                     "문장만 고친다:")
        for item in gate["split_particles"][:10]:
            parts.append(f"- {item['section']}: `{item['쓴 꼴']}` -> "
                         f"`{item['써야 할 꼴']}`")

    if gate.get("draft_cut_off"):
        parts.append("본문이 출력 상한에 걸려 중간에서 끊겼다. 생각을 적는 데 쓴 "
                     "토큰이 많아 본문을 끝까지 쓸 자리가 남지 않았다. **다시 쓸 "
                     "때는 생각을 짧게 하고 본문에 토큰을 써라.** 절마다 무엇을 쓸지 "
                     "따져 보는 대신 자리표와 뼈대가 적어 둔 대로 바로 쓴다. 마지막 "
                     "절과 참고 문헌까지 다 나와야 한다.")

    if gate.get("split_pinned"):
        parts.append("못 박은 줄의 글자는 다 있는데 줄이 쪼개졌거나 다른 줄과 "
                     "붙었다. 아래 줄은 저마다 **본문에서도 한 줄**이어야 한다. "
                     "문단 가운데서 줄을 바꾸지 않고, 두 문단을 한 문단으로 "
                     "붙이지도 않는다. 표의 구분선은 칸 수까지 그대로 맞춘다:")
        for item in gate["split_pinned"]:
            parts.append(f"- {item}")
    if gate.get("length_range"):
        parts.append("절의 본문 글자 수가 뼈대가 정한 범위를 벗어났다. 문장 수를 "
                     "지켰어도 반려다. 길면 설명을 덧붙인 자리를 걷어내고, 짧으면 "
                     "빠뜨린 자리를 찾는다. 줄이려고 자리를 빠뜨리거나 채우려고 "
                     "같은 말을 되풀이하지 않는다:")
        목표 = paragraph_targets()
        for item in gate["length_range"]:
            줄 = (f"- {item['section']}: 지금 {item['chars']}자인데 "
                  f"{item['floor']}~{item['cap']}자여야 한다 ({item['어긋남']})")
            # 어느 문단을 얼마나 고칠지까지 일러 준다. 절 전체의 수만 주면
            # 모델이 조금씩 더듬다 같은 자리를 되풀이한다.
            칸 = 목표.get(item["section"])
            if 칸:
                몫 = ", ".join(f"{i}문단 {n:,}자" for i, n in enumerate(칸, 1))
                줄 += (f"\n  이 절은 문단 {len(칸)}개이고, 문단마다 {몫} 이다"
                       f" (합 {sum(칸):,}자, 공백 뺌). `placement.md` 의 이 절을"
                       f" 다시 보고, 목표에 못 미치는 문단에 그 문단이 맡은"
                       f" 내용을 채운다. 문단을 새로 만들지 않는다.")
            parts.append(줄)
    if gate.get("out_of_order"):
        parts.append("못 박은 문장, 그림 줄, 캡션이 뼈대가 적은 차례와 다르게 놓였다. "
                     "뼈대의 차례대로 다시 놓는다. 그림은 줄과 캡션이 한 덩이다:")
        for item in gate["out_of_order"]:
            parts.append(f"- `{item['먼저 와야 할 것']}` 다음에 "
                         f"`{item['뒤로 밀린 것']}` 이 와야 한다")
    if gate["unverified"]:
        parts.append(f"숫자 시트에 없는 수치: {gate['unverified']}")
        parts.append("그 수치를 지우거나 숫자 시트에 있는 값으로 바꾼다.")
    if gate["reworded"]:
        parts.append("캡션이 숫자 시트와 다르다:")
        for item in gate["reworded"]:
            parts.append(f"- {item['figure']}: 적어야 할 것 \"{item['recorded']}\"")
    if gate["banned"]:
        parts.append(f"쓰지 말라고 한 표현이 들어 있다: {gate['banned']}")
        parts.append("style.md 의 '쓰지 말아야 할 표현' 표에서 그 행의 오른쪽으로 바꾼다.")
        # 이름만 주면 모델이 그 말을 글에서 찾지 못한다. 문장을 함께 보인다.
        for item in gate.get("banned_places", []):
            if item.get("sentence"):
                parts.append(f"- `{item['phrase']}` 가 든 문장: "
                             f"\"{item['sentence']}\"")
    if gate.get("unused_refs"):
        parts.append("참고문헌에 올려 놓고 본문에서 한 번도 대지 않은 글이 있다. "
                     "새 문장을 만들지 말고, 그 절에서 이미 그 이야기를 하는 "
                     "문장에 이름만 넣는다. 어느 절에서 누구를 대는지는 뼈대의 "
                     "머리 규칙 15 에 표로 있다:")
        for item in gate["unused_refs"][:10]:
            parts.append(f"- {item['서지']} -> 본문에 \"{item['본문에 없는 말']}\" 가 없다")
    if gate.get("missing_yields"):
        parts.append("제안한 경로의 단계별 예측 수율이 본문에 없다. "
                     "숫자 시트에서 읽어 그 물질의 덩어리에 적는다:")
        for item in gate["missing_yields"][:10]:
            parts.append(f"- {item['물질']}: {item['빠진 값']}%")
    if gate.get("bad_reasons"):
        parts.append("제안 근거가 숫자 시트와 맞지 않는다. 시트의 why 에 없는 말을 "
                     "하지 말고, 거기 있는 것을 하나도 빠뜨리지 않는다:")
        for item in gate["bad_reasons"][:8]:
            parts.append("- " + "; ".join(f"{k}: {v}" for k, v in item.items()))
    if gate.get("dots"):
        parts.append("가운뎃점이 들어 있다. 쉼표나 '와' 로 바꾼다:")
        for item in gate["dots"][:6]:
            parts.append(f"- {item['line']}행: {item['text']}")
    if gate.get("dashes"):
        parts.append("긴 대시가 들어 있다. 콜론이나 쉼표로 바꾼다:")
        for item in gate["dashes"][:6]:
            parts.append(f"- {item['line']}행: {item['text']}")
    if gate.get("ko_names"):
        parts.append("물질 이름을 영문으로 쓴다:")
        for item in gate["ko_names"][:8]:
            parts.append(f"- {item['written']} 은 {item['should_be']} 로")
    if gate.get("wordy_columns"):
        parts.append("표의 열 이름에 조사와 서술어가 들어갔다. 명사구로 줄인다:")
        for item in gate["wordy_columns"][:6]:
            parts.append(f"- \"{item['column']}\"")
    if gate.get("bad_captions"):
        parts.append("캡션은 `Figure N: ` 으로 시작하는 한 줄이다. 번호 뒤에 "
                     "마침표를 찍지 않고, 아래에 설명 문장을 따로 두지 않으며, "
                     "140자를 넘지 않고, 서술어가 아니라 명사로 맺는다:")
        for item in gate["bad_captions"][:8]:
            parts.append(f"- {item.get('자리','')}: {item.get('왜','')}")
    if gate.get("uncaptioned"):
        parts.append("그림 줄 바로 아래에 `Figure N: ` 캡션이 없는 그림이 있다:")
        for item in gate["uncaptioned"][:8]:
            parts.append(f"- {item.get('그림 줄','')}")
    if gate["missing_sections"]:
        parts.append(f"빠진 절: {gate['missing_sections']}")
    if gate.get("header"):
        h = gate["header"]
        parts.append("제목 아래 머리말 줄이 뼈대와 다르다. 줄이거나 바꾸지 말고 "
                     "뼈대의 줄을 글자 그대로 옮긴다:")
        parts.append(f"- 적어야 할 것: {h['the_template_says']}")
        parts.append(f"- 지금 적힌 것: {h['the_report_says']}")
    if gate.get("echoed"):
        parts.append("같은 문장이 두 절에 그대로 나온다. 뒤에 나온 쪽을 지우거나 "
                     "그 절에서만 할 수 있는 이야기로 바꿔 쓴다:")
        for item in gate["echoed"]:
            parts.append(f"- {item['sections']}: \"{item['sentence'][:60]}…\"")
    if gate.get("twice_in_one"):
        parts.append("한 절 안에서 같은 구절을 두 번 썼다. 뒤에 나온 쪽에서 그 "
                     "구절을 덜어 내고, 앞 문장이 이미 말한 것은 가리키기만 한다. "
                     "같은 이름을 늘어놓는 대신 몇 종인지로 줄여 쓴다:")
        for item in gate["twice_in_one"]:
            parts.append(f"- {item['절']}: \"{item['겹친 토막']}\" 가 "
                         f"\"{item['앞 문장']}…\" 와 \"{item['뒤 문장']}…\" 에 "
                         "둘 다 들어 있다")
    if gate.get("deep_steps"):
        parts.append("단계 번호가 그 후보의 경로 길이를 넘는다. 표 2의 "
                     "최상위 경로 단계 수를 넘는 단계 번호는 쓸 수 없다:")
        for item in gate["deep_steps"]:
            parts.append(f"- {item['candidate']}: {item['step_written']}단계로 적었는데 "
                         f"경로는 {item['route_is_this_long']}단계다")
    if gate.get("copied"):
        parts.append("지시 파일에 적힌 문장을 본문에 그대로 옮겼다. 지시는 무엇을 쓰라는 \n"
                     "말이지 쓸 내용이 아니다. 그 자리에는 숫자나 판단을 적는다:")
        for item in gate["copied"]:
            parts.append(f"- {item['section']}: \"{item['sentence']}\"")
    if gate.get("markers"):
        parts.append("보고서 본문에 남기지 않을 줄이 들어갔다. 그 줄은 전부 "
                     "지운다. '읽음 표시' 는 write_report 의 read_check 칸에만 "
                     "넣는다. 서식의 `<본문>`, `<Figure N>`, `<Table N>` 은 "
                     "자리를 가리키는 표시일 뿐이니, 그 자리에 글을 써 넣으면서 "
                     "표시는 지운다. `</본문>` 같은 닫는 표시는 쓰지 않는다. "
                     "표시를 남기면 그 줄이 문단 하나로 세어져, 못 박은 문장이 "
                     "모두 한 문단씩 밀린 자리에 앉은 것으로 잡힌다.")
    if gate.get("hidden"):
        parts.append("수를 가리키면서 수를 적지 않은 문장이 있다. 숫자 시트에서 "
                     "그 값을 찾아 문장 안에 적는다. 값이 없으면 그 문장을 지운다:")
        for item in gate["hidden"]:
            parts.append(f"- {item['section']}: \"{item['sentence']}\"")
    if gate.get("backwards"):
        parts.append("전체와 부분을 거꾸로 적은 자리가 있다. 앞에 전체를, 뒤에 "
                     "부분을 쓴다:")
        for item in gate["backwards"]:
            parts.append(f"- \"{item['text']}\" — 전체 {item['whole']}, 부분 {item['part']}")
    if gate.get("yield_order"):
        parts.append("단계별 예측 수율을 엉뚱한 단계에 붙였다. 숫자 시트의 "
                     "`<물질> 제안한 경로 N단계의 수율 예측값` 을 단계마다 읽는다. "
                     "값이 있는 단계는 `N단계가 v%` 로 쓰고, 값이 null 인 단계는 "
                     "`N단계가 학습 범위 밖이라 값을 쓰지 못했다` 로 쓴다. "
                     "값이 없는 단계 때문에 뒤 단계의 번호를 앞으로 당기지 않는다:")
        for item in gate["yield_order"][:8]:
            parts.append(f"- {item['물질']}: {item['왜']}")
    if gate.get("caveat_misplaced"):
        parts.append("숫자 시트의 추천 경로 `caveats` 가 본문에 없거나, 제안하지 "
                     "않은 경로의 일로 적혔다. caveat 는 제안한 경로의 주의 사항이다. "
                     "그 시약이나 단가 이야기는 제안한 Route 를 주어로 써서 적고, "
                     "뺀 경로의 이야기와 섞지 않는다:")
        for item in gate["caveat_misplaced"][:8]:
            parts.append(f"- {item['물질']}: {item['왜']}")
    if gate.get("thrice_said"):
        parts.append("한 물질의 4절 덩어리에서 같은 수(`N단계`, `N건`, `N종`)를 "
                     "세 번 이상 말했다. 두 번까지만 말한다. 되풀이되는 문장은 "
                     "합치거나 지우고, 같은 숫자를 다시 쓰지 않는다:")
        for item in gate["thrice_said"][:8]:
            parts.append(f"- {item['물질']}: `{item['토큰']}` {item['횟수']}회")
    if gate.get("required_missing"):
        parts.append("본문이 꼭 지녀야 할 숫자가 빠졌다. 숫자 시트의 그 값을 그대로 "
                     "옮겨 해당 절에 적는다. 쉼표는 천 단위마다 붙인다:")
        for item in gate["required_missing"][:10]:
            parts.append(f"- {item['항목']}: {item.get('값', '')} ({item['왜']})")
    if gate.get("priced_axis"):
        parts.append("4절이 `단가가 잡힌 수` 를 경로를 견주는 말로 썼다. 단가가 "
                     "잡혔는지는 자료가 있고 없고의 문제지 경로의 좋고 나쁨이 "
                     "아니다. 그 말을 지우고 견주는 말은 단계 수, 출발물질 수, "
                     "변이원성 양성 건수로만 한다:")
        for item in gate["priced_axis"][:6]:
            parts.append(f"- {item['문장']}")
    if gate.get("gate3_divider"):
        parts.append("5절이 관문 3 을 경로를 가른 것처럼 썼다. 관문 3 은 467개를 "
                     "모두 통과시켜 아무것도 가르지 않았다. 5절에서 관문 3 을 "
                     "원인으로 말하지 않는다. 실제로 가른 관문의 이름과 수를 쓴다:")
        for item in gate["gate3_divider"][:6]:
            parts.append(f"- {item['문장']}")
    if gate.get("pyo_called"):
        parts.append("표를 `표 N` 으로 가리켰다. 표를 가리킬 때는 `Table N` 으로 쓴다:")
        for item in gate["pyo_called"][:6]:
            parts.append(f"- {item['line']}행: ...{item['text']} -> {item['should_be']}")
    if gate.get("abstract_no_total"):
        parts.append("초록에 거르기를 시작한 경로 수 8,900 이 없다. 첫 문장을 "
                     "`모델이 제시한 경로를 모두 수집해 8,900개에서 출발해, 경로당 "
                     "계산 비용이 싼 선별부터 차례로 걸렀다.` 꼴로 쓰고, 둘째 문장에 "
                     "물질마다 몇 개에서 몇 개로 줄었는지를 두 수로 적어라:")
        for item in gate["abstract_no_total"][:2]:
            parts.append(f"- 지금 초록: {item['초록']}")
    if gate.get("search_count_misused"):
        parts.append("`선별을 지난 경로` 를 말하면서 3절의 탐색 경로 수(82, 4,882)를 "
                     "붙였다. 그 둘은 AiZynthFinder 가 찾은 경로 수다. 선별을 지난 "
                     "경로는 다섯 물질을 통틀어 467개이고 물질마다 몇 개인지는 숫자 "
                     "시트에 없다. 그 문장에서 수를 빼라:")
        for item in gate["search_count_misused"][:6]:
            parts.append(f"- {item['문장']}")
    if gate.get("caption_above"):
        parts.append("표 캡션이 표 위에 왔다. 표를 먼저 쓰고 그 다음 줄에 캡션을 "
                     "쓴다. 그림은 그림 아래에 캡션이다:")
        for item in gate["caption_above"][:6]:
            parts.append(f"- {item['line']}행: {item['캡션']}")
    if gate.get("alien_axis"):
        parts.append("뺀 경로를 되살리는 문장이 그 물질에 없는 축을 들었다. 그 경로의 "
                     "`제외 사유` 에 있는 축만 쓴다. 조건으로만 뺀 경로에 변이원성을 "
                     "붙이지 마라:")
        for item in gate["alien_axis"][:6]:
            parts.append(f"- {item['물질']} (시트의 축: {item['시트의 축']}): {item['문장']}")
    if gate.get("missing_phrase"):
        parts.append("7절 소절에서 반드시 쓰라고 한 말이 빠졌다. 문장 수 상한 안에서 "
                     "다른 문장을 줄이고 이것을 넣어라:")
        for item in gate["missing_phrase"][:4]:
            parts.append(f"- {item['소절']} 에 `{item['빠진 말']}` 이 없다 "
                         f"({item['무엇']})")
    if gate.get("announced_tables"):
        parts.append("`Table N 은 ... 을 보여 준다` 꼴로 표를 받았다. 그 꼴은 표가 이미 "
                     "말하는 것을 한 번 더 말한다. 표를 가리키는 문장 자체가 금지는 "
                     "아니다. 금지는 이 꼴이다. 그 값으로 무엇이 갈렸는지, 또는 그 표가 "
                     "무엇까지만 담는지를 쓰는 문장으로 바꿔라:")
        for item in gate["announced_tables"][:4]:
            parts.append(f"- {item['문장']}")
    if gate.get("forbidden_axis"):
        parts.append("4절 비교 자리가 허락되지 않은 축을 끌어왔다. 비교해도 되는 축은 "
                     "단계 수, 출발물질 수, 변이원성 양성 건수 셋뿐이다. `단가가 잡힌 수` "
                     "로는 비교하지 않는다. 그 축을 빼고, 셋 안에서 다른 것이 없으면 "
                     "`목록 안에서 다른 것이 없었다` 한 문장으로 끝내라:")
        for item in gate["forbidden_axis"][:4]:
            parts.append(f"- {item['물질']}: {item['문장']}")
    if gate.get("glued_counter"):
        parts.append("수를 세는 말 앞에 숫자를 붙여 썼다. `2건수` 가 아니라 `두 건수` 다. "
                     "여기서 `두` 는 세어 본 값이 아니라 앞에 말한 두 가지를 가리키는 "
                     "말이라 숫자로 적지 않는다:")
        for item in gate["glued_counter"][:4]:
            parts.append(f"- {item['쓴 말']}: {item['문장']}")
    if gate.get("wrong_version"):
        parts.append("본문이 댄 도구 버전이 시트와 다르다. 우리가 돌린 버전은 Table 1 에 "
                     "적힌 값뿐이다. 참고문헌 제목에 든 수를 버전으로 돌려 쓰지 마라 — "
                     "그 꼴은 문헌을 가리킬 때만 쓴다:")
        for item in gate["wrong_version"][:4]:
            parts.append(f"- {item['도구']}: 본문 {item['본문']}, 시트 {item['시트']}")
    if gate.get("named_authors"):
        parts.append("본문이 문헌을 사람 이름으로 불렀다. 번호로만 가리켜라. "
                     "`Ishida[2]` 가 아니라 `선행 연구[2]` 나 그 글이 한 일을 적는다:")
        for item in gate["named_authors"][:6]:
            parts.append(f"- {item['이름']}: {item['문장']}")
    if gate.get("t3_numbers"):
        parts.append("Table 4 칸에 수가 들어갔다. 이 절은 그 수를 본문에서 이미 쓰므로 "
                     "표에 또 적으면 표값 되풀이로 반려다. 표를 지우지 말고 칸에서 수만 "
                     "빼라:")
        for item in gate["t3_numbers"][:4]:
            parts.append(f"- {item['행']}")
    if gate.get("counts_off_slot"):
        parts.append("축별 제외 건수를 4절 윤곽에 적었다. 그 집계는 이 절 **마지막 두 "
                     "문장**의 것이다. 윤곽 둘째 문장은 빠진 것들이 독성과 조건 두 축에 "
                     "걸렸다는 것만 쓰고 건수는 적지 마라:")
        for item in gate["counts_off_slot"][:4]:
            parts.append(f"- {item['몇 번째 문장']}번째 문장: {item['문장']}")
    if gate.get("dead_keys"):
        parts.append("검사기가 시트에서 찾는 말이 시트에 없다. 이것은 보고서의 흠이 "
                     "아니라 검사기의 흠이므로, 보고서를 고치지 말고 사용자에게 알려라:")
        for item in gate["dead_keys"][:4]:
            parts.append(f"- {item['찾던 것']}: {item['왜']}")
    if gate.get("table_missing"):
        parts.append("표 캡션은 있는데 그 위에 표가 없다. `|` 로 된 줄을 캡션 바로 위에 "
                     "넣어라. Table 4 은 `모델 한계` 절에서 각 행에 모델 이름과 걸린 곳과 "
                     "근거를 **말로만** 적는다. 칸에 수를 적지 마라 — 이 절은 그 수를 "
                     "본문에서 이미 쓰므로, 표에 또 적으면 표값 되풀이로 반려다. "
                     "표를 지우지 말고 수를 빼라:")
        for item in gate["table_missing"][:4]:
            parts.append(f"- {item['표']}: {item['왜']}")
    if gate.get("long_blocks"):
        parts.append("4절 물질 덩어리가 열두 문장을 넘었다. 필수 자리를 다 쓰고 할 말이 "
                     "없으면 거기서 끝낸다. 수를 채우려고 앞에서 한 말을 다른 말로 다시 "
                     "쓰지 마라. 넘은 덩어리에서 되풀이된 문장을 지워 열둘 안으로 맞춰라:")
        for item in gate["long_blocks"][:5]:
            parts.append(f"- {item['물질']}: {item['문장 수']}문장")
    if gate.get("stray_counts"):
        parts.append("축별 제외 건수를 3절에 적었다. 그 집계는 4절 마지막 두 문장의 "
                     "것이다. 3절에서는 그 수를 빼고 어느 시약이 왜 위험한지만 밝혀라. "
                     "두 축에 같이 걸린 경로의 단서도 4절에서만 쓴다:")
        for item in gate["stray_counts"][:4]:
            parts.append(f"- {item['쓴 수']}: {item['문장']}")
    if gate.get("wrong_axis_citation"):
        parts.append("ICH Q3C 를 단가 축에 붙였다. Q3C 는 잔류용매를 1급·2급·3급으로 "
                     "가른 분류이지 값과는 상관이 없다. 그 분류는 용매 등급 문장에서 "
                     "대고, 단가 문장에서는 문헌을 빼라:")
        for item in gate["wrong_axis_citation"][:4]:
            parts.append(f"- {item['붙은 축']}: {item['문장']}")
    if gate.get("twin_sentences"):
        parts.append("한 덩어리나 한 절 안에서 같은 문장을 글자까지 같게 두 번 썼다. "
                     "뒤의 것을 지워라. 자리를 메우려고 앞 문장을 옮겨 적지 마라:")
        for item in gate["twin_sentences"][:4]:
            parts.append(f"- {item['어디']}: {item['문장']}")
    if gate.get("lost_last_slot"):
        parts.append("4절 물질 덩어리에서 마지막 자리가 비었다. 뺀 경로가 있는 물질은 "
                     "무엇이 풀리면 그 경로를 다시 볼 수 있는지를 **덩어리의 마지막 "
                     "문장**으로 쓴다. 그 자리에 앞에서 이미 쓴 단가나 5절에서 할 판단을 "
                     "붙이지 마라:")
        for item in gate["lost_last_slot"][:5]:
            parts.append(f"- {item['물질']}: {item['왜']}")
    if gate.get("invented_reason"):
        parts.append("7.3 이 물성값 없는 까닭을 지어냈다. 숫자 시트에는 조회에서 빠진 "
                     "시약·용매의 까닭이 없다. `자료가 만들어진 뒤에 쓰인 약이라` 는 후보 "
                     "약 3종을 판단하지 못한 까닭이지 이쪽 까닭이 아니다. "
                     "`나머지는 물성값이 없다` 에서 끊어라:")
        for item in gate["invented_reason"][:4]:
            parts.append(f"- {item['문장']}")
    if gate.get("fig14_atoms"):
        parts.append("7.4 가 Figure 14 로 받으면서 그림에 없는 원자를 들었다. "
                     "H14, C10, C4 와 그 거리는 우리가 따로 잰 값이라 Figure 14 에 "
                     "없다. Figure 14 에 인쇄된 것은 `Discovery Studio 가 그림에 띄운 "
                     "거리` 뿐이다. 이웃 원자를 말한 문장에서 Figure 14 를 빼라:")
        for item in gate["fig14_atoms"][:4]:
            parts.append(f"- {item['문장']}")
    if gate.get("geurim_called"):
        parts.append("그림을 `그림 N` 으로 가리켰다. 캡션에서도 본문에서도 그림은 "
                     "`Figure N` 으로 쓴다:")
        for item in gate["geurim_called"][:6]:
            parts.append(f"- {item['line']}행: ...{item['text']} -> {item['should_be']}")
    if gate.get("sub_over_cap"):
        parts.append("7절 소절이 정해진 문장 수를 넘었다. 7.1 은 3문장, 7.2 는 "
                     "많아도 6문장, 7.3 은 많아도 6문장, 7.4 는 3문장이다. "
                     "7.3 은 표와 캡션 아래에 문장을 두지 않는다. "
                     "넘은 만큼 문장을 지워라:")
        for item in gate["sub_over_cap"][:6]:
            parts.append(f"- {item['소절']}: {item['실제']}문장 (상한 {item['상한']})")
    if gate.get("twice_said"):
        parts.append("한 물질 덩어리 안에서 같은 수를 두 번 적었다. 뒤에 적은 것을 "
                     "지우고 다른 것으로 견줘라:")
        for item in gate["twice_said"][:6]:
            parts.append(f"- {item['후보']}: {item['수']} -> {item['문장']}")
    if gate.get("t6_rows"):
        # `액체는 빼라` 고만 적었더니 모델이 dichloromethane 줄을 통째로 지워
        # 표가 다섯 줄이 됐다. 그 줄은 남기고 상태 칸만 고치는 것이라고 적는다.
        parts.append("Table 7 은 여섯 줄이다 — toluene 의 `끓어 날아감` 1 줄, "
                     "고체 4 줄, dichloromethane 1 줄. **dichloromethane 줄은 "
                     "지우지 말고 상태 칸을 `끓는점에 가장 가까움` 으로 적어라.** "
                     "`액체` 나 `판단 못 함` 이라고 적힌 칸이 있으면 그 칸을 "
                     "고치는 것이지 줄을 빼는 것이 아니다. 아래 행을 고쳐라:")
        for item in gate["t6_rows"][:6]:
            parts.append(f"- {item['행']}")
    if gate.get("coverage_flipped"):
        parts.append("조회한 수와 물성값이 있는 수의 크기를 뒤집어 썼다. 조회한 "
                     "것의 절반을 넘게 찾았다:")
        for item in gate["coverage_flipped"][:6]:
            parts.append(f"- {item['문장']}")
    if gate.get("route_zero"):
        parts.append("경로 번호를 0부터 세어 적었다. 본문은 후보 1~후보 3 으로 부른다:")
        for item in gate["route_zero"][:6]:
            parts.append(f"- {item['line']}행: {item['text']}")
    if gate.get("s1_total"):
        parts.append("1절에 전체 경로 수를 숫자로 적었다. 그 수는 2절과 3절의 것이다:")
        for item in gate["s1_total"][:6]:
            parts.append(f"- {item['문장']}")
    if gate.get("caption_restated"):
        parts.append("캡션을 다시 쓴 문장이 있다. 표나 그림을 받는 문장에는 거기서 "
                     "무엇이 읽히는지를 써라:")
        for item in gate["caption_restated"][:6]:
            parts.append(f"- {item['line']}행: {item['문장']}")
    if gate.get("table_numbers"):
        parts.append(f"표 번호가 1부터 차례로 나오지 않는다. 지금 순서: "
                     f"{gate['table_numbers']}. 등장 순서대로 1부터 다시 매긴다.")
    parts.append("\n걸리지 않은 절은 글자 하나도 바꾸지 않는다. "
                 "숫자, ChEMBL ID, 표, 그림 경로, 캡션, 절 제목은 그대로 둔다.")
    return "\n".join(parts)


def calls_leaked_as_text(content: str) -> list[dict]:
    """도구 호출이 진짜 호출이 아니라 글자 그대로 새어 나온 것을 풀어 낸다.

    solar-pro-4 가 보고서를 다 써 놓고 도구 호출을 본문에 글자로 뱉은 적이 있다.
    `<|tool_call:start|>write_report<|tool_arg:start|>markdown<|tool_arg:value|>`
    로 시작해 보고서 전체와 read_check 까지 그 안에 들어 있었다. 보고서는 멀쩡한데
    껍데기 때문에 통째로 반려됐다. 껍데기를 벗겨 진짜 호출과 같은 꼴로 만든다.
    """
    if "<|tool_call:start|>" not in content:
        return []
    out = []
    for chunk in content.split("<|tool_call:start|>")[1:]:
        name = chunk.split("<|tool_arg:start|>", 1)[0]
        name = name.strip().splitlines()[0].strip() if name.strip() else ""
        if not name:
            continue
        args = {}
        for piece in chunk.split("<|tool_arg:start|>")[1:]:
            if "<|tool_arg:value|>" not in piece:
                continue
            key, value = piece.split("<|tool_arg:value|>", 1)
            # 끝 표시는 있을 수도 없을 수도 있다. 마지막 인자는 잘려 오기도 한다.
            for mark in ("<|tool_arg:end|>", "<|tool_call:end|>"):
                value = value.split(mark, 1)[0]
            args[key.strip()] = value
        if not args:
            continue
        # read_check 는 목록 꼴 문자열로 온다. 진짜 호출과 같게 맞춘다.
        if "read_check" in args:
            try:
                args["read_check"] = json.loads(args["read_check"])
            except json.JSONDecodeError:
                args["read_check"] = re.findall(r"[A-Z]+-[A-Z0-9]+",
                                                args["read_check"])
        out.append({"function": {"name": name,
                                 "arguments": json.dumps(args,
                                                         ensure_ascii=False)}})
    return out


# 한 판이 20분을 훌쩍 넘기는 일이 있다. 그동안 밖에서는 멈춘 것인지 도는 것인지
# 알 길이 없었다. 출력을 파이프로 받으면 버퍼에 고여 끝날 때까지 한 줄도 안
# 나오기 때문이다. 그래서 턴마다 상태를 따로 적는다. 사람이 보든 다른 스크립트가
# 보든 같은 파일을 읽는다.
# 한도(429)에 걸렸을 때 기다리는 법. 기다리는 시간보다 **못 받는 것**이 비싸다.
# 덩이 하나를 못 받으면 그 바퀴가 통째로 헛돌기 때문이다. 그래서 넉넉히 기다리되,
# 기다리는 동안 다른 덩이는 계속 간다(병렬이라 한 덩이가 서 있어도 나머지는 진행).
# 공급자가 Retry-After 로 일러 주면 그것을 따르고, 없으면 60초에서 시작해 늘린다.
WAIT_FIRST_SECONDS = 60
WAIT_CAP_SECONDS = 300

SLOW_AFTER_SECONDS = 20 * 60


def note_progress(output_path: pathlib_Path, **fields) -> None:
    """지금 어디쯤인지를 `<판>.progress.json` 에 적는다. 실패해도 생성을 막지 않는다."""
    try:
        where = output_path.with_name(output_path.stem + ".progress.json")
        fields["적은 때"] = time.strftime("%Y-%m-%d %H:%M:%S")
        where.write_text(json.dumps(fields, ensure_ascii=False, indent=1) + "\n",
                         encoding="utf-8")
    except OSError:
        pass


# ───────── 절마다 따로 쓰는 모드 ─────────
#
# 한 호출이 한 덩이를 맡는다. 소절은 되도록 부모 절과 한 덩이다 — 5.1 은 5절과
# 함께 써야 서로 겹치거나 빠지지 않는다.
#
# 7절만 둘로 쪼갠다. 뼈대가 7절에 356줄을 쓰고 소절이 넷이라, 한 덩이로 보내면
# 모델이 지시를 따지다 토큰을 다 쓰고 **절을 통째로 내지 않는다.** 실제로 그랬다 —
# 13판은 고쳐쓰기에서, 14판은 첫 판부터 7절이 0자였다. 같은 356줄이라도 4절은
# 소절이 없어 3,100자를 냈으니, 긴 것 자체가 아니라 소절이 겹겹인 것이 걸린다.
# 7.1~7.2 와 7.3~7.4 는 서로 다른 도구를 말해 겹칠 거리가 없다.
SECTION_GROUPS = (
    ("0. Abstract", ("0 Abstract",)),
    ("1. Introduction", ("1 Introduction",)),
    ("2. Tools and Benchmarks", ("2 Tools and Benchmarks",)),
    ("3. Materials and Methods", ("3 Materials and Methods",)),
    ("4. Results", ("4 Results",)),
    ("5. Discussion", ("5 Discussion", "5.1")),
    ("6. Conclusion", ("6 Conclusion",)),
    ("7. Additional Analysis", ("7 Additional Analysis", "7.1", "7.2")),
    ("7.3~7.4", ("7.3", "7.4")),
    ("8. References", ("8 References", "참고한 저장소")),
)

# 절 전체를 탓하는 게이트(글자 수, 금지어)는 어느 소절 탓인지 말하지 않는다.
# 7절을 두 덩이로 쪼갰으므로, 그런 흠은 두 덩이가 다 들어야 한다. 한쪽만 고치면
# 나머지가 흠을 안은 채 `clean` 으로 넘어간다.
ALSO_BLAMED_BY = {
    "7.3~7.4": ("7 Additional Analysis",),
}

WRITE_SECTION_TOOL = [t for t in TOOLS
                      if t["function"]["name"] == "write_section"]


def build_messages_one_group(heading: str, members: tuple) -> list[dict]:
    """한 덩이를 쓰라고 이르는 메시지. 참고 문서는 미리 다 넣는다.

    도구로 파일을 열게 하면 절마다 왕복이 대여섯 번 더 붙는다. 참고 문서를 다
    넣어도 들어가는 토큰이 70,000개 남짓이고 맥락은 512,000개라 넉넉하다. 실제로
    한 판에서 가장 많이 들어간 호출도 맥락의 20%였다.
    """
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    parts = ["아래는 보고서를 쓰는 데 필요한 참고 문서 전부다. "
             "이 문서들 바깥의 정보를 쓰지 않는다."]
    for title, path in REFERENCES:
        parts.append(f"\n\n===== {title} ({path.relative_to(ROOT).as_posix()}) =====\n")
        parts.append(path.read_text(encoding="utf-8"))

    others = [h for h, _ in SECTION_GROUPS if h != heading]
    def _제목(m: str) -> str:
        깊은 = m[0].isdigit() and "." in m.split()[0]
        return f"`{'###' if 깊은 else '##'} {m}`"

    inside = "".join(f"\n- {_제목(m)}" for m in members)
    # 다른 묶음을 묶음 이름으로만 적으면 모델이 그것이 어느 제목인지 모른다.
    # `7.3~7.4` 라고만 적었더니 7절을 맡은 호출이 7.3 과 7.4 까지 써서 그 둘이
    # 보고서에 두 번씩 들어갔다. 그래서 제목을 그대로 나열한다.
    남의제목 = "\n".join(
        f"- {_제목(m)}" for h, ms in SECTION_GROUPS if h != heading for m in ms)
    parts.append(f"""

===== 이번에 쓸 것 =====

**`{heading}` 한 덩이만 쓴다.** 그 덩이에 드는 제목은 이것뿐이다:{inside}

나머지 절은 다른 호출에서 따로 쓴다. 여기서는 쓰지 마라. 한 글자도 내지 마라.
**아래 제목 가운데 하나라도 네 글에 나오면 반려다:**
{남의제목}

- 보고서 제목 줄(`# ...`)과 이름 줄은 쓰지 않는다. 그것은 따로 붙인다.
- 위에 적힌 **첫 제목 줄부터** 시작해서, 맡은 덩이가 끝나는 데서 멈춘다.
  `###` 로 시작하는 덩이면 `##` 절 제목을 쓰지 않는다. 그 절의 머리말은 다른
  호출이 이미 썼다.
- 다른 절을 가리키며 "뒤에서 다룬다" 같은 말을 쓰지 않는다. 읽는 사람에게는
  모든 절이 한 보고서로 붙어 보인다.
- 이 덩이에 그림이나 표가 있으면 뼈대가 적은 그대로 옮겨 적는다.
- 글자 수와 문장 수 범위는 뼈대가 이 절에 적어 둔 값을 지킨다.
- 다 썼으면 write_section 도구로 낸다. 대화 본문에 쓰지 않는다.
""")
    return [{"role": "system", "content": skill},
            {"role": "user", "content": "".join(parts)}]


# 그 바퀴에 한도를 만났는지. 만났으면 다음 바퀴는 더 적게 보낸다. 기다리는 것보다
# 안 걸리는 것이 낫기 때문이다.
hit_the_limit = threading.Event()


def ask_for_one_group(heading, members, key, args, extra_note=None) -> dict:
    """한 덩이를 받아 온다. 돌려주는 것은 글과 그 호출이 어땠는지다."""
    messages = build_messages_one_group(heading, members)
    if extra_note:
        messages.append({"role": "user", "content": extra_note})
    # 한도(429)에 걸리면 기다렸다 다시 보낸다. 덩이를 한꺼번에 보내면 공급자가
    # 받아 주는 수를 넘기 쉽고, 그때 그 덩이는 글을 못 받는다. 지난 글은 지켜지지만
    # 그 고쳐쓰기 바퀴는 헛돈다. 9판에서 두 바퀴가 그렇게 날아갔다.
    response = None
    for attempt in range(4):
        try:
            response = call_solar(messages, key, args.temperature, args.timeout,
                                  WRITE_SECTION_TOOL, args.reasoning,
                                  args.max_tokens, args.model)
            break
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")[:400]
            retryable = error.code == 429 or 500 <= error.code < 600
            if retryable and attempt < 3:
                wait = (error.headers.get("Retry-After") if error.headers else None)
                try:
                    naps = min(float(wait), WAIT_CAP_SECONDS)
                except (TypeError, ValueError):
                    naps = min(WAIT_FIRST_SECONDS * (2 ** attempt), WAIT_CAP_SECONDS)
                if error.code == 429:
                    hit_the_limit.set()
                print(f"  [{heading}] HTTP {error.code}, {naps:.0f}초 기다렸다 "
                      f"다시 보낸다 ({attempt + 1}/3)", flush=True)
                time.sleep(naps)
                continue
            return {"heading": heading, "markdown": "", "finish": None,
                    "error": f"HTTP {error.code}: {body}", "usage": {}}
    if response is None:
        return {"heading": heading, "markdown": "", "finish": None,
                "error": "답을 못 받았다", "usage": {}}

    choice = response["choices"][0]
    usage = response.get("usage") or {}
    message = choice["message"]
    calls = message.get("tool_calls") or calls_leaked_as_text(
        message.get("content") or "")
    text = ""
    for call in calls:
        if call["function"]["name"] != "write_section":
            continue
        try:
            text = json.loads(call["function"]["arguments"]).get("markdown") or ""
        except json.JSONDecodeError:
            text = ""
        break
    if not text:
        # 도구를 안 부르고 본문으로 답한 경우. 제목 줄로 시작하면 받아 준다.
        spoken, _ = strip_fence((message.get("content") or "").strip())
        if spoken.lstrip().startswith("#"):
            text = spoken
    return {"heading": heading, "markdown": text.strip(),
            "finish": choice.get("finish_reason"), "usage": usage,
            "error": None if text else "절을 내지 않았다"}


def assemble(pieces: dict, titles) -> str:
    """받은 덩이들을 보고서 하나로 붙인다. 제목 줄과 이름 줄은 여기서 붙인다.

    머리말을 모델에게 맡기지 않는 이유는, 그것이 고정된 두 줄이고 절마다 따로
    쓰는 판에서는 어느 호출이 그것을 맡는지가 애매해지기 때문이다.
    """
    head = ["# 의약품 5종의 합성 경로 예측과 경로 선정", "",
            "AI신약학과 20251266 최예빈", ""]
    body = []
    for heading, _ in SECTION_GROUPS:
        chunk = (pieces.get(heading) or "").strip()
        if chunk:
            body.append(chunk)
    return "\n".join(head) + "\n\n".join(body) + "\n"




def headings_the_gate_blames(gate: dict) -> list:
    """검사기가 걸고 넘어진 덩이의 이름. 절 이름이 안 붙은 흠은 모두에게 돌린다.

    고쳐쓰기가 쓰는 잣대와 같아야 한다. 다르면 `clean` 이라 적어 둔 덩이를 다음
    판이 가져다 썼는데 실은 걸려 있던 덩이가 된다.
    """
    if gate["verdict"].get("passed"):
        return []
    complaint = revision_request(gate)
    blamed, nameless = [], True
    for heading, members in SECTION_GROUPS:
        듣는이름 = tuple(members) + ALSO_BLAMED_BY.get(heading, ())
        if any(m in line for line in complaint.splitlines() for m in 듣는이름):
            blamed.append(heading)
            nameless = False
    return [h for h, _ in SECTION_GROUPS] if nameless else blamed

def whole_so_far(report: str, mine: str) -> str:
    """지금까지 모인 보고서 전체를 보여 주는 말. 겹침과 어긋남을 막으려는 것이다.

    절마다 따로 쓰면 서로가 무엇을 썼는지 모른다. 그래서 같은 문장이 두 절에 나고,
    참고 문헌 절이 본문에서 무엇을 인용했는지 모른 채 목록을 적는다. 첫 판에서
    스물여덟 게이트가 걸렸고 그 가운데 여럿이 이 모양이었다. 맥락은 한 호출에
    20%쯤만 차므로 전체를 넣어도 넉넉하다.
    """
    return ("아래는 다른 절들이 쓴 글까지 합쳐 지금까지 모인 보고서 전체다. "
            f"**네가 고칠 것은 `{mine}` 덩이뿐이다.** 나머지는 고치지 말고, "
            "다만 네 덩이가 다른 절과 같은 문장을 쓰지 않았는지, 다른 절이 쓴 수와 "
            "어긋나지 않는지, 본문이 인용한 것과 참고 문헌이 맞는지를 보는 데 "
            "쓴다.\n\n===== 지금까지 모인 보고서 =====\n\n" + report)

def run_sections_mode(key, args):
    """덩이마다 따로, 그리고 한꺼번에 보낸다."""
    import concurrent.futures

    begun = time.monotonic()
    usage_total = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    pieces: dict[str, str] = {}
    trace = []
    cut_off_anywhere = False

    def gather(jobs, round_name):
        nonlocal cut_off_anywhere
        done_count = 0
        got_something = False
        hit_the_limit.clear()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.at_once) as pool:
            futures = {pool.submit(ask_for_one_group, heading, members, key,
                                   args, note): heading
                       for heading, members, note in jobs}
            for future in concurrent.futures.as_completed(futures):
                got = future.result()
                done_count += 1
                for k in usage_total:
                    usage_total[k] += (got["usage"] or {}).get(k, 0) or 0
                if got["finish"] == "length":
                    cut_off_anywhere = True
                if got["markdown"]:
                    pieces[got["heading"]] = got["markdown"]
                    got_something = True
                chars = len(re.sub(r"\s+", "", got["markdown"]))
                print(f"  [{round_name} {done_count}/{len(jobs)}] "
                      f"{got['heading']}: {chars:,}자, "
                      f"나온 토큰 {(got['usage'] or {}).get('completion_tokens', 0):,}"
                      + (f"  ← {got['error']}" if got["error"] else "")
                      + ("  ← 출력 상한을 다 썼다" if got["finish"] == "length" else ""),
                      flush=True)
                trace.append({"round": round_name, "heading": got["heading"],
                              "chars": chars, "finish": got["finish"],
                              "error": got["error"],
                              "usage": got["usage"]})
                note_progress(args.output, 단계=f"{round_name}: {done_count}/{len(jobs)} 덩이",
                              흐른초=round(time.monotonic() - begun),
                              고쳐쓰기=0 if round_name == "첫 판" else 1,
                              본문글자=sum(len(v) for v in pieces.values()))
        if hit_the_limit.is_set() and args.at_once > 1:
            args.at_once -= 1
            print(f"  한도를 만났다. 다음 바퀴는 한 번에 {args.at_once}개만 보낸다.",
                  flush=True)
        return got_something

    first = [(h, m, None) for h, m in SECTION_GROUPS]
    if args.reuse:
        kept = pathlib_Path(args.reuse)
        if not kept.exists():
            kept = args.output.parent / f"{args.reuse}.pieces.json"
        if kept.exists():
            saved = json.loads(kept.read_text(encoding="utf-8"))
            clean = set(saved.get("clean") or [])
            for heading, text in (saved.get("pieces") or {}).items():
                if heading in clean and text:
                    pieces[heading] = text
            first = [(h, m, None) for h, m in SECTION_GROUPS if h not in clean]
            print(f"지난 판 {kept.name} 에서 깨끗한 덩이 {len(clean)}개를 가져다 쓴다. "
                  f"새로 쓸 덩이는 {len(first)}개다.", flush=True)
            for h in sorted(clean):
                print(f"  그대로 쓴다: {h}", flush=True)
        else:
            print(f"가져올 판을 못 찾았다: {args.reuse}. 아홉 덩이를 다 쓴다.",
                  flush=True)

    print(f"덩이 {len(first)}개를 한 번에 {args.at_once}개씩 보낸다", flush=True)
    if first:
        gather(first, "첫 판")

    report = assemble(pieces, None)
    args.output.write_text(report, encoding="utf-8")
    gate = gate_report(args.output, "length" if cut_off_anywhere else "stop")

    revisions, empty_rounds = 0, 0
    while not gate["verdict"].get("passed") and revisions < MAX_REVISIONS:
        revisions += 1
        # 걸린 것이 어느 절 이야기인지 가려, 그 덩이만 다시 쓰게 한다. 절 이름이
        # 안 붙은 흠은 보고서 전체를 보는 것이므로 모든 덩이에 함께 붙인다.
        complaint = revision_request(gate)
        wanted = []
        for heading, members in SECTION_GROUPS:
            # 절 이름을 통째로 맞댄다. 앞의 수만 떼어 맞대면 `0 Abstract` 가
            # `0` 으로 줄어 숫자 0 이 든 아무 줄에나 걸려, 아홉 덩이가 모두
            # 걸린 것으로 나왔다. 그래서 첫 고쳐쓰기부터 전부를 다시 썼다.
            mine = [line for line in complaint.splitlines()
                    if any(m in line for m in members)]
            if mine:
                wanted.append((heading, members,
                               "지난번에 네가 쓴 이 덩이가 검사기에 걸렸다. "
                               "같은 덩이를 처음부터 다시 쓴다. 걸린 것은 이렇다:\n\n"
                               + "\n".join(mine)
                               + "\n\n지난번 네 글은 이랬다:\n\n"
                               + (pieces.get(heading) or "")
                               + "\n\n" + whole_so_far(report, heading)))
        전부_다시 = not wanted
        if 전부_다시:
            # 어느 묶음인지 가릴 수 없는 흠이다. 가장 긴 묶음부터 다시 본다.
            wanted = [(h, m, "검사기가 보고서 전체를 보고 아래를 걸었다. 네 묶음에 "
                             "해당하는 것이 있으면 고쳐 다시 쓴다:\n\n" + complaint
                             + "\n\n지난번 네 글은 이랬다:\n\n" + (pieces.get(h) or "")
                             + "\n\n" + whole_so_far(report, h))
                      for h, m in SECTION_GROUPS]
        # 걸린 사유를 로그에 적는다. 적지 않으면 판이 끝날 때까지 왜 다시 쓰는지
        # 알 수 없고, 묶음 개수만 보고 짐작하게 된다. 실제로 2개까지 줄었다가
        # 10개로 튄 판에서 까닭을 못 찾아 로그를 다시 읽어야 했다.
        # `revision_request()` 가 게이트마다 `문장 수 상한 초과:` 같은 머리말을
        # 콜론으로 끝내고 그 아래에 `- ` 로 세부를 적는다. 머리말만 모으면 어느
        # 게이트가 걸렸는지 한눈에 보인다. 앞 몇 줄만 적으면 게이트가 여럿일 때
        # 뒤쪽을 놓친다.
        줄 = [l.rstrip() for l in complaint.splitlines() if l.strip()]
        머리 = [l.strip() for l in 줄
                if l.strip().endswith(':') and not l.strip().startswith('-')]
        print(f"고쳐쓰기 {revisions}: 묶음 {len(wanted)}개를 다시 쓴다"
              + ("  ← 절을 가릴 수 없는 흠이라 전부" if 전부_다시 else ""), flush=True)
        for l in 머리:
            세부 = [x.strip() for x in 줄[줄.index(l) + 1:] if x.strip().startswith('-')][:2]
            print(f"    걸린 게이트: {l[:120]}", flush=True)
            for d in 세부:
                print(f"        {d[:130]}", flush=True)
        if not 머리:
            for l in 줄[:4]:
                print(f"    걸린 것: {l[:150]}", flush=True)
        cut_off_anywhere = False
        if not gather(wanted, f"고쳐쓰기 {revisions}"):
            empty_rounds += 1
            revisions -= 1
            print(f"  이 바퀴는 한 덩이도 받지 못했다. 고쳐쓰기로 세지 않는다 "
                  f"({empty_rounds}/3)", flush=True)
            if empty_rounds >= 3:
                print("  세 바퀴를 내리 받지 못했다. 여기서 멈춘다.", flush=True)
                break
            continue
        empty_rounds = 0
        report = assemble(pieces, None)
        args.output.write_text(report, encoding="utf-8")
        gate = gate_report(args.output, "length" if cut_off_anywhere else "stop")

    # 덩이별 글을 따로 남긴다. 다음 판이 깨끗한 덩이를 다시 쓰지 않고 가져다 쓴다.
    # 같은 덩이를 판마다 새로 쓰면 시간도 토큰도 들고, 맞게 쓴 것이 다시 틀리기도
    # 한다. 걸린 덩이에만 힘을 쓰려는 것이다.
    args.output.with_suffix(".pieces.json").write_text(
        json.dumps({"pieces": pieces,
                    "clean": sorted(set(h for h, _ in SECTION_GROUPS)
                                    - set(headings_the_gate_blames(gate))),
                    "gate_passed": bool(gate["verdict"].get("passed"))},
                   ensure_ascii=False, indent=2),
        encoding="utf-8")

    seconds = round(time.monotonic() - begun, 1)
    return {"report": report, "gate": gate, "revisions": revisions,
            "usage": usage_total, "seconds": seconds, "trace": trace,
            "finish": "length" if cut_off_anywhere else "stop"}


def run_tools_mode(key, args):
    messages = build_messages_tools()
    already_read: set[str] = set()
    empty_replies = 0
    refusals = 0
    last_report = None   # 마지막으로 받은 보고서. 수정이 엎어져도 이것은 남긴다
    best_report = None   # 검사기를 통과하지 못했지만 받아는 둔 것
    best_failed = None   # 그 판이 떨어뜨린 게이트 수
    trace = []
    usage_total = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    report = None
    read_check = None
    finish = None
    begun = time.monotonic()
    warned_slow = False
    revisions = 0
    gate = None

    for turn in range(MAX_TOOL_CALLS):
        spent = sum(len(m.get("content") or "") for m in messages)
        if spent > MAX_TOTAL_CHARS:
            trace.append({"turn": turn, "stopped": "누적 입력 상한 초과",
                          "total_chars": spent})
            break
        try:
            # 참고 파일을 다 읽었으면 읽기 도구를 거둬들인다. 읽을 것이 남아
            # 있지 않은데 읽기 도구가 보이면 모델이 같은 파일을 되읽으며 돈다.
            offered = TOOLS
            if REFERENCE_PATHS <= already_read:
                offered = [x for x in TOOLS
                           if x["function"]["name"] == "write_report"] or TOOLS
            note_progress(args.output, 단계="모델의 답을 기다린다",
                          흐른초=round(time.monotonic() - begun),
                          고쳐쓰기=revisions, 턴=turn,
                          본문글자=len(last_report or ""))
            response = call_solar(messages, key, args.temperature, args.timeout,
                                  offered, args.reasoning, args.max_tokens, args.model)
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")[:600]
            trace.append({"turn": turn, "http_error": error.code, "body": body,
                          "total_chars": spent})
            break
        turn_usage = response.get("usage") or {}
        for k in usage_total:
            usage_total[k] += turn_usage.get(k, 0) or 0
        choice = response["choices"][0]
        finish = choice.get("finish_reason")
        asked = turn_usage.get("prompt_tokens") or 0
        answered = turn_usage.get("completion_tokens") or 0
        filled = asked / CONTEXT_LIMIT_TOKENS * 100 if CONTEXT_LIMIT_TOKENS else 0
        print(f"  턴 {turn}: 들어간 토큰 {asked:,} (맥락의 {filled:.0f}%), "
              f"나온 토큰 {answered:,} / {args.max_tokens:,}"
              + ("  ← 출력 상한을 다 썼다" if finish == "length" else ""), flush=True)
        note_progress(args.output, 단계=f"{turn}번째 답을 받았다",
                      흐른초=round(time.monotonic() - begun),
                      고쳐쓰기=revisions,
                      들어간토큰=asked, 맥락이찬정도=f"{filled:.0f}%",
                      나온토큰=answered, 출력상한=args.max_tokens,
                      멈춘이유=finish,
                      본문글자=len(last_report or ""))
        msg = choice["message"]
        calls = msg.get("tool_calls") or []
        if not calls:
            # 호출이 글자로 새어 나왔는지 본다. 보고서를 다 쓰고도
            # 껍데기 때문에 통째로 버려진 적이 있다.
            calls = calls_leaked_as_text(msg.get("content") or "")
            if calls:
                trace.append({"turn": turn,
                              "note": "도구 호출이 글자로 와서 풀어 썼다",
                              "tool": calls[0]["function"]["name"]})
        messages.append({
            "role": "assistant",
            "content": msg.get("content") or "",
            **({"tool_calls": calls} if calls else {}),
        })
        if not calls:
            trace.append({"turn": turn, "tool_calls": 0,
                          "content_chars": len(msg.get("content") or "")})
            # 도구를 쓰지 않고 본문으로 답한 경우. 본문이 보고서일 수도 있고,
            # "도구를 부르겠다" 같은 한 줄일 수도 있다. 짧은 것을 보고서로 받으면
            # 앞서 제대로 받아 둔 보고서를 그 한 줄이 덮어쓴다. 길이로 가른다.
            spoken, _ = strip_fence((msg.get("content") or "").strip())
            # 모델이 보고서 앞에 "아래와 같이 작성하였다" 같은 한 줄을 붙이는
            # 일이 있다. 첫 글자가 # 가 아니라는 이유로 통째로 버리면 다 쓴
            # 보고서를 잃는다. 제목 줄부터 잘라 쓴다.
            head = spoken.find("\n# ")
            if head > 0 and not spoken.lstrip().startswith("#"):
                spoken = spoken[head + 1:]
            if len(spoken) >= 2000 and spoken.lstrip().startswith("#"):
                # write_report 를 부르지 않고 본문으로 보고서를 낸 것이다. 어느
                # 길로 왔든 검사기는 똑같이 돌려야 하므로 받은 것으로 치고 내려간다.
                report = last_report = spoken
                done = True
            else:
                # 짧은 한 줄이다. 보고서가 아니다. 앞서 받아 둔 것을 지키고 끝낸다.
                # 긴데도 여기로 왔다면 보고서를 못 알아본 것이다. 무엇이 왔는지
                # 봐야 고치므로 그대로 남긴다.
                if len(spoken) >= 2000:
                    # args.output 은 Path 다. 문자열을 더하면 터진다.
                    # 실제로 이 자리에서 터져, 무엇이 왔는지 볼 수 없었다.
                    rejected = args.output.with_name(
                        args.output.name + ".rejected")
                    rejected.write_text(spoken, encoding="utf-8")
                # 짧은 한 줄 하나로 실행을 끝내지 않는다. 고침 1회 만에 모델이
                # "알겠다" 한 줄을 내서 남은 열아홉 번의 기회를 통째로 버린
                # 적이 있다. 몇 번 다시 시켜 보고, 그래도 안 되면 끝낸다.
                empty_replies += 1
                if empty_replies <= 3:
                    messages.append({"role": "user", "content": (
                        "말로 답하지 말고 write_report 도구를 불러라. 고칠 곳은 "
                        "바로 위에 적어 두었다. 보고서 전문을 markdown 인자에 "
                        "담아 넘겨라.")})
                    continue
                report = last_report
                break
        else:
            done = False

        for call in calls:
            name = call["function"]["name"]
            raw = call["function"].get("arguments") or "{}"
            try:
                a = json.loads(raw)
            except json.JSONDecodeError:
                a = {}
            if name == "list_dir":
                result = tool_list_dir(a.get("path", ""))
            elif name == "read_file":
                path = a.get("path", "")
                if path in already_read:
                    # 같은 파일을 다시 읽어도 내용을 또 보내지 않는다. 한 번 그대로
                    # 돌려줬더니 모델이 숫자 시트를 17번 요청해 문맥을 다 썼다.
                    result = (f"{path} 은 이미 읽었다. 위 대화에 그 내용이 있다. "
                              "다시 읽지 말고 그것을 쓰라.")
                else:
                    result = tool_read_file(path)
                    if not result.startswith(("거절", "오류")):
                        already_read.add(path)
                if REFERENCE_PATHS <= already_read:
                    result += ("\n\n참고 파일을 다 읽었다. 이제 보고서를 완성해 "
                               "write_report 도구로 제출하라.")
            elif name == "write_report":
                report = a.get("markdown", "")
                if report.strip():
                    last_report = report
                read_check = a.get("read_check")
                result = "받았다."
                done = True
            else:
                result = f"거절: {name} 은 없는 도구다."
            if result.startswith("거절"):
                refusals += 1
                if refusals >= 3:
                    result += (
                        f"\n\n거절이 {refusals}번째다. 이 도구는 skill/ 밖을 "
                        "영영 열지 못한다. 다른 경로를 시도해도 같은 답이 온다. "
                        "읽기를 그만두고 지금 가진 것만으로 write_report 를 불러라. "
                        "필요한 숫자는 .claude/skills/organic-synthesis-final-report/references/facts.json 안에 전부 있다.")
            trace.append({
                "turn": turn, "tool": name, "args": a if name != "write_report"
                else {"markdown_chars": len(a.get("markdown", "")), "read_check": read_check},
                "result_chars": len(result),
                "refused": result.startswith("거절"),
            })
            # reasoning 을 max 로 올리면 id 없는 도구 호출이 섞여 온다.
            # 그대로 꺼내 쓰다가 KeyError 로 한 판이 통째로 죽었다. 844초를
            # 쓰고 본문을 받은 뒤였다. 없으면 우리가 하나 지어 붙인다.
            call_id = call.get("id") or f"call_{turn}_{len(messages)}"
            messages.append({"role": "tool", "tool_call_id": call_id,
                             "name": name, "content": result[:MAX_READ_BYTES]})
        if not done:
            continue

        empty_replies = 0
        # 보고서를 받았다. 검사기를 돌려 걸린 것이 있으면 그것만 고치게 한다.
        args.output.write_text((report or last_report or "").strip() + "\n",
                               encoding="utf-8")
        gate = gate_report(args.output, finish)
        passed = bool(gate["verdict"].get("passed"))
        # 통과하지 못한 판 가운데 걸린 게이트가 가장 적었던 것을 들고 간다.
        # 전에는 첫 판을 받아 두기만 하고 아무 데도 쓰지 않아, 통과 못 한
        # 실행이 뒤로 갈수록 나빠진 마지막 초안을 출력 파일에 남겼다.
        if not passed:
            failed_now = sum(
                1 for key, value in gate["verdict"].items()
                if key != "passed" and isinstance(value, bool) and not value)
            if best_report is None or failed_now < best_failed:
                best_report = report or last_report
                best_failed = failed_now
        trace.append({"turn": turn, "gate": gate["verdict"],
                      "over_cap": gate["over_cap"],
                      "unverified": gate["unverified"],
                      "revision": revisions})
        spent_now = time.monotonic() - begun
        failed_keys = [k for k, v in gate["verdict"].items()
                       if k != "passed" and v is False]
        note_progress(args.output,
                      단계="고쳐쓰기" if revisions else "첫 판",
                      흐른초=round(spent_now),
                      고쳐쓰기=revisions,
                      본문글자=len((report or last_report or "")),
                      걸린게이트=len(failed_keys),
                      걸린것=failed_keys[:8],
                      멈춘이유=finish,
                      통과=passed)
        if spent_now > SLOW_AFTER_SECONDS and not warned_slow:
            warned_slow = True
            print(f"  [느리다] {spent_now/60:.0f}분째다. 고쳐쓰기 {revisions}번, "
                  f"본문 {len(report or last_report or ''):,}자. "
                  f"`scripts/check_progress.py` 로 바깥에서도 볼 수 있다", flush=True)
        if passed or revisions >= MAX_REVISIONS:
            break
        revisions += 1
        freed = prune_old_drafts(messages)
        if freed > 0:
            print(f"  지난 초안 {freed:,} 바이트를 대화에서 비웠다", flush=True)
        messages.append({"role": "user", "content": revision_request(gate)})

    # 끝내 통과하지 못했으면 가장 적게 걸린 판을 출력 파일에 남긴다.
    if gate is not None and not bool(gate["verdict"].get("passed")) \
            and best_report and best_report.strip():
        kept = best_report.strip() + "\n"
        on_disk = (args.output.read_text(encoding="utf-8")
                   if args.output.exists() else "")
        if kept != on_disk:
            args.output.write_text(kept, encoding="utf-8")
            gate = gate_report(args.output, finish)
            report = best_report
            trace.append({"turn": "final",
                          "kept": "걸린 게이트가 가장 적었던 판",
                          "failed": best_failed,
                          "gate": gate["verdict"]})

    return report, read_check, usage_total, trace, finish, gate, revisions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("tools", "paste", "sections"),
                        default="tools")
    # 절마다 따로 쓰는 모드에서 한 번에 몇 덩이를 보낼지. 너무 높이면 공급자가
    # 받아 주지 않고, 1 이면 차례로 보내는 것과 같다.
    parser.add_argument("--at-once", type=int, default=3, dest="at_once")
    parser.add_argument("--reuse", default=None,
                        help="지난 판 이름. 그 판에서 검사기에 걸리지 않은 "
                             "덩이를 그대로 가져다 쓰고 나머지만 새로 쓴다.")
    parser.add_argument("--output", type=Path, default=ROOT / "report/report.md")
    parser.add_argument("--receipt", type=Path, default=ROOT / "report/report.receipt.json")
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    # 교수가 solar-mini-4-5 도 허용했다. 어느 쪽으로 썼는지 보고서에 적어야 하므로
    # 모델을 고를 수 있게 하고, 고른 값을 영수증에 남긴다.
    parser.add_argument("--model", default=MODEL,
                        help="쓸 모델. 안 주면 generation_settings.json 의 값")
    parser.add_argument("--reasoning", choices=REASONING_LEVELS, default=DEFAULT_REASONING,
                        help="추론 수준. 안 주면 공급자 기본값은 꺼짐이라 명시한다")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS,
                        dest="max_tokens")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()

    args.output = args.output.resolve()
    args.receipt = args.receipt.resolve()
    for p in (args.output, args.receipt):
        if not p.is_relative_to(ROOT):
            raise SystemExit(f"{p} 가 저장소 밖이다")
    args.output.parent.mkdir(parents=True, exist_ok=True)

    key = read_key()
    started = time.perf_counter()
    trace = None
    read_check = None
    gate = None
    revisions = 0

    try:
        if args.mode == "tools":
            report, read_check, usage, trace, finish, gate, revisions = run_tools_mode(key, args)
        elif args.mode == "sections":
            got = run_sections_mode(key, args)
            report = got["report"]
            usage = got["usage"]
            trace = got["trace"]
            finish = got["finish"]
            gate = got["gate"]
            revisions = got["revisions"]
            # 절마다 따로 쓰는 판은 '읽음 표시' 를 받지 않는다. 참고 문서를 미리
            # 다 넣으므로 모델이 읽었는지를 그 값으로 확인할 일이 없다.
            read_check = None
        else:
            messages = build_messages_paste()
            response = call_solar(messages, key, args.temperature, args.timeout,
                                  None, args.reasoning, args.max_tokens, args.model)
            usage = response.get("usage", {})
            finish = response["choices"][0].get("finish_reason")
            report, _ = strip_fence(response["choices"][0]["message"]["content"].strip())
            gate, revisions = None, 0
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")[:800]
        raise SystemExit(f"Solar API 오류 {error.code}: {body}") from None

    seconds = round(time.perf_counter() - started, 1)

    if not report:
        receipt = {
            "created_at": utc_now(), "mode": args.mode, "model": args.model,
            "seconds": seconds, "usage": usage, "finish_reason": finish,
            "status": "failed", "error": "보고서를 받지 못했다",
            "tool_trace": trace,
        }
        args.receipt.write_text(json.dumps(receipt, ensure_ascii=False, indent=1),
                                encoding="utf-8")
        print(json.dumps(receipt, ensure_ascii=False, indent=1))
        return 1

    report, fenced = strip_fence(report.strip())
    args.output.write_text(report.strip() + "\n", encoding="utf-8")

    expected = {}
    for _, path in REFERENCES:
        text = path.read_text(encoding="utf-8")
        m = re.search(r"읽음 표시:\s*([A-Z0-9-]+)", text)
        if not m and path.suffix == ".json":
            m = re.search(r'"read_token"\s*:\s*"([A-Z0-9-]+)"', text)
        if m:
            expected[path.relative_to(ROOT).as_posix()] = m.group(1)

    got = set(read_check or [])
    if args.mode == "tools":
        read_result = {
            "expected": expected,
            "reported": sorted(got),
            "all_present": set(expected.values()) <= got if expected else None,
            "files_opened": sorted({t["args"].get("path") for t in (trace or [])
                                   if t.get("tool") == "read_file" and t.get("args")}),
        }
    else:
        read_result = {"expected": expected,
                       "note": f"{args.mode} 모드에서는 참고 문서를 미리 다 넣으므로 파일 열람을 검증하지 않는다"}

    receipt = {
        "created_at": utc_now(),
        "mode": args.mode,
        "model": args.model,
        "endpoint": ENDPOINT,
        "settings_from": SETTINGS_PATH.relative_to(ROOT).as_posix(),
        "temperature": args.temperature,
        "reasoning_effort": args.reasoning,
        "max_tokens": args.max_tokens,
        "context_limit_tokens": CONTEXT_LIMIT_TOKENS,
        "output_limit_tokens": OUTPUT_LIMIT_TOKENS,
        "usage": usage,
        "seconds": seconds,
        "finish_reason": finish,
        "status": "ok",
        "output_was_fenced": fenced,
        "read_check": read_result,
        "gate": gate,
        "revisions": revisions,
        "tool_trace": trace,
        "inputs": {path.relative_to(ROOT).as_posix(): digest(path) for _, path in REFERENCES}
        | {".claude/skills/organic-synthesis-final-report/SKILL.md": digest(SKILL / "SKILL.md")},
        "output": {
            "path": args.output.relative_to(ROOT).as_posix(),
            "characters": len(report),
            "sha256": digest(args.output),
        },
        "likeness_to_final": likeness_to_final(report),
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    args.receipt.write_text(json.dumps(receipt, ensure_ascii=False, indent=1), encoding="utf-8")
    brief = {k: receipt[k] for k in ("mode", "model", "usage", "seconds",
                                     "finish_reason", "output")}
    brief["read_check"] = read_result
    brief["gate"] = (gate or {}).get("verdict")
    brief["revisions"] = revisions
    brief["likeness_to_final"] = receipt["likeness_to_final"]
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
