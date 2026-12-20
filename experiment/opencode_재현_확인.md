# opencode 에서 스킬이 뜨는지 실제로 확인했다

교수가 이 저장소를 opencode 에서 열어 Solar Pro 4 로 보고서를 다시 뽑는다. 문서를
읽어 경로를 맞추는 것만으로는 뜨는지 알 수 없어, 실제로 켜서 확인했다.

## 환경

- opencode v2.3.0
- 모델 `upstage/solar-pro4` (`opencode models` 목록에 있다)
- 작업 폴더 `C:\Users\User\DSWU\synthesis`

## 확인 1. 스킬이 목록에 뜨는가

    opencode run --model upstage/solar-pro4 \
      "organic 으로 시작하는 skill id 가 있나?"

답:

    organic-synthesis-final-report

## 확인 2. 스킬이 실제로 열리는가

    opencode run --model upstage/solar-pro4 \
      "@organic-synthesis-final-report 스킬을 열어라.
       보고서를 쓰기 전에 읽으라고 적힌 참고 파일의 이름을 전부 나열해라."

답:

    → Skill "organic-synthesis-final-report"

    1. references/report_template.md
    2. references/report_outline.md
    3. references/facts.json
    4. references/style.md
    5. references/writing_checklist.md
    6. references/keywords.md
    7. references/predicates.md
    8. references/pipeline.md

여덟 개를 하나도 빠뜨리거나 더하지 않고 집었고, 읽음 표시 확인 절차까지 스스로
말했다. 스킬이 열리고 그 안의 지시가 전달된다는 뜻이다.

## 스킬을 둔 자리

`opencode` 공식 문서의 프로젝트 탐색 경로는 `.opencode/skills` 이고 `.claude/skills`
와 `.agents/skills` 는 호환 경로다. `opencode.json` 의 `skills` 로 디렉터리를 직접
가리킬 수도 있다. 설정이 조금만 달라도 안 뜨므로 네 자리에 모두 두었다.

| 자리 | 무엇인가 |
|---|---|
| `.claude/skills/organic-synthesis-final-report` | 원본. 파이프라인 스크립트가 여기서 읽는다 |
| `.opencode/skills/organic-synthesis-final-report` | opencode 기본 경로 |
| `.agents/skills/organic-synthesis-final-report` | 공통 호환 경로 |
| `skill/organic-synthesis-final-report` | `opencode.json` 이 가리키는 곳 |

`opencode.json`:

    {"$schema":"https://opencode.ai/config.json","skills":{"paths":["./skill"]}}

네 자리는 `scripts/sync_skill.py` 가 원본에서 복사한다. 손으로 고치면 갈라진다.
같은지 보려면:

    envs/main/Scripts/python.exe scripts/sync_skill.py --check

## 부르는 법

문서에 적힌 방법은 프롬프트 안에서 `@organic-synthesis-final-report` 이다.
모델이 스스로 고를 때는 `skill` 도구를 id 로 부른다. 어느 쪽이든 탐색 경로에
있어야 한다.
