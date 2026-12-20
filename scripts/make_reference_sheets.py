"""낱말 시트와 서술어 시트를 숫자 시트에서 뽑는다.

왜 이것이 필요한가. Solar Pro 4 에게 사실을 스스로 만들게 하고 있었다. 단계 수와
수율의 인과 방향을 정하게 했더니 `적을수록` 이라고 거꾸로 썼다. 반응식을 보고
종류를 판단하게 했더니 환원을 `산화` 라고 썼다. 다섯 물질을 견주어 일반화하게
했더니 `다섯 물질 모두 같은 단계 수` 라고 했는데 imatinib 은 2, 3, 3 단계다.
셋 다 모델의 잘못이 아니라 시킬 일이 아닌 것을 시킨 것이다.

그래서 보고서의 큰 틀은 그대로 두고, 모델이 머리로 하던 것만 파일로 옮긴다.
문체는 style.md, 낱말은 keywords.md, 서술어는 predicates.md, 숫자는 facts.json
에서 꺼내 쓰기만 하면 되게 한다. 두 시트는 손으로 적지 않고 여기서 뽑는다.
손으로 적으면 숫자 시트와 또 어긋나고, 어긋난 것을 모델이 그대로 베낀다.

    envs/main/Scripts/python.exe scripts/make_reference_sheets.py
"""
from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
REFS = ROOT / ".claude" / "skills" / "organic-synthesis-final-report" / "references"


def load(path: Path):
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def facts_index(facts: dict) -> dict:
    """label -> (value, unit, measured_with). 라벨이 곧 그 수가 무엇인지다."""
    out = {}
    for sec in facts.get("sections", []):
        for fa in sec.get("facts", []):
            out[fa.get("label", "")] = (
                fa.get("value"), fa.get("unit"), fa.get("measured_with") or "")
    return out


def section_facts(facts: dict, title: str) -> list:
    for sec in facts.get("sections", []):
        if sec.get("title") == title:
            return sec.get("facts", [])
    return []


# ---------------------------------------------------------------- 낱말 시트

