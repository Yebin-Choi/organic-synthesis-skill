# 낱말 시트

보고서에 쓸 낱말은 여기 적힌 꼴 그대로 쓴다. **여기 없는 이름을 지어내지
않는다.** 이 파일은 `scripts/make_reference_sheets.py` 가 숫자 시트에서
뽑는다. 손으로 고치지 않는다. 고치면 숫자 시트와 어긋나고, 어긋난 것을
그대로 베끼게 된다.

## 물질 이름

영문으로만 쓴다. 한글 음역을 쓰지 않는다.

- `acetaminophen`
- `celecoxib`
- `imatinib`
- `lapatinib`
- `valsartan`

나열할 때는 `A, B, C, D와 E` 꼴이다. `A와 B와 C` 는 반려다.

## 물질마다 정해진 것

| 물질 | 제안한 경로 | 경로별 단계 수 | 뺀 경로 수 |
|---|---|---|---|
| acetaminophen | 후보 1 | 1단계, 1단계, 1단계 | 1 |
| celecoxib | 후보 3 | 1단계, 1단계, 1단계 | 0 |
| imatinib | 후보 1 | 2단계, 3단계, 3단계 | 2 |
| lapatinib | 후보 3 | 3단계, 3단계, 3단계 | 1 |
| valsartan | 후보 2 | 3단계, 3단계, 3단계 | 1 |

**단계 수가 물질마다 다르다.** imatinib 은 경로마다 단계 수가 다르고
나머지 넷은 같다. `다섯 물질 모두 같은 단계 수` 라고 쓰면 반려다.

## 도구 이름

- `AI신약학과 20251266 최예빈`

철자를 바꾸지 않는다. `AiZynthFinder`, `ASKCOS`, `Parrot`, `Yield-BERT`,
`DRFP`, `SynthEx`, `ReRx` 가 정해진 꼴이다.

## 선별 이름

| 선별 | 부르는 이름 | 거른 것 |
|---|---|---|
| 1 | 1차 선별 출발물질을 살 수 있는지와 단계 수 | 경로를 가장 많이 걸렀다 |
| 2 | 2차 선별 변이원성 | 다음으로 걸렀다 |
| 3 | 3차 선별 부산물 수 | 아무 경로도 자르지 않았다 |

3차 선별 이 경로를 갈랐다고 쓰면 반려다. 하나도 자르지 않았다.

## 축 이름

- 비교한 축 3개: `최고 온도`, `용매 등급`, `출발물질 단가`
- 용매 등급 이름: `Recommended`, `Problematic`, `Hazardous`,
  `Highly hazardous`. 한글로 옮기지 않는다.
- ICH Q3C 의 등급은 **`1급, 2급과 3급`** 으로 쓴다. `1급과 2급과 3급` 은
  `A와 B와 C` 꼴이라 반려다. 나열이 셋이면 마지막만 와/과 로 잇는다.

## 시약과 용매 이름

영문으로만 쓴다. 한글 이름을 쓰면 반려다.

- `1,1'-(azodicarbonyl)dipiperidine` / `1,2-dichloroethane` / `1,2-dimethoxyethane` / `1,4-dioxane`
- `1-butanol` / `2-propanol` / `N,N'-dicyclohexylcarbodiimide` / `N,N-diisopropylethylamine`
- `N,N-dimethylformamide` / `N-methyl-2-pyrrolidone` / `acetic acid` / `acetone`
- `acetonitrile` / `benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate` / `boron tribromide` / `cesium carbonate`
- `chloroform` / `di-tert-butyl azodicarboxylate` / `dibutyltin oxide` / `dichloromethane`
- `dimethyl sulfoxide` / `ethanol` / `ethyl acetate` / `hydrogen`
- `hydrogen bromide` / `hydrogen chloride` / `methanol` / `o-xylene`
- `oxalyl chloride` / `palladium` / `phosphoryl chloride` / `potassium carbonate`
- `potassium iodide` / `potassium tert-butoxide` / `pyridine` / `sodium carbonate`
- `sodium cyanoborohydride` / `sodium hydride` / `sodium hydroxide` / `sodium triacetoxyborohydride`
- `tetrahydrofuran` / `tetrakis(triphenylphosphine)palladium(0)` / `thionyl chloride` / `toluene`
- `tributylphosphine` / `triethylamine` / `trimethylaluminium` / `trimethylsilyl azide`
- `triphenylphosphine` / `water`

