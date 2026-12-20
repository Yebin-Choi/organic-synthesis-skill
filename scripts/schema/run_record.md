# 실행 레코드 스키마

모델 실행 하나가 레코드 하나다. **성공과 실패가 같은 스키마를 쓴다.**
`results/<후보>/raw/<모델>_run.json`

```
{
  "model":           "aizynthfinder" | "askcos" | "parrot" | "yieldbert" | "drfp" | "synthex" | "rerx_ames",
  "stage":           "route" | "condition" | "yield" | "tox",
  "candidate":       후보 key,
  "status":          "ok" | "failed" | "not_applicable" | "blocked_upstream",
  "reportable":      bool,
  "attribution":     "drug" | "model" | "operator_parameter" | "none",
  "error_category":  짧은 분류 문자열 또는 null,
  "error_message":   사람이 읽을 한 문장 또는 null,
  "blocked_by":      {"stage":…, "candidate":…, "reason":…} 또는 null,
  "declared_budget": 이 실행에 선언한 운영자 파라미터 (없으면 생략),
  "artifact":        이 파일 경로,
  "wall_seconds":    float
}
```

## status — 네 값의 경계

| 값 | 뜻 | 누가 만드는가 |
|---|---|---|
| `ok` | **러너가 오류 없이 돌아 스키마를 통과하는 JSON을 남겼다.** 예측의 유용성과 무관하다 | 러너 |
| `failed` | 러너가 돌았으나 결과가 없거나 예외가 났다 | 러너 |
| `not_applicable` | 모델의 적용 범위 밖이라 **물어볼 수 없는** 질문이었다 | 러너 (규칙은 아래) |
| `blocked_upstream` | 상류 단계가 실패해 입력 자체가 없다 | **`collect_results.py`가 자동 합성** |

`ok`는 실행 성공이고 예측의 보고 가능성은 `reportable`로 따로 적는다.
두 개를 한 값에 담으면 같은 숫자가 두 뜻을 갖게 되어 게이트가 모순된다.

## attribution — 거짓 귀속을 막는 네 값

| 값 | 쓰는 경우 |
|---|---|
| `drug` | **선언된 예산 안에서 소진했는데도** 결과가 없다. 분자 쪽 진술 |
| `model` | 모델 자체의 적용 범위·학습 분포·출력 형식이 못 받아낸다 |
| `operator_parameter` | 우리가 고른 설정이 결과를 정했다 |
| `none` | 성공, 또는 `not_applicable` |

`operator_parameter`가 필요한 자리는 AiZynthFinder 밖에도 있다 —
ASKCOS `n_conditions`(작은 값에서 점수 상위가 반환되지 않는 것이 실측됐다),
Yield-BERT 입력 절단 길이, Parrot 빔 폭, SynthEx 범위 축소, Docker 타임아웃,
facts.md 토큰 상한 집행. 이 어휘가 없으면 이것들이 만든 실패가 `model`로 **거짓 귀속**된다.

## 셀 단위 `not_applicable` 규칙

격자는 후보 5 × 모델 6 = 30칸이다. 판정은 **칸 단위**이고 후보 단위가 아니다.

| 모델 | `not_applicable` 조건 |
|---|---|
| AiZynthFinder | 타깃이 재고에 있어 역합성이 성립하지 않는다 (아세트아미노펜) |
| ASKCOS / Parrot | 입력 반응이 없다 → 이것은 `blocked_upstream`이고 `not_applicable`이 아니다 |
| Yield-BERT | 반응 유형이 체크포인트의 학습 반응과 다르다 → `ok` + `reportable: false` |
| DRFP | 같은 기준 |
| SynthEx | 테스트 수준만 실행하기로 범위를 좁혔다 → `reason`에 그렇게 적는다 |
| ReRx Ames | 구조가 입력되면 항상 적용 가능하다. `not_applicable` 없음 |

Stage 3의 입력은 **solved 경로의 반응**으로 고정한다.
solved 0건이고 unsolved 경로만 있는 경우 하류는 `blocked_upstream`이다.

## 구조적 가능 셀 K

게이트의 분모다. 30칸에서 구조적으로 `ok`가 될 수 없는 칸을 빼고 센다.
`ok` 절대값을 게이트로 쓰면 **설계된 실패가 실현될수록 게이트가 실패**하므로 상대화한다.

| 차감 | 칸 |
|---|---|
| SynthEx 열 (테스트 1~2건만) | −3 ~ −4 |
| 아세트아미노펜 × AiZynthFinder (재고 보유) | −1 |
| 경로 미해결 후보의 하류 (ASKCOS·Parrot·수율 2종) | 측정 후 확정 |

K는 12/13에 산정해 `results/screening/K.json`에 남기고, 게이트는 `ok ≥ K − 2`다.