def keywords_md(facts: dict, routes: dict, names: dict) -> str:
    idx = facts_index(facts)
    out: list[str] = []
    w = out.append

    w("# 낱말 시트")
    w("")
    w("보고서에 쓸 낱말은 여기 적힌 꼴 그대로 쓴다. **여기 없는 이름을 지어내지")
    w("않는다.** 이 파일은 `scripts/make_reference_sheets.py` 가 숫자 시트에서")
    w("뽑는다. 손으로 고치지 않는다. 고치면 숫자 시트와 어긋나고, 어긋난 것을")
    w("그대로 베끼게 된다.")
    w("")

    w("## 물질 이름")
    w("")
    w("영문으로만 쓴다. 한글 음역을 쓰지 않는다.")
    w("")
    cands = [c["candidate"] for c in routes.get("candidates", [])]
    for c in cands:
        w(f"- `{c}`")
    w("")
    w("나열할 때는 `A, B, C, D와 E` 꼴이다. `A와 B와 C` 는 반려다.")
    w("")

    w("## 물질마다 정해진 것")
    w("")
    w("| 물질 | 제안한 경로 | 경로별 단계 수 | 뺀 경로 수 |")
    w("|---|---|---|---|")
    for c in routes.get("candidates", []):
        steps = ", ".join(f"{r.get('steps')}단계"
                          for r in sorted(c.get("routes", []),
                                          key=lambda r: r.get("route_rank", 0)))
        w(f"| {c['candidate']} | 후보 {c['recommended_route_rank'] + 1} "
          f"| {steps} | {c.get('n_excluded', 0)} |")
    w("")
    w("**단계 수가 물질마다 다르다.** imatinib 은 경로마다 단계 수가 다르고")
    w("나머지 넷은 같다. `다섯 물질 모두 같은 단계 수` 라고 쓰면 반려다.")
    w("")

    w("## 도구 이름")
    w("")
    for fa in section_facts(facts, "도구 목록"):
        v = fa.get("value")
        if isinstance(v, str):
            w(f"- `{v}`")
        elif isinstance(v, dict) and v.get("name"):
            w(f"- `{v['name']}`")
    w("")
    w("철자를 바꾸지 않는다. `AiZynthFinder`, `ASKCOS`, `Parrot`, `Yield-BERT`,")
    w("`DRFP`, `SynthEx`, `ReRx` 가 정해진 꼴이다.")
    w("")

    w("## 선별 이름")
    w("")
    w("| 선별 | 부르는 이름 | 거른 것 |")
    w("|---|---|---|")
    w("| 1 | 1차 선별 출발물질을 살 수 있는지와 단계 수 | 경로를 가장 많이 걸렀다 |")
    w("| 2 | 2차 선별 변이원성 | 다음으로 걸렀다 |")
    w("| 3 | 3차 선별 부산물 수 | 아무 경로도 자르지 않았다 |")
    w("")
    w("3차 선별 이 경로를 갈랐다고 쓰면 반려다. 하나도 자르지 않았다.")
    w("")

    w("## 축 이름")
    w("")
    w("- 비교한 축 3개: `최고 온도`, `용매 등급`, `출발물질 단가`")
    w("- 용매 등급 이름: `Recommended`, `Problematic`, `Hazardous`,")
    w("  `Highly hazardous`. 한글로 옮기지 않는다.")
    w("- ICH Q3C 의 등급은 **`1급, 2급과 3급`** 으로 쓴다. `1급과 2급과 3급` 은")
    w("  `A와 B와 C` 꼴이라 반려다. 나열이 셋이면 마지막만 와/과 로 잇는다.")
    w("")

    w("## 시약과 용매 이름")
    w("")
    w("영문으로만 쓴다. 한글 이름을 쓰면 반려다.")
    w("")
    # 값은 {"ko":…, "en":…, "kind":…} 꼴이다. 영문 이름만 꺼낸다.
    seen = {v.get("en") for v in (names.get("map") or {}).values()
            if isinstance(v, dict) and v.get("en")}
    # 제외 사유에 적힌 시약 이름도 긁어 온다. 이 시트가 `여기 없는 이름을
    # 지어내지 않는다` 라고 못 박아 두었으므로, 여기 없는 시약은 모델이 통째로
    # 빼 버린다. oxalyl chloride 와 trimethylsilyl azide 가 그래서 빠질 뻔했다.
    for sec in facts.get("sections", []):
        if "제외" not in str(sec.get("title", "")):
            continue
        for fa in sec.get("facts", []):
            blob = f"{fa.get('text', '')} {fa.get('value', '')}"
            for m in re.finditer(r"\b[a-z][a-z]+(?: [a-z]+){1,2}\b", blob):
                word = m.group()
                # 영문 두세 낱말 가운데 시약 이름 꼴만 거른다.
                if any(word.endswith(x) for x in
                       (" chloride", " bromide", " azide", " hydride",
                        " oxide", " acid", " carbonate", " hydroxide",
                        " tribromide", " oxychloride")):
                    seen.add(word)
    seen = sorted(seen)
    for i in range(0, len(seen), 4):
        w("- " + " / ".join(f"`{x}`" for x in seen[i:i + 4]))
    w("")

    w("## 수의 이름")
    w("")
    w("숫자를 쓸 때는 그 숫자가 **무엇의 수인지** 아래 이름 그대로 쓴다.")
    w("이름을 바꿔 부르면 반려다.")
    w("")
    w("| 값 | 무엇의 수인가 |")
    w("|---|---|")
    pick = ["찾은 경로 수 최소", "찾은 경로 수 최대", "전수 경로 수",
            "용매 등급을 찾은 경로 수",
            "용매 등급이 Hazardous 이거나 Highly hazardous 인 경로 수",
            "학습 범위 밖인 반응 수", "제안한 경로에서 모든 단계의 수율을 낸 물질 수"]
    for label in pick:
        if label in idx:
            v, unit, _ = idx[label]
            w(f"| {v}{unit or ''} | {label} |")
    w("")
    w("`찾은 경로 수` 를 `1차 선별을 지난 경로 수` 라고 부르면 반려다. 다른 수다.")
    w("용매 등급 수의 분모는 `용매 등급을 찾은 경로 수` 하나뿐이다.")
    w("**467 은 이름이 둘이다.** 숫자 시트의 `경로 거르기` 절은 이 수를 "
      "`2차 선별 변이원성을 지난 경로 수` 와 `3차 선별 부산물 수를 지난 경로 수` "
      "로 부르고, 위 표는 `용매 등급을 찾은 경로 수` 로 부른다. 같은 467 개다. "
      "선별 이야기를 할 때는 `선별을 지난 경로`, 용매 등급의 분모로 쓸 때는 "
      "`용매 등급을 찾은 경로` 로 부른다. 한동안 위 표가 뒤쪽 이름 하나만 "
      "옳다고 적어 두어, 선별을 말하는 네 문장이 모두 반려 대상이 됐다.")
    w("")

    w("## 7절에서만 쓰는 이름")
    w("")
    w("철자가 정해져 있다. 한글로 옮기지 않는다.")
    w("")
    w("- 하네스: `opencode`, `pi`, `feynman` — 시트의 표 값대로 소문자다")
    w("- 계산과 조회: `MOPAC`, `PM6`, `PM7`, `EPI Suite`")
    w("- 구조를 보는 프로그램: `Discovery Studio`")
    w("")
    w("`오픈코드`, `파이`, `파인만`, `디스커버리 스튜디오` 로 쓰면 반려다.")
    w("Discovery Studio 는 `BIOVIA Discovery Studio` 로 늘여 쓰지 않는다.")
    w("")

    w("## 모델 성능을 말하는 용어")
    w("")
    w("**용어는 영문과 약어 그대로 쓴다. 한글로 옮기면 반려다.** `R2` 를")
    w("`결정계수` 로, `MAE` 를 `평균절대오차` 로, `fingerprint` 를 `지문` 으로")
    w("바꾸지 않는다.")
    w("")
    w("대신 **한 번만** 한 마디로 풀어 준다. 두 번째부터는 용어만 쓴다. 풀이는")
    w("아래 문장을 그대로 쓴다.")
    w("")
    w("**푸는 자리는 그 용어에 수를 붙여 처음 쓰는 절이다.** 용어만 들고 비교하는")
    w("문장에는 풀이를 붙이지 않는다. `R2` 와 `MAE` 는 **5절 Discussion** 에서")
    w("처음 수와 함께 나오므로 거기서 푼다 — 2절에서 `R2 가 가장 높았다` 처럼")
    w("견주기만 하는 자리에는 붙이지 않는다. `학습 범위` 는 0절 Abstract 가")
    w("처음이다.")
    w("")
    w("| 용어 | 수와 함께 처음 쓸 때 붙이는 풀이 |")
    w("|---|---|")
    w("| `R2` | 1 에 가까울수록 잘 맞힌 것이다 |")
    w("| `MAE` | 평균 몇 %p 빗나갔는지다 |")
    w("| `학습 범위` | 모델이 배운 반응과 얼마나 비슷한지로 가른 테두리다 |")
    w("")
    # 한동안 이 줄이 `r2` 로 쓰라고 했는데, facts.json 의 그림 캡션은 `R2` 이고
    # 캡션은 글자 그대로 옮기는 것이라 바꿀 수가 없다. 그래서 한 문단 안에서
    # 같은 양이 두 철자로 불렸고, 풀이는 소문자 쪽에만 붙어 독자가 다른 지표로
    # 읽었다. 캡션 쪽을 이길 수 없으니 본문을 캡션에 맞춘다.
    w("`R2` 는 어디서나 이 철자로 쓴다. `r2`, `R²`, `결정계수` 로 바꾸지 않는다.")
    w("숫자 시트의 라벨에 소문자 `r2` 가 섞여 있어도 본문에서는 `R2` 로 쓴다.")
    w("")
    w("이렇게 부른다. 다르게 부르면 반려다.")
    w("")
    w("| 이렇게 쓴다 | 이렇게 쓰지 않는다 |")
    w("|---|---|")
    w("| `모델이 배운 반응` | `제 학습 반응군`, `자체 학습 도메인` |")
    w("| `학습 범위 안에 든 반응` | `도메인 내 반응`, `인도메인 반응` |")
    w("| `학습 범위 밖인 반응` | `도메인 밖`, `아웃오브디스트리뷰션` |")
    w("| `예측이 퍼진 폭` | `예측 분산`, `예측 산포` |")
    w("| `Buchwald-Hartwig 반응` | `부흐발트-하트비히 반응` |")
    w("| `USPTO 반응 기록` | `특허 반응`, `미국 특허청 반응` |")
    w("")
    return "\n".join(out) + "\n"


