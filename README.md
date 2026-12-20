# 유기합성 경로 예측 보고서를 쓰는 스킬

AI신약학과 20251266 최예빈 · AI신약 유기합성학 기말 과제

승인 의약품 다섯 종의 역합성 경로를 예측하고 반응 조건과 수율을 평가했다.
대상은 acetaminophen, celecoxib, imatinib, lapatinib, valsartan 이다.

**보고서 본문은 사람이 쓰지 않았다.** `skill/` 폴더 하나만 주고 Solar Pro 4
가 썼다. 모델은 그 폴더의 파일을 도구로 직접 열어 읽는다 — 붙여넣어 주지
않는다.

## 다시 뽑는 법

opencode 에서 Upstage 를 연결하고 이 폴더를 열어 스킬을 부른다.

    @organic-synthesis-final-report

`opencode.json` 이 모델과 한도를 쥐고 있다 — `upstage/solar-pro4`,
`reasoningEffort` 는 `max`, 문맥 524,288, 출력 131,072 다. `skills` 항목이
`./skill` 을 가리키므로 스킬은 그 자리에서 읽힌다.

돌릴 때마다 **글자는 다르고 숫자는 같은** 보고서가 나온다. 숫자의 출처는
`facts.json` 하나뿐이고, 스킬이 거기 없는 수를 본문에 못 쓰게 막는다.

생각에 토큰을 다 써서 본문이 마지막 절에서 끊기면 `reasoningEffort` 를
`high` 로 낮춘다. 스킬도 절을 나눠 내도록 적어 두었다.

## 무엇이 들어 있나

### `skill/organic-synthesis-final-report/`

`SKILL.md` 가 절차와 절대 규칙을 쥐고, `references/` 의 열넷이 각각 한
가지를 맡는다.

| 파일 | 맡은 것 |
|---|---|
| `facts.json` | 본문에 쓸 수 있는 숫자 전부 — 25절, 352항목 |
| `facts.md` | 같은 것을 사람이 읽는 꼴로 편 것 |
| `report_outline.md` | 절마다 무엇을 쓸지, 그림·표 자리, 문장 수 상한 |
| `placement.md` | 문단과 문장을 어느 자리에 앉힐지 |
| `report_template.md` | 머리말과 절 차례 |
| `writing_checklist.md` | 절마다 빠지면 안 되는 것 |
| `style.md` | 문체와 금지어 |
| `keywords.md` | 물질·시약·도구 이름 |
| `predicates.md` | 방향이 있는 말, 문장 꼴 |
| `endings.md` | 절을 맺는 꼴 |
| `tables.md` | 표의 값과 머리글 |
| `final_review.md` | 다 쓴 뒤 스스로 보는 것 |
| `pipeline.md` | 이 결과가 어떻게 나왔는지 |
| `generation_settings.json` | 모델 이름과 문맥·출력 한도 |

두 파일이 같은 것을 다르게 말할 때 어느 쪽을 따르는지는 `SKILL.md` 에
박아 두었다 — 숫자와 이름은 `facts.json`, 문장 꼴은 `report_outline.md`,
금지어는 `style.md` 가 이긴다.

### `report/`

`Organic_Synthesis_report.docx` 가 제출본이다. `figures/` 에 그림 23장이
있고 보고서가 쓰는 것은 14장이다.

### `experiment/`

본문의 수가 나온 자리다. 폴더마다 `README.md` 로 그 안에 무엇이 들었는지
적어 두었다.

| 폴더 | 무엇 |
|---|---|
| `<물질>/raw/` | AiZynthFinder 경로 탐색. 확장 예산을 100·300·1000·3000 으로 올려 가며 돌렸다 |
| `route/` | Synthex 로도 돌린 기록 |
| `condition/` | ASKCOS context recommender 와 Parrot 의 반응 조건 |
| `yield/` | Yield-BERT 와 DRFP 로 잰 수율 |
| `cost/`, `extra/cost/` | Enamine 단가 조회 |
| `tox/` | EPI Suite 로 본 물성과 독성 |
| `bonus/`, `extra/` | MOPAC 분자궤도, 3차원 구조, 반응 중심 접근성 |
| `recommendation/` | 고른 경로와 제외 사유 |
| `harness/`, `harness3/` | 스킬을 도구로 읽게 한 방식과 붙여넣은 방식의 비교 |
| `env/` | 돌린 환경 |

## 쓴 모델

| 무엇 | 어디서 |
|---|---|
| 역합성 경로 탐색 | [AiZynthFinder](https://github.com/MolecularAI/aizynthfinder) 4.4.1 |
| 경로 탐색 (대조) | [Synthex](https://github.com/microsoft/synthex) |
| 반응 조건 추천 | [ASKCOS v2 context_recommender](https://github.com/ASKCOS/askcos2_core) |
| 반응 조건 (대조) | [Parrot](https://github.com/wangxr0526/Parrot) |
| 수율 예측 | [rxn_yields](https://github.com/rxn4chemistry/rxn_yields) (Yield-BERT) |
| 반응 지문 | [DRFP](https://github.com/reymond-group/drfp) 0.3.7 |

그 밖에 분자궤도는 MOPAC (PM7), 물성과 독성은 EPI Suite, 단가는 Enamine,
3차원 구조는 Discovery Studio Visualizer 로 보았다.

어느 수가 어느 실험에서 나왔는지는 `facts.json` 의 항목마다 `source` 와
`measured_with` 에 적혀 있다.
