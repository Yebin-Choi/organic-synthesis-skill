"""보고서를 채점 항목으로 검수하고, 고칠 곳을 skill/ 안에서 지목하게 한다.

보고서 본문은 손대지 않는다. 문체가 어색하면 스킬의 프롬프트를 고쳐 다시
생성한다. 그래서 이 검수기는 "보고서의 몇 번째 줄을 이렇게 바꿔라" 를 받지
않고, "skill/ 의 어느 파일의 어느 지시를 어떻게 바꿔라" 만 받는다.

지적마다 `verify_by` 를 반드시 달게 한다. 어떤 파일의 어떤 값을 보면 그 지적이
맞는지 아닌지 판가름나는지를 적는 칸이다. 이게 없으면 검수기가 지어낸 지적과
진짜 결함을 가릴 수 없다. 실제로 지난 라운드에서 존재하지도 않는 키를 근거로
든 지적이 하나 있었고, 이 칸 덕분에 걸러냈다.

API 키는 UPSTAGE_API_KEY 환경변수나 ~/.upstage_key 에서 읽는다. 키 값은 어떤
출력에도 적지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://api.upstage.ai/v1/chat/completions"
MODEL = "solar-pro-4"

# 과제가 준 배점. 검수기는 이 네 축으로만 점수를 매긴다.
RUBRIC = [
    ("합성 정보 제공 다양성", 30,
     "합성 경로, 산출율, 합성 조건 세 축이 모두 숫자로 들어갔는가. "
     "축 하나가 빈칸이면 크게 깎는다"),
    ("보고서 가독성", 30,
     "구조 이미지가 있는가. 그림과 표가 본문과 맞물려 읽히는가. "
     "번역투나 LLM 티가 나는 문장이 있는가"),
    ("스킬 재현성", 20,
     "같은 skill/ 폴더로 다시 돌렸을 때 같은 숫자가 나오는가. "
     "문체가 자연스럽지 않으면 이 항목에서 깎인다"),
    ("추가 점수", 20, "본체 밖에서 더 한 분석이 있는가"),
]

SKILL_FILES = [
    ".claude/skills/organic-synthesis-final-report/SKILL.md",
    ".claude/skills/organic-synthesis-final-report/references/style.md",
    ".claude/skills/organic-synthesis-final-report/references/report_outline.md",
    ".claude/skills/organic-synthesis-final-report/references/report_template.md",
    ".claude/skills/organic-synthesis-final-report/references/pipeline.md",
]

SCHEMA = """{
 "scores": [{"axis": "<배점 이름>", "max": <만점>, "given": <준 점수>,
             "why": "<한 문장>"}],
 "total": <합계>,
 "findings": [
  {"axis": "<어느 배점에 걸리는가>",
   "severity": "high|medium|low",
   "where": "<보고서의 어느 절, 표, 그림인가>",
   "claim": "<무엇이 잘못됐는가. 한두 문장>",
   "verify_by": "<이 지적이 맞는지 어떤 파일의 어떤 값을 보면 판가름나는가. 파일 경로와 키 이름을 적는다>",
   "fix_target": "<skill/ 아래 파일 경로 하나>",
   "fix": "<그 파일의 어느 지시를 어떻게 바꾸면 되는가>"}
 ]
}"""


def read_key() -> str:
    key = os.environ.get("UPSTAGE_API_KEY", "").strip()
    key_file = Path.home() / ".upstage_key"
    if not key and key_file.exists():
        key = key_file.read_text(encoding="utf-8").strip()
    if not key:
        raise SystemExit(f"UPSTAGE_API_KEY 가 없다. 환경변수나 {key_file} 에 넣는다.")
    return key


def call(messages, key, timeout=600) -> dict:
    body = {"model": MODEL, "messages": messages, "temperature": 0.2}
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def build_prompt(report: str, facts: str, skills: dict[str, str],
                 checklist: str = "") -> str:
    rubric = "\n".join(f"- {name} ({pts}점): {how}" for name, pts, how in RUBRIC)
    skill_block = "\n\n".join(
        f"### {path}\n```\n{text}\n```" for path, text in skills.items())
    check_block = ""
    if checklist:
        check_block = f"""
## 먼저 확인할 것: 사용자가 이미 지적한 목록