# -------------------------------------------------------------- 서술어 시트

def predicates_md(facts: dict, routes: dict) -> str:
    idx = facts_index(facts)
    out: list[str] = []
    w = out.append

    w("# 서술어 시트")
    w("")
    w("무엇을 말할 때 어떤 서술어를 쓰는지 여기 적어 둔다. **방향이 있는 말은")
    w("여기 적힌 방향으로만 쓴다.** 뒤집어 쓰면 반려다. 이 파일은")
    w("`scripts/make_reference_sheets.py` 가 뽑는다. 손으로 고치지 않는다.")
    w("")

    w("## 방향이 정해진 말")
    w("")
    w("아래는 뒤집어 쓰기 쉬운 것들이다. 왼쪽대로만 쓴다.")
    w("")
    w("| 이렇게 쓴다 | 이렇게 쓰면 반려 |")
    w("|---|---|")
    # `곱으로 깎인다` 는 style.md 금지어 표에 있다. 여기서 권하면 쓰는 쪽은
    # 금지어를 쓰게 되고 게이트는 그것을 반려한다. 어느 쪽으로도 못 간다.
    w("| 단계가 **많을수록** 중간체를 거칠 때마다 수율이 단계마다 곱해져 "
      "줄어들고 정제 횟수가 늘어난다 | 단계 수가 적을수록 … 줄어들고 |")
    # 뼈대 1절은 `경로를 찾기 어려워진다` 로 쓰라고 한다. 이 표가 그것을
    # 반려 칸에 넣어 두어, 뼈대를 따르면 이 표를 어기게 되어 있었다.
    w("| 분자가 클수록 끊어 볼 결합 자리가 늘어 같은 탐색 반복 상한에서 "
      "**경로를 찾기 어려워진다** | 분자가 클수록 경로를 찾기 쉬워진다 |")
    w("| 최근접 이웃 유사도가 **높을수록** 학습 자료와 닮았다 "
      "| 유사도가 낮을수록 닮았다 |")
    w("| 퍼진 폭이 오차의 **2배에 못 미치면** 경로를 가르는 근거가 못 된다 "
      "| 오차가 폭보다 작으니 쓸 수 있다 |")
    w("")

    w("## 경로를 뺄 때")
    w("")
    w("- 주어는 **뺀 경로**다. 제안한 경로를 주어로 쓰지 않는다.")
    # style.md 와 뼈대가 `Route` 를 쓰지 말라고 한다. 이 꼴이 그 금지의 출처였다.
    w("- 꼴: `후보 N은 <사유>로 뺐다`")
    w("- 서술어를 한 문장에 두 번 쓰지 않는다. `조건에 빠져 빠졌다` 는 반려다.")
    w("- 뺀 경로가 **0개**인 물질은 `빠진 경로가 없었다` 라고 쓴다.")
    w("  `모두 독성이 있어 제외되지 않았다` 처럼 인과가 거꾸로 읽히게 쓰면 반려다.")
    w("")
    zero = [c["candidate"] for c in routes.get("candidates", [])
            if not c.get("n_excluded")]
    if zero:
        w(f"뺀 경로가 0개인 물질: {', '.join(zero)}. 이 물질은 경로 3개가 모두")
        w("같은 변이원성 건수를 가져 **그것으로 가를 수 없었다**고 쓴다.")
        w("")

    w("## 수율을 말할 때")
    w("")
    # `예측 수율` 이라는 말이 빠진 꼴을 주면, 뼈대가 그 말을 반드시 넣으라고 해도
    # 모델은 이 꼴을 따른다. 실제로 다섯 물질 모두 이 꼴로 쓰여 반려됐다.
    w("- 한 문장에 `예측 수율` 이라는 말을 반드시 넣는다. 그 말이 없으면 무엇의")
    w("  몇 퍼센트인지가 문장에 없다.")
    w("- 값이 있는 단계: `제안한 경로의 단계별 예측 수율은 N단계 X%다`")
    w("- 값이 없는 단계: **이유를 지어내지 않는다.** 숫자 시트의 그 단계")
    w("  항목에 있는 `measured_with` 를 읽어 그대로 쓴다. 이유는 두 가지이고")
    w("  섞어 쓰면 반려다.")
    w("")
    w("| 이유 | 이렇게 쓴다 |")
    w("|---|---|")
    w("| 학습 범위 밖 | 그 단계는 학습 범위 밖이라 값을 쓰지 않았다 |")
    w("| 채점되지 않음 | 그 단계는 수율 모델이 채점하지 못해 값이 없다 |")
    w("")
    w("- `N단계 모두 학습 범위 밖` 이라고 쓰지 않는다. 단계마다 다르다.")
    w("")
    w("| 물질 | 쓸 수 있는 단계 / 전체 |")
    w("|---|---|")
    for c in routes.get("candidates", []):
        best = next((r for r in c.get("routes", [])
                     if r.get("route_rank") == c["recommended_route_rank"]), {})
        w(f"| {c['candidate']} | {best.get('yield_steps_usable', 0)} / "
          f"{best.get('steps', '?')} |")
    w("")

    w("## 축이 작동했는지 말할 때")
    w("")
    w("- 실제로 **갈라 준** 축만 `작동한 근거` 로 적는다.")
    w("- 단계 수와 용매 등급은 작동한 근거가 아니다. 이유는 물질마다 다르다.")
    w("  네 물질은 경로 3개의 단계 수가 같아 갈리지 않았고, imatinib 은 선별을")
    w("  지난 경로가 하나뿐이라 비교할 상대가 없었다.")
    w("- 그러므로 `다섯 물질 모두 …` 로 묶지 않는다.")
    w("")

    w("## 그림 설명을 쓸 때")
    w("")
    w("- 캡션의 말을 되읊지 않는다.")
    w("- **반응의 종류와 방향을 말하지 않는다.** `산화`, `환원`, `축합`, `치환`,")
    w("  `첨가`, `아민화`, `커플링` 을 쓰지 않는다. 숫자 시트의")
    w("  `<물질> 1순위 조건에서 새로 생기는 것` 에 적힌 것만 쓴다. 그 항목은")
    w("  반응식에서 RDKit 으로 센 것이고 반응 이름이 아니다.")
    w("")
    have = sorted({fa["label"].split(" 1순위")[0]
                   for sec in facts.get("sections", [])
                   for fa in sec.get("facts", [])
                   if " 1순위 조건에서 새로 생기는 것" in fa.get("label", "")})
    allc = [c["candidate"] for c in routes.get("candidates", [])]
    missing = [c for c in allc if c not in have]
    if missing:
        w(f"근거가 있는 물질: {', '.join(have)}.")
        w(f"**근거가 없는 물질: {', '.join(missing)}.** 이 물질의 그림 설명에서는")
        w("반응에 대해 아무 말도 하지 않고, 단계 수와 출발물질 종수처럼 셀 수")
        w("있는 것만 쓴다.")
        w("")
    w("- 경로 그림 다섯 장의 설명을 같은 꼴로 쓰지 않는다. 물질 이름만 바꾼")
    w("  같은 문장은 반려다.")
    w("- 수는 숫자로 센다. `세 단계` 가 아니라 `3단계` 다.")
    w("")

    w("## 한 문장에 담는 것")
    w("")
    w("- 한 문장에 한 가지만 담는다. 근거가 셋이면 문장도 셋이다.")
    w("- `그 이유는 ~ 때문이다` 를 쓰지 않는다. 호응이 겹친다.")
    w("- 한 문장 안에서 같은 수를 두 번 적지 않는다.")
    w("- 나열은 `A, B와 C` 다. `A와 B와 C` 는 반려다.")
    w("")

    w("## 모델 성능을 말할 때")
    w("")
    w("성능을 적는 문장은 **셋을 이 차례로** 담는다. 하나라도 빠지면 반려다.")
    w("")
    w("1. 그 모델이 **무엇을 배웠는지** — 자료 이름과 건수를 적는다")
    w("2. 그 자료에서 **얼마나 맞혔는지** (수)")
    w("3. 그 수가 **무슨 뜻인지** (한 마디) — 절에서 처음 나오는 지표에만 붙인다")
    w("")
    w("쓴다: `Yield-BERT는 자기가 배운 Buchwald-Hartwig 반응 1,188건에서")
    w("R2 0.9481, MAE 4.251%p를 냈다.`")
    w("")
    w("**한 문장에 R2 와 MAE 를 함께 적는다.** 둘을 두 문장으로 쪼개지 않는다.")
    w("지표가 무슨 뜻인지는 그 절에서 처음 나올 때 한 번만, 앞선 문장에 따로 적는다")
    w("— `R2는 1에 가까울수록 잘 맞힌 것이고, MAE는 평균 몇 %p 빗나갔는지다.` 처럼.")
    w("성능 문장마다 되풀이하면 절이 글자 상한을 넘는다.")
    w("")
    w("쓰지 않는다: `Yield-BERT는 제 학습 반응군에서 R2 0.9481 을 냈다.`")
    w("")
    w("걸리는 것은 `제 학습 반응군` 이다. 무엇을 배웠는지가 그 말에 뭉개져 있다.")
    w("자료 이름과 건수를 적는다. 수를 둘 쓴 것은 흠이 아니다.")
    w("")
    w("- **한 문장에 도구 하나다.** `A 는 … 냈고, B 는 … 냈으며` 로 이어 붙이면")
    w("  한 문장에 수가 여섯 개 들어가 읽히지 않는다.")
    w("- **한 문장에 수를 셋 넘게 넣지 않는다.** 넘치면 문장을 자른다.")
    w("- 바로 잇따른 두 문장의 머리 열두 자가 같으면 반려다.")
    w("- 성능이 낮은 모델도 낮다고 쓴다. 낮은 것을 숨기면 반려다.")
    w("")

    w("## 수율 축을 말할 때")
    w("")
    w("**수율 축은 성공했다. 실패로 쓰면 반려다.**")
    w("")
    w("| 이렇게 쓴다 | 이렇게 쓰지 않는다 |")
    w("|---|---|")
    w("| 수율 값은 나왔지만 경로를 가르는 근거로는 쓰지 않았다 | 수율 예측은 실패했다 |")
    w("| 오차가 예측이 퍼진 폭의 65% 를 차지해 폭이 오차의 2배에 못 미친다 "
      "| 오차가 예측이 퍼진 폭보다 크다 |")
    w("| 모델이 돌아가지 않은 것이 아니라 차이가 오차에 묻힌 것이다 | 모델이 쓸모없었다 |")
    w("")
    w("**MAE 19.7 은 폭 30.1 보다 작다.** 부등호를 뒤집으면 반려다.")
    w("")
    w("수 두 개를 적고 바로 결론으로 건너뛰지 않는다. 가운데에 그 둘이 무슨")
    w("뜻인지를 장면으로 한 문장 넣는다. `경로 2개의 수율 예측이 10%p 차이 나도")
    w("경로 하나를 재는 값 자체가 평균 19.7%p 씩 흔들린다` 처럼 쓴다.")
    w("")

    return "\n".join(out) + "\n"