## 수의 이름

숫자를 쓸 때는 그 숫자가 **무엇의 수인지** 아래 이름 그대로 쓴다.
이름을 바꿔 부르면 반려다.

| 값 | 무엇의 수인가 |
|---|---|
| 82개 | 찾은 경로 수 최소 |
| 4882개 | 찾은 경로 수 최대 |
| 467개 | 용매 등급을 찾은 경로 수 |
| 37개 | 용매 등급이 Hazardous 이거나 Highly hazardous 인 경로 수 |
| 4개 | 학습 범위 밖인 반응 수 |
| 3종 | 제안한 경로에서 모든 단계의 수율을 낸 물질 수 |

`찾은 경로 수` 를 `1차 선별을 지난 경로 수` 라고 부르면 반려다. 다른 수다.
용매 등급 수의 분모는 `용매 등급을 찾은 경로 수` 하나뿐이다.
**467 은 이름이 둘이다.** 숫자 시트의 `경로 거르기` 절은 이 수를 `2차 선별 변이원성을 지난 경로 수` 와 `3차 선별 부산물 수를 지난 경로 수` 로 부르고, 위 표는 `용매 등급을 찾은 경로 수` 로 부른다. 같은 467 개다. 선별 이야기를 할 때는 `선별을 지난 경로`, 용매 등급의 분모로 쓸 때는 `용매 등급을 찾은 경로` 로 부른다. 한동안 위 표가 뒤쪽 이름 하나만 옳다고 적어 두어, 선별을 말하는 네 문장이 모두 반려 대상이 됐다.

## 7절에서만 쓰는 이름

철자가 정해져 있다. 한글로 옮기지 않는다.

- 하네스: `opencode`, `pi`, `feynman` — 시트의 표 값대로 소문자다
- 계산과 조회: `MOPAC`, `PM6`, `PM7`, `EPI Suite`
- 구조를 보는 프로그램: `Discovery Studio`

`오픈코드`, `파이`, `파인만`, `디스커버리 스튜디오` 로 쓰면 반려다.
Discovery Studio 는 `BIOVIA Discovery Studio` 로 늘여 쓰지 않는다.

## 모델 성능을 말하는 용어

**용어는 영문과 약어 그대로 쓴다. 한글로 옮기면 반려다.** `R2` 를
`결정계수` 로, `MAE` 를 `평균절대오차` 로, `fingerprint` 를 `지문` 으로
바꾸지 않는다.

대신 **한 번만** 한 마디로 풀어 준다. 두 번째부터는 용어만 쓴다. 풀이는
아래 문장을 그대로 쓴다.

**푸는 자리는 그 용어에 수를 붙여 처음 쓰는 절이다.** 용어만 들고 비교하는
문장에는 풀이를 붙이지 않는다. `R2` 와 `MAE` 는 **5절 Discussion** 에서
처음 수와 함께 나오므로 거기서 푼다 — 2절에서 `R2 가 가장 높았다` 처럼
견주기만 하는 자리에는 붙이지 않는다. `학습 범위` 는 0절 Abstract 가
처음이다.

| 용어 | 수와 함께 처음 쓸 때 붙이는 풀이 |
|---|---|
| `R2` | 1 에 가까울수록 잘 맞힌 것이다 |
| `MAE` | 평균 몇 %p 빗나갔는지다 |
| `학습 범위` | 모델이 배운 반응과 얼마나 비슷한지로 가른 테두리다 |

`R2` 는 어디서나 이 철자로 쓴다. `r2`, `R²`, `결정계수` 로 바꾸지 않는다.
숫자 시트의 라벨에 소문자 `r2` 가 섞여 있어도 본문에서는 `R2` 로 쓴다.

이렇게 부른다. 다르게 부르면 반려다.

| 이렇게 쓴다 | 이렇게 쓰지 않는다 |
|---|---|
| `모델이 배운 반응` | `제 학습 반응군`, `자체 학습 도메인` |
| `학습 범위 안에 든 반응` | `도메인 내 반응`, `인도메인 반응` |
| `학습 범위 밖인 반응` | `도메인 밖`, `아웃오브디스트리뷰션` |
| `예측이 퍼진 폭` | `예측 분산`, `예측 산포` |
| `Buchwald-Hartwig 반응` | `부흐발트-하트비히 반응` |
| `USPTO 반응 기록` | `특허 반응`, `미국 특허청 반응` |

읽음 표시: 0F61-A075-4840