새 결함을 찾기 전에 아래 목록을 **하나도 빠뜨리지 말고** 확인한다.
항목마다 보고서에서 반영됐는지 보고, 안 됐으면 findings 에 넣는다.
findings 의 `axis` 에는 항목 번호(예: `T9`)를 그대로 적는다.
반영된 항목은 findings 에 넣지 않는다.

{checklist}
"""
    return f"""너는 이 보고서를 채점하는 사람이다. 칭찬은 쓰지 않는다. 결함만 찾는다.
{check_block}

## 배점
{rubric}

## 지켜야 할 규칙
1. 보고서 본문을 고치라고 하지 않는다. 고칠 곳은 반드시 `skill/` 아래 파일이다.
   보고서는 그 폴더를 읽어 다시 생성되므로, 폴더를 고쳐야 다음 생성부터 고쳐진다.
2. 지적마다 `verify_by` 를 적는다. 어떤 파일의 어떤 값을 보면 그 지적이 맞는지
   틀리는지 판가름나는지를 쓴다. 짐작으로 쓴 지적은 여기서 걸러진다.
   근거를 댈 수 없으면 그 지적은 쓰지 않는다.
3. 숫자를 지적할 때는 아래 사실 모음에 그 숫자가 있는지 먼저 확인한다.
   사실 모음에 없는 숫자를 보고서가 썼다면 그것이 결함이다. 반대로 사실 모음에
   있는 값을 보고서가 옮긴 것이라면 결함이 아니다.
4. 문체 지적은 그 문장을 그대로 인용한다. 인용 없이 "번역투다" 라고만 쓰지 않는다.
5. 한국어로 쓴다.

## 사실 모음 (보고서가 쓸 수 있는 숫자의 전부)
```json
{facts}
```

## 스킬 폴더
{skill_block}

## 검수할 보고서
```markdown
{report}
```

## 답하는 꼴
아래 JSON 하나만 낸다. 다른 말은 붙이지 않는다.

{SCHEMA}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="report/report.md")
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--checklist", default="report/사용자_지적사항.md",
                    help="사용자가 지적한 목록. 검수기가 항목마다 반영 여부를 본다")
    args = ap.parse_args()

    report_path = ROOT / args.report
    report = report_path.read_text(encoding="utf-8")
    facts = (ROOT / ".claude/skills/organic-synthesis-final-report/references/facts.json").read_text(encoding="utf-8")
    skills = {p: (ROOT / p).read_text(encoding="utf-8") for p in SKILL_FILES}

    cl = ROOT / args.checklist if args.checklist else None
    checklist = cl.read_text(encoding="utf-8") if cl and cl.is_file() else ""
    prompt = build_prompt(report, facts, skills, checklist)
    print(f"프롬프트 {len(prompt):,} 글자, 검수 요청", flush=True)

    key = read_key()
    response = call([{"role": "user", "content": prompt}], key)
    text = response["choices"][0]["message"]["content"]
    usage = response.get("usage", {})

    # 울타리를 쳐서 돌려주는 경우가 있다
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        verdict = json.loads(body)
    except json.JSONDecodeError as exc:
        verdict = {"parse_error": str(exc), "raw": text}

    out = ROOT / "experiment" / "critic"
    out.mkdir(parents=True, exist_ok=True)
    record = {
        "round": args.round,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "critic_model": MODEL,
        "report": args.report,
        "report_sha256": hashlib.sha256(report.encode("utf-8")).hexdigest(),
        "facts_sha256": hashlib.sha256(facts.encode("utf-8")).hexdigest(),
        "prompt_chars": len(prompt),
        "usage": usage,
        "verdict": verdict,
    }
    path = out / f"critic_round_{args.round}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1),
                    encoding="utf-8")

    if "scores" in verdict:
        for s in verdict["scores"]:
            print(f"  {s['axis']:16s} {s['given']:>3}/{s['max']:<3} {s['why']}")
        print(f"  {'합계':16s} {verdict.get('total')}/100")
        bad = verdict.get("findings", [])
        print(f"\n지적 {len(bad)}건")
        for i, f in enumerate(bad, 1):
            print(f"  {i}. [{f.get("severity")}] {f.get("where")} : {f.get('claim')}")
            print(f"     확인: {f.get('verify_by')}")
            print(f"     고칠 곳: {f.get('fix_target')}")
    else:
        print("JSON 파싱 실패. raw 를 파일에서 확인한다.", file=sys.stderr)
    print(f"\n{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