# ------------------------------------------------------------ 절별 점검표

# 절 차례는 report_template.md 의 것이다. 여기 적힌 제목과 글자까지 같아야 한다.
SECTIONS = (
    "0. Abstract", "1. Introduction", "2. Tools and Benchmarks",
    "3. Materials and Methods", "4. Results", "5. Discussion",
    "6. Conclusion", "7. Additional Analysis", "8. References",
)

# 절마다 어느 낱말과 어느 서술어를 보는지. 두 시트의 소제목을 가리킨다.
WHERE_TO_LOOK = {
    "0. Abstract": (["물질 이름", "도구 이름", "선별 이름", "수의 이름"],
                    ["방향이 정해진 말", "수율을 말할 때"]),
    "1. Introduction": (["물질 이름", "축 이름"],
                        ["방향이 정해진 말"]),
    "2. Tools and Benchmarks": (["도구 이름", "수의 이름",
                                 "모델 성능을 말하는 용어"],
                                ["방향이 정해진 말", "모델 성능을 말할 때"]),
    "3. Materials and Methods": (["선별 이름", "축 이름", "수의 이름"],
                                 ["방향이 정해진 말"]),
    "4. Results": (["물질마다 정해진 것", "시약과 용매 이름"],
                   ["경로를 뺄 때", "수율을 말할 때", "그림 설명을 쓸 때"]),
    "5. Discussion": (["축 이름", "수의 이름", "모델 성능을 말하는 용어"],
                      ["축이 작동했는지 말할 때", "수율을 말할 때",
                       "모델 성능을 말할 때", "수율 축을 말할 때"]),
    "6. Conclusion": (["물질마다 정해진 것", "축 이름"],
                      ["축이 작동했는지 말할 때"]),
    "7. Additional Analysis": (["물질 이름", "7절에서만 쓰는 이름",
                                "모델 성능을 말하는 용어"],
                               ["한 문장에 담는 것", "모델 성능을 말할 때"]),
    "8. References": ([], []),
}


