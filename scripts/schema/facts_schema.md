# facts.json 스키마

Solar가 읽는 **유일한 숫자 출처**다. 보고서에 등장하는 수치는 전부 여기서 추적돼야 한다.
형상은 검사기 `check_report.py`가 파싱하는 구조에 맞춘다 — **평면 dict가 아니다.**

```
{
  "sections": [
    {
      "title": "후보 선정",
      "facts": [
        {"label": "셀레콕시브 solved route 수", "value": 27, "unit": null,
         "source": "results/celecoxib/raw/aizynth_run.json",
         "measured_with": "aizynthfinder 4.4.1, iteration_limit 10000"}
      ]
    },
    {
      "title": "그림 목록",
      "facts": [
        {"label": "fig1_candidates.png",
         "value": {"caption": "그림 1. 후보 5종의 구조와 분자 크기",
                   "source_data": "results/screening/screening.csv"}}
      ]
    },
    {
      "title": "구조 카운트",
      "facts": [
        {"label": "후보 수", "value": 5}, {"label": "모델 수", "value": 6},
        {"label": "격자 칸 수", "value": 30}, {"label": "기계 게이트 수", "value": 9}
      ]
    },
    {
      "title": "외부 인용",
      "facts": [
        {"label": "GD 39 규칙 적중률", "value": 0.741,
         "source": "external_document",
         "measured_with": "OPERA 물성, AD=1 부분집합 (전체 라벨 1,322건 중 부분집합, 건수 미기재)",
         "not_revalidated": true}
      ]
    }
  ]
}
```

## 그림 엔트리 — 캡션 게이트의 유일한 입력

검사기는 `sections` 중 `title == "그림 목록"`인 절의 `facts`를 돌며,
`label`이 `.png`로 끝나고 `value`가 dict이며 `caption` 키를 가진 것만 캡션으로 읽는다.
**엔트리가 없는 그림은 캡션 비교에서 탈락한다** — 선례의 `captions_verbatim: false`가
정확히 이 공백 1건(`fig13_generated.png`) 때문이었다. 캡션을 Solar가 바꾼 것이 아니다.

캡션에는 **측정 의존 토큰을 넣지 않는다.** 후보 이름이나 개수를 캡션에 넣으면
동결된 문자열 안에 측정값이 들어가 문자 단위 비교가 깨진다.

## 3자 동일성

다음 세 집합이 같아야 한다. **Stage 1과 Stage 4의 게이트 항목이다.**

1. `skill/references/report_template.md`의 png 경로 집합
2. `skill/references/report_outline.md` 그림 번호표의 파일명 집합
3. `facts.json` "그림 목록" 절의 `.png` label 집합

선례의 캡션 실패와 그림순서 실패 두 건이 모두 이 동일성 위반이었다.
템플릿은 권위가 아니라 **번호표의 사본**이다.

## 외부 인용의 등록 경로

`source: "external_document"`인 fact는 숫자 검사에서 제외되지만,
보고서에 **출처와 측정 조건이 함께** 나와야 한다.
이 경로가 없으면 정상 인용이 "근거 없는 수치"로 잡히거나,
조용히 화이트리스트에 들어가 추적성 원칙에 구멍이 난다.

## 구조 카운트를 등록하는 이유

검사기의 `TRIVIAL` 면제(0~30, 100, 1000, 2025, 2026)를 축소하면
이 보고서가 쓰는 작은 정수(후보 5, 모델 6, 칸 30, 게이트 9, 조건 3, 절 7)가
전부 등록 대상이 된다. 미리 "구조 카운트" 절에 넣어둔다.
