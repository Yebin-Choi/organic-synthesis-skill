# 추가 분석의 원자료

- `cost/` — Enamine 단가 조회 결과. `prices.csv` 가 받은 값이고,
  `snapshots/` 는 조회 응답을 그대로 받아 둔 것이다. 파일 이름은
  `CAS번호__공급사_제품번호` 꼴이다. `densities.csv` 는 g 당 단가로
  바꿀 때 쓴 밀도, `assumptions.json` 은 값을 못 받은 물질을 어떻게
  셈했는지다.
- `ds/` — Discovery Studio Visualizer 로 본 반응 중심의 접근성.

단가는 조회한 날의 값이라 다시 돌리면 달라질 수 있다. 조회한 날과
환율은 `cost/assumptions.json` 에 적혀 있다.