def placements(outline: str) -> dict:
    """뼈대에서 그림과 표가 어느 절 어디에 오는지 읽는다."""
    out = {s: {"figures": [], "tables": []} for s in SECTIONS}
    for m in re.finditer(r"^### (Figure|Table) (\d+) — (.+)$", outline, re.M):
        kind, num, where = m.group(1), int(m.group(2)), m.group(3).strip()
        sec = next((s for s in SECTIONS if where.startswith(s)), None)
        if sec is None:
            continue
        spot = where[len(sec):].lstrip("절, ").strip() or "이 절 안"
        # 캡션은 바로 아래 블록의 `Figure N: ...` 줄에서 읽는다. 한동안
        # `facts.json` 의 그림 목록 차례가 Figure 번호와 같다고 보고
        # `order[num - 1]` 로 집어 왔는데, 두 차례가 달라서 점검표의 캡션이
        # 통째로 한 칸씩 밀려 있었다. 2절 Figure 3 에 깔때기 캡션(Figure 5의
        # 것)이 붙어 있었고, 보고서가 그쪽을 따랐다면 재현성이 깨진다.
        # 보고서가 맞춰야 하는 글자는 뼈대의 이 줄이므로 여기서 읽는다.
        tail = outline[m.end():m.end() + 400]
        cap_hit = re.search(rf"^{kind} {num}: (.+)$", tail, re.M)
        cap = cap_hit.group(1).strip() if cap_hit else ""
        out[sec]["figures" if kind == "Figure" else "tables"].append(
            (num, spot, cap))
    # 표는 뼈다귀의 번호표에 적혀 있다. `| Table N | <절> | <캡션> |` 꼴이다.
    for m in re.finditer(r"^\|\s*Table (\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$",
                         outline, re.M):
        num, where, cap = int(m.group(1)), m.group(2).strip(), m.group(3).strip()
        # 절 칸에 괄호가 붙어 있으면 그 안이 자리다. 전에는 표의 자리를 무조건
        # `이 절 안` 으로 적었는데, Table 4 는 5절이 아니라 5.1 안에 들어간다.
        # 점검표가 `이 절 안` 이라고 말하고 뼈대가 `5.1 안` 이라고 말하면 모델은
        # 절마다 다른 쪽을 고르고, 같은 결함이 돌아온다.
        spot_hit = re.search(r"\(([^)]+)\)\s*$", where)
        spot = spot_hit.group(1).strip() if spot_hit else "이 절 안"
        head = where[:spot_hit.start()].strip() if spot_hit else where
        sec = next((s for s in SECTIONS if head.startswith(s)), None)
        if sec and not any(n == num for n, *_ in out[sec]["tables"]):
            out[sec]["tables"].append((num, spot, cap))
    return out


