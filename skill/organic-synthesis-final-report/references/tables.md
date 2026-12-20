# 표 일곱 개

**표는 지어내지 않는다. 아래 것을 글자 그대로 옮겨 적는다.**
열 이름, 열 수, 행 차례, 칸 안의 값까지 그대로다. 칸을 더하거나
빼지 않는다.

표마다 바로 아래에 캡션 한 줄이 오고, 그 캡션은 `facts.json` 의
그림·표 목록에 적힌 것을 옮긴다. 캡션 아래에 설명 문장을 따로
두지 않는다. 표가 말한 수를 본문 문장으로 되풀이하지 않는다.

## Table 1

| 합성 단계 | 도구 | 버전 | 입력 | 출력 | 사용 여부 |
|---|---|---|---|---|---|
| 합성 경로 | AiZynthFinder | 4.4.1 | 목표 분자 SMILES | 역합성 경로 | 사용 |
| 합성 조건 | ASKCOS | v2 FP 엔드포인트 | 반응 SMILES | 온도, 용매, 시약 | 사용 |
| 합성 조건 | Parrot | 커밋 0fb2325 | 반응 SMILES | 시약, 용매 | 사용 |
| 산출율 | Yield-BERT | 커밋 d9e6b87 | 반응 SMILES | 수율 예측값 | 사용 |
| 산출율 | DRFP | drfp 0.3.7 | 반응 SMILES | 반응 벡터 | 사용 |
| 합성 경로 | SynthEx | 커밋 e4ff392 | 목표 분자 SMILES | 역합성 경로 | 비교용 |
| 독성 | ReRx | xgboost 3.4.1 | 구조 SMILES | 변이원성 점수 | 사용 |

## Table 2

| 비교 축 | 가져온 곳 | 어떻게 썼나 |
|---|---|---|
| 단계마다 필요한 온도 | EcoScale 점수표의 온도 벌점표[6] | 벌점표를 그대로 가져왔다 |
| 단계마다 쓰는 용매의 등급 | CHEM21 용매 선택 지침[4] | 공표한 등급을 그대로 가져왔고 1급, 2급과 3급의 구분은 ICH Q3C[5]를 따랐다 |
| 출발물질 단가 | 공개 카탈로그 | 값을 찾은 것만 쓰고 찾지 못한 것은 찾지 못했다고 적었다. 시약과 촉매, 용매의 값을 경로 비용에 넣는 문제는 아직 풀리지 않아 출발물질만 셌다[10] |

## Table 3

| 물질 | 온도 | 용매 | 시약 |
|---|---|---|---|
| acetaminophen | 43.65℃ | 2순위 N,N-dimethylformamide | 조건 없음 |
| celecoxib | 31.75℃ | methanol | 조건 없음 |
| imatinib | 7.82℃ | N,N-dimethylformamide, water | N,N-diisopropylethylamine, benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate |
| lapatinib | 32.27℃ | tetrahydrofuran | 조건 없음 |
| valsartan | 87.9℃ | 조건 없음 | sodium carbonate |

## Table 4

| 모델 | 걸린 곳 | 근거 |
|---|---|---|
| Yield-BERT | 학습 범위 밖 | Buchwald-Hartwig 단일 반응군만 학습했고 이 과제의 반응은 그 반응군이 아니다 |
| DRFP | 학습 범위 밖 | AstraZeneca 제약사 내부 실험 기록 반응 분포에서 학습했고 이 과제 반응의 fingerprint 켜진 비트가 학습 자료보다 훨씬 적다 |
| 다시 학습한 RandomForest | 학습 범위 밖인 반응 | 학습 자료와의 Tanimoto 유사도가 낮은 반응은 범위 밖으로 보았다 |
| ReRx | 무기 화합물 채점 불가 | 무기 화합물은 학습 자료에 같은 꼴이 없어 구조 상태 inorganic으로 제외된다 |
| SynthEx | 경로 검토 단계 미완료 | 모델이 돌려준 글의 형식이 SynthEx가 요구하는 기록 형식과 어긋나서 멈췄다 |

## Table 5

| 하네스 | 걸린 시간 | 프롬프트 토큰 | 쪽수 | 상한을 넘은 절 | 금지어 수 |
|---|---|---|---|---|---|
| feynman | 348.1초 | 1,120,594 | 9.2 | 3 Materials and Methods | 3 |
| opencode | 74.1초 | 308,851 | 6.8 | 1 Introduction | 1 |
| pi | 504.8초 | 624,698 | 7.3 | 4 Results | 1 |

## Table 6

| 계산 | 대상 | 결과 |
|---|---|---|
| PM6 로 구한 산성 수소의 pKa | acetaminophen 페놀 수소 | 9.487, 문헌 구간과 가까움 |
| CHARGES 로 본 형식전하 | 중성 원본 4종과 산성 수소를 지운 짝 2종 | 중성 0, 산성 수소 제거 -1 |
| PM7 + GRAPHF 로 구한 분자궤도 | acetaminophen | 최고 점유 궤도 -8.517 eV, 최저 빈 궤도 -0.066 eV |

## Table 7

| 물질 | 종류 | 녹는점 (도) | 끓는점 (도) | 반응 온도 (도) | 상태 |
|---|---|---|---|---|---|
| toluene | 용매 | -94.9 | 110.6 | 138.53 | 끓어 날아감 |
| 4-aminophenol | 출발물질 | 187.5 | 284.0 | 43.65 | 고체 |
| 2,4-Diaminotoluene | 출발물질 | 99.0 | 292.0 | 88.22 | 고체 |
| sodium carbonate | 시약 | 851.0 | 없음 | 87.9 | 고체 |
| potassium carbonate | 시약 | 891.0 | 없음 | 36.32 | 고체 |
| dichloromethane | 용매 | -95.1 | 40.0 | 37.34 | 끓는점에 가장 가까움 |

위 일곱 개가 보고서에 들어갈 표의 전부다. 여덟째 표를 만들지
않는다.

읽음 표시: 80EA-DEEE-35CA
