# acetaminophen (CHEMBL112) 의 경로 탐색 원자료

`raw/` 에 AiZynthFinder 가 남긴 것이 그대로 들어 있다.

- `raw/aizynth_all_routes.json.gz`
- `raw/aizynth_ladder_100.json`
- `raw/aizynth_ladder_1000.json`
- `raw/aizynth_ladder_300.json`
- `raw/aizynth_ladder_3000.json`
- `raw/aizynth_run.json`
- `raw/byproducts.json.gz`
- `raw/reactions.json`

`aizynth_ladder_<N>.json` 의 N 은 한 번 탐색에 준 확장 예산이다.
예산을 올려 가며 돌려야 예산에 따라 경로가 달라지는지 볼 수 있다.
`aizynth_all_routes.json.gz` 는 찾은 경로 전부, `aizynth_run.json` 은
그 가운데 고른 것과 돌린 조건이다.