def caption_order(final: str) -> dict:
    """확정된 보고서에 캡션이 나오는 차례를 읽는다.

    점검표가 그림을 먼저 묶고 표를 나중에 묶어 내던 때에 2절과 7절의 차례가
    확정본과 뒤집혔다. 점검표는 "이 차례대로, 하나도 빼지 않는다" 라고 못 박는
    파일이라, 뒤집힌 차례가 그대로 지시가 된다. 확정본에서 읽으면 어긋날 수 없다.
    """
    차례 = {}
    for k, raw in enumerate(final.split("\n")):
        m = re.match(r"^(Figure|Table) (\d+):", raw.strip())
        if m:
            차례[(m.group(1), int(m.group(2)))] = k
    return 차례


def checklist_md(facts: dict, outline: str, final: str) -> str:
    place = placements(outline)
    caps = {fa["label"]: (fa.get("value") or {}).get("caption", "")
            for fa in section_facts(facts, "그림 목록")}
    order = [fa["label"] for fa in section_facts(facts, "그림 목록")]
    out: list[str] = []
    w = out.append

    w("# 절별 점검표")
    w("")
    w("절을 하나 쓸 때마다 **이 파일의 그 절 부분을 찾아 읽는다.** 낱말과 서술어는")
    w("`keywords.md` 와 `predicates.md` 의 가리킨 소제목에서 꺼낸다. 숫자는")
    w("`facts.json` 에서 꺼낸다. 이 파일은")
    w("`scripts/make_reference_sheets.py` 가 뽑는다. 손으로 고치지 않는다.")
    w("")
    w("절을 다 썼으면 **`다 쓰고 확인할 것` 을 하나씩 짚는다.** 하나라도 아니면")
    w("그 절을 다시 쓴다.")
    w("")

    for sec in SECTIONS:
        kw, pr = WHERE_TO_LOOK.get(sec, ([], []))
        figs = place[sec]["figures"]
        tabs = place[sec]["tables"]
        w(f"## {sec}")
        w("")
        if kw:
            w("**쓸 낱말** — `keywords.md` 에서 본다: "
              + ", ".join(f"`{x}`" for x in kw))
            w("")
        if pr:
            w("**쓸 서술어** — `predicates.md` 에서 본다: "
              + ", ".join(f"`{x}`" for x in pr))
            w("")
        if figs or tabs:
            w("**이 절에 들어가는 그림과 표** (이 차례대로, 하나도 빼지 않는다)")
            w("")
            w("| 번호 | 캡션 | 자리 |")
            w("|---|---|---|")
            # 그림을 먼저 다 적고 표를 나중에 적으면 확정본과 차례가
            # 뒤집힌다 (2절은 Table 1 이 먼저, 7절은 Table 5 가 먼저다).
            순서 = caption_order(final)
            섞음 = ([("Figure", num, spot, cap) for num, spot, cap in figs]
                    + [("Table", num, spot, cap) for num, spot, cap in tabs])
            섞음.sort(key=lambda x: 순서.get((x[0], int(x[1])), 10 ** 6))
            for 종류, num, spot, cap in 섞음:
                w(f"| {종류} {num} | {cap} | {spot} |")
            w("")
        w("**다 쓰고 확인할 것**")
        w("")
        w("- [ ] 절 제목이 `" + sec + "` 그대로다")
        if figs:
            w(f"- [ ] 그림 {len(figs)}장이 위 차례대로 들어갔다. "
              "번호를 건너뛰거나 바꾸지 않았다")
            w("- [ ] 그림마다 바로 아래에 `Figure N: <캡션>` 한 줄이 있고, "
              "캡션이 위 표와 글자까지 같다")
            w("- [ ] 캡션 아래에 설명 문장을 따로 쓰지 않았다")
            w("- [ ] 캡션을 문장형으로 맺지 않았다")
            w("- [ ] 본문이 캡션에 적은 숫자를 되읊지 않는다")
        if tabs:
            w(f"- [ ] 표 {len(tabs)}개가 들어갔고 `Table N: <캡션>` 을 붙였다")
            w("- [ ] 표의 값을 본문에서 다시 적지 않았다")
        if sec in ("5. Discussion", "7. Additional Analysis") and (figs or tabs):
            w("- [ ] 그림이나 표를 늘어놓기만 하지 않고, 본문이 그것에서 "
              "무엇이 읽히는지를 번호를 불러 가며 받았다")
        if sec == "7. Additional Analysis":
            w("- [ ] 소절 네 개가 7.1 7.2 7.3 7.4 차례로 있다")
        w("- [ ] 쓴 숫자가 전부 `facts.json` 에 있고, 그 수가 무엇의 수인지 "
          "`keywords.md` 의 이름대로 불렀다")
        w("- [ ] 방향이 있는 말을 `predicates.md` 에 적힌 방향으로 썼다")
        w("- [ ] 본문 문장 수가 `report_outline.md` 의 이 절 상한 안이다")
        w("- [ ] `A와 B와 C` 꼴이 없다. 나열은 `A, B와 C` 다")
        w("")

    w("## 보고서를 다 썼을 때")
    w("")
    w(f"- [ ] 그림 {len(order)}장이 전부 들어갔다. 번호가 1부터 {len(order)}까지 "
      "빠짐없이 이어진다")
    n_tab = sum(len(place[x]["tables"]) for x in SECTIONS)
    w(f"- [ ] 표 {n_tab}개가 전부 들어갔다. 번호가 1부터 {n_tab}까지 "
      "빠짐없이 이어진다")
    w("- [ ] 절이 0절 Abstract 부터 8절 References 까지 아홉 개이고, 그 뒤에 "
      "`참고한 저장소` 가 하나 더 있다. 그 아래 소절은 5.1 과 7.1~7.4 "
      "다섯이다. 절을 더하거나 빼거나 합치지 않았다")
    w("- [ ] `읽음 표시` 줄이 본문에 들어가지 않았다")
    w("")
    return "\n".join(out) + "\n"


