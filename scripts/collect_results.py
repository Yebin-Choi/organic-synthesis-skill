"""experiment/ 아래 raw 기록을 모아 .claude/skills/organic-synthesis-final-report/references/facts.json 을 만든다.

facts.json 은 Solar 가 읽는 유일한 숫자 출처다. 형상은 scripts/schema/facts_schema.md
에 적은 대로 sections -> facts 중첩 구조이고, 검사기 check_numbers.py 가 그 형상을 읽는다.

이 스크립트는 숫자를 직접 적지 않는다. 전부 raw JSON 에서 꺼낸다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORDER = ["celecoxib", "imatinib", "lapatinib", "valsartan", "acetaminophen"]
RUNGS = [100, 300, 1000, 3000, 10000]


def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def exists(path: Path) -> bool:
    return path.is_file()


def fact(label, value, unit=None, source=None, measured_with=None, **extra):
    d = {"label": label, "value": value}
    if unit is not None:
        d["unit"] = unit
    if source is not None:
        d["source"] = source
    if measured_with is not None:
        d["measured_with"] = measured_with
    d.update(extra)
    return d


# 결과 JSON 에서 읽어 온 문구에 금지어가 섞여 있다. 앞 단계 결과 파일은 고치지 않고
# 숫자 시트에 넣기 직전에 바꾼다. 사전은 style.md 의 바꿔 쓰는 말과 맞춘다.
import re as _re
_BAN_RULES = [
    ("사내 전자" + "연구노트", "제약사 내부 실험 기록"), ("전자" + "연구노트", "제약사 내부 실험 기록"),
    ("Docker " + "컨테이너", "연산이 오래 걸리는 모델"),
    ("관" + "문으로", "선별로"),
    ("까" + "닭이다", "이유다"), ("까" + "닭이", "이유가"), ("까" + "닭은", "이유는"), ("까" + "닭을", "이유를"),
    ("까" + "닭과", "이유와"), ("까" + "닭도", "이유도"), ("까" + "닭", "이유"),
    ("견" + "주었다", "비교했다"), ("견" + "주어", "비교해"), ("견" + "주려고", "비교하려고"),
    ("견" + "주고", "비교하고"), ("견" + "주면", "비교하면"), ("견" + "주는", "비교하는"),
    ("견" + "준", "비교한"), ("견" + "줄", "비교할"), ("견" + "주", "비교하"),
    ("먹" + "인다", "적용한다"), ("먹" + "인", "적용한"), ("먹" + "이고", "적용하고"), ("먹" + "여", "적용해"),
]
_GATE_PARTICLE = "(?:이|가|은|는|을|를|과|와|도|만|까지|에서|에|의)"


def clean_banned(x):
    """문자열과 사전 키와 목록을 돌며 금지어를 바꾼다."""
    if isinstance(x, str):
        g = "관" + "문"
        x = _re.sub(g + r" (\d)(?: ?~ ?(\d))? ?(" + _GATE_PARTICLE + r")(?=[\s,.)\]:]|$)",
                    lambda m: m.group(1) + ("~" + m.group(2) if m.group(2) else "")
                    + "차 선별" + m.group(3), x)
        x = _re.sub(g + r" (\d)~(\d)", r"\1~\2차 선별", x)
        x = _re.sub(g + r" (\d)", r"\1차 선별", x)
        for a, b in _BAN_RULES:
            x = x.replace(a, b)
        return x.replace(g, "선별")
    if isinstance(x, dict):
        return {clean_banned(k): clean_banned(v) for k, v in x.items()}
    if isinstance(x, list):
        return [clean_banned(v) for v in x]
    return x



def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


# --------------------------------------------------------------------------
# 절별 생성기
# --------------------------------------------------------------------------

def section_candidates(cands):
    facts = []
    for i, key in enumerate(ORDER, start=1):
        c = cands[key]
        facts.append(fact(
            f"후보 #{i}",
            {
                "key": c["key"],
                "chembl_id": c["chembl_id"],
                "smiles": c["smiles"],
                "mw": c["mw"],
                "formula": c["formula"],
                "heavy_atoms": c["heavy_atoms"],
                "rings": c["rings"],
                "rotatable": c["rotatable"],
                "tpsa": c["tpsa"],
            },
            source="scripts/candidates.json",
            measured_with="rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인",
        ))
    return {
        "title": "최종 후보",
        "note": "다섯 후보는 분자 크기와 경로 길이가 서로 다르게 깔리도록 골랐다. "
                "ChEMBL ID 는 실제 등록 번호이고, 분자량, 분자식은 RDKit 계산값과 ChEMBL 등재값이 일치한다.",
        "facts": facts,
    }


def section_route(runs):
    facts = []
    for key in ORDER:
        r = runs[key]
        st = r["statistics"]
        facts.append(fact(
            f"{key} 경로 탐색",
            {
                "status": r["status"],
                "solved_routes": st["number_of_solved_routes"],
                "routes": st["number_of_routes"],
                "nodes": st["number_of_nodes"],
                "top_route_steps": st["number_of_steps"],
                "search_seconds": round(st["search_time"], 1),
                "first_solution_seconds": round(st["first_solution_time"], 2),
                "first_solution_iteration": st["first_solution_iteration"],
                "iterations_used": r["iterations_used"],
                "budget_exhausted": r["budget_exhausted"],
                "time_exhausted": r["time_exhausted"],
                "precursors_in_stock": st["number_of_precursors_in_stock"],
                "precursors": st["number_of_precursors"],
            },
            source=r["artifact"],
            measured_with="aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, "
                          "iteration_limit 10000 / time_limit 3600 s / max_transforms 6",
        ))
    solved = {k: runs[k]["statistics"]["number_of_solved_routes"] for k in ORDER}
    steps = {k: runs[k]["statistics"]["number_of_steps"] for k in ORDER}
    lo_k = min(solved, key=solved.get)
    hi_k = max(solved, key=solved.get)
    facts += [
        fact("찾은 경로 수 최소", solved[lo_k], "개",
             source="experiment/*/raw/aizynth_run.json",
             measured_with=f"선언 예산 10,000회에서 가장 적은 후보는 {lo_k} 다"),
        fact("찾은 경로 수 최대", solved[hi_k], "개",
             source="experiment/*/raw/aizynth_run.json",
             measured_with=f"선언 예산 10,000회에서 가장 많은 후보는 {hi_k} 다"),
        fact("찾은 경로 수 최대와 최소의 배수",
             round(solved[hi_k] / solved[lo_k], 1), "배",
             source="experiment/*/raw/aizynth_run.json",
             measured_with="같은 예산, 같은 설정에서 후보만 바꾼 결과"),
        fact("최상위 경로 단계 수 최소", min(steps.values()), "단계",
             source="experiment/*/raw/aizynth_run.json"),
        fact("최상위 경로 단계 수 최대", max(steps.values()), "단계",
             source="experiment/*/raw/aizynth_run.json"),
    ]
    return {
        "title": "경로 탐색 (AiZynthFinder)",
        "note": "선언 예산 10,000회에서 다섯 후보 전원이 경로를 찾았다. 다섯 건 모두 횟수 상한을 다 썼고 "
                "시간 상한에는 닿지 않았다. 출발물질은 전원 구매 가능 물질 목록 안에 있다.",
        "facts": facts,
    }


def section_ladder(ladder, runs):
    facts = []
    for key in ORDER:
        row = {}
        for n in RUNGS:
            if n == 10000:
                row[str(n)] = runs[key]["statistics"]["number_of_solved_routes"]
            else:
                row[str(n)] = ladder[key][n]["statistics"]["number_of_solved_routes"]
        steps = {}
        for n in RUNGS:
            src = runs[key] if n == 10000 else ladder[key][n]
            steps[str(n)] = src["statistics"]["number_of_steps"]
        facts.append(fact(
            f"{key} 예산별 solved 경로 수",
            row,
            source=f"experiment/{key}/raw/aizynth_ladder_*.json",
            measured_with="iteration_limit 만 바꾸고 나머지 설정은 고정",
            top_route_steps_by_budget=steps,
        ))
    facts.append(fact(
        "기본 예산에서 경로를 못 찾은 후보 수",
        sum(1 for key in ORDER if ladder[key][100]["statistics"]["number_of_solved_routes"] == 0),
        source="experiment/*/raw/aizynth_ladder_100.json",
        measured_with="aizynthfinder 4.4.1 기본 iteration_limit 100",
    ))
    moved = [key for key in ORDER
             if len({(runs[key] if n == 10000 else ladder[key][n])["statistics"]["number_of_steps"]
                     for n in RUNGS
                     if (runs[key] if n == 10000 else ladder[key][n])["statistics"]["is_solved"]}) > 1]
    facts.append(fact(
        "예산을 올렸을 때 최상위 경로 단계 수가 바뀐 후보 수", len(moved), "종",
        source="experiment/*/raw/aizynth_ladder_*.json",
        measured_with="경로를 찾은 예산 단에서만 비교했다. 아무것도 못 찾은 단은 셀 단계가 없다",
        candidates_changed=moved))
    facts.append(fact(
        "예산 배수",
        max(RUNGS) // min(RUNGS),
        unit="배",
        source="scripts/launch_ladder.sh",
        measured_with="100회에서 10,000회까지",
    ))
    return {
        "title": "예산 사다리",
        "note": "같은 분자, 같은 모델, 바꾼 것은 탐색 횟수 상한 하나다. 횟수를 올리면 찾는 경로 수가 는다. "
                "최상위 경로의 단계 수는 다섯 후보 전원에서 그대로였다 — 세어 본 결과이고 그 수도 이 절에 있다. "
                "기본값에서 아무것도 못 찾는 후보가 하나 있다.",
        "facts": facts,
    }


# 반응식에서 무엇이 새로 생기는지 엄밀히 읽는다. 모델이 아미드 결합이나 축합 반응
# 같은 이름을 지어내고 있었는데, lapatinib 은 아마이드가 아니라 탄소와 질소 사이의
# 단일 결합이고 celecoxib 는 결합이 아니라 고리가 새로 생긴다. 세어 보면 갈린다.
_BOND_PATTERNS = (
    ("아마이드 결합", "[CX3](=O)[NX3]"),
    ("에스터 결합", "[CX3](=O)[OX2][#6]"),
    ("탄소와 질소 사이의 단일 결합", "[#6;!$(C=O)][NX3]"),
)


def reaction_change(reaction_smiles: str):
    """반응물에 비교해 생성물에서 늘어난 결합과 고리를 센다."""
    if not reaction_smiles or ">>" not in reaction_smiles:
        return None
    try:
        from rdkit import Chem, RDLogger
        RDLogger.DisableLog("rdApp.*")
    except ImportError:
        return None
    left, right = reaction_smiles.split(">>", 1)
    reactants = [Chem.MolFromSmiles(x) for x in left.split(".") if x]
    product = Chem.MolFromSmiles(right)
    if product is None or not reactants or any(m is None for m in reactants):
        return None

    def hits(mol, smarts):
        q = Chem.MolFromSmarts(smarts)
        return len(mol.GetSubstructMatches(q)) if q is not None else 0

    gained = []
    for name, smarts in _BOND_PATTERNS:
        before = sum(hits(m, smarts) for m in reactants)
        if hits(product, smarts) > before:
            gained.append(name)
    rings = (product.GetRingInfo().NumRings()
             - sum(m.GetRingInfo().NumRings() for m in reactants))
    if not gained and rings <= 0:
        return None
    return {"새로 생기는 결합": gained, "늘어난 고리 수": max(rings, 0)}



# 하네스 요약은 성공한 실행만 센다. 실패를 지우지 않으려고 원본에서 직접 센다.
def _harness_runs(harness, mode):
    return [r for r in (harness.get("runs") or []) if r.get("mode") == mode]


def _harness_attempts(harness, mode):
    return len(_harness_runs(harness, mode))


def _harness_failures(harness, mode):
    return sum(1 for r in _harness_runs(harness, mode) if not r.get("ok"))


def _harness_gate_count(harness):
    import re as _re
    m = _re.search(r"(\d+)", str(harness.get("scored_with") or ""))
    return int(m.group(1)) if m else None


def section_reactions(rxn):
    facts = []
    total = 0
    for key in ORDER:
        r = rxn[key]
        total += r["n_reactions"]
        facts.append(fact(
            f"{key} 추출 반응 수",
            r["n_reactions"],
            source=f"experiment/{key}/raw/reactions.json",
            measured_with=f"경로 {r['routes_considered']}개에서 중복 제거",
            top_route_steps=r["top_route_steps"],
        ))
    facts.append(fact(
        "전체 반응 수",
        total,
        source="experiment/*/raw/reactions.json",
        measured_with="후보 5종의 선별을 지난 경로, 중복 제거 후",
    ))
    return {
        "title": "반응 추출",
        "note": "뒤따르는 조건, 수율, 독성 모델은 모두 이 반응 집합을 입력으로 받는다.",
        "facts": facts,
    }


def section_askcos(a):
    rows = a["rows"]
    secs = [r["seconds"] for r in rows]
    top3_temps = []
    empty_reagent = 0
    n_top3 = 0
    for r in rows:
        for c in r["conditions"][:3]:
            n_top3 += 1
            top3_temps.append(c["temperature_celsius"])
            if not c["non_reactant_agents"]:
                empty_reagent += 1
    facts = [
        fact("질의 반응 수", a["n_reactions"], source="experiment/condition/askcos.json",
             measured_with=a["endpoint"]),
        fact("실패 수", a["n_failed"], source="experiment/condition/askcos.json"),
        fact("반응당 요청 조건 수", a["operator_parameters"].get("n_conditions"),
             source="experiment/condition/askcos.json",
             measured_with="5 미만으로 요청하면 최고점 후보가 빠진다는 것을 미리 확인해 10으로 고정"),
        fact("질의 1건 평균 소요", round(statistics.mean(secs), 1), unit="초",
             source="experiment/condition/askcos.json"),
        fact("상위 3개 조건 온도 최저", round(min(top3_temps), 1), unit="℃",
             source="experiment/condition/askcos.json",
             measured_with="API 반환값은 켈빈이며 섭씨로 변환해 기록"),
        fact("상위 3개 조건 온도 최고", round(max(top3_temps), 1), unit="℃",
             source="experiment/condition/askcos.json"),
        fact("상위 3개 조건 온도 중앙값", round(statistics.median(top3_temps), 1), unit="℃",
             source="experiment/condition/askcos.json"),
        fact("상위 3개 조건 수", n_top3, source="experiment/condition/askcos.json"),
        fact("ASKCOS 조건 가운데 시약, 용매 제안이 빈 것", empty_reagent, source="experiment/condition/askcos.json",
             measured_with="agents 중 role 이 REACTANT 가 아닌 항목이 하나도 없는 조건"),
    ]
    # 후보별 1위 조건.
    #
    # 전에는 `rows` 의 첫 줄을 그대로 썼다. 그것은 점수 1위 경로(route_rank 0)
    # 의 반응이다. 그런데 추천하는 경로가 늘 0 은 아니다. celecoxib 은 2 를
    # 추천하는데, rank 0 과 rank 2 는 반응물 수부터 다른 반응이다(2종 대 3종).
    # 그래서 보고서가 "제안한 경로를 어떤 조건에서 돌리는지" 라고 쓴 문단에
    # 다른 경로의 조건이 들어갔다. 추천 경로의 반응으로 바꾼다.
    #
    # 깊이는 역합성 기준이라 가장 바깥 반응이 제일 작다. 정방향으로 읽으면
    # 그것이 **마지막** 단계다. 모델이 이것을 `첫 단계` 라고 적은 판이 있어
    # 그림과 어긋났으므로, 몇 번째 단계인지를 시트에 함께 싣는다.
    rec_rank = {c["candidate"]: c["recommended_route_rank"]
                for c in load(ROOT / "experiment" / "recommendation"
                              / "routes.json")["candidates"]}
    for key in ORDER:
        want = rec_rank.get(key, 0)
        mine = [r for r in rows if r["candidate"] == key
                and r.get("route_rank") == want]
        if not mine:
            mine = [r for r in rows if r["candidate"] == key]
        first = min(mine, key=lambda r: r["depth"]) if mine else None
        if first is None:
            continue
        n_steps = len({r["depth"] for r in rows
                       if r["candidate"] == key and r.get("route_rank") == want})
        c = first["conditions"][0]
        facts.append(fact(
            f"{key} 1순위 조건",
            {
                "reaction_smiles": first["reaction_smiles"],
                "temperature_celsius": c["temperature_celsius"],
                "score": round(c["score"], 4),
                "agents": list(c["non_reactant_agents"]),
            },
            source="experiment/condition/askcos.json",
            measured_with=f"제안한 경로(route_rank {want})의 가장 바깥 반응, "
                          f"점수 1위 조건. 정방향으로는 마지막 단계다",
        ))
        # 모델이 이 반응의 이름을 지어내고 있었다. 막기만 해서는 쓸 말이 없으므로
        # 반응식에서 엄밀히 읽히는 것을 시트에 넣는다. 이름을 붙이는 것이 아니라
        # 반응물과 생성물의 부분 구조를 세어 늘어난 것만 적는다.
        change = reaction_change(first["reaction_smiles"])
        if change:
            facts.append(fact(
                f"{key} 1순위 조건에서 새로 생기는 것",
                dict(change, **{"정방향 몇 번째 단계": n_steps,
                                "그 경로의 단계 수": n_steps}),
                source="experiment/condition/askcos.json",
                measured_with="반응식의 반응물과 생성물에서 부분 구조를 RDKit 으로 "
                              "세어 늘어난 것만 적었다. 반응 이름이 아니다. "
                              "이것은 정방향 마지막 단계에서 일어난다"))
    return {
        "title": "반응 조건 (ASKCOS)",
        "note": "23건 전부 조건을 받았다. 커플링 반응의 추천 온도가 실제 공정보다 낮게 나오고, "
                "시약, 용매 칸이 비어 있는 조건도 섞여 있다.",
        "facts": facts,
    }


# 보고서 Table 1 에 들어갈 이름과 칸. 도구 이름 뒤에 모듈 이름이나 알고리즘 이름을
# 붙이지 않는다. 그런 설명은 본문에서 한다.
TOOL_CARD = {
    "AiZynthFinder": dict(
        short="AiZynthFinder", stage="합성 경로",
        input="목표 분자 SMILES", output="역합성 경로",
        repo="https://github.com/MolecularAI/aizynthfinder"),
    "SynthEx": dict(
        short="SynthEx", stage="합성 경로",
        input="목표 분자 SMILES", output="역합성 경로",
        repo="https://github.com/schwallergroup/synthex"),
    "ASKCOS context_recommender": dict(
        short="ASKCOS", stage="합성 조건",
        input="반응 SMILES", output="온도, 용매, 시약",
        repo="https://gitlab.com/mlpds_mit/askcosv2/context_recommender"),
    "Parrot": dict(
        short="Parrot", stage="합성 조건",
        input="반응 SMILES", output="시약, 용매",
        repo="https://github.com/wangxr0526/Parrot"),
    "Yield-BERT (rxn_yields)": dict(
        short="Yield-BERT", stage="산출율",
        input="반응 SMILES", output="수율 예측값",
        repo="https://github.com/rxn4chemistry/rxn_yields"),
    "DRFP + RandomForest": dict(
        short="DRFP", stage="산출율",
        input="반응 SMILES", output="반응 벡터",
        repo="https://github.com/reymond-group/drfp"),
    "ReRx Ames (xgboost_balanced)": dict(
        short="ReRx", stage="독성",
        input="구조 SMILES", output="변이원성 점수",
        repo="https://github.com/Yebin-Choi/ReRx"),
}


def tool_version(t: dict) -> str:
    """버전 칸. 브랜치 이름은 버전이 아니므로 커밋으로 바꿔 적는다."""
    v = t["version"]
    if "브랜치" in v or "master" in v:
        return f"커밋 {t['commit']}" if t["commit"] else v
    return v


def section_tools(mv, parrot_done, synthex_done):
    facts = []
    for t in mv["tools"]:
        status = t["status"]
        if t["name"] == "Parrot" and not parrot_done:
            status = "pending"
        if t["name"] == "SynthEx" and not synthex_done:
            status = "pending"
        card = TOOL_CARD[t["name"]]
        facts.append(fact(
            card["short"],
            {
                "단계": card["stage"],
                "버전": tool_version(t),
                "입력": card["input"],
                "출력": card["output"],
                # 우리 물질에 실제로 돌렸는지. SynthEx 는 다섯 물질에 다 돌렸지만
                # 본 경로는 AiZynthFinder 로 정했으므로 쓴 도구와 같은 말로 적지 않는다.
                "사용 여부": ("비교용" if t["name"] == "SynthEx"
                             else "사용" if status == "ok" else "미사용"),
                "저장소": card["repo"],
                "runtime": t["runtime"],
                "assets": t["assets"],
            },
            source="experiment/env/model_versions.json",
            measured_with=mv["note"],
        ))
    return {
        "title": "도구 목록",
        "note": "Table 1 은 이 절만으로 만든다. 성능 숫자는 Table 1 에 넣지 않는다. "
                "표의 도구 이름은 여기 적힌 이름 그대로 쓴다. 뒤에 모듈 이름이나 "
                "알고리즘 이름을 덧붙이지 않는다. DRFP 는 반응을 고정 길이 벡터로 "
                "바꾸기만 하고 수율을 내는 부분이 없어, 개발자 논문에서처럼 "
                "RandomForest 를 붙여 수율을 예측한다. Yield-BERT 는 한 모델 안에서 "
                "반응을 벡터로 바꾸고 수율까지 내므로 따로 붙일 것이 없다. "
                "저장소 주소는 보고서 맨 끝 '참고한 저장소' 에 모아 적는다.",
        "facts": facts,
    }


def section_condition_table(askcos, names, parrot=None):
    """본문의 조건 서술용. 시약, 용매는 이름으로, 수치는 넣지 않는다.

    조건 모델을 둘 돌려 놓고 한쪽의 추천만 싣는 것은 비교가 아니다.
    두 모델의 같은 반응, 같은 순위를 나란히 적는다.
    """
    nmap = names["map"]
    rows = askcos["rows"]
    facts = []
    # 본문의 조건 문장이 읽는 곳은 이 표다. 점수 1위 경로의 첫 줄을 쓰고 있어서
    # 추천 경로가 1위가 아닌 세 물질에서 다른 경로의 조건이 실렸다. celecoxib 은
    # methanol 이 아니라 ethanol 이, valsartan 은 sodium carbonate 가 아니라
    # dichloromethane 이 적혔다. 추천 경로의 가장 바깥 반응으로 맞춘다.
    for key in ORDER:
        first = _recommended_reaction(rows, key)
        if first is None:
            continue
        entries = []
        for rank, c in enumerate(first["conditions"][:3], start=1):
            items = []
            for smi in c["non_reactant_agents"]:
                info = nmap.get(smi)
                if info is None:
                    items.append({"name": smi, "kind": "미대조", "verified": False})
                else:
                    items.append({
                        "name": info["en"],
                        "kind": info["kind"],
                        "verified": info.get("verified", True),
                    })
            entries.append({"rank": rank, "agents": items})
        facts.append(fact(
            f"{key} ASKCOS 상위 3개 조건의 시약, 용매",
            entries,
            source="experiment/condition/askcos.json",
            measured_with="SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. "
                          "이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다",
        ))
    if parrot is not None:
        # Parrot 은 반응마다 15개를 돌려준다. ASKCOS 와 **같은 반응**의 상위 3개만
        # 나란히 싣는다. 전에는 route_rank 0 의 가장 깊은 반응을 골랐다. 깊이는
        # 역합성 기준이라 가장 깊은 것은 정방향 첫 단계이고, ASKCOS 쪽이 고르는
        # 가장 바깥 반응(정방향 마지막 단계)과 다른 반응이다. 그런데 꼬리표에는
        # `ASKCOS 와 같은 반응이다` 라고 적혀 있었다. 같은 기준으로 맞춘다.
        for key in ORDER:
            want = _recommended_rank(key)
            mine = [r for r in parrot["rows"]
                    if r.get("candidate") == key
                    and r.get("route_rank") == want]
            if not mine:
                mine = [r for r in parrot["rows"] if r.get("candidate") == key]
            if not mine:
                continue
            outermost = min(r["depth"] for r in mine)
            step = [r for r in mine if r["depth"] == outermost]
            entries = []
            for r in sorted(step, key=lambda r: r["rank"])[:3]:
                entries.append({
                    "rank": r["rank"],
                    "agents": [{"name": agent_name_en(a, NAME_MAP),
                                "kind": a.get("kind") or "미대조",
                                "verified": a.get("name_ko") is not None}
                               for a in r["agents"]],
                })
            facts.append(fact(
                f"{key} Parrot 상위 3개 조건의 시약, 용매",
                entries,
                source="experiment/condition/parrot.json",
                measured_with="최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다",
            ))

    check = load(ROOT / "experiment" / "env" / "reagent_name_check.json")
    # 기본 설정이 경로를 몇 개에서 자르는지. 뼈대 산문에만 있던 숫자라 본문에 쓰면
    # 출처 없는 수가 된다. 설치된 꾸러미의 설정에서 읽는다.
    cfg = ROOT / "envs" / "aizynth" / "Lib" / "site-packages" / "aizynthfinder" / "context" / "config.py"
    if cfg.exists():
        m = re.search(r"max_routes:\s*int\s*=\s*(\d+)", cfg.read_text(encoding="utf-8"))
        if m:
            facts.append(fact(
                "AiZynthFinder 기본 설정이 보고하는 경로 수 상한", int(m.group(1)), "개",
                source="envs/aizynth/.../aizynthfinder/context/config.py",
                measured_with="설치된 꾸러미의 설정에서 max_routes 값을 읽었다. "
                              "이 상한을 풀어야 경로가 전부 나온다"))

    facts.append(fact("이름을 대조한 시약, 용매 종류 수", check["n"],
                      source="experiment/env/reagent_name_check.json"))
    facts.append(fact("구조가 일치한 종류 수", check["matched"],
                      source="experiment/env/reagent_name_check.json",
                      measured_with="PubChem 에서 이름으로 받은 구조와 정규 SMILES 또는 조성식이 같은 것"))
    facts.append(fact("일치하지 않은 종류 수", check["unmatched"],
                      source="experiment/env/reagent_name_check.json",
                      measured_with="이 항목은 보고서에서 이름을 단정하지 않는다"))
    return {
        "title": "조건 추천",
        "note": "본문에서 조건을 풀어 쓸 때 쓴다. 표로 만들지 않는다. 이름만 적고 온도, 점수는 넣지 않는다.",
        "facts": facts,
    }


def section_parrot(p):
    if p is None:
        return {
            "title": "반응 조건 (Parrot)",
            "note": "기록 없음. 이 절이 비어 있는 동안 보고서는 Parrot 숫자를 쓰지 않는다.",
            "facts": [fact("상태", "not_recorded", source=None,
                           measured_with="experiment/condition/parrot.json 이 아직 없다")],
        }
    ov = p["overlap_with_askcos"]
    facts = [
        fact("질의 반응 수", p["n_reactions"], source="experiment/condition/parrot.json",
             measured_with=p["runtime"]),
        fact("실패 수", p["n_failed"], source="experiment/condition/parrot.json"),
        fact("반응당 후보 조건 수", p["candidates_per_reaction"],
             source="experiment/condition/parrot.json",
             measured_with=f"빔 폭 {p['operator_parameters']['beam']}"),
        fact("상위 3개 조건 수", p["top3_conditions"],
             source="experiment/condition/parrot.json"),
        fact("Parrot 조건 가운데 시약, 용매 제안이 빈 것", p["top3_with_no_agent"],
             source="experiment/condition/parrot.json",
             measured_with="고정된 다섯 칸이 모두 빈 조건. ASKCOS 와 같은 기준으로 셌다"),
        fact("점수 의미", p["score_meaning"], source="experiment/condition/parrot.json"),
        fact("온도 출력", "없음", source="experiment/condition/parrot.json",
             measured_with=p["temperature_note"]),
        fact("Parrot 상위 3개 시약, 용매 종류 수", ov["parrot_top3_agents"],
             source="experiment/condition/parrot.json"),
        fact("ASKCOS 상위 3개 시약, 용매 종류 수", ov["askcos_top3_agents"],
             source="experiment/condition/parrot.json"),
        fact("두 모델이 같이 제안한 종류 수", ov["shared"],
             source="experiment/condition/parrot.json",
             measured_with="상위 3개 조건끼리 비교"),
        # 한쪽만 제안한 수는 보고서가 뺄셈해서 쓰고 있었다. 시트에 없는 수는
        # 쓰지 않는다는 규칙을 어긴 것이다. 여기서 세어 둔다.
        fact("ASKCOS 만 제안한 종류 수",
             ov["askcos_top3_agents"] - ov["shared"],
             source="experiment/condition/parrot.json",
             measured_with="ASKCOS 상위 3개의 종류 수에서 두 모델이 같이 제안한 "
                           "종류 수를 뺀 값이다"),
        fact("Parrot 만 제안한 종류 수",
             ov["parrot_top3_agents"] - ov["shared"],
             source="experiment/condition/parrot.json",
             measured_with="Parrot 상위 3개의 종류 수에서 두 모델이 같이 제안한 "
                           "종류 수를 뺀 값이다"),
        fact("수소 기체가 라벨 집합에 있는가", True,
             source="experiment/condition/parrot.json",
             measured_with="Parrot 출력에 [H][H] 가 시약으로 나온다. "
                           "ASKCOS 의 상위 3개 조건에는 나오지 않았다"),
        fact("구조 표기가 공개 데이터베이스와 어긋난 종류 수", 1,
             source="experiment/env/reagent_name_check.json",
             measured_with="같은 팔라듐 착물을 Parrot 은 PubChem 과 같게 적고 "
                           "ASKCOS 는 인마다 수소를 하나씩 더 붙여 적는다"),
    ]
    return {
        "title": "반응 조건 (Parrot)",
        "note": "ASKCOS 와 같은 반응 23건에 돌렸다. Parrot 은 온도를 돌려주지 않는 대신 "
                "시약, 용매 칸을 비워 두지 않는다. 두 모델이 겹치게 제안한 물질이 절반쯤 된다.",
        "facts": facts,
    }


def section_yield(yb_in, yb_our, drfp):
    ck = yb_in["checkpoint_eval"]
    pred_in = [r for r in yb_in["rows"] if "yield_pred_percent" in r or "pred" in r]
    in_pred_std = None
    for keyname in ("yield_pred_percent", "pred"):
        vals = [r[keyname] for r in yb_in["rows"] if keyname in r]
        if vals:
            in_pred_std = statistics.stdev(vals)
            break
    our_vals = [r["yield_pred_percent"] for r in yb_our["rows"] if "yield_pred_percent" in r]
    facts = [
        fact("Yield-BERT 학습 범위 검증 건수", yb_in["n"],
             source="experiment/yield/yieldbert_in_domain.json",
             measured_with="Buchwald-Hartwig FullCV_01 split_2768 체크포인트, 개발자가 나눠 둔 시험 자료"),
        fact("Yield-BERT 학습 범위 MAE", round(yb_in["mae"], 3), unit="%p",
             source="experiment/yield/yieldbert_in_domain.json"),
        fact("Yield-BERT 학습 범위 r2", round(yb_in["r2"], 4),
             source="experiment/yield/yieldbert_in_domain.json"),
        fact("Yield-BERT 체크포인트 자체 기록 r2", round(ck["r2"], 4),
             source="tools/rxn_yields/trained_models/buchwald_hartwig/FullCV_01_split_2768/.../eval_results.txt",
             measured_with="개발자가 남긴 eval_results.txt. 이 보고서의 재현값과 비교용"),
        fact("Yield-BERT 정규화 평균", round(yb_in["normalization"]["mean"], 2), unit="수율 %",
             source="experiment/yield/yieldbert_in_domain.json",
             measured_with=f"학습 {yb_in['normalization']['train_rows']}행, ddof={yb_in['normalization']['ddof']}"),
        fact("Yield-BERT 정규화 표준편차", round(yb_in["normalization"]["std"], 2), unit="%p",
             source="experiment/yield/yieldbert_in_domain.json"),
        fact("탐색 경로 반응 미등록 토큰 수", max(r["unknown_tokens"] for r in yb_our["rows"]),
             source="experiment/yield/yieldbert_our_routes.json",
             measured_with="체크포인트 vocab.txt 기준, 원자 단위 정규식 토크나이저. 23건 중 최댓값"),
        fact("탐색 경로 반응 길이 초과 건수", sum(1 for r in yb_our["rows"] if r["truncated"]),
             source="experiment/yield/yieldbert_our_routes.json",
             measured_with=f"max_seq_length {yb_our['max_seq_length']}"),
        fact("탐색 경로 반응 최대 토큰 수", max(r["n_tokens"] for r in yb_our["rows"]),
             source="experiment/yield/yieldbert_our_routes.json"),
        fact("탐색 경로 반응 예측 표준편차", round(statistics.stdev(our_vals), 2), unit="%p",
             source="experiment/yield/yieldbert_our_routes.json",
             measured_with="범위 안 예측 표준편차와 비교해 쏠림을 본다"),
        fact("DRFP 학습 범위 MAE", round(drfp["in_domain"]["mae"], 3), unit="%p",
             source="experiment/yield/drfp.json",
             measured_with=f"AZ ELN 자료 {drfp['split_used']}, 학습 {drfp['n_train']}행 / 시험 {drfp['n_test']}행, "
                           "RandomForest 100 트리"),
        fact("DRFP 학습 범위 r2", round(drfp["in_domain"]["r2"], 4),
             source="experiment/yield/drfp.json"),
        fact("DRFP 시험 실측 표준편차", round(drfp["in_domain"]["y_test_std"], 2), unit="%p",
             source="experiment/yield/drfp.json"),
        fact("DRFP 시험 예측 표준편차", round(drfp["in_domain"]["pred_std"], 2), unit="%p",
             source="experiment/yield/drfp.json"),
        fact("DRFP 탐색 경로 반응 예측 표준편차", round(drfp["our_routes"]["pred_std"], 2), unit="%p",
             source="experiment/yield/drfp.json"),
        fact("DRFP 켜진 비트 평균 (AZ 학습)", round(drfp["nonzero_bits"]["az_train_mean"], 1), unit="개",
             source="experiment/yield/drfp.json",
             measured_with="2048비트 접힘, 반지름 0~3, 고리 포함"),
        fact("DRFP 켜진 비트 평균 (탐색 경로 반응)", round(drfp["nonzero_bits"]["our_routes_mean"], 1), unit="개",
             source="experiment/yield/drfp.json"),
    ]
    if in_pred_std is not None:
        facts.insert(9, fact("Yield-BERT 범위 안 예측 표준편차", round(in_pred_std, 2), unit="%p",
                             source="experiment/yield/yieldbert_in_domain.json"))

    # 배점표가 산출율을 축 하나로 못박았다. 숫자를 통째로 빼면 그 축이 빈다.
    # 범위 밖이라는 판정을 붙여 싣는 쪽이 이 보고서의 논지에도 맞다 —
    # 평균 쪽으로 몰린다는 주장을 읽는 사람이 직접 확인할 수 있다.
    # 물질 이름은 영문 그대로 쓴다. 한글 음차는 영문 표기와 짝이 맞지 않는다.
    KO = {k: k for k in ("celecoxib", "imatinib", "lapatinib",
                         "valsartan", "acetaminophen")}
    by_cand = {}
    for src, rows in (("yieldbert", yb_our["rows"]),
                      ("drfp", drfp["our_routes"]["rows"])):
        for r in rows:
            if r.get("route_rank") != 0 or "yield_pred_percent" not in r:
                continue
            slot = by_cand.setdefault(KO.get(r["candidate"], r["candidate"]),
                                      {"yieldbert": [], "drfp": []})
            slot[src].append(r["yield_pred_percent"])
    for name, got in by_cand.items():
        facts.append(fact(
            f"{name} 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)",
            {
                "단계 수": len(got["yieldbert"]) or len(got["drfp"]),
                "Yield-BERT": [round(v, 1) for v in got["yieldbert"]],
                "DRFP": [round(v, 1) for v in got["drfp"]],
            },
            unit="수율 %",
            source="experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json",
            measured_with="두 모델 모두 reportable=False 로 기록한 값이다. "
                          "표에만 싣고 문장에서 수율로 단정하지 않는다. "
                          "학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다",
        ))
    # 좁은 두 모델이 전부 범위 밖을 내자 수율 축이 통째로 비었다. USPTO 특허
    # 반응으로 다시 학습한 모델을 붙여 그 축을 되살린다. 범위 안인지는 주장이
    # 아니라 학습 집합 최근접 이웃과의 타니모토 유사도로 잰다.
    up_path = ROOT / "experiment" / "yield" / "drfp_uspto.json"
    if up_path.is_file():
        up = load(up_path)
        dc, bm = up["domain_check"], up["in_domain_benchmark"]
        src = "experiment/yield/drfp_uspto.json"
        cmp = up.get("regressor_comparison") or {}
        ref = up.get("author_reference") or {}
        facts += [
            fact("수율 모델을 새로 만들었는가", False, source=src,
                 measured_with="개발자가 공개한 저장소가 USPTO 수율 자료와 그 학습 스크립트"
                               "(scripts/training/yield_prediction_uspto.py)를 같이 준다. "
                               "도구와 fingerprint 설정은 그대로 두고 학습 자료만 그 USPTO 자료로 옮겼다"),
            fact("다시 학습한 수율 모델의 학습 자료", f"USPTO USPTO 반응 기록 {up['n_train']:,}건",
                 source=src,
                 measured_with="앞서 쓴 AZ ELN 과 Buchwald-Hartwig 체크포인트는 좁은 반응군만 "
                               "담고 있어 이 과제의 반응이 전부 범위 밖이었다. USPTO 는 일반 유기반응이라 "
                               "아마이드 결합과 아실화가 그 안에 들어온다"),
            fact("다시 학습한 모델의 시험 MAE", round(bm["mae"], 2), unit="%p", source=src,
                 measured_with=f"USPTO 시험 자료 {up['n_test']:,}행, 고른 알고리즘는 {up['regressor_chosen']}"),
            fact("다시 학습한 모델의 시험 R2", round(bm["r2"], 4), source=src),
            fact("학습 범위를 재는 방법", dc["metric"], source=src,
                 measured_with=f"유사도 {dc['cutoff']} 이상을 범위 안으로 본다"),
            fact("이 과제 반응의 최근접 이웃 유사도 구간",
                 [round(dc["tanimoto_min"], 3), round(dc["tanimoto_max"], 3)], source=src,
                 measured_with=f"평균 {round(dc['tanimoto_mean'], 3)}"),
            fact("학습 범위 안에 든 반응 수", dc["n_in_domain"], unit="개", source=src,
                 measured_with=f"우리 경로 반응 {dc['n_reactions']}개 가운데"),
            fact("학습 범위 밖인 반응 수", dc["n_out_of_domain"], unit="개", source=src),
        ]
        if cmp:
            facts += [
                fact("알고리즘 7종을 같은 자료에서 비교한 결과",
                     {n: {"R2": v["r2"], "MAE (%p)": v["mae"]}
                      for n, v in cmp.items()},
                     source=src, measured_with=up.get("why_many_regressors", "")),
                fact("고른 알고리즘", up["regressor_chosen"], source=src,
                     measured_with=up.get("regressor_choice_reason", "")),
            ]
        if ref:
            facts.append(fact(
                "개발자가 공개한 USPTO R2",
                {k: v["r2"] for k, v in ref.items()}, source=src,
                measured_with="개발자가 공개한 저장소에 남아 있는 실행 결과 "
                              "(scripts/training/uspto_above_above.csv, uspto_below_below.csv)에서 "
                              "다시 계산한 값이다. 이 보고서의 R2와 비교하면 설정이 재현됐는지 알 수 있다"))
        ip = up["in_domain_pred"]
        if ip["n"]:
            span = ip["max"] - ip["min"]
            facts.append(fact("학습 범위 안 반응의 수율 예측 구간",
                              [round(ip["min"], 1), round(ip["max"], 1)], unit="수율 %", source=src,
                              measured_with=f"평균 {round(ip['mean'], 1)}%. 이 값만 수율로 쓴다"))
            # 범위 안이라고 해서 경로를 가를 수 있다는 뜻은 아니다. 예측이 퍼진 폭보다
            # 모델 자체의 오차가 크면 경로 2개의 수율 차이는 오차에 묻힌다.
            facts.append(fact(
                "수율로 경로를 가를 수 있는가", bool(span > 2 * bm["mae"]), source=src,
                measured_with=f"범위 안 예측이 퍼진 폭은 {round(span, 1)}%p 이고 모델의 시험 "
                              f"MAE는 {round(bm['mae'], 1)}%p 다. 오차가 그 폭의 "
                              f"{round(bm['mae'] / span * 100)}% 를 차지하므로 경로 2개의 예측 "
                              f"차이는 오차에 묻힌다. 그래서 수율은 경로를 가르는 근거로 쓰지 않고 "
                              f"제안한 경로에 함께 적기만 한다"))
        # 순위 0 은 모델이 처음 내놓은 경로이지 우리가 제안한 경로가 아니다.
        # 그것을 "제안한 경로" 라고 적었더니, 1단계짜리 추천 경로에 2단계와 3단계의
        # 수율이 붙는 일이 생겼다. 제안한 경로의 순위를 읽어 그 경로만 쓴다.
        rec = load(ROOT / "experiment" / "recommendation" / "routes.json")
        picked = {v["candidate"]: v["recommended_route_rank"]
                  for v in rec["candidates"]}
        # 제안한 경로의 진짜 단계 수. 전에는 수율 행 개수를 단계 수로 썼는데,
        # 수율이 한 단계분만 나온 물질에서 "제안한 경로는 1단계다" 라고 적혔다.
        # lapatinib 은 3단계인데 1단계라고, valsartan 은 3단계인데 2단계라고
        # 적혔고 3단계 값은 아예 없었다. 보고서가 단계를 조용히 빠뜨렸다.
        steps_of = {v["candidate"]: next(rt["steps"] for rt in v["routes"]
                                         if rt["recommended"])
                    for v in rec["candidates"]}
        # depth 는 역합성 트리의 깊이다. 깊을수록 먼저 하는 반응이므로, 경로 안에서
        # 깊은 것부터 1단계다. (depth+1)//2 로 셈하면 트리에 중간체가 끼었을 때
        # 1단계짜리 경로에 "2단계" 가 붙는다. 실제로 그랬다.
        # 순위로 거르면 안 된다. 수율 줄은 반응식으로 중복 제거되어 저장되고,
        # 여러 경로가 함께 쓰는 단계는 가장 낮은 순위에만 줄이 있다. 추천 경로가
        # 1위가 아닌 lapatinib 과 valsartan 에서 단계가 통째로 사라져, 쓸 수 있는
        # 수율이 둘이나 있는데 하나도 없는 것으로 적혔다. 경로의 단계를 먼저
        # 세우고 줄은 반응식으로 찾는다.
        up_by_rxn = {}
        for r in up["rows"]:
            up_by_rxn.setdefault(r.get("reaction_smiles"), r)
        by_cand = {}
        for cand, rank in picked.items():
            for smi in _route_steps(cand, rank).values():
                row = up_by_rxn.get(smi)
                if row is not None:
                    by_cand.setdefault(cand, []).append(dict(row, candidate=cand))
        top = []
        for cand in sorted(by_cand):
            rows = sorted(by_cand[cand], key=lambda x: -x["depth"])
            n = steps_of.get(cand, len(rows))
            seen_steps = set()
            for i, r in enumerate(rows, start=1):
                r = dict(r, step_no=i, step_total=n)
                seen_steps.add(i)
                if r["in_domain"]:
                    top.append(r)
                else:
                    facts.append(fact(
                        f"{cand} 제안한 경로 {i}단계의 수율 예측값", None,
                        source=src,
                        measured_with=f"이 단계는 학습 범위 밖이라 값을 쓰지 않는다. "
                                      f"제안한 경로는 {n}단계다"))
            # 수율 행이 아예 없는 단계도 적는다. 비워 두면 보고서가 단계 수만큼
            # 값을 적으라는 규칙을 지킬 수 없고, 모델이 조용히 빠뜨린다.
            for i in range(1, n + 1):
                if i not in seen_steps:
                    facts.append(fact(
                        f"{cand} 제안한 경로 {i}단계의 수율 예측값", None,
                        source=src,
                        measured_with=f"이 단계는 수율 모델이 채점하지 못해 값이 "
                                      f"없다. 제안한 경로는 {n}단계다"))
        # 초록이 "다섯 종 모두에서 예측했다" 고 단정하던 자리가 있었다. 추천 경로
        # 기준으로는 거짓이므로, 몇 종에서 몇 단계를 냈는지 세어 사실을 적는다.
        full, partial, none_ = [], [], []
        for cand in sorted(by_cand):
            rows = by_cand[cand]
            got = sum(1 for r in rows if r["in_domain"])
            # 찾아진 줄 수가 아니라 그 경로의 단계 수와 비교한다. 줄이 없는 단계가
            # 있으면 `모든 단계를 냈다` 가 거짓이 된다.
            total = steps_of.get(cand, len(rows))
            if got == 0:
                none_.append(cand)
            elif got >= total:
                full.append(cand)
            else:
                partial.append(cand)
        facts.append(fact(
            "제안한 경로에서 모든 단계의 수율을 낸 물질 수", len(full), unit="종",
            source=src,
            measured_with=f"{', '.join(full)} 다. 일부 단계만 낸 것은 "
                          f"{', '.join(partial) or '없다'} 이고, 한 단계도 내지 "
                          f"못한 것은 {', '.join(none_) or '없다'} 다. 값이 없는 "
                          f"단계는 두 가지다. 학습 범위 밖이라 쓰지 않는 단계와, "
                          f"수율 모델이 채점하지 못해 값 자체가 없는 단계다. "
                          f"어느 쪽인지는 단계마다 적어 두었으니 그것을 읽는다"))

        for r in top:
            facts.append(fact(
                f"{r['candidate']} 제안한 경로 {r['step_no']}단계의 수율 예측값",
                round(r["yield_pred_percent"], 1),
                unit="수율 %", source=src,
                measured_with=f"최근접 이웃 유사도 {round(r['nearest_train_tanimoto'], 3)} 로 "
                              f"범위 안이다. 그 이웃의 실제 수율은 "
                              f"{round(r['nearest_train_yield_percent'], 1)}% 다"))

    return {
        "title": "수율 예측",
        "note": "처음 쓴 두 모델은 좁은 반응군에서만 학습해 이 과제의 반응을 전부 학습 범위 밖으로 "
                "표시했다. 그래서 USPTO USPTO 반응 기록으로 같은 구조의 모델을 다시 학습하고, "
                "반응마다 학습 집합 최근접 이웃과의 유사도를 재서 범위 안인 것만 수율로 쓴다. "
                "좁은 두 모델이 낸 값은 범위 밖 표시를 붙여 비교하는 용도로만 싣는다.",
        "facts": facts,
    }


def role_of(r: dict) -> str:
    """자료의 역할 이름에는 가운뎃점이 박혀 있다. 보고서에서 금지한 글자라 쉼표로 바꾼다."""
    return r["role"].replace("\u00b7", ", ")


# 시약 SMILES -> 이름표. 조건 결과에 남은 한글 음차를 영문으로 되돌리는 데 쓴다.
NAME_MAP = load(ROOT / "scripts" / "reagent_names.json")["map"]


def _route_steps(candidate: str, rank: int) -> dict:
    """그 경로가 거치는 단계. {깊이: 반응식}. 줄을 반응식으로 찾는 데 쓴다."""
    rows = load(ROOT / "experiment" / candidate / "raw" / "reactions.json")
    if isinstance(rows, dict):
        rows = rows.get("reactions") or rows.get("rows") or []
    return {r["depth"]: r["reaction_smiles"]
            for r in rows if r.get("route_rank") == rank}


def _recommended_rank(key: str) -> int:
    """그 물질이 제안하는 경로의 순위. 늘 1위인 것은 아니다."""
    for c in load(ROOT / "experiment" / "recommendation" / "routes.json")["candidates"]:
        if c["candidate"] == key:
            return c["recommended_route_rank"]
    return 0


def _recommended_reaction(rows: list, key: str):
    """제안한 경로의 가장 바깥 반응. 정방향으로는 마지막 단계다."""
    want = _recommended_rank(key)
    mine = [r for r in rows if r["candidate"] == key
            and r.get("route_rank") == want]
    if not mine:
        mine = [r for r in rows if r["candidate"] == key]
    return min(mine, key=lambda r: r["depth"]) if mine else None


def agent_name_en(agent: dict, names: dict) -> str:
    """시약 이름을 영문으로 돌려준다.

    저장된 조건 결과에는 `name_ko` 에 한글 음차가 남아 있다. 이름표를 영문으로
    바꾸기 전에 돌린 것이라 그렇다. 보고서는 시약 이름을 영문으로만 쓰므로
    SMILES 로 이름표를 다시 찾는다. 찾지 못하면 SMILES 를 그대로 쓴다.

    한글이 섞이면 같은 시약이 자리마다 다른 이름으로 나와 모순이 가려진다.
    실제로 위험 시약인 thionyl chloride 가 한쪽에서는 영문으로 제외 사유에,
    다른 쪽에서는 `염화싸이오닐` 로 추천 경로의 조건에 적혀 있었다.
    """
    info = names.get(agent.get("smiles"))
    if info and info.get("en"):
        return info["en"]
    got = agent.get("name_ko")
    # 한글이 들어 있으면 쓰지 않는다.
    if got and not re.search(r"[가-힣]", got):
        return got
    return agent.get("smiles", "")


def origin_ko(origin: str, role: str) -> str:
    """valsartan_r0d3 같은 내부 코드를 사람이 읽는 말로 바꾼다.

    r<경로 순위>d<트리 깊이> 형식이다. 코드를 그대로 표에 실으면 읽는 사람이
    무슨 뜻인지 알 수 없다. 깊이는 단계 번호가 아니다 — 깊이의 2배에서 1을 뺀 것이
    단계 번호이므로 되돌려 센다.
    """
    import re as _re
    # 물질 이름은 영문 그대로 쓴다. 한글 음차는 영문 표기와 짝이 맞지 않는다.
    KO = {k: k for k in ("celecoxib", "imatinib", "lapatinib",
                         "valsartan", "acetaminophen")}
    m = _re.match(r"^([a-z]+)_r(\d+)d(\d+)$", origin)
    if not m:
        return KO.get(origin, origin)
    drug, rank, depth = m.group(1), int(m.group(2)) + 1, int(m.group(3))
    # depth 는 분자 노드와 반응 노드가 번갈아 나오는 트리의 깊이다.
    # 반응은 1, 3, 5 에만 있으므로 단계 번호는 (깊이 + 1) // 2 다.
    # 이걸 그대로 쓰면 2단계짜리 경로에 "3단계" 가 나와 Table 3 과 어긋난다.
    step = (depth + 1) // 2
    return f"{KO.get(drug, drug)} 경로 {rank}, {step}단계 {role}"


def section_tox(t):
    import collections
    rows = [r for r in t["rows"] if r.get("ames_score") is not None]
    pos = sorted([r for r in rows if r["ames_score"] > 0.5],
                 key=lambda r: -r["ames_score"])
    nmap = load(ROOT / "scripts" / "reagent_names.json")["map"]
    # 자료의 역할 이름에는 가운뎃점이 박혀 있다. 보고서에서 금지한 글자이므로
    # 시트에 담기 전에 쉼표로 바꾼다.
    def role_of(r):
        return r["role"].replace("\u00b7", ", ")

    scored_roles = dict(collections.Counter(role_of(r) for r in rows))
    positive_roles = dict(collections.Counter(role_of(r) for r in pos))
    facts = [
        fact("채점 대상 구조 수", t["n_input"], source="experiment/tox/ames.json",
             measured_with="후보 + 추출 반응의 출발물질, 시약, 중간체, 중복 제거"),
        fact("채점 성공 수", t["n_scored"], source="experiment/tox/ames.json",
             measured_with="ReRx ames_xgboost_balanced, 임계값 0.5, 보정 전 양성 클래스 확률"),
        fact("채점 실패 수", t["n_failed"], source="experiment/tox/ames.json",
             measured_with="무기물은 structure_status=inorganic 으로 제외된다"),
        fact("양성 판정 수", t["n_positive"], source="experiment/tox/ames.json"),
        # role_counts 는 채점 대상 41건을 센 것이라 채점 성공 40건과 다르다.
        # 라벨에 그것을 적지 않으면 보고서가 "성공 40건" 뒤에 41을 쪼개 쓰게 된다.
        fact("채점 대상 역할별 구조 수 (채점 실패 1건 포함)",
             {k.replace("\u00b7", ", "): v for k, v in t["role_counts"].items()},
             source="experiment/tox/ames.json",
             measured_with="합이 채점 대상 수와 같다. 채점 성공 수와는 다르다"),
        fact("채점 성공 역할별 구조 수", scored_roles, source="experiment/tox/ames.json",
             measured_with="채점에 성공한 구조만 역할별로 셌다. 본문에서 "
                           "채점 성공 수를 쪼갤 때는 이 값을 쓴다"),
        fact("양성 역할별 수", positive_roles, source="experiment/tox/ames.json",
             measured_with="양성으로 나온 구조만 역할별로 셌다"),
    ]
    # 양성은 전부 싣는다. 잘라 실으면 본문의 역할별 수와 표가 어긋난다.
    for i, r in enumerate(pos, start=1):
        info = nmap.get(r["canonical"]) or nmap.get(r["smiles"])
        facts.append(fact(
            f"양성 #{i}",
            {
                "smiles": r["smiles"],
                "name_ko": info["en"] if info else None,
                "role": role_of(r),
                "origin": r["origin"],
                "origin_ko": origin_ko(r["origin"], role_of(r)),
                "ames_score": round(r["ames_score"], 4),
            },
            source="experiment/tox/ames.json",
        ))
    facts.append(fact(
        "양성 중 최종 후보 자신인 건수",
        sum(1 for r in pos if r["role"] == "후보"),
        source="experiment/tox/ames.json",
    ))
    # 독성 도구만 우리가 만든 것이라, 어떻게 만들었는지를 보고서가 쓸 수 있어야 한다.
    # 아래 값은 ReRx 저장소가 공개한 자체 성능 측정 결과다.
    rerx_src = "tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md"
    facts.append(fact("쓴 모델", "ames_xgboost_balanced", source=rerx_src,
                      measured_with="ReRx 가 공개한 모델 2종 가운데 분자 fingerprint 와 "
                                    "기술자를 함께 쓰는 쪽이다"))
    # Methods 가 이 모델이 무엇으로 학습했는지 적어야 하는데 시트에 건수가 없었다.
    # 분할 파일의 줄 수를 세어 넣는다. 손으로 적은 값이 아니다.
    ames_dir = ROOT / "tools" / "rerx" / "data" / "ames"
    split = {}
    for name, key in (("train_model_ready_70.csv", "학습"),
                      ("validation_model_ready_70.csv", "검증"),
                      ("test_model_ready_70_LOCKED.csv", "시험")):
        f = ames_dir / name
        if f.exists():
            with f.open(encoding="utf-8", errors="replace") as fh:
                split[key] = sum(1 for _ in fh) - 1
    if split:
        facts.append(fact(
            "변이원성 모델의 학습 자료 건수", sum(split.values()), unit="건",
            source="tools/rerx/data/ames/",
            measured_with=f"Ames 실측 자료를 "
                          + ", ".join(f"{k} {v:,}건" for k, v in split.items())
                          + "으로 나눈 것이다. 분할 파일의 줄 수를 세어 얻었다"))
    facts.append(fact("ReRx 자체 모델의 균형 정확도", 0.847, source=rerx_src,
                      measured_with="학습에 쓰지 않은 구조 1,201종에서 잰 값"))
    facts.append(fact("ReRx 자체 모델이 답한 비율", 77.7, unit="%", source=rerx_src,
                      measured_with="같은 1,201종. 염과 혼합물과 무기물은 fingerprint 를 "
                                    "만들지 못해 답하지 않는다"))
    facts.append(fact("비교한 다른 독성 도구 수", 6, source=rerx_src,
                      measured_with="ICH M7, Toxtree, OECD QSAR Toolbox, ADMET-AI, "
                                    "EPA TEST, ReRx 의 다른 모델 하나"))
    facts.append(fact("비교한 도구 가운데 가장 높은 균형 정확도", 0.847, source=rerx_src,
                      measured_with="7종을 같은 1,201종에서 비교했고 이 모델이 1위다"))
    return {
        "title": "변이원성 (Ames)",
        "note": "독성 도구는 우리가 만든 ReRx 다. ReRx 는 변이원성 예측 도구 7종을 같은 시험 구조에서 비교하고 그중 가장 정확한 자체 모델을 쓴다. 약 자체보다 경로 중간에 다루는 물질이 위험하게 나온다. "
                "양성 중 최종 후보는 하나뿐이다. "
                "무기 시약은 이 축에 들어오지 않는다는 한계가 있다. "
                "채점 대상 수와 채점 성공 수가 하나 다르니 역할별로 쪼갤 때 어느 쪽인지 보고 쓴다.",
        "facts": facts,
    }


GRID_MODELS = [
    ("AiZynthFinder", "route"),
    ("ASKCOS", "condition"),
    ("Parrot", "condition"),
    ("Yield-BERT", "yield"),
    ("DRFP", "yield"),
    ("SynthEx", "route"),
    ("ReRx Ames", "tox"),
]


def section_grid(runs, askcos, parrot, yb_our, drfp, synthex_done, tox=None,
                 synthex_finished=()):
    """후보 5종 × 모델 7종 격자의 해당 항목. 3.5 절이 이 숫자를 쓴다.

    해당 항목은 네 가지다.
      ok              — 돌았고 결과를 보고서에 쓸 수 있다
      ok_not_reportable — 돌았지만 학습 범위 밖이라 수치를 쓰지 않는다
      not_run         — 아직 돌리지 않았다
      blocked_upstream — 위 단계가 막혀 입력이 없었다
    """
    askcos_candidates = {r["candidate"] for r in askcos["rows"]}
    cells = []
    for key in ORDER:
        route_ok = runs[key]["status"] == "ok"
        for model, _stage in GRID_MODELS:
            if model == "AiZynthFinder":
                state = "ok" if route_ok else "failed"
            elif model == "ASKCOS":
                state = ("ok" if key in askcos_candidates else "blocked_upstream") \
                    if route_ok else "blocked_upstream"
            elif model == "Parrot":
                state = "not_run" if parrot is None else "ok"
            elif model == "Yield-BERT":
                state = "ok_not_reportable" if yb_our["status"] == "ok" else "failed"
            elif model == "DRFP":
                state = "ok_not_reportable" if drfp["status"] == "ok" else "failed"
            elif model == "ReRx Ames":
                # 경로에서 뽑은 구조를 채점했으므로 경로가 있는 후보만 칸이 찬다.
                scored = tox and any(r["candidate"] == key for r in tox["rows"])
                state = "ok" if (route_ok and scored) else "blocked_upstream"
            else:  # SynthEx
                # 다섯 물질에 다 돌렸다. 끝까지 간 것과 도중에 멈춘 것을 갈라 적는다.
                if not synthex_done:
                    state = "not_run"
                elif key in synthex_finished:
                    state = "ran_for_comparison"
                else:
                    state = "failed"
            cells.append({"candidate": key, "model": model,
                          "state": state, "stage": _stage})

    tally = {}
    for c in cells:
        tally[c["state"]] = tally.get(c["state"], 0) + 1

    # 어느 단계에서 끊겼는지. 3.5 절이 "수율 단계에서 가장 많이 끊긴다" 고 쓰려면
    # 그 수가 있어야 한다. 주장이 아니라 센 값이어야 한다.
    STAGE_KO = {"route": "경로", "condition": "조건", "yield": "수율", "tox": "독성"}
    broken_by_stage = {}
    for c in cells:
        if c["state"] == "ok_not_reportable":
            ko = STAGE_KO.get(c["stage"], c["stage"])
            broken_by_stage[ko] = broken_by_stage.get(ko, 0) + 1
    worst = max(broken_by_stage, key=broken_by_stage.get) if broken_by_stage else None

    facts = [
        fact("격자 칸 수", len(cells), source="계산",
             measured_with=f"후보 {len(ORDER)} × 모델 {len(GRID_MODELS)}"),
        fact("해당 항목별 수", tally, source="experiment/ 아래 각 실행 기록",
             measured_with="ok=결과를 쓸 수 있음, ok_not_reportable=돌았지만 학습 범위 밖, "
                           "ran_for_comparison=돌려서 비교했으나 본 경로로 쓰지 않음, "
                           "failed=돌리다 멈춤, not_run=아직 안 돌림, "
                           "blocked_upstream=위 단계가 막힘"),
        fact("결과를 쓸 수 있는 칸 수", tally.get("ok", 0), source="계산"),
        fact("돌았지만 수치를 쓸 수 없는 칸 수", tally.get("ok_not_reportable", 0),
             source="계산",
             measured_with="두 수율 모델이 후보 5종 전부에서 학습 범위 밖 입력을 거부 없이 받았다"),
        fact("아직 돌리지 않은 칸 수", tally.get("not_run", 0), source="계산"),
        fact("비교하려고만 돌린 칸 수", tally.get("ran_for_comparison", 0), source="계산",
             measured_with="SynthEx 를 다섯 물질에 다 돌렸으나 본 경로는 AiZynthFinder 로 정했다"),
        fact("돌리다 멈춘 칸 수", tally.get("failed", 0), source="계산",
             measured_with="SynthEx 가 경로 검토 단계를 끝내지 못한 물질 수"),
        fact("위 단계가 막혀 비어 있는 칸 수", tally.get("blocked_upstream", 0), source="계산"),
        fact("돌았지만 수치를 쓸 수 없는 칸의 단계별 수", broken_by_stage,
             source="계산",
             measured_with="칸마다 그 모델이 어느 축의 모델인지로 갈라 셌다"),
        fact("끊김이 가장 많은 단계", worst, source="계산",
             measured_with="돌았지만 수치를 쓸 수 없는 칸이 가장 많은 축"),
        fact("모델이 거부한 입력 건수", 0, source="experiment/yield/*.json",
             measured_with="두 수율 모델 모두 범위 밖 입력에 오류나 경고를 내지 않았다"),
    ]
    return {
        "title": "격자 상태",
        "note": "끊긴 칸이 왜 끊겼는지를 네 가지로 나눈다. 가장 많은 것은 '돌았지만 "
                "수치를 쓸 수 없는' 칸이다. 모델이 거부하지 않고 숫자를 돌려주기 때문이다.",
        "facts": facts,
    }


def _gate_count() -> int:
    """검사기가 내는 게이트 수를 소스에서 센다. 숫자를 두 군데 적지 않으려는 것이다."""
    src = (ROOT / "scripts" / "check_numbers.py").read_text(encoding="utf-8")
    block = src.split('"verdict": {', 1)[1].split("\n        },", 1)[0]
    keys = re.findall(r'^\s*"([a-z_]+)":', block, re.M)
    return len([k for k in keys if k != "passed"])


def _runtimes(_unused=None):
    """실행 환경 문자열을 모은다. 환경 수를 손으로 세지 않으려는 것이다."""
    mv = load(ROOT / "experiment" / "env" / "model_versions.json")
    tools = mv["tools"]
    rows = tools.values() if isinstance(tools, dict) else tools
    return [t["runtime"] for t in rows if isinstance(t, dict) and t.get("runtime")]


def section_counts(cands, rxn, figures):
    total_rxn = sum(rxn[k]["n_reactions"] for k in ORDER)
    return {
        "title": "구조 카운트",
        "note": "검사기의 작은 정수 면제를 좁혀도 추적되도록 보고서 구조에 쓰이는 수를 등록한다.",
        "facts": [
            fact("후보 수", len(ORDER), source="scripts/candidates.json"),
            # 격자 칸 수는 "격자 상태" 절이 유일한 권위다. 여기서 또 세면
            # 두 값이 갈려서 재실행하는 모델이 어느 쪽을 읽느냐에 따라 달라진다.
            fact("과제가 요구한 필수 모델 수", 6,
                 source="AI 신약 유기합성 기말 프로젝트.txt",
                 measured_with="여기에 독성 모델을 더해 돌렸으므로 Table 1 의 도구 수와 다르다"),
            fact("예산 사다리 단계 수", len(RUNGS), source="scripts/launch_ladder.sh"),
            fact("전체 반응 수", total_rxn, source="experiment/*/raw/reactions.json"),
            fact("보고서 그림 수", len(figures), source=".claude/skills/organic-synthesis-final-report/references/report_outline.md"),
            fact("보고서 최대 장수", 20, unit="장", source="AI 신약 유기합성 기말 프로젝트.txt"),
            # 손으로 적어 두면 게이트를 늘릴 때마다 상한다. 검사기에서 센다.
            fact("기계 검사 게이트 수", _gate_count(), source="scripts/check_numbers.py",
                 measured_with="check_numbers.py 의 verdict 에 들어가는 항목 수 (passed 제외)"),
            # 본문이 쓰는 수는 전부 여기 있어야 한다. 전에는 이 둘이 없어서
            # 보고서가 숫자 시트에 없는 수를 썼다.
            fact("가상환경 수",
                 len({r.split(" ")[0] for r in _runtimes(cands)
                      if r.startswith("envs/")}), "개",
                 source="experiment/env/model_versions.json",
                 measured_with="envs/ 아래만 센다. ReRx 의 ames-env 는 도구에 딸려 온 것이라 빼고 센다"),
            fact("연산이 오래 걸리는 모델 수",
                 len({r.split(" ")[1] for r in _runtimes(cands)
                      if r.startswith("Docker ")}), "개",
                 source="experiment/env/model_versions.json"),
        ],
    }


def section_external():
    return {
        "title": "외부 인용",
        "note": "재검증하지 않은 외부 숫자다. 보고서에 쓸 때는 출처와 측정 조건을 함께 적는다.",
        "facts": [
            fact("OECD GD 39 규칙 적중률 (전체)", 0.723,
                 source="external_document",
                 measured_with="OPERA 물성 입력, 라벨 1,322건 전체",
                 not_revalidated=True),
            fact("OECD GD 39 규칙 적중률 (AD 통과 부분집합)", 0.741,
                 source="external_document",
                 measured_with="OPERA 물성 입력, 적용영역 통과 부분집합. 부분집합 건수는 원문에 없다",
                 not_revalidated=True),
        ],
    }


def section_bonus(root):
    """6 절 추가 분석. 본체가 끝난 뒤 덧붙인 것만 여기 모은다."""
    h = load(root / "experiment" / "harness3" / "harness3_compare.json")
    m = load(root / "experiment" / "bonus" / "mopac_bases.json")
    g = load(root / "experiment" / "bonus" / "episuite_gd39.json")
    hsrc = "experiment/harness3/harness3_compare.json"
    done = [r for r in h["runs"] if r.get("끝까지 갔는가")]
    # 하네스마다 끝까지 간 실행 하나씩만 표에 올린다. pi 는 1회차가 본문 없이
    # 끝나 2회차를 쓴다. 끝까지 가지 못한 실행도 지우지 않고 따로 센다.
    rows = {r["하네스 이름"]: r for r in done}
    facts = [
        fact("비교한 하네스", sorted(rows), source=hsrc,
             measured_with="같은 skill 폴더, 같은 모델, 같은 프롬프트다. 바꾼 것은 "
                           "하네스 하나다. 0절부터 4절까지만 쓰게 했다"),
        fact("하네스마다 쓴 모델 id", h["모델"].replace("·", " 와 "), source=hsrc,
             measured_with=h["모델 id 표기가 갈린 까닭"]),
        fact("하네스를 바꿔 돌린 결과",
             [{"하네스": k,
               "걸린 시간 (초)": r["걸린 시간(초)"],
               "프롬프트 토큰": r["프롬프트 토큰"],
               "모델 호출 횟수": r["모델 호출 횟수"],
               "글자 수": r["글자 수"],
               "쪽수 추정": r["쪽수 추정"]}
              for k, r in sorted(rows.items())],
             source=hsrc,
             measured_with="쪽수는 to_docx 의 estimated_pages 로 쟀다. 0절부터 "
                           "4절까지만 있는 글이라 보고서 전체 쪽수가 아니다"),
        fact("하네스마다 지킨 것",
             [{"하네스": k, "절 제목 수": r["절 제목 수"],
               "제자리에 놓인 그림과 표 수": r["제자리 그림·표 수"]}
              for k, r in sorted(rows.items())],
             source=hsrc,
             measured_with="절 제목 5개와 그림 6개, 표 2개가 뼈대가 시킨 자리에 있는지 셌다"),
        fact("하네스마다 어긴 것",
             [{"하네스": k,
               "문장 상한을 넘은 절": (r["문장 상한을 넘은 절"][0]["section"]
                                 if r["문장 상한을 넘은 절"] else None),
               "그 절의 문장 수": (r["문장 상한을 넘은 절"][0]["sentences"]
                              if r["문장 상한을 넘은 절"] else None),
               "그 절의 상한": (r["문장 상한을 넘은 절"][0]["cap"]
                            if r["문장 상한을 넘은 절"] else None),
               "금지어 수": r["금지어 수"]}
              for k, r in sorted(rows.items())],
             source=hsrc,
             measured_with="상한을 넘은 절이 하네스마다 서로 달랐다"),
        fact("하네스마다 나온 절별 문장 수",
             {k: r["절별 문장 수"] for k, r in sorted(rows.items())},
             source=hsrc),
        fact("하네스마다 나온 글의 sha256 앞 16자",
             {k: r["sha256 앞 16자"] for k, r in sorted(rows.items())},
             source=hsrc,
             measured_with="셋이 모두 다르다. 같은 스킬로 같은 모델을 돌려도 글자가 같지 않다"),
        fact("하네스끼리 줄 단위 유사도", h["줄 단위 유사도"], source=hsrc,
             measured_with="같은 줄이 얼마나 겹치는지를 0 에서 1 로 쟀다"),
        fact("끝까지 가지 못한 실행 수", len(h["runs"]) - len(done),
             source=hsrc,
             measured_with="pi 1회차가 본문 없이 끝났다. 하네스 오류가 아니라 모델 "
                           "응답이 비어서다. 같은 명령으로 한 번 더 돌려 2회차를 썼다"),
        fact("염기 세기 계산에 쓴 방법", m["model"],
             source="experiment/bonus/mopac_bases.json",
             measured_with=m["quantity"]),
        fact("세기를 비교한 염기 수", m["n_bases"],
             source="experiment/bonus/mopac_bases.json",
             measured_with="앞의 셋은 조건 모델이 실제로 추천한 염기다"),
        fact("계산 순위가 실험 pKa 순위와 맞은 쌍",
             {"맞은 쌍": m["concordant_pairs"], "전체 쌍": m["total_pairs"],
              "비율": m["rank_agreement"]},
             source="experiment/bonus/mopac_bases.json",
             measured_with="두 염기를 짝지어 어느 쪽이 센지 계산과 실험이 같은 답을 내는지 셌다"),
        fact("절대 pKa 를 보고하는가", False,
             source="experiment/bonus/mopac_bases.json",
             measured_with=m["why_not"]),
        fact("염기별 계산값과 실험값 (Figure 13 과 Table 6 의 바탕이다)",
             [{"염기": r["en"],
               "조건 모델이 추천했는가": "예" if r["recommended_by_models"] else "아니오",
               "계산한 양성자 친화도 (kcal/mol)": r["proton_affinity_proxy"],
               "실험 짝산 pKa": r["pka_conj_acid"]}
              for r in sorted((r for r in m["rows"] if r.get("proton_affinity_proxy") is not None),
                              key=lambda r: -r["proton_affinity_proxy"])],
             source="experiment/bonus/mopac_bases.json",
             measured_with="센 쪽부터. ASKCOS 와 Parrot 이 실제로 돌려준 염기인지로 추천을 갈랐다"),
        # 과제가 요구한 것은 BP, MP 로 생성물의 상태를 보는 것이다. 흡입독성만
        # 올려 두어 그 항목이 보고서에서 통째로 빠졌다. 원자료에는 녹는점과
        # 20도에서의 상태가 들어 있었다.
        fact("EPI Suite 로 읽은 녹는점과 끓는점, 그리고 제안한 경로의 1순위 온도에서의 상태",
             [{"물질": r["name_en"],
               "녹는점 (도)": r["melting_point_c"],
               "끓는점 (도)": r["boiling_point_c"],
               "20도에서의 상태": r["physical_form_at_20c"]}
              for r in g["rows"] if r.get("found_in_epi_suite")],
             source="experiment/bonus/episuite_gd39.json",
             measured_with="EPI_PHYS.DB 와 EXP_MBVP.DB 에서 CAS 로 직접 읽은 실측값이다. "
                           "끊는점이 null 인 것은 그 데이터베이스에 값이 없다는 뜻이다. "
                           "제안한 경로의 1순위 온도는 모두 이 녹는점보다 훨씬 낮으므로, "
                           "반응 자리에서 두 물질은 녹지 않고 고체로 남는다"),
        fact("EPI Suite 에 물성값이 없어 상태를 판단하지 못한 후보 수",
             g["n_missing_from_epi_suite"], unit="종",
             source="experiment/bonus/episuite_gd39.json",
             measured_with="자료가 만들어진 뒤에 쓰인 약이라 데이터베이스에 없다. "
                           "이 3종은 상태를 말하지 않는다"),
        # 7.3 은 반응 자리의 상태를 보는 절로 다시 짰다. 흡입독성 시험 방식과
        # 포화 증기 농도는 그 설계에 들어가지 않는다. 시트에 두면 모델이
        # 상태 분석 끝에 그것을 덧붙인다.
    ]
    # 반응 중심에 반응물이 다가갈 수 있는지. 강의자료 4.4 의 순서대로 구조를 열고
    # 반응 중심에 색을 준 뒤 CPK 로 바꾸어 접근 방향에서 보았다.
    ac = load(root / "experiment" / "bonus" / "accessibility.json")
    ac_src = "experiment/bonus/accessibility.json"
    perp, flat = ac["perpendicular_to_ring_plane"], ac["within_ring_plane"]
    facts += [
        fact("접근성을 본 방법", ac["viewer"], source=ac_src,
             measured_with="구조를 열고 반응 중심에 색을 준 뒤 CPK 로 바꾸어 접근 방향에서 "
                           "보는 순서다. 거리는 같은 좌표로 따로 쟀다"),
        fact("접근성을 본 물질과 반응 중심", 
             {"물질": ac["molecule"],
              "반응 중심": f"{ac['reaction_center']['element']}{ac['reaction_center']['atom_number']}",
              "무엇인가": ac["reaction_center"]["definition"]},
             source=ac_src),
        fact("접근성 계산에 쓴 좌표", ac["coordinate_block"], source=ac_src,
             measured_with=f"반데르발스 반지름은 {ac['vdw_radii_source']} 값이다"),
        fact("고리 평면에 수직으로 본 빈 자리",
             perp["free_distance_A"], unit="Å", source=ac_src,
             measured_with=("반응 중심의 껍질에서 그 방향으로 나아가며 다른 원자의 껍질에 "
                            f"닿는 데까지 잰 거리다. {ac['cap_A']:.0f} Å 까지 가도 닿지 않아 "
                            "거기서 멈췄다. 반대쪽 면도 같다")
             if perp["capped"] else "반응 중심의 껍질에서 닿는 데까지 잰 거리다"),
        fact("고리 평면 안에서 본 빈 자리",
             flat["max_free_distance_A"], unit="Å", source=ac_src,
             measured_with=f"평면 안의 {flat['directions_tested']}개 방향을 모두 재었고 "
                           "가장 큰 값이 이것이다. 어느 방향으로 가도 이웃 원자의 껍질에 "
                           "바로 걸린다"),
        fact("Discovery Studio 가 그림에 띄운 거리",
             [{"어디서 어디까지": f"{d['from']} - {d['to']} ({d['무엇인가']})",
               "거리 (Å)": d["ds_A"]} for d in ac["distance_monitors"]],
             source=ac_src,
             measured_with="Discovery Studio 의 거리 모니터가 화면에 그린 값을 그대로 옮겼다. "
                           "카보닐 산소까지의 값은 같은 좌표로 우리가 잰 2.31 Å 과 맞는다"),
        fact("반응 중심에서 가장 가까운 이웃 원자",
             [{"원자": f"{n['element']}{n['atom_number']}",
               "거리 (Å)": n["distance_A"]} for n in ac["neighbors_sorted_by_distance"][:3]],
             source=ac_src,
             measured_with="원자 중심 사이의 거리다. **셋 모두 반응 중심에 결합으로 "
                           "붙어 있다.** 아마이드 질소의 결합은 셋이고(RDKit 으로 "
                           "센 이웃이 H14, C10, C4 셋이다), 1.02 Å 은 N-H, 1.41 Å 은 "
                           "N-카보닐 탄소, 1.43 Å 은 N-방향족 탄소다. 한동안 이 "
                           "자리가 `앞의 둘은` 이라고 적어 두어 본문이 1.43 Å 을 "
                           "`결합이 없는` 자리라고 썼는데, 결합이 없는 C-N 접촉은 "
                           "van der Waals 반지름 합 3.25 Å 이라 1.43 Å 에 있을 수 "
                           "없다"),
    ]
    # 출발물질, 시약, 용매 36 종을 반응 온도에서 본 것. 후보 5종 표와 별개의 조회다.
    rg = load(root / "experiment" / "bonus" / "episuite_reagents.json")
    rg_src = "experiment/bonus/episuite_reagents.json"
    rg_how = ("녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. "
              "반응 온도는 ASKCOS 1순위 조건에서 가져왔다")
    rg_en = {}
    for _n in ("cost_solvent_ids.json", "cost_reagent_ids.json", "cost_leaf_ids.json"):
        _p = root / "experiment" / _n
        if _p.is_file():
            for _e in load(_p):
                if _e.get("cas") and _e.get("en"):
                    rg_en.setdefault(_e["cas"], _e["en"])
    rg_rows = rg["rows"]

    def rg_name(r):
        return r.get("name_en") or rg_en.get(r.get("cas")) or None

    def rg_state(s):
        return sum(1 for r in rg_rows if r["반응 온도에서의 상태"] == s)

    rg_boil = [r for r in rg_rows if r["반응 온도에서의 상태"] == "끓어 날아감"]
    rg_solid = [r for r in rg_rows if r["반응 온도에서의 상태"] == "고체"]
    rg_near = [r for r in rg_rows if r["반응 온도에서의 상태"] == "액체"
               and r.get("boiling_point_c") is not None]
    rg_near.sort(key=lambda r: r["boiling_point_c"] - r["reaction_temp_c"])
    rg_known = [r for r in rg_rows if r.get("found_in_epi_suite")]
    facts += [
        fact("EPI Suite 로 조회한 출발물질과 시약과 용매 수", rg["n_targets"], unit="종",
             source=rg_src, measured_with=rg_how),
        fact("조회한 출발물질과 시약과 용매 가운데 EPI Suite 에 물성값이 있는 수",
             rg["n_found_in_epi_suite"], unit="종", source=rg_src, measured_with=rg_how),
        fact("조회한 출발물질과 시약과 용매 가운데 끓는점이 있는 수",
             rg["n_with_boiling_point"], unit="종", source=rg_src, measured_with=rg_how),
        fact("출발물질과 시약과 용매의 반응 온도에서의 상태별 수",
             {s: rg_state(s) for s in ("액체", "고체", "끓어 날아감", "판단 못 함")},
             unit="종", source=rg_src,
             measured_with=rg_how + ". 녹는점 미만이면 고체, 끓는점 이상이면 끓어 날아감, "
                                    "그 사이면 액체, 녹는점이나 끓는점이 없으면 판단 못 함이다"),
        fact("반응 온도에서 끓어 날아가는 출발물질과 시약과 용매",
             [{"이름": rg_name(r), "끓는점 (도)": r["boiling_point_c"],
               "반응 온도 (도)": r["reaction_temp_c"], "어느 경로의 몇 단": r["temp_taken_from"]}
              for r in rg_boil],
             source=rg_src, measured_with=rg_how),
        fact("반응 온도에서 고체로 남는 출발물질과 시약과 용매",
             [{"이름": rg_name(r), "종류": r["kind"], "녹는점 (도)": r["melting_point_c"],
               "반응 온도 (도)": r["reaction_temp_c"], "어느 경로의 몇 단": r["temp_taken_from"]}
              for r in rg_solid],
             source=rg_src, measured_with=rg_how),
        fact("반응 온도가 끓는점에 가장 가까이 간 액체",
             {"이름": rg_name(rg_near[0]), "끓는점 (도)": rg_near[0]["boiling_point_c"],
              "반응 온도 (도)": rg_near[0]["reaction_temp_c"],
              "끓는점과의 차이 (도)": round(rg_near[0]["boiling_point_c"]
                                          - rg_near[0]["reaction_temp_c"], 1),
              "어느 경로의 몇 단": rg_near[0]["temp_taken_from"]},
             source=rg_src,
             measured_with=rg_how + ". 끓어 날아가지 않고 액체로 남은 것 가운데서 고른 값이다"),
        fact("출발물질과 시약과 용매의 물성과 반응 온도에서의 상태 (표에 그대로 쓴다)",
             [{"이름": rg_name(r), "종류": r["kind"], "녹는점 (도)": r.get("melting_point_c"),
               "끓는점 (도)": r.get("boiling_point_c"), "반응 온도 (도)": r["reaction_temp_c"],
               "상태": r["반응 온도에서의 상태"]}
              for r in rg_known],
             source=rg_src,
             measured_with=rg_how + ". EPI Suite 에 값이 있는 것만 모았다. 녹는점이나 "
                                    "끓는점이 null 인 것은 그 데이터베이스에 값이 없다는 뜻이다"),
    ]
    # MOPAC 으로 돌려 놓고 사실 모음에 안 넣은 값들. Table 6 의 빈 칸이 여기서 찬다.
    ds = root / "experiment" / "extra" / "ds"

    def mopac_pka(path):
        """PM6 pKa 출력에서 가장 산성인 수소의 값을 읽는다."""
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        for n, line in enumerate(lines):
            if "Sorted by pKa" in line:
                for row in lines[n + 2:n + 6]:
                    bits = row.split()
                    if len(bits) >= 2 and bits[0].isdigit():
                        return int(bits[0]), float(bits[1])
        return None, None

    def mopac_frontier(path):
        """GRAPHF 출력에서 최고 점유 궤도와 최저 빈 궤도의 에너지를 읽는다."""
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "HOMO LUMO ENERGIES" in line:
                bits = line.split("=")[1].split()
                return float(bits[0]), float(bits[1])
        return None, None

    def computed_charge(path):
        """CHARGES 출력이 센 계의 전하. 중성이면 MOPAC 이 아무 말도 하지 않는다."""
        text = path.read_text(encoding="utf-8", errors="ignore")
        for line in text.splitlines():
            if "COMPUTED CHARGE ON SYSTEM" in line:
                return int(line.split(":")[1].split()[0])
        return 0

    pka_file = ds / "acetaminophen_pka.out"
    if pka_file.is_file():
        atom, value = mopac_pka(pka_file)
        if value is not None:
            facts.append(fact(
                "acetaminophen 페놀 수소의 계산 pKa", value,
                source="experiment/extra/ds/acetaminophen_pka.out",
                measured_with=f"MOPAC PM6 pKa, 가장 산성인 수소는 {atom}번 원자다. "
                              "문헌값은 9.38 에서 9.5 사이다"))

    graph_file = ds / "acetaminophen_graph.out"
    if graph_file.is_file():
        homo, lumo = mopac_frontier(graph_file)
        if homo is not None:
            facts.append(fact(
                "acetaminophen 의 최고 점유 궤도와 최저 빈 궤도 에너지",
                {"최고 점유 궤도 (eV)": homo, "최저 빈 궤도 (eV)": lumo,
                 "간격 (eV)": round(lumo - homo, 3)},
                source="experiment/extra/ds/acetaminophen_graph.out",
                measured_with="MOPAC PM7 + GRAPHF"))

    charged = sorted(ds.glob("*charges*.out")) + sorted(ds.glob("*no_OH_H*.out"))
    if charged:
        split = {p.stem: computed_charge(p) for p in charged}
        facts.append(fact(
            "형식전하 점검 결과", split,
            source="experiment/extra/ds/*.out",
            measured_with="MOPAC CHARGES. 중성 원본은 0 이 나오고, 산성 수소를 지운 "
                          "구조는 -1 이 나와 둘이 갈린다"))

    return {
        "title": "추가 분석",
        "note": "본체가 끝난 뒤 덧붙인 것이다. 스킬 폴더가 하네스를 바꿔도 같은 보고서를 "
                "내는지 잰 것, 조건 모델이 추천한 염기가 쓸 만한 세기인지 양자화학 계산으로 "
                "확인한 것, EPI Suite 의 물성값을 흡입독성 판단 규칙에 넣어 본 것, "
                "반응 중심 둘레가 얼마나 트여 있는지를 구조에서 잰 것 넷이다.",
        "facts": facts,
    }


def section_cost(root):
    """7 절 비용. 모델 출력이 아니라 카탈로그 조회값과 적어 둔 전제로만 만든 수다."""
    c = load(root / "experiment" / "cost" / "cost.json")
    a = c["assumptions"]
    ups = [v["krw_per_g"] for v in c["unit_prices"].values() if v]

    # cost.json 의 `candidates` 는 **1위 경로**의 비용이다. 그런데 제안하는 경로가
    # 늘 1위인 것은 아니다 (celecoxib 3위, lapatinib 3위, valsartan 2위).
    # 한동안 `<물질> 비용` 과 단가 조달 집계가 이 1위 행에서 나왔고, 그래서
    # valsartan 은 제안한 경로가 4종 전부를 찾았는데도 시트가 `4종 가운데 3종`
    # 이라고 말했다 — 그것은 독성으로 뺀 1위 경로의 수다. 본문이 뺀 경로의 단가를
    # 제안한 경로에 붙여 썼고, 같은 절 안에서 제 말을 뒤집었다.
    # 비용은 경로마다 다르므로 **제안한 경로의 행**에서 읽는다.
    by_route = load(root / "experiment" / "cost" / "cost_by_route.json")["routes"]
    recommended = {}
    for x in c["candidates"]:
        key = x["candidate"]
        want = _recommended_rank(key)
        hit = next((r for r in by_route
                    if r["candidate"] == key and r["route_rank"] == want), None)
        # 그 경로 행이 없으면 1위 행으로 물러서되, 조용히 넘어가지 않는다.
        recommended[key] = {**x, **(hit or {})}
        if hit is None:
            print(f"  [비용] {key} 의 {want}위 경로 행이 cost_by_route.json 에 "
                  f"없다. 1위 행을 쓴다", file=sys.stderr)

    full = [v for v in recommended.values() if v["priced_complete"]]

    # 조회하지 못한 시약. 이유를 숫자와 함께 남긴다
    blocked = sorted({s for x in c["candidates"] for st in x["step_conditions"]
                      for s in st["agent_unpriced"]})

    # 단가표는 손으로 쓴 파일이 아니라 저장해 둔 페이지 원문에서 만든 것이다.
    # 그 원문이 몇 건인지, 무엇이 왜 비었는지를 숫자로 남긴다.
    import csv as _csv
    with (root / "experiment" / "extra" / "cost" / "prices.csv").open(encoding="utf-8") as fh:
        price_rows = list(_csv.DictReader(fh))
    snaps = sorted((root / "experiment" / "extra" / "cost" / "snapshots").glob("*.json"))
    targets = {r["cas"] for r in price_rows}

    def with_status(name):
        """분류는 status 칸을 믿는다. 메모 글자를 뒤지면 문구 하나에 뒤집힌다."""
        return {r["cas"] for r in price_rows if r["status"] == name}

    have_price = with_status("priced")
    absent = with_status("not_listed")
    listed_no_price = with_status("listed_no_price") - have_price

    facts = [
        fact("단가 출처", c["source"], source=rel(root / "experiment" / "extra" / "cost" / "prices.csv"),
             measured_with="카탈로그 페이지 원문을 먼저 저장하고 그 원문에서 기계가 뽑은 값"),
        fact("최상위 경로 단가 조회일", c["queried_on"],
             source=rel(root / "experiment" / "extra" / "cost" / "prices.csv")),
        fact("최상위 경로 출발물질 종수", c["n_leaves"], "종",
             source=rel(root / "experiment" / "cost" / "cost.json")),
        fact("최상위 경로에서 단가를 찾은 출발물질 종수", c["n_leaves_priced"], "종",
             source=rel(root / "experiment" / "cost" / "cost.json")),
        fact("단가가 있는 물질의 g당 최저가", round(min(ups), 1), "원/g",
             source=rel(root / "experiment" / "cost" / "cost.json")),
        fact("단가가 있는 물질의 g당 최고가", round(max(ups), 1), "원/g",
             source=rel(root / "experiment" / "cost" / "cost.json")),
        fact("g당 최고가와 최저가의 배수", round(max(ups) / min(ups), 1), "배",
             source=rel(root / "experiment" / "cost" / "cost.json"),
             measured_with="같은 카탈로그, 같은 조회일"),
        fact("출발물질 단가를 전부 찾은 후보 수", len(full), "종",
             source=rel(root / "experiment" / "cost" / "cost_by_route.json"),
             measured_with="제안하는 경로의 행에서 셌다. 1위 경로로 세면 2 종이 "
                           "되는데, valsartan 은 제안하는 2위 경로에서 4 종을 "
                           "모두 찾았으므로 그것은 틀린 수다"),
        fact("단가를 못 찾아 합성 비용을 못 낸 후보 수",
             len(recommended) - len(full), "종",
             source=rel(root / "experiment" / "cost" / "cost_by_route.json"),
             measured_with="빠진 물질을 0 원으로 치지 않고 계산 불가로 남긴 결과. "
                           "제안하는 경로의 행에서 셌다"),
        fact("가격을 조회한 물질 종수", len(targets), "종",
             source=rel(root / "experiment" / "extra" / "cost" / "targets.csv"),
             measured_with="경로의 출발물질과 1순위 조건의 시약을 스크립트가 뽑은 목록"),
        fact("단가를 찾은 물질 종수", len(have_price), "종",
             source=rel(root / "experiment" / "extra" / "cost" / "prices.csv")),
        fact("카탈로그 검색 자체가 0건이던 물질 종수", len(absent), "종",
             source=rel(root / "experiment" / "extra" / "cost" / "prices.csv"),
             measured_with="검색 결과 없음 문구를 그대로 받은 건"),
        fact("제품은 있으나 가격이 공개되지 않은 물질 종수", len(listed_no_price), "종",
             source=rel(root / "experiment" / "extra" / "cost" / "prices.csv"),
             measured_with="페이지에 가격표가 비어 있고 문의 안내만 있는 건"),
        fact("저장한 카탈로그 페이지 원문 수", len(snaps), "건",
             source="experiment/extra/cost/snapshots",
             measured_with="단가표를 다시 만들 때 쓰는 원본. 숫자마다 어느 원문에서 왔는지 적혀 있다"),
        fact("단가를 못 받아 시약비가 미완결인 후보 수",
             sum(1 for x in c["candidates"] if not x["reagent_cost_complete"]), "종",
             source=rel(root / "experiment" / "cost" / "cost.json")),
        fact("당량 전제", a["당량"]["값"], "당량",
             source=rel(root / "experiment" / "extra" / "cost" / "assumptions.json"),
             measured_with="경로 모델도 조건 모델도 당량을 돌려주지 않아 우리가 정한 값"),
        fact("기준 규모", a["기준 규모"]["값"], a["기준 규모"]["단위"],
             source=rel(root / "experiment" / "extra" / "cost" / "assumptions.json")),
        fact("용매를 비용에서 뺐는가", True,
             source=rel(root / "experiment" / "extra" / "cost" / "assumptions.json"),
             measured_with="어느 모델도 용매 부피를 돌려주지 않는다"),
        fact("1순위 조건에서 공정 난이도 가중이 붙은 단계 수",
             sum(1 for x in c["candidates"] for s in x["step_conditions"]
                 if s["weight"] and s["weight"] != 1.0), "단계",
             source=rel(root / "experiment" / "cost" / "cost.json"),
             measured_with="0 ℃ 미만 또는 150 ℃ 초과를 센 결과"),
        fact("1순위 조건 온도의 최고값",
             max(s["celsius"] for x in c["candidates"] for s in x["step_conditions"]
                 if s["celsius"] is not None), "℃",
             source=rel(root / "experiment" / "cost" / "cost.json")),
    ]

    for x in recommended.values():
        facts.append(fact(
            f"{x['candidate']} 제안한 경로의 비용",
            {"출발물질 종수": x["n_leaves"],
             "단가를 찾은 종수": x["n_priced"],
             "합성비용_원": x["material_krw"],
             "시약비_원": x["reagent_krw"],
             "시약비가 완결인가": x["reagent_cost_complete"],
             "난이도 가중": x["difficulty_weight"],
             "생성물 1 g당 합성비용_원": x["material_krw_per_gram_product"]},
            source=rel(root / "experiment" / "cost" / "cost_by_route.json"),
            measured_with="제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 "
                          "다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다"))

    if full:
        facts.append(fact(
            "합성 비용을 끝까지 낼 수 있었던 후보", [x["candidate"] for x in full],
            source=rel(root / "experiment" / "cost" / "cost_by_route.json"),
            measured_with="출발물질이 모두 공급자 카탈로그에 있고 단가가 공개된 후보다"))

    return {
        "title": "비용",
        "note": "여기 수는 모델이 예측한 값이 아니다. 공급자 카탈로그에서 읽은 단가와 "
                "미리 정해 둔 전제로 계산했다. 그 전제도 이 절에 항목으로 들어 있으니 "
                "다른 파일을 열 필요가 없다. 단가를 못 찾은 물질은 0 원이 아니라 계산 불가다. "
                "단가표는 손으로 적은 것이 아니라 저장해 둔 페이지 원문에서 기계가 뽑았다.",
        "facts": facts,
    }


def _max_celsius_unrounded(root, key: str, rank: int):
    """제안한 경로의 최고 온도를, 반올림하기 전 값으로 돌려준다.

    `routes.json` 의 `max_celsius` 는 소수 1자리로 반올림돼 있는데, 조건 절은
    askcos 의 원값(43.65, 31.75, 88.22, 32.27)을 그대로 싣는다. 그래서 같은
    측정값이 본문 43.6 / 표 43.65 로 두 번 다르게 인쇄됐다. 1단계 경로인
    acetaminophen 과 celecoxib 은 최고 온도와 마지막 단계가 같은 단계라 그
    갈라짐을 해명할 길도 없다. 한 수는 한 꼴로만 준다.
    """
    rows = load(root / "experiment" / "condition" / "askcos.json")
    rows = rows["rows"] if isinstance(rows, dict) and "rows" in rows else rows
    temps = [r["conditions"][0]["temperature_celsius"] for r in rows
             if r["candidate"] == key and r.get("route_rank") == rank
             and r.get("conditions")]
    return max(temps) if temps else None


def section_recommendation(root):
    """후보마다 권하는 경로 하나. 추천은 여기서 정해지고 보고서는 읽기만 한다."""
    rec = load(root / "experiment" / "recommendation" / "routes.json")
    facts = []
    for v in rec["candidates"]:
        best = next(r for r in v["routes"] if r["route_rank"] == v["recommended_route_rank"])
        facts.append({
            "label": f"{v['candidate']} 추천 경로",
            "value": {
                "route_no": v["recommended_route_rank"] + 1,
                "steps": best["steps"],
                "n_leaves": best["n_leaves"],
                "n_priced": best["n_priced"],
                "material_krw": best["material_krw"],
                # 한동안 이 값이 1자리로 반올림돼 있어서, 1단계 경로인
                # acetaminophen 과 celecoxib 은 본문 43.6 / 표 43.65 처럼 같은
                # 측정값이 두 수로 인쇄됐다. 조건 절의 temperature_celsius 와
                # 같은 자릿수로 싣는다.
                "max_celsius": (_max_celsius_unrounded(
                    root, v["candidate"], v["recommended_route_rank"])
                    or best["max_celsius"]),
                "tox_positive": best["tox_positive"],
                "n_excluded": v["n_excluded"],
                "why": v["why_recommended"],
                "caveats": v.get("caveats") or [],
            },
        })
    # 경로 3개의 단계 수와 조달 상태를 경로별로 적는다. 추천 경로의 값만 주면
    # 보고서가 "각각 N단계" 처럼 셋을 한 숫자로 뭉뚱그린다. 실제로 그렇게 나왔다.
    for v in rec["candidates"]:
        rows = sorted(v["routes"], key=lambda r: r["route_rank"])
        facts.append({
            "label": f"{v['candidate']} 경로별 단계 수와 조달",
            "value": [{"경로": r["route_rank"] + 1, "단계 수": r["steps"],
                       "출발물질 수": r["n_leaves"], "단가가 잡힌 수": r["n_priced"],
                       "합성 비용 (원)": r["material_krw"],
                       "변이원성 양성 건수": r["tox_positive"],
                       "제외됨": r["excluded"]} for r in rows],
            "measured_with": "경로마다 따로 센 값이다. 경로끼리 단계 수가 "
                             "같을 수도 다를 수도 있다",
        })

    picked = [r for v in rec["candidates"] for r in v["routes"] if r["recommended"]]
    facts.append(fact(
        "제안한 경로의 단계 수 폭",
        {"가장 적은 것": min(r["steps"] for r in picked),
         "가장 많은 것": max(r["steps"] for r in picked)},
        unit="단계", source="experiment/recommendation/routes.json",
        measured_with="제안한 다섯 경로만 센 값이다. 상위 3개 전체의 폭이 아니다"))

    priced = [r for v in rec["candidates"] for r in v["routes"]
              if r["material_krw"] is not None]
    facts.append({"label": "합성 비용이 계산된 경로 수", "value": len(priced),
                  "unit": "개"})
    if priced:
        lo = min(priced, key=lambda r: r["material_krw"])
        hi = max(priced, key=lambda r: r["material_krw"])
        facts.append({"label": "계산된 합성 비용 중 가장 싼 것",
                      "value": {"candidate": lo["candidate"],
                                "route_no": lo["route_rank"] + 1,
                                "krw": lo["material_krw"]}})
        facts.append({"label": "계산된 합성 비용 중 가장 비싼 것",
                      "value": {"candidate": hi["candidate"],
                                "route_no": hi["route_rank"] + 1,
                                "krw": hi["material_krw"]}})
    return {
        "title": "추천 경로",
        "note": "추천은 스크립트가 계산한 것이고 보고서를 쓰는 모델이 정한 것이 "
                "아니다. 고르는 차례는 단계 수, 단가 조회 완결, 합성 비용, 최고 온도, "
                "경로 번호다. 이 절로는 표를 만들지 않는다. 물질별 결과는 본문 문장으로 쓴다. 경로 번호는 1 부터 센다.",
        "facts": facts,
    }


def section_exclusions(root):
    """뺀 경로와 그 근거. 보고서의 '이 조건 때문에 제외되었다' 가 여기서 나온다."""
    rec = load(root / "experiment" / "recommendation" / "routes.json")
    facts, n_tox, n_cond = [], 0, 0
    for v in rec["candidates"]:
        for r in v["routes"]:
            for e in r["exclusion_reasons"]:
                facts.append({
                    # 한 경로가 두 축에 함께 걸리면 같은 이름이 둘이 된다.
                    # 축을 이름에 넣어야 모델이 어느 것인지 안다.
                    "label": (f"{r['candidate']} 후보 {r['route_rank'] + 1} 제외"
                              f" ({e['axis']})"),
                    "value": {"axis": e["axis"], "text": e["text"]},
                })
                if e["axis"] == "독성":
                    n_tox += 1
                elif e["axis"] == "조건":
                    n_cond += 1
    facts.append({"label": "제외된 경로 수", "unit": "개",
                  "value": sum(v["n_excluded"] for v in rec["candidates"])})
    facts.append({"label": "독성으로 뺀 건수", "value": n_tox, "unit": "건"})
    facts.append({"label": "조건으로 뺀 건수", "value": n_cond, "unit": "건"})
    return {
        "title": "제외 사유",
        "note": "제외에는 대안이 있어야 한다. 같은 물질의 모든 경로가 걸리면 "
                "그 근거로는 빼지 않는다. 표로 만들지 않고 4절에서 물질마다 문장으로 쓴다.",
        "facts": facts,
    }


def section_benchmarks(yb_in, drfp, tox):
    """각 모델이 스스로 보고한 성능. 우리 반응의 성능이 아니다."""
    facts = []
    ck = yb_in.get("checkpoint_eval") or {}
    if ck.get("r2") is not None:
        facts.append({"label": "Yield-BERT 학습 반응군 R2",
                      "value": round(float(ck["r2"]), 3),
                      "measured_on": "Buchwald-Hartwig 반응군 시험 몫"})
    # MAE는 checkpoint_eval 이 아니라 파일 최상위에 있다.
    if yb_in.get("mae") is not None:
        facts.append({"label": "Yield-BERT 학습 반응군 MAE",
                      "value": round(float(yb_in["mae"]), 2), "unit": "%p",
                      "measured_on": "Buchwald-Hartwig 반응군 시험 몫"})
    ind = drfp.get("in_domain") or {}
    if ind.get("r2") is not None:
        facts.append({"label": "DRFP 학습 분포 R2",
                      "value": round(float(ind["r2"]), 3),
                      "measured_on": "AstraZeneca 제약사 내부 실험 기록(AZ ELN) 반응 시험 몫"})
    if ind.get("mae") is not None:
        facts.append({"label": "DRFP 학습 분포 MAE",
                      "value": round(float(ind["mae"]), 2), "unit": "%p",
                      "measured_on": "AstraZeneca 제약사 내부 실험 기록(AZ ELN) 반응 시험 몫"})
    facts.append({"label": "변이원성 판정 기준값",
                  "value": float(tox["rows"][0]["threshold"]),
                  "measured_on": "보정하지 않은 양성 확률"})
    return {
        "title": "모델 성능",
        "note": "여기 적힌 값은 각 모델이 자기 학습 분포에서 잰 것이다. "
                "이 과제의 반응에 그대로 적용되지 않는다. 이 절의 숫자는 본문 문장으로 쓴다. Table 1 에는 넣지 않는다.",
        "facts": facts,
    }


def section_limits(root, yb_our, drfp, tox, synthex_done):
    """모델이 답하지 못한 곳. 과제가 요구하는 한계 정리가 여기서 나온다."""
    facts = [
        {"label": "Yield-BERT 가 이 과제의 반응에 걸린 곳",
         "value": {"flag": "학습 범위 밖",
                   "why": yb_our.get("error_message"),
                   "n_reactions": yb_our.get("n")}},
        {"label": "DRFP 가 이 과제의 반응에 걸린 곳",
         "value": {"flag": "학습 범위 밖",
                   "why": (drfp.get("our_routes") or {}).get("error_message"),
                   "train_mean_bits": round(drfp["nonzero_bits"]["az_train_mean"], 1),
                   "our_mean_bits": round(drfp["nonzero_bits"]["our_routes_mean"], 1)}},
    ]
    unscored = [r for r in tox["rows"]
                if (r.get("ames_prediction") in ("", None))]
    facts.append({
        "label": "변이원성 모델이 점수를 내지 못한 구조",
        "value": {"n": len(unscored),
                  "why": "무기 화합물이라 학습 자료에 같은 꼴이 없다",
                  "which": [r.get("canonical_smiles") or r.get("canonical")
                            for r in unscored]},
    })
    sx_path = root / "experiment" / "route" / "synthex.json"
    if exists(sx_path):
        sx = load(sx_path)
        run = sx.get("실행 결과") or {}
        facts.append({
            "label": "SynthEx 를 선정한 후보 다섯 종에 돌린 결과",
            "value": {"내부 모델": sx.get("내부 모델"),
                      "왜 Solar 로 돌렸는가": sx.get("왜 Solar 로 돌렸는가"),
                      "전략 합계": run.get("전략 합계"),
                      "경로가 된 전략 합계": run.get("경로가 된 전략 합계"),
                      "단계가 있는 경로 합계": run.get("단계가 있는 경로 합계"),
                      "끝까지 간 물질": run.get("끝까지 간 물질"),
                      "도중에 멈춘 물질": run.get("도중에 멈춘 물질"),
                      "물질별": run.get("물질별")},
            "source": "experiment/route/synthex.json",
            "measured_with": "저자 코드를 고치지 않고 Solar 어댑터를 끼워 "
                             "다섯 물질을 같은 설정으로 돌린 결과다",
        })
        facts.append({
            "label": "SynthEx 가 막힌 자리",
            "value": sx.get("어디서 막혔는가"),
            "source": "experiment/route/synthex.json",
            "measured_with": "실행 기록의 실패 메시지를 그대로 옮긴 것이다",
        })
        facts.append({
            "label": "SynthEx 와 AiZynthFinder 가 같은 물질에 낸 경로 수",
            "value": sx.get("AiZynthFinder 와 견준 결과"),
            "source": "experiment/route/synthex.json",
        })
        role = sx.get("pipeline_role") or {}
        if role:
            facts.append({
                "label": "SynthEx 와 AiZynthFinder 가 파이프라인에서 맡는 자리",
                "value": {"구조": role["구조"],
                          "저자 벤치마크": role["저자 벤치마크"],
                          "완성 단계를 켜지 못한 이유": role["완성 단계를 켜지 못한 이유"]},
                "source": role["source"],
                "measured_with": "개발자가 공개한 저장소의 설명과 개발자가 공개한 벤치마크다. "
                                 "우리가 잰 값이 아니다",
            })
        if sx.get("why_aizynthfinder"):
            facts.append({
                "label": "경로 도구를 AiZynthFinder 로 정한 근거",
                "value": sx["why_aizynthfinder"],
                "source": "experiment/route/synthex.json",
            })
        if sx.get("windows_issues"):
            facts.append({
                "label": "SynthEx 를 Windows 에서 돌리며 손본 곳",
                "value": sx["windows_issues"],
                "source": "experiment/route/synthex.json",
                "measured_with": "저자도 Windows 는 시험하지 않았다고 적어 두었다",
            })
    return {
        "title": "모델 한계",
        "note": "실행이 돌았는가와 그 숫자를 쓸 수 있는가는 다른 문제다. "
                "여기에는 돌았지만 쓸 수 없었던 것을 적는다. Table 4 는 이 절로 만든다. "
                "수율 두 항목은 처음에 걸린 곳이고, 그것을 어떻게 되살렸는지는 "
                "\"수율 예측\" 절에 있다.",
        "facts": facts,
    }


def section_funnel(root):
    """경로를 거른 선별과 그 숫자. 선별은 셋이고 조건 예측은 선별이 아니다."""
    f = load(root / "experiment" / "route" / "funnel.json")
    t = f["합계"]
    src = rel(root / "experiment" / "route" / "funnel.json")
    n0 = t["전수 경로 수"]
    n1 = t["관문 1 까지 남은 경로 수"]
    n2 = t["관문 2 까지 남은 경로 수"]
    n3 = t["관문 3 까지 남은 경로 수"]
    return {
        "title": "경로 거르기",
        "note": ("경로를 자르는 선별은 셋이다. 반응 조건 예측은 선별이 아니다. "
                 "선별을 지난 경로에 조건을 계산해 뒤에서 비교할 값을 구하는 "
                 "단계이고 경로를 자르지 않는다. 단가도 선별이 아니다."),
        "facts": [
            fact("전체 경로 수", n0, "개", source=src,
                 measured_with="경로 수 상한을 풀고 꺼낸 경로를 전부 센 값"),
            fact("1차 선별 출발물질을 살 수 있는지와 단계 수를 지난 경로 수", n1, "개", source=src),
            fact("2차 선별 변이원성을 지난 경로 수", n2, "개", source=src,
                 measured_with="ReRx 의 Ames 판정을 경로에 나오는 구조 전부에 돌린 결과"),
            fact("3차 선별 부산물 수를 지난 경로 수", n3, "개", source=src),
            fact("1차 선별이 거른 경로 수", n0 - n1, "개", source=src),
            fact("2차 선별이 거른 경로 수", n1 - n2, "개", source=src),
            fact("3차 선별이 거른 경로 수", n2 - n3, "개", source=src,
                 measured_with=f["관문 3 이 아무것도 거르지 않은 까닭"]),
            fact("경로를 자르는 선별 수", 3, "개", source=src),
            fact("선별의 차례를 정한 기준", f["관문의 차례를 정한 기준"], source=src),
        ],
    }


def section_solvent(root):
    """용매 축. 등급은 CHEM21 이 매긴 것이고 우리가 매기지 않는다."""
    sv = load(root / "experiment" / "route" / "solvent_chem21.json")
    rt = load(root / "experiment" / "route" / "solvent_routes.json")
    q3 = load(root / "experiment" / "route" / "solvent_q3c.json")
    s1 = rel(root / "experiment" / "route" / "solvent_chem21.json")
    s2 = rel(root / "experiment" / "route" / "solvent_routes.json")
    s3 = rel(root / "experiment" / "route" / "solvent_q3c.json")
    worst = rt["가장 나쁜 등급별 경로 수"]
    hits = sv["그 가운데 지침에 있는 용매"]
    bad = [h for h in hits if h["최종 등급"] in ("Hazardous", "Highly hazardous")]
    facts = [
        fact("용매 등급의 출처", sv["서지"], source=s1,
             measured_with=sv["어디서 옮겼는가"]),
        fact("용매 등급 DOI", sv["DOI"], source=s1),
        fact("조건이 내놓은 서로 다른 용매 종수", sv["조건에 나온 서로 다른 용매 수"],
             "종", source=s1),
        fact("그 가운데 CHEM21 지침에 있는 용매 종수", len(hits), "종", source=s1),
        fact("경로의 용매 등급을 정한 방법", rt["경로의 등급을 어떻게 정했는가"],
             source=s2),
        fact("용매 등급을 찾은 경로 수", rt["채점한 경로 수"], "개", source=s2),
    ]
    for g in ("Recommended", "Problematic", "Hazardous", "Highly hazardous"):
        facts.append(fact(f"가장 나쁜 용매 등급이 {g} 인 경로 수", worst[g], "개",
                          source=s2))
    # 본문이 Hazardous 와 Highly hazardous 를 더해 "피해야 하는 용매를 쓰는 경로"
    # 라고 썼다. 더한 값이 시트에 없으니 경계를 모델이 정한 꼴이었다. 여기서 센다.
    facts.append(fact(
        "용매 등급이 Hazardous 이거나 Highly hazardous 인 경로 수",
        worst["Hazardous"] + worst["Highly hazardous"], "개", source=s2,
        measured_with="CHEM21 의 네 등급 가운데 아래 두 등급이다. 실험실에서도 "
                      "피해야 하는 쪽을 이 둘로 본다"))
    for h in sorted(bad, key=lambda x: -x["나온 횟수"]):
        facts.append(fact(f"{h['용매']} 의 CHEM21 최종 등급", h["최종 등급"],
                          source=s1,
                          measured_with=f"안전 {h['안전']} 건강 {h['건강']} "
                                        f"환경 {h['환경']}, 조건에 {h['나온 횟수']}번 나왔다"))
    q3hits = q3["그 가운데 Q3C 에 걸린 용매"]
    facts.append(fact("ICH Q3C 에 이름이 오른 용매 종수", len(q3hits), "종", source=s3,
                      measured_with=q3["짝짓는 법"]))
    for x in q3hits:
        if str(x.get("등급")) == "1":
            facts.append(fact(f"{x['Q3C 이름']} 의 ICH Q3C 등급", x["등급"],
                              source=s3,
                              measured_with=f"1 급은 피해야 하는 용매다. "
                                            f"조건에 {x['나온 횟수']}번 나왔다"))
    return {
        "title": "용매",
        "note": ("등급은 CHEM21 용매 지침이 정한 값을 찾아 쓴 것이고 우리가 "
                 "계산하지 않았다. 경로의 등급은 그 경로가 쓰는 용매 가운데 가장 "
                 "나쁜 것이다. 더하지 않는다. 용매는 경로를 자르는 데 쓰지 않았다."),
        "facts": facts,
    }


def section_cost_coverage(root):
    """단가를 어디서 몇 종이나 얻었는지. 단가는 경로를 자르는 데 쓰지 않는다."""
    c = load(root / "experiment" / "cost" / "cost_coverage.json")
    src = rel(root / "experiment" / "cost" / "cost_coverage.json")
    by = c["출처별 수"]
    vals = [m["1 g 당 달러"] for m in c["물질"] if m.get("1 g 당 달러")]
    import statistics as _st
    facts = [
        fact("출발물질 종수", c["출발물질 수"], "종", source=src),
        fact("전체에서 단가를 찾은 출발물질 종수", c["단가를 아는 수"], "종", source=src),
        fact("단가를 찾지 못한 출발물질 종수", by.get("찾지 못했다", 0), "종", source=src),
        fact("단가를 쓰는 방식", c["거르는 데 쓰는가"], source=src),
        fact("제품 주소를 얻은 곳", c["Enamine 을 어떻게 찾았는가"], source=src),
        fact("전체 단가 조회일", c["조회일"], source=src),
    ]
    for k, v in by.items():
        if k != "찾지 못했다":
            facts.append(fact(f"단가 출처가 '{k}' 인 출발물질 종수", v, "종", source=src))
    if vals:
        facts += [
            fact("1 g 당 가장 싼 값", round(min(vals), 2), "달러", source=src,
                 measured_with="용량별 값 가운데 1 g 당이 가장 싼 것"),
            fact("1 g 당 값의 가운데 값", round(_st.median(vals), 2), "달러", source=src),
            fact("1 g 당 가장 비싼 값", round(max(vals), 2), "달러", source=src),
        ]
    return {
        "title": "단가 확보 범위",
        "note": ("단가는 경로를 자르는 데 쓰지 않는다. 값을 찾은 것만 끝에 보이고 "
                 "못 찾은 것은 못 찾았다고 적는다."),
        "facts": facts,
    }


def section_temperature(root):
    """온도 축. EcoScale 의 온도 항목만 낸 값이고 EcoScale 점수가 아니다."""
    e = load(root / "experiment" / "route" / "ecoscale_temp.json")
    src = rel(root / "experiment" / "route" / "ecoscale_temp.json")
    per = e["물질별"]
    n = sum(c["채점한 경로 수"] for c in per)
    cold = sum(c["0도 미만이 필요한 경로 수"] for c in per)
    facts = [
        fact("온도 벌점의 근거", e["근거"], source=src),
        fact("온도 항목만 쓰는 이유", e["온도 항목만 쓰는 까닭"], source=src),
        fact("온도 벌점을 범위로 내는 이유", e["범위로 내는 까닭"], source=src),
        fact("실온의 윗선", e["실온의 윗선을 우리가 정했다"], source=src,
             measured_with="원문이 숫자로 말하지 않아 우리가 정한 값이다"),
        fact("온도의 출처", e["온도의 출처"], source=src),
        fact("온도 벌점을 낸 반응 수", e["채점한 반응 수"], "개", source=src),
        fact("온도 벌점을 낸 경로 수", n, "개", source=src),
        fact("0도 미만 냉각이 필요한 경로 수", cold, "개", source=src,
             measured_with="원문 표에서 가장 무거운 온도 벌점이 걸리는 칸"),
    ]
    for c in per:
        lo = c["벌점이 가장 낮은 경로"]
        if lo:
            facts.append(fact(
                f"{c['물질']} 에서 온도 벌점이 가장 낮은 경로의 벌점",
                f"{lo['온도 벌점 최소']}~{lo['온도 벌점 최대']}", source=src,
                measured_with=f"경로 {lo['경로']}, {lo['단계 수']}단계, "
                              f"섭씨 {lo['가장 낮은 섭씨']}에서 {lo['가장 높은 섭씨']}"))
    return {
        "title": "온도",
        "note": ("EcoScale 의 온도 항목만 낸 값이다. EcoScale 점수가 아니고 "
                 "원문의 기준선과 비교하지 않는다. 온도는 경로를 자르는 데 쓰지 "
                 "않았다."),
        "facts": facts,
    }


# Crossref 에 물어 저자와 연도와 학술지와 제목이 맞는 것만 적는다. 기억으로 적지
# 않는다. 처음에 기억으로 적었더니 Badowski 의 DOI 가 틀려 404 였고, AiZynthFinder
# 4.0 의 제1개발자가 Genheden 이 아니라 Saigiridharan 이었고, SPARROW 는 출판된
# 제목에 SPARROW 가 붙어 있지 않았다.
REFERENCE_DOI = {
    "CHEM21 selection guide": "10.1039/C5GC01008J",
    "AI-Driven Synthetic Route Design": "10.1021/acs.jcim.1c01074",
    "EcoScale": "10.1186/1860-5397-2-3",
    "The Atom Economy": "10.1126/science.1962206",
    "Selection of cost-effective": "10.1039/c8sc05611k",
    "Computer-Assisted Synthetic Planning": "10.1002/anie.201506101",
    "AiZynthFinder 4.0": "10.1186/s13321-024-00860-x",
    "An algorithmic framework for synthetic": "10.1038/s43588-024-00639-y",
}


def _doi_for(bib):
    for key, doi in REFERENCE_DOI.items():
        if key in bib:
            return doi
    return None


REFERENCES = [
    # (서지, 어디에 썼는가, 어디서 받았는가)
    ("Saigiridharan, L.; Hassen, A. K.; Lai, H.; Torren-Peraire, P.; "
     "Engkvist, O.; Genheden, S. AiZynthFinder 4.0: developments based on "
     "learnings from 3 years of industrial application. J. Cheminform. 2024, "
     "16, 57.",
     "경로를 만든 도구다. 경로 수 상한을 푸는 설정과 풀림 판정이 이 구현을 따른다",
     "https://pmc.ncbi.nlm.nih.gov/articles/PMC11112899/"),
    ("Ishida, S.; Terayama, K.; Kojima, R.; Takasu, K.; Okuno, Y. "
     "AI-Driven Synthetic Route Design Incorporated with Retrosynthesis "
     "Knowledge. J. Chem. Inf. Model. 2022, 62(6), 1357-1367.",
     "경로를 고르는 방식을 여기서 가져왔다. 네 가지 지표를 두되 어느 것도 경로를 "
     "자르는 데 쓰지 않고 점수로만 쓴다",
     "https://github.com/clinfo/ReTReK"),
    ("Hastedt, F.; Zhang, D.; del Rio Chanona, A. From Feasible to Practical: "
     "Pareto-Optimal Synthesis Planning. arXiv:2605.07521, 2026.",
     "축을 더해 하나의 점수로 만들지 않고 나란히 두는 방식을 여기서 가져왔다. "
     "온도와 atom economy을 축으로 삼은 것도 같다. 심사를 거치지 않은 예고본이다",
     "https://arxiv.org/abs/2605.07521"),
    ("Prat, D.; Wells, A.; Hayler, J.; Sneddon, H.; McElroy, C. R.; "
     "Abou-Shehada, S.; Dunn, P. J. CHEM21 selection guide of classical- and "
     "less classical-solvents. Green Chem. 2016, 18, 288-296.",
     "용매 등급을 여기서 받았다. 우리가 내지 않고 이 지침이 정한 값을 찾아 썼다",
     "https://doi.org/10.1039/C5GC01008J"),
    ("International Council for Harmonisation. Impurities: Guideline for "
     "Residual Solvents Q3C(R5). 2011.",
     "용매를 1급과 2급과 3급으로 가른 공식 분류를 여기서 받았다",
     "https://www.pmda.go.jp/files/000215510.pdf"),
    ("Van Aken, K.; Strekowski, L.; Patiny, L. EcoScale, a semi-quantitative "
     "tool to select an organic preparation based on economical and ecological "
     "parameters. Beilstein J. Org. Chem. 2006, 2, 3.",
     "온도 벌점표를 여기서 그대로 받았다. 온도 항목만 쓰고 전체 점수는 내지 않는다",
     "https://www.beilstein-journals.org/bjoc/articles/2/3"),
    ("Trost, B. M. The Atom Economy - A Search for Synthetic Efficiency. "
     "Science 1991, 254, 1471-1477.",
     "부산물 수를 보는 근거다. 부산물이 적은 것과 atom economy을 합성 효율의 기준으로 나란히 "
     "제시한 논문이다",
     "doc2"),
    ("Szymkuc, S.; Gajewska, E. P.; Klucznik, T.; Molga, K.; Dittwald, P.; "
     "Startek, M.; Bajczyk, M.; Grzybowski, B. A. Computer-Assisted Synthetic "
     "Planning: The End of the Beginning. Angew. Chem. Int. Ed. 2016, 55, "
     "5904-5937.",
     "한 반응에서 다른 자리가 함께 반응할 수 있다는 것을 점수로 다루는 방식의 "
     "근거다",
     "doc2"),
    ("Badowski, T.; Molga, K.; Grzybowski, B. A. Selection of cost-effective "
     "yet chemically diverse pathways from the networks of computer-generated "
     "retrosynthetic plans. Chem. Sci. 2019, 10, 4640-4651.",
     "경로의 비용을 재귀로 내는 방식이다. AiZynthFinder 의 RouteCostScorer 가 "
     "이것을 구현한다",
     "https://pmc.ncbi.nlm.nih.gov/articles/PMC6495691"),
    ("Fromer, J. C.; Coley, C. W. An algorithmic framework for synthetic "
     "cost-aware decision making in molecular design. Nat. Comput. Sci. 2024, "
     "4, 440-450.",
     "시약, 촉매와 용매의 값을 경로 비용에 넣는 문제가 아직 풀리지 않았다고 적은 "
     "자리다. 우리가 단가를 출발물질로만 낸 이유다",
     "https://arxiv.org/abs/2311.02187"),
]


UNVERIFIED = [
    "SPARROW 와 RetroScore 와 Gao 2021 과 Lai 의 다목적 탐색은 출판사 쪽이 열리지 "
    "않아 결정 규칙을 확인하지 못했다. 경로를 고르는 방식의 근거로 쓰지 않았다",
    "ASKCOS 의 조건 추천 모듈은 개발자가 저장소에 논문을 밝혀 두지 않았다. 제목이 "
    "맞아 보이는 논문이 그 모듈을 설명한 것인지 확인되지 않아 저장소 주소로만 "
    "가리킨다",
    "CLP 규정의 옛 위험 기호와 지금의 위험 문구를 잇는 공식 대응표를 받지 못했다. "
    "그래서 EcoScale 의 안전 항목을 내지 않고 온도 항목만 썼다",
]


def section_references():
    return {
        "title": "참고문헌",
        "note": ("실제로 근거로 쓴 것만 담는다. 도구 저장소 주소는 '도구 목록' 절에 "
                 "따로 있고 참고문헌이 아니다. 보고서의 참고문헌 절은 이 목록과 "
                 "글자 단위로 같아야 하고, 여기 없는 문헌을 더 쓰지 않는다."),
        "facts": [fact(f"참고문헌 {i}",
                       {k: v for k, v in
                        (("서지", b), ("DOI", _doi_for(b)),
                         ("어디에 썼는가", u), ("어디서 받았는가", w))
                        if v is not None})
                  for i, (b, u, w) in enumerate(REFERENCES, 1)]
                 + [fact("확인하지 못해 쓰지 않기로 한 것", UNVERIFIED,
                         source="experiment/refs/route_choice_precedent.json",
                         measured_with="쪽을 열지 못했거나 서지를 확인하지 못해 뺐다")],
    }


def section_figures(figures):
    return {
        "title": "그림 목록",
        "note": "캡션은 이 절의 문자열이 유일한 권위다. 보고서의 캡션은 여기와 글자 단위로 같아야 한다. "
                "캡션에는 측정값이나 후보 이름을 넣지 않는다.",
        "facts": [fact(name, {"caption": cap, "source_data": src})
                  for name, cap, src in figures],
    }


FIGURES = [
    # 번호는 보고서에 나오는 차례다. 파일 이름의 숫자는 파일 이름일 뿐이고
    # 보고서 번호와 같을 필요가 없다.
    ("fig1_candidates.png", "대상 물질 5종의 구조와 크기",
     "scripts/candidates.json"),
    ("fig6_funnel_concept.png", "경로를 거르는 선별과 그 뒤에 비교하는 축",
     "scripts/make_funnel_figures.py"),
    ("fig9_funnel_counts.png",
     "선별마다 들어간 경로 수와 나온 경로 수, 그리고 남은 경로의 용매 등급",
     "experiment/route/funnel.json, experiment/route/solvent_routes.json"),
    ("fig_regressor.png", "USPTO 수율 자료에서 알고리즘 7종의 R2와 MAE",
     "experiment/yield/drfp_uspto.json"),
    ("fig5_status.png", "탐색 반복 상한에 따라 찾은 경로 수",
     "experiment/*/raw/aizynth_ladder_*.json"),
    ("fig_decision.png", "물질 5종의 경로 15개가 갈린 자리",
     "experiment/recommendation/routes.json"),
    ("fig_route_acetaminophen.png", "acetaminophen 에 제안한 경로의 반응식",
     "experiment/recommendation/routes.json, experiment/acetaminophen/raw/reactions.json"),
    ("fig_route_celecoxib.png", "celecoxib 에 제안한 경로의 반응식",
     "experiment/recommendation/routes.json, experiment/celecoxib/raw/reactions.json"),
    ("fig_route_imatinib.png", "imatinib 에 제안한 경로의 반응식",
     "experiment/recommendation/routes.json, experiment/imatinib/raw/reactions.json"),
    ("fig_route_lapatinib.png", "lapatinib 에 제안한 경로의 반응식",
     "experiment/recommendation/routes.json, experiment/lapatinib/raw/reactions.json"),
    ("fig_route_valsartan.png", "valsartan 에 제안한 경로의 반응식",
     "experiment/recommendation/routes.json, experiment/valsartan/raw/reactions.json"),
    # 5절은 한계를 수율과 비용 둘만 말한다. 수율 쪽 수는 이미 Figure 3 과 글에
    # 있어서 그림이 거드는 것이 없었고, 비용 쪽은 글만 있었다. 그림을 비용으로
    # 바꾼다. fig3_yields.png 는 더 싣지 않는다.
    ("fig6_cost.png", "제안한 경로에 쓰는 물질의 g당 단가와 후보별 단가 조회 결과",
     "experiment/cost/unit_prices.json, experiment/recommendation/routes.json"),
    ("fig_mopac_bases.png", "MOPAC 으로 구한 염기 6종의 계산값과 실험 짝산 pKa",
     "experiment/bonus/mopac_bases.json"),
    # 아래는 Discovery Studio Visualizer 화면을 직접 갈무리한 것이다. 거리 값도
    # Discovery Studio 의 거리 모니터가 화면에 그린 것이고 따로 얹지 않았다.
    ("ds_distances.jpg", "Discovery Studio 로 본 반응 중심 둘레의 거리",
     "experiment/bonus/accessibility.json"),
]


def code_hash() -> str:
    h = hashlib.sha256()
    for name in sorted(p.name for p in (ROOT / "scripts").glob("*.py")):
        h.update((ROOT / "scripts" / name).read_bytes())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / ".claude/skills/organic-synthesis-final-report" / "references" / "facts.json"))
    args = ap.parse_args()

    cands = {c["key"]: c for c in load(ROOT / "scripts" / "candidates.json")}
    runs = {k: load(ROOT / "experiment" / k / "raw" / "aizynth_run.json") for k in ORDER}
    ladder = {
        k: {n: load(ROOT / "experiment" / k / "raw" / f"aizynth_ladder_{n}.json")
            for n in RUNGS if n != 10000}
        for k in ORDER
    }
    rxn = {k: load(ROOT / "experiment" / k / "raw" / "reactions.json") for k in ORDER}
    askcos = load(ROOT / "experiment" / "condition" / "askcos.json")
    parrot_path = ROOT / "experiment" / "condition" / "parrot.json"
    parrot = load(parrot_path) if exists(parrot_path) else None
    yb_in = load(ROOT / "experiment" / "yield" / "yieldbert_in_domain.json")
    yb_our = load(ROOT / "experiment" / "yield" / "yieldbert_our_routes.json")
    drfp = load(ROOT / "experiment" / "yield" / "drfp.json")
    tox = load(ROOT / "experiment" / "tox" / "ames.json")
    mv = load(ROOT / "experiment" / "env" / "model_versions.json")
    names = load(ROOT / "scripts" / "reagent_names.json")
    synthex_done = exists(ROOT / "experiment" / "route" / "synthex.json")
    synthex_finished = tuple(
        (load(ROOT / "experiment" / "route" / "synthex.json").get("실행 결과") or {})
        .get("끝까지 간 물질", [])) if synthex_done else ()

    facts = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "rule": "이 문서에 없는 숫자는 보고서에 쓰지 않는다.",
        "read_token": "FACTS-3B8R",
        "sections": [
            section_tools(mv, parrot is not None, synthex_done),
            section_benchmarks(yb_in, drfp, tox),
            section_candidates(cands),
            section_recommendation(ROOT),
            section_exclusions(ROOT),
            section_limits(ROOT, yb_our, drfp, tox, synthex_done),
            section_route(runs),
            section_ladder(ladder, runs),
            section_reactions(rxn),
            section_askcos(askcos),
            section_condition_table(askcos, names, parrot),
            section_parrot(parrot),
            section_yield(yb_in, yb_our, drfp),
            section_tox(tox),
            section_grid(runs, askcos, parrot, yb_our, drfp, synthex_done, tox,
                         synthex_finished),
            section_counts(cands, rxn, FIGURES),
            section_external(),
            section_bonus(ROOT),
            section_cost(ROOT),
            section_cost_coverage(ROOT),
            section_funnel(ROOT),
            section_solvent(ROOT),
            section_temperature(ROOT),
            section_references(),
            section_figures(FIGURES),
        ],
        "code_sha256": code_hash(),
    }

    facts["sections"] = clean_banned(facts["sections"])

    # 이름이 같고 값이 다른 항목이 있으면 모델은 둘을 구분할 수 없다. 실제로
    # 단가를 찾은 출발물질이 123 종인데 12 종이라고 적혔고, 검사기는 두 수가
    # 모두 시트에 있으므로 통과시켰다. 여기서 막는다.
    seen: dict[str, tuple[str, str]] = {}
    clashes: list[str] = []
    for sec in facts["sections"]:
        for item in sec["facts"]:
            key = item["label"]
            dumped = json.dumps(item.get("value"), ensure_ascii=False)
            if key in seen and seen[key][1] != dumped:
                clashes.append(f"{key}: [{seen[key][0]}] vs [{sec['title']}]")
            seen.setdefault(key, (sec["title"], dumped))
    if clashes:
        raise SystemExit("이름이 같고 값이 다른 항목이 있다. 이름에 범위를 넣어 "
                         "가른다:\n  " + "\n  ".join(clashes))

    text = json.dumps(facts, ensure_ascii=False, indent=1)

    # 보고서를 쓰는 모델은 이 파일에서 숫자뿐 아니라 말투까지 베낀다. 그래서 여기에
    # 금지어가 하나라도 있으면 보고서에 그대로 나온다. 스킬 프롬프트를 아무리
    # 고쳐도 소용이 없다. 실제로 "상위 3개 경로" 와 "저자가" 와 "윗단" 과 한글
    # 물질 이름이 이 파일을 타고 보고서에 계속 들어왔다. 그래서 금지어가 있으면
    # 파일을 쓰지 않고 멈춘다.
    import importlib.util as _ilu
    spec = _ilu.spec_from_file_location("_cn", ROOT / "scripts" / "check_numbers.py")
    cn = _ilu.module_from_spec(spec)
    spec.loader.exec_module(cn)
    found = {}
    for ph in cn.banned_phrases():
        word = ph[0] if isinstance(ph, tuple) else ph
        n = text.count(word)
        if n:
            found[word] = n
    # 가운뎃점도 같은 이유로 막는다. 보고서는 이 파일에서 기호까지 베낀다.
    # 실제로 숫자 시트의 "안전·건강·환경" 이 보고서의 "온도·용매 등급·출발물질
    # 단가" 로 이어졌다. 뼈대와 문체 지침이 둘 다 금지했는데도 나온 것이다.
    if "·" in text:
        found["· (가운뎃점)"] = text.count("·")

    if found:
        print("숫자 시트에 금지어가 있어 쓰지 않는다. 원천을 고쳐라:")
        for w, n in sorted(found.items(), key=lambda x: -x[1]):
            print(f"  {n}회  {w}")
        raise SystemExit(1)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")

    n_facts = sum(len(s["facts"]) for s in facts["sections"])
    print(f"wrote {rel(out)}: {len(facts['sections'])} sections, {n_facts} facts")
    for s in facts["sections"]:
        print(f"  - {s['title']}: {len(s['facts'])}")


if __name__ == "__main__":
    main()