def template_md(final: str) -> str:
    """확정본의 차례를 그대로 베껴 빈 서식을 만든다.

    손으로 쓰던 때에 절 구조를 여섯 자리에서 틀리게 말했다 — 5절을 "네 문단"
    이라 하고, 7.4 를 "본문 뒤에 그림" 이라 하고(뼈대가 과거 흠으로 적어 둔
    바로 그 꼴이다), 2절의 도구 여덟을 줄마다 떼라고 했다. SKILL.md 가 이
    파일을 맨 처음 통째로 읽으라 하므로 모델은 틀린 구조부터 본다.

    여기서는 **자리만** 적는다. 문장 수도 문단 수도 적지 않는다 — 그것은
    report_outline.md 와 placement.md 의 몫이고, 두 곳에 적으면 모델이
    가까운 쪽을 따른다.
    """
    머리 = [
        "# 보고서 뼈대",
        "",
        "절 제목과 차례는 아래 그대로다. 절을 더하거나 빼거나 합치지 않는다.",
        "",
        "**수는 여기 적지 않는다.** 문장 수는 `report_outline.md` 의",
        "`본문 상한: N문장` 줄이, 문단 수와 문단별 글자 수는 `placement.md` 가",
        "유일한 기준이다. 한 가지를 두 파일이 말하면 모델은 가까운 쪽을 따른다.",
        "",
        "`<본문>` 은 문단 하나가 들어갈 자리다. 몇 문장을 쓸지는 뼈대가 말한다.",
        "`<Figure N>` 과 `<Table N>` 은 그림·표와 그 캡션이 통째로 들어갈 자리다.",
        "",
        "**이 꺾쇠 표시는 자리를 가리킬 뿐이고 보고서에 남기지 않는다.** 그 자리에",
        "글을 써 넣으면서 표시는 지운다. `</본문>` 같은 닫는 표시는 없다. 표시를",
        "남기면 검사기가 그 줄을 문단 하나로 세어, 못 박은 문장이 모두 한 문단씩",
        "밀린 자리에 앉은 것으로 잡힌다.",
        "캡션 글자는 지어내지 않는다 — `facts.json` 의 그림 목록에 적힌 것을 옮긴다.",
        "캡션은 **그림 아래, 표 아래**에 한 줄만 온다. 캡션 아래에 설명 문장을",
        "따로 두지 않는다.",
        "",
        "이 파일은 확정된 보고서에서 뽑아 만든다. 손으로 고치지 않는다 —",
        "`scripts/make_reference_sheets.py` 를 고쳐야 바뀐다.",
        "",
        "---",
        "",
    ]
    몸 = []
    앞이문단 = False
    for raw in final.split("\n"):
        l = raw.strip()
        if not l:
            # 빈 줄이 문단 경계다. 그냥 건너뛰면 이어지는 문단 둘이 <본문>
            # 하나로 세어져, 서식이 확정본보다 문단이 적다고 말한다.
            # 3절이 5문단인데 3개, 6절이 3문단인데 1개로 나왔다.
            앞이문단 = False
            continue
        if l.startswith("#"):
            몸.append("")
            몸.append(l)
            앞이문단 = False
        elif l.startswith("!["):
            continue                      # 그림 파일 줄은 다음 캡션과 한 덩이다
        elif l.startswith("Figure ") and ":" in l:
            몸.append(f"<{l.split(':')[0].strip()}>")
            앞이문단 = False
        elif l.startswith("Table ") and ":" in l:
            몸.append(f"<{l.split(':')[0].strip()}>")
            앞이문단 = False
        elif l.startswith("|"):
            continue                      # 표의 행은 캡션이 대표한다
        else:
            if not 앞이문단:
                몸.append("<본문>")
                앞이문단 = True
    out = "\n".join(머리) + "\n".join(몸).lstrip("\n") + "\n"
    # 보고서 제목 바로 다음 줄은 학과·학번·이름이지 문단이 아니다.
    # 그것까지 <본문> 으로 적으면 모델이 거기에 글을 쓴다.
    #
    # 자리만 비워 두었더니 모델이 `화학과` 라고 지어냈다. 과목 이름에서
    # 짐작한 것이다. 학과·학번·이름은 자리가 아니라 **사실**이고, 시트에도
    # 없어서 모델이 기댈 데가 없었다. 확정본의 그 줄을 그대로 옮긴다.
    줄들 = final.split("\n")
    머리글 = [l for l in 줄들 if l.startswith("# ")]
    if 머리글:
        k = 줄들.index(머리글[0])
        쓴이 = next((l.strip() for l in 줄들[k + 1:k + 4] if l.strip()), "")
        if 쓴이 and not 쓴이.startswith("#"):
            out = out.replace(f"{머리글[0].strip()}\n<본문>",
                              f"{머리글[0].strip()}\n{쓴이}", 1)
    return out


def tables_md(final: str) -> str:
    """확정된 보고서에서 표 일곱 개를 통째로 뽑아 적는다.

    표를 모델이 제 손으로 짜면 열이 사라진다. Table 3 은 온도 칸이 빠져
    그 칸을 설명하는 문장만 남았고, Table 6 은 행 셋이 통째로 다른 것으로
    바뀌었으며, Table 7 은 `상태가 갈린 물질` 표에 `액체` 행이 섞였다.
    열이 어디 적혀 있는지가 뼈대 여기저기 흩어져 있었고 Table 3 은 아예
    없었다. 여기 한곳에 모아 글자 그대로 옮기게 한다.
    """
    import re
    out = ["# 표 일곱 개", "",
           "**표는 지어내지 않는다. 아래 것을 글자 그대로 옮겨 적는다.**",
           "열 이름, 열 수, 행 차례, 칸 안의 값까지 그대로다. 칸을 더하거나",
           "빼지 않는다.", "",
           "표마다 바로 아래에 캡션 한 줄이 오고, 그 캡션은 `facts.json` 의",
           "그림·표 목록에 적힌 것을 옮긴다. 캡션 아래에 설명 문장을 따로",
           "두지 않는다. 표가 말한 수를 본문 문장으로 되풀이하지 않는다.", ""]
    블록 = re.findall(r"(?:^|\n)((?:\|[^\n]*\n)+)", final)
    for i, b in enumerate(블록, 1):
        out.append(f"## Table {i}")
        out.append("")
        out.extend(b.strip().split("\n"))
        out.append("")
    out.append("위 일곱 개가 보고서에 들어갈 표의 전부다. 여덟째 표를 만들지")
    out.append("않는다.")
    return "\n".join(out)


def facts_md(facts: dict) -> str:
    """`facts.json` 을 사람이 읽는 꼴로 푼다.

    같은 자료의 다른 표현이다. 수의 출처는 `facts.json` 하나뿐이고 이 파일은
    그것을 읽기 쉽게 편 것이므로, 둘이 어긋날 수가 없다 — 이 파일이 그
    json 에서 뽑혀 나온다.

    왜 만드나. 145KB 짜리 json 을 통째로 읽히면 모델이 끝까지 못 읽고 제
    요약 스크립트를 지어낸 판이 있었다. 한 줄에 한 항목씩 `- **라벨**: 값`
    으로 펴 두면 절마다 필요한 자리만 찾아 읽을 수 있다.

    값이 묶음(dict, list)인 항목은 풀어 적는다. json 에서는 중괄호 안에
    숨어 있어 모델이 그 안의 수를 못 찾고 지나쳤다.
    """
    out = ["# 숫자 시트 (읽는 꼴)", "",
           f"> {facts.get('rule', '')}", "",
           "**기계가 읽는 원본은 `facts.json` 이다.** 이 파일은 같은 자료를",
           "읽기 쉽게 편 것이고, 그 json 에서 뽑혀 나온다. 수를 고치려면",
           "실험 생성기를 다시 돌린다.", "",
           f"읽음 표시는 `facts.json` 의 `read_token` 을 쓴다: "
           f"`{facts.get('read_token', '')}`", ""]

    def 값글(v) -> str:
        if isinstance(v, dict):
            return ", ".join(f"{k} {값글(x)}" for k, x in v.items())
        if isinstance(v, list):
            return ", ".join(값글(x) for x in v)
        if isinstance(v, bool):
            return "그렇다" if v else "아니다"
        if v is None:
            return "없음"
        if isinstance(v, float):
            return f"{v:,.4f}".rstrip("0").rstrip(".")
        if isinstance(v, int):
            return f"{v:,}"
        return str(v)

    for s in facts.get("sections", []):
        out.append(f"## {s.get('title', '')}")
        out.append("")
        if s.get("note"):
            out.append(f"*{s['note']}*")
            out.append("")
        for f in s.get("facts", []):
            단위 = f" {f['unit']}" if f.get("unit") else ""
            줄 = f"- **{f.get('label', '')}**: {값글(f.get('value'))}{단위}"
            꼬리 = []
            if f.get("source"):
                꼬리.append(f.get("source"))
            if f.get("measured_with"):
                꼬리.append(f"잰 방법 — {f['measured_with']}")
            if f.get("measured_on"):
                꼬리.append(f"잰 날 {f['measured_on']}")
            if 꼬리:
                줄 += "  <sub>" + " / ".join(꼬리) + "</sub>"
            out.append(줄)
        out.append("")
    return "\n".join(out)


def main() -> int:
    facts = load(REFS / "facts.json")
    routes = load(ROOT / "experiment" / "recommendation" / "routes.json")
    try:
        names = load(ROOT / "scripts" / "reagent_names.json")
    except FileNotFoundError:
        names = {"map": {}}

    with io.open(REFS / "report_outline.md", encoding="utf-8") as fh:
        outline = fh.read()
    with io.open(ROOT / "report" / "report.final.md", encoding="utf-8") as fh:
        final = fh.read()

    import hashlib
    for name, text in (("keywords.md", keywords_md(facts, routes, names)),
                       ("predicates.md", predicates_md(facts, routes)),
                       ("writing_checklist.md", checklist_md(facts, outline, final)),
                       ("report_template.md", template_md(final)),
                       ("tables.md", tables_md(final)),
                       ("facts.md", facts_md(facts))):
        # 읽음 표시를 여기서 찍는다. 손으로 찍으면 다시 뽑을 때 날아간다.
        tok = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12].upper()
        tok = "-".join(tok[i:i + 4] for i in range(0, 12, 4))
        if name == "facts.md":
            # 이 파일은 `facts.json` 의 read_token 을 쓴다. 제 표시를 또 붙이면
            # 한 자료에 표시가 둘이 되어 모델이 어느 것을 적을지 헷갈린다.
            tok = facts.get("read_token", tok)
            text = text.rstrip() + "\n"
        else:
            text = text.rstrip() + f"\n\n읽음 표시: {tok}\n"
        path = REFS / name
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"  {path.relative_to(ROOT)}  {len(text):,} 글자  읽음 표시 {tok}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
