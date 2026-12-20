# 숫자 시트 (읽는 꼴)

> 이 문서에 없는 숫자는 보고서에 쓰지 않는다.

**기계가 읽는 원본은 `facts.json` 이다.** 이 파일은 같은 자료를
읽기 쉽게 편 것이고, 그 json 에서 뽑혀 나온다. 수를 고치려면
실험 생성기를 다시 돌린다.

읽음 표시는 `facts.json` 의 `read_token` 을 쓴다: `FACTS-3B8R`

## 도구 목록

*Table 1 은 이 절만으로 만든다. 성능 숫자는 Table 1 에 넣지 않는다. 표의 도구 이름은 여기 적힌 이름 그대로 쓴다. 뒤에 모듈 이름이나 알고리즘 이름을 덧붙이지 않는다. DRFP 는 반응을 고정 길이 벡터로 바꾸기만 하고 수율을 내는 부분이 없어, 개발자 논문에서처럼 RandomForest 를 붙여 수율을 예측한다. Yield-BERT 는 한 모델 안에서 반응을 벡터로 바꾸고 수율까지 내므로 따로 붙일 것이 없다. 저장소 주소는 보고서 맨 끝 '참고한 저장소' 에 모아 적는다.*

- **보고서 머리말**: AI신약학과 20251266 최예빈  <sub>과제 제출자 / 잰 방법 — 제목 바로 다음 줄에 이 한 줄을 그대로 적는다</sub>
- **AiZynthFinder**: 단계 합성 경로, 버전 4.4.1, 입력 목표 분자 SMILES, 출력 역합성 경로, 사용 여부 사용, 저장소 https://github.com/MolecularAI/aizynthfinder, runtime envs/aizynth (python 3.12.10, rdkit 2023.9.6, torch 2.5.1), assets USPTO 로 학습한 확장 모델 + USPTO 로 학습한 거르개 + 구매 가능 물질 목록  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **ASKCOS**: 단계 합성 조건, 버전 v2 FP 엔드포인트, 입력 반응 SMILES, 출력 온도, 용매, 시약, 사용 여부 사용, 저장소 https://gitlab.com/mlpds_mit/askcosv2/context_recommender, runtime Docker askcos/context_recommender:1.0-cpu (4.65 GB), localhost:9901, assets 저자 배포 모델 가중치 (이미지 내장)  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **Parrot**: 단계 합성 조건, 버전 커밋 0fb2325, 입력 반응 SMILES, 출력 시약, 용매, 사용 여부 사용, 저장소 https://github.com/wangxr0526/Parrot, runtime Docker parrot:cpu (3.74 GB), --gpu -1, --shm-size 2g, assets Parrot_train_in_USPTO_Condition_enhance 체크포인트, USPTO_condition_final 라벨 집합  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **Yield-BERT**: 단계 산출율, 버전 커밋 d9e6b87, 입력 반응 SMILES, 출력 수율 예측값, 사용 여부 사용, 저장소 https://github.com/rxn4chemistry/rxn_yields, runtime envs/yield (python 3.12.10, torch 2.15.0+cpu, transformers 5.24.1), assets buchwald_hartwig/FullCV_01_split_2768/checkpoint-1730-epoch-10  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **DRFP**: 단계 산출율, 버전 drfp 0.3.7, 입력 반응 SMILES, 출력 반응 벡터, 사용 여부 사용, 저장소 https://github.com/reymond-group/drfp, runtime envs/main (python 3.12.10, scikit-learn 1.9.1), assets AZ ELN 공개 분할 az-2048-3-true.pkl.gz  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **SynthEx**: 단계 합성 경로, 버전 커밋 e4ff392, 입력 목표 분자 SMILES, 출력 역합성 경로, 사용 여부 비교용, 저장소 https://github.com/schwallergroup/synthex, runtime envs/synthex (python 3.12.10, rdkit 2026.3.6), Gemini API, assets 외부 LLM 호출  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>
- **ReRx**: 단계 독성, 버전 xgboost 3.4.1, 입력 구조 SMILES, 출력 변이원성 점수, 사용 여부 사용, 저장소 https://github.com/Yebin-Choi/ReRx, runtime tools/rerx/external_tools/ames-env (python 3.12.10, rdkit 2026.3.4), assets ames_xgboost_balanced 저장 모델, 임계값 0.5  <sub>experiment/env/model_versions.json / 잰 방법 — 버전은 각 환경에서 importlib.metadata.version 으로, 커밋은 git rev-parse 로 읽은 값이다. 손으로 적지 않았다.</sub>

## 모델 성능

*여기 적힌 값은 각 모델이 자기 학습 분포에서 잰 것이다. 이 과제의 반응에 그대로 적용되지 않는다. 이 절의 숫자는 본문 문장으로 쓴다. Table 1 에는 넣지 않는다.*

- **Yield-BERT 학습 반응군 R2**: 0.949  <sub>잰 날 Buchwald-Hartwig 반응군 시험 몫</sub>
- **Yield-BERT 학습 반응군 MAE**: 4.25 %p  <sub>잰 날 Buchwald-Hartwig 반응군 시험 몫</sub>
- **DRFP 학습 분포 R2**: 0.232  <sub>잰 날 AstraZeneca 제약사 내부 실험 기록(AZ ELN) 반응 시험 몫</sub>
- **DRFP 학습 분포 MAE**: 20.78 %p  <sub>잰 날 AstraZeneca 제약사 내부 실험 기록(AZ ELN) 반응 시험 몫</sub>
- **변이원성 판정 기준값**: 0.5  <sub>잰 날 보정하지 않은 양성 확률</sub>

## 최종 후보

*다섯 후보는 분자 크기와 경로 길이가 서로 다르게 깔리도록 골랐다. ChEMBL ID 는 실제 등록 번호이고, 분자량, 분자식은 RDKit 계산값과 ChEMBL 등재값이 일치한다.*

- **후보 #1**: key celecoxib, chembl_id CHEMBL118, smiles Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1, mw 381.38, formula C17H14F3N3O2S, heavy_atoms 26, rings 3, rotatable 3, tpsa 77.98  <sub>scripts/candidates.json / 잰 방법 — rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인</sub>
- **후보 #2**: key imatinib, chembl_id CHEMBL941, smiles Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1, mw 493.62, formula C29H31N7O, heavy_atoms 37, rings 5, rotatable 7, tpsa 86.28  <sub>scripts/candidates.json / 잰 방법 — rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인</sub>
- **후보 #3**: key lapatinib, chembl_id CHEMBL554, smiles CS(=O)(=O)CCNCc1ccc(-c2ccc3ncnc(Nc4ccc(OCc5cccc(F)c5)c(Cl)c4)c3c2)o1, mw 581.07, formula C29H26ClFN4O4S, heavy_atoms 40, rings 5, rotatable 11, tpsa 106.35  <sub>scripts/candidates.json / 잰 방법 — rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인</sub>
- **후보 #4**: key valsartan, chembl_id CHEMBL1069, smiles CCCCC(=O)N(Cc1ccc(-c2ccccc2-c2nn[nH]n2)cc1)C(C(=O)O)C(C)C, mw 435.53, formula C24H29N5O3, heavy_atoms 32, rings 3, rotatable 10, tpsa 112.07  <sub>scripts/candidates.json / 잰 방법 — rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인</sub>
- **후보 #5**: key acetaminophen, chembl_id CHEMBL112, smiles CC(=O)Nc1ccc(O)cc1, mw 151.16, formula C8H9NO2, heavy_atoms 11, rings 1, rotatable 1, tpsa 49.33  <sub>scripts/candidates.json / 잰 방법 — rdkit Descriptors.MolWt / rdMolDescriptors, ChEMBL API 조회로 ID, 분자량, 분자식 교차 확인</sub>

## 추천 경로

*추천은 스크립트가 계산한 것이고 보고서를 쓰는 모델이 정한 것이 아니다. 고르는 차례는 단계 수, 단가 조회 완결, 합성 비용, 최고 온도, 경로 번호다. 이 절로는 표를 만들지 않는다. 물질별 결과는 본문 문장으로 쓴다. 경로 번호는 1 부터 센다.*

- **acetaminophen 추천 경로**: route_no 1, steps 1, n_leaves 2, n_priced 2, material_krw 35.8, max_celsius 43.65, tox_positive 0, n_excluded 1, why 남은 경로 2개가 모두 1단계라 단계 수로는 갈리지 않았다, 출발물질 단가가 모두 조회된다, 그 전제에서 합성 비용을 끝까지 낼 수 있다, 1순위 조건의 최고 온도는 43.6도다, ASKCOS 1순위 조건에 위험 시약이 없다, caveats 
- **celecoxib 추천 경로**: route_no 3, steps 1, n_leaves 3, n_priced 3, material_krw 16,280.6, max_celsius 31.75, tox_positive 1, n_excluded 0, why 남은 경로 3개가 모두 1단계라 단계 수로는 갈리지 않았다, 출발물질 단가가 모두 조회된다, 그 전제에서 합성 비용을 끝까지 낼 수 있다, 1순위 조건의 최고 온도는 31.8도다, ASKCOS 1순위 조건에 위험 시약이 없다, caveats 
- **imatinib 추천 경로**: route_no 1, steps 2, n_leaves 3, n_priced 2, material_krw 없음, max_celsius 88.22, tox_positive 3, n_excluded 2, why 선별을 지난 경로가 이것 하나뿐이다(2단계), 1순위 조건의 최고 온도는 88.2도다, ASKCOS 1순위 조건에 위험 시약이 없다, caveats 출발물질 3개 가운데 1개는 단가가 잡히지 않는다. 단계 수가 적다는 것이 구하기 쉽다는 뜻은 아니다
- **lapatinib 추천 경로**: route_no 3, steps 3, n_leaves 4, n_priced 3, material_krw 없음, max_celsius 32.27, tox_positive 1, n_excluded 1, why 남은 경로 2개가 모두 3단계라 단계 수로는 갈리지 않았다, 1순위 조건의 최고 온도는 32.3도다, caveats phosphoryl chloride를 쓰는 경로다. 같은 물질의 3개 경로가 모두 이 시약을 써서 그것을 이유로 뺄 수 없었다, 출발물질 4개 가운데 1개는 단가가 잡히지 않는다. 단계 수가 적다는 것이 구하기 쉽다는 뜻은 아니다, 3단계 가운데 수율을 쓸 수 있는 단계는 2개뿐이다. 나머지는 값이 없거나 학습 범위 밖이다
- **valsartan 추천 경로**: route_no 2, steps 3, n_leaves 4, n_priced 4, material_krw 66,927.6, max_celsius 87.9, tox_positive 0, n_excluded 1, why 남은 경로 2개가 모두 3단계라 단계 수로는 갈리지 않았다, 출발물질 단가가 모두 조회된다, 그 전제에서 합성 비용을 끝까지 낼 수 있다, 1순위 조건의 최고 온도는 87.9도다, ASKCOS 1순위 조건에 위험 시약이 없다, caveats 3단계 가운데 수율을 쓸 수 있는 단계는 2개뿐이다. 나머지는 값이 없거나 학습 범위 밖이다
- **acetaminophen 경로별 단계 수와 조달**: 경로 1, 단계 수 1, 출발물질 수 2, 단가가 잡힌 수 2, 합성 비용 (원) 35.8, 변이원성 양성 건수 0, 제외됨 아니다, 경로 2, 단계 수 1, 출발물질 수 2, 단가가 잡힌 수 2, 합성 비용 (원) 204.5, 변이원성 양성 건수 0, 제외됨 아니다, 경로 3, 단계 수 1, 출발물질 수 1, 단가가 잡힌 수 1, 합성 비용 (원) 180.2, 변이원성 양성 건수 0, 제외됨 그렇다  <sub>잰 방법 — 경로마다 따로 센 값이다. 경로끼리 단계 수가 같을 수도 다를 수도 있다</sub>
- **celecoxib 경로별 단계 수와 조달**: 경로 1, 단계 수 1, 출발물질 수 2, 단가가 잡힌 수 2, 합성 비용 (원) 17,699.2, 변이원성 양성 건수 1, 제외됨 아니다, 경로 2, 단계 수 1, 출발물질 수 2, 단가가 잡힌 수 2, 합성 비용 (원) 17,699.2, 변이원성 양성 건수 1, 제외됨 아니다, 경로 3, 단계 수 1, 출발물질 수 3, 단가가 잡힌 수 3, 합성 비용 (원) 16,280.6, 변이원성 양성 건수 1, 제외됨 아니다  <sub>잰 방법 — 경로마다 따로 센 값이다. 경로끼리 단계 수가 같을 수도 다를 수도 있다</sub>
- **imatinib 경로별 단계 수와 조달**: 경로 1, 단계 수 2, 출발물질 수 3, 단가가 잡힌 수 2, 합성 비용 (원) 없음, 변이원성 양성 건수 3, 제외됨 아니다, 경로 2, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 2, 합성 비용 (원) 없음, 변이원성 양성 건수 4, 제외됨 그렇다, 경로 3, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 3, 합성 비용 (원) 없음, 변이원성 양성 건수 5, 제외됨 그렇다  <sub>잰 방법 — 경로마다 따로 센 값이다. 경로끼리 단계 수가 같을 수도 다를 수도 있다</sub>
- **lapatinib 경로별 단계 수와 조달**: 경로 1, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 3, 합성 비용 (원) 없음, 변이원성 양성 건수 2, 제외됨 그렇다, 경로 2, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 2, 합성 비용 (원) 없음, 변이원성 양성 건수 1, 제외됨 아니다, 경로 3, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 3, 합성 비용 (원) 없음, 변이원성 양성 건수 1, 제외됨 아니다  <sub>잰 방법 — 경로마다 따로 센 값이다. 경로끼리 단계 수가 같을 수도 다를 수도 있다</sub>
- **valsartan 경로별 단계 수와 조달**: 경로 1, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 3, 합성 비용 (원) 없음, 변이원성 양성 건수 1, 제외됨 그렇다, 경로 2, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 4, 합성 비용 (원) 66,927.6, 변이원성 양성 건수 0, 제외됨 아니다, 경로 3, 단계 수 3, 출발물질 수 4, 단가가 잡힌 수 3, 합성 비용 (원) 없음, 변이원성 양성 건수 0, 제외됨 아니다  <sub>잰 방법 — 경로마다 따로 센 값이다. 경로끼리 단계 수가 같을 수도 다를 수도 있다</sub>
- **제안한 경로의 단계 수 폭**: 가장 적은 것 1, 가장 많은 것 3 단계  <sub>experiment/recommendation/routes.json / 잰 방법 — 제안한 다섯 경로만 센 값이다. 상위 3개 전체의 폭이 아니다</sub>
- **합성 비용이 계산된 경로 수**: 7 개
- **계산된 합성 비용 중 가장 싼 것**: candidate acetaminophen, route_no 1, krw 35.8
- **계산된 합성 비용 중 가장 비싼 것**: candidate valsartan, route_no 2, krw 66,927.6

## 제외 사유

*제외에는 대안이 있어야 한다. 같은 물질의 모든 경로가 걸리면 그 근거로는 빼지 않는다. 표로 만들지 않고 4절에서 물질마다 문장으로 쓴다.*

- **acetaminophen 후보 3 제외 (조건)**: axis 조건, text boron tribromide를 쓴다. boron tribromide: 물과 폭발적으로 반응한다. 같은 물질에 이 시약을 쓰지 않는 경로가 있다
- **imatinib 후보 2 제외 (독성)**: axis 독성, text 변이원성 양성 구조가 4건 있다. 같은 물질의 다른 경로는 3건이다
- **imatinib 후보 2 제외 (조건)**: axis 조건, text thionyl chloride를 쓴다. thionyl chloride: 물과 세차게 반응하고 염화수소를 낸다. 같은 물질에 이 시약을 쓰지 않는 경로가 있다
- **imatinib 후보 3 제외 (독성)**: axis 독성, text 변이원성 양성 구조가 5건 있다. 같은 물질의 다른 경로는 3건이다
- **imatinib 후보 3 제외 (조건)**: axis 조건, text oxalyl chloride를 쓴다. oxalyl chloride: 물과 반응해 일산화탄소와 염화수소를 낸다. 같은 물질에 이 시약을 쓰지 않는 경로가 있다
- **lapatinib 후보 1 제외 (독성)**: axis 독성, text 변이원성 양성 구조가 2건 있다. 같은 물질의 다른 경로는 1건이다
- **valsartan 후보 1 제외 (독성)**: axis 독성, text 변이원성 양성 구조가 1건 있다. 같은 물질의 다른 경로는 0건이다
- **valsartan 후보 1 제외 (조건)**: axis 조건, text dibutyltin oxide, trimethylsilyl azide, sodium cyanoborohydride를 쓴다. dibutyltin oxide: 유기주석 화합물이라 독성이 높다. trimethylsilyl azide: 아자이드라 충격과 열에 터질 수 있다. sodium cyanoborohydride: 산과 만나면 사이안화수소를 낸다. 같은 물질에 이 시약을 쓰지 않는 경로가 있다
- **제외된 경로 수**: 5 개
- **독성으로 뺀 건수**: 4 건
- **조건으로 뺀 건수**: 4 건

## 모델 한계

*실행이 돌았는가와 그 숫자를 쓸 수 있는가는 다른 문제다. 여기에는 돌았지만 쓸 수 없었던 것을 적는다. Table 4 는 이 절로 만든다. 수율 두 항목은 처음에 걸린 곳이고, 그것을 어떻게 되살렸는지는 "수율 예측" 절에 있다.*

- **Yield-BERT 가 이 과제의 반응에 걸린 곳**: flag 학습 범위 밖, why 이 체크포인트는 Buchwald-Hartwig 단일 반응군(아릴할라이드 + 메틸aniline, Pd 촉매 고정)에서 학습됐다. 우리 경로의 반응은 그 반응군이 아니므로 출력 숫자를 수율로 보고하지 않는다., n_reactions 23
- **DRFP 가 이 과제의 반응에 걸린 곳**: flag 학습 범위 밖, why AstraZeneca 제약사 내부 실험 기록 반응 분포에서 학습됐다. DRFP는 어휘가 없어 어떤 반응도 인코딩되므로 범위 밖 입력이 거부되지 않는다. 숫자는 보고하지 않는다., train_mean_bits 98.1, our_mean_bits 38.8
- **변이원성 모델이 점수를 내지 못한 구조**: n 1, why 무기 화합물이라 학습 자료에 같은 꼴이 없다, which O=S(Cl)Cl
- **SynthEx 를 선정한 후보 다섯 종에 돌린 결과**: 내부 모델 solar-pro-4, 왜 Solar 로 돌렸는가 개발자가 공개한 저장소는 공급자를 Gemini 하나로 고정해 두었고, 저자 기본 모델 gemini-3.1-pro-preview 는 가진 키로는 요청이 받아들여지지 않았다. 강의자료는 SynthEx 안쪽 경로 추론 모델을 Solar Pro 4 로 두는 설정을 쓴다. 저자 코드는 고치지 않고, 같은 자리에 끼울 Solar 어댑터를 따로 써서 다섯 물질 전부를 돌렸다., 전략 합계 15, 경로가 된 전략 합계 12, 단계가 있는 경로 합계 10, 끝까지 간 물질 acetaminophen, imatinib, lapatinib, 도중에 멈춘 물질 celecoxib, valsartan, 물질별 acetaminophen 끝낸 단계 strategies, routes, reviewed_routes, analyses, stitched_routes, 마지막 상태 complete, 전략 수 3, 경로가 된 전략 수 3, 단계가 있는 경로 수 3, 경로 단계 수 4, 3, 4, 멈춘 단계 없음, 멈춘 이유 없음, 경로가 되지 못한 전략 , 모델 호출 수 34, 경로 검토에 쓴 시간 (초) 278.2922, celecoxib 끝낸 단계 strategies, routes, 마지막 상태 failed, 전략 수 3, 경로가 된 전략 수 3, 단계가 있는 경로 수 2, 경로 단계 수 4, 0, 3, 멈춘 단계 reviewed_routes, 멈춘 이유 every item in stage 'reviewed_routes' failed; first failure was RuntimeError: Editor did not submit within 60 turns, 경로가 되지 못한 전략 , 모델 호출 수 199, 경로 검토에 쓴 시간 (초) 6,355.8654, imatinib 끝낸 단계 strategies, routes, reviewed_routes, analyses, stitched_routes, 마지막 상태 complete, 전략 수 3, 경로가 된 전략 수 3, 단계가 있는 경로 수 2, 경로 단계 수 3, 5, 0, 멈춘 단계 없음, 멈춘 이유 없음, 경로가 되지 못한 전략 , 모델 호출 수 91, 경로 검토에 쓴 시간 (초) 591.1247, lapatinib 끝낸 단계 strategies, routes, reviewed_routes, analyses, stitched_routes, 마지막 상태 complete, 전략 수 3, 경로가 된 전략 수 1, 단계가 있는 경로 수 1, 경로 단계 수 3, 멈춘 단계 없음, 멈춘 이유 없음, 경로가 되지 못한 전략 전략 Form the biaryl ether linkage via a Suzuki-Miyaura cross-coupling between a protected boronic ester derivative of the fluorophenyl ether fragment and the chloro-substituted pyridine fragment., 걸린 곳 ValueError, 메시지 Route Builder exhausted 3 proposals for step 1: ValueError: No valid JSON object in model response: , 전략 Assemble the core via a palladium-catalyzed Buchwald-Hartwig amination to install the amine side chain onto the pyridine ring, followed by a Suzuki coupling to attach the fluorophenyl ether moiety., 걸린 곳 ValueError, 메시지 Route Builder exhausted 3 proposals for step 2: reaction_conditions: unexpected field; remove it., 모델 호출 수 67, 경로 검토에 쓴 시간 (초) 3,015.1866, valsartan 끝낸 단계 strategies, routes, 마지막 상태 failed, 전략 수 3, 경로가 된 전략 수 2, 단계가 있는 경로 수 2, 경로 단계 수 5, 4, 멈춘 단계 reviewed_routes, 멈춘 이유 every item in stage 'reviewed_routes' failed; first failure was ValueError: Route Builder exhausted 3 proposals for step 2: step_rationale: unexpected field; remove it. reaction_conditions: unexpected field; remove it., 경로가 되지 못한 전략 전략 Forming the central piperidine scaffold via a reductive amination between the piperidine precursor and the benzylamine side chain, followed by acylation with the valeryl chloride and esterification., 걸린 곳 ValueError, 메시지 Route Builder exhausted 3 proposals for step 2: step_rationale: unexpected field; remove it. reaction_conditions: unexpected field; remove it., 모델 호출 수 151, 경로 검토에 쓴 시간 (초) 4,920.0523  <sub>experiment/route/synthex.json / 잰 방법 — 저자 코드를 고치지 않고 Solar 어댑터를 끼워 다섯 물질을 같은 설정으로 돌린 결과다</sub>
- **SynthEx 가 막힌 자리**: 막힌 단계 경로 검토 (reviewed_routes). 검토자가 경로를 되돌려 보내면 수정자가 고쳐 다시 내는 되먹임이다, celecoxib 수정자가 60턴 안에 고친 경로를 제출하지 못해 상한에 걸렸다. 이 단계에만 6,356초를 썼다, valsartan 수정자가 내놓은 경로에 기록 형식에 없는 항목(step_rationale, reaction_conditions)이 계속 붙어 세 번 모두 퇴짜를 맞았다, lapatinib 전략 3개 가운데 2개가 경로 작성 단계에서 같은 이유로 떨어졌다. 하나는 JSON 이 아닌 응답, 하나는 기록 형식에 없는 항목이다, 공통 화학이 틀려서 멈춘 것이 아니라, 모델이 돌려준 글의 형식이 SynthEx 가 요구하는 기록 형식과 어긋나서 멈췄다. 강의자료에 적힌 저자 실행도 같은 단계에서 멈췄다.  <sub>experiment/route/synthex.json / 잰 방법 — 실행 기록의 실패 메시지를 그대로 옮긴 것이다</sub>
- **SynthEx 와 AiZynthFinder 가 같은 물질에 낸 경로 수**: 셈한 것 같은 물질, 같은 날, 같은 SMILES 로 도구 2종이 각각 내놓은 경로 수, 물질별 acetaminophen AiZynthFinder 82, SynthEx 3, celecoxib AiZynthFinder 421, SynthEx 2, imatinib AiZynthFinder 4,882, SynthEx 2, lapatinib AiZynthFinder 3,339, SynthEx 1, valsartan AiZynthFinder 123, SynthEx 2, 출발물질 조달 AiZynthFinder 는 다섯 물질 모두 출발물질이 재고 목록 안에 있는 경로를 냈다. SynthEx 는 완성 단계가 꺼져 있어 그 확인이 없다.  <sub>experiment/route/synthex.json</sub>
- **SynthEx 와 AiZynthFinder 가 파이프라인에서 맡는 자리**: 구조 SynthEx 는 AiZynthFinder 를 대체하는 도구가 아니다. 전략을 세우는 앞 단계은 템플릿 확장 정책을 LLM 으로 바꾼 탐색이고, 그 앞 단계이 구매 가능한 물질까지 내려보내지 못한 출발물질만 뒤 단계의 짧은 템플릿 탐색으로 마무리한다. 그 뒤 단계이 AiZynthFinder 4.4.1 이다., 저자 벤치마크 대상 천연물 1,098종, 템플릿 탐색만 (AiZynthFinder 계열) 13.8, SynthEx 전략을 세우는 단계만 20.8, SynthEx 전략을 세우는 단계 + 템플릿 완성 67.2, 단위 경로를 찾은 비율 (%), 완성 단계를 켜지 못한 이유 완성 단계에는 개발자가 따로 배포하는 재고 목록과 확장 정책 자산이 있어야 하고, 매니페스트의 SHA-256 해시까지 맞아야 한다. 그 자산은 저장소에 들어 있지 않다.  <sub>tools/synthex/README.md, tools/synthex/instructions.md / 잰 방법 — 개발자가 공개한 저장소의 설명과 개발자가 공개한 벤치마크다. 우리가 잰 값이 아니다</sub>
- **경로 도구를 AiZynthFinder 로 정한 근거**: SynthEx 는 복잡한 천연물을 큰 덩어리로 끊을 전략을 먼저 세우고, 끊어 낸 조각 가운데 아직 살 수 없는 것을 AiZynthFinder 같은 템플릿 탐색에 넘겨 마무리한다. 우리 다섯은 저분자 의약품이라 그 전략이 필요한 물질이 아니다. 그래서 템플릿 탐색만 단독으로 쓸 것인지가 실제 문제였다., SynthEx 가 겨냥한 대상은 템플릿이 닿지 않는 복잡한 천연물이다. 우리 후보 5종은 USPTO 반응 기록 안에 있는 승인 의약품이라 템플릿 탐색이 잘 듣는 쪽이다., 완성 단계 자산이 저장소에 없어 전략을 세우는 단계만 돌릴 수 있는데, 저자 숫자로도 전략을 세우는 단계만으로는 20.8% 이고 67.2% 는 뒤 단계의 템플릿 탐색이 붙어야 나온다., 다섯 물질을 둘 다 돌려 보니 경로 수가 자릿수로 갈렸다. AiZynthFinder 는 82개에서 4,882개를 냈고 SynthEx 는 1개에서 3개를 냈다., 다섯 물질 가운데 둘은 SynthEx 가 경로 검토 단계를 끝내지 못했다. 다섯 물질에 같은 기준을 적용하려면 다섯 모두 같은 단계까지 가야 한다., 완성 단계를 끄면 출발물질이 구매 가능하다는 보장이 없어진다. 우리 비용 축은 출발물질 단가를 조회할 수 있어야 성립하므로 그 축이 통째로 무너진다.  <sub>experiment/route/synthex.json</sub>
- **SynthEx 를 Windows 에서 돌리며 손본 곳**: 설정 파일을 플랫폼 기본 인코딩으로 읽는다. 주석에 한글이 있으면 cp949 디코딩 오류로 멈춘다., completion.enabled 가 false 여도 완성 단계용 환경변수 두 개를 반드시 요구한다., 체크포인트를 쓸 때 줄바꿈을 CRLF 로 바꿔 저장하는데 해시는 LF 기준으로 계산해 다시 읽을 때 어긋난다., 모델이 돌려준 글자를 플랫폼 기본 인코딩으로 적는다. en-dash 처럼 cp949 에 없는 글자가 오면 쓰다가 멈추고 빈 파일만 남는다.  <sub>experiment/route/synthex.json / 잰 방법 — 저자도 Windows 는 시험하지 않았다고 적어 두었다</sub>

## 경로 탐색 (AiZynthFinder)

*선언 예산 10,000회에서 다섯 후보 전원이 경로를 찾았다. 다섯 건 모두 횟수 상한을 다 썼고 시간 상한에는 닿지 않았다. 출발물질은 전원 구매 가능 물질 목록 안에 있다.*

- **celecoxib 경로 탐색**: status ok, solved_routes 421, routes 3,030, nodes 7,506, top_route_steps 1, search_seconds 122.7, first_solution_seconds 0.01, first_solution_iteration 1, iterations_used 10,000, budget_exhausted 그렇다, time_exhausted 아니다, precursors_in_stock 2, precursors 2  <sub>results/celecoxib/raw/aizynth_run.json / 잰 방법 — aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, iteration_limit 10000 / time_limit 3600 s / max_transforms 6</sub>
- **imatinib 경로 탐색**: status ok, solved_routes 4,882, routes 10,379, nodes 37,566, top_route_steps 2, search_seconds 275.4, first_solution_seconds 0.67, first_solution_iteration 1, iterations_used 10,000, budget_exhausted 그렇다, time_exhausted 아니다, precursors_in_stock 3, precursors 3  <sub>results/imatinib/raw/aizynth_run.json / 잰 방법 — aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, iteration_limit 10000 / time_limit 3600 s / max_transforms 6</sub>
- **lapatinib 경로 탐색**: status ok, solved_routes 3,339, routes 9,823, nodes 28,510, top_route_steps 3, search_seconds 234.4, first_solution_seconds 0.84, first_solution_iteration 3, iterations_used 10,000, budget_exhausted 그렇다, time_exhausted 아니다, precursors_in_stock 4, precursors 4  <sub>results/lapatinib/raw/aizynth_run.json / 잰 방법 — aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, iteration_limit 10000 / time_limit 3600 s / max_transforms 6</sub>
- **valsartan 경로 탐색**: status ok, solved_routes 123, routes 13,532, nodes 42,276, top_route_steps 3, search_seconds 317.8, first_solution_seconds 23.42, first_solution_iteration 445, iterations_used 10,000, budget_exhausted 그렇다, time_exhausted 아니다, precursors_in_stock 4, precursors 4  <sub>results/valsartan/raw/aizynth_run.json / 잰 방법 — aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, iteration_limit 10000 / time_limit 3600 s / max_transforms 6</sub>
- **acetaminophen 경로 탐색**: status ok, solved_routes 82, routes 547, nodes 1,168, top_route_steps 1, search_seconds 16.3, first_solution_seconds 0.04, first_solution_iteration 1, iterations_used 10,000, budget_exhausted 그렇다, time_exhausted 아니다, precursors_in_stock 2, precursors 2  <sub>results/acetaminophen/raw/aizynth_run.json / 잰 방법 — aizynthfinder 4.4.1, USPTO 로 학습한 확장 모델과 거르개, 구매 가능 물질 목록은 ZINC, iteration_limit 10000 / time_limit 3600 s / max_transforms 6</sub>
- **찾은 경로 수 최소**: 82 개  <sub>experiment/*/raw/aizynth_run.json / 잰 방법 — 선언 예산 10,000회에서 가장 적은 후보는 acetaminophen 다</sub>
- **찾은 경로 수 최대**: 4,882 개  <sub>experiment/*/raw/aizynth_run.json / 잰 방법 — 선언 예산 10,000회에서 가장 많은 후보는 imatinib 다</sub>
- **찾은 경로 수 최대와 최소의 배수**: 59.5 배  <sub>experiment/*/raw/aizynth_run.json / 잰 방법 — 같은 예산, 같은 설정에서 후보만 바꾼 결과</sub>
- **최상위 경로 단계 수 최소**: 1 단계  <sub>experiment/*/raw/aizynth_run.json</sub>
- **최상위 경로 단계 수 최대**: 3 단계  <sub>experiment/*/raw/aizynth_run.json</sub>

## 예산 사다리

*같은 분자, 같은 모델, 바꾼 것은 탐색 횟수 상한 하나다. 횟수를 올리면 찾는 경로 수가 는다. 최상위 경로의 단계 수는 다섯 후보 전원에서 그대로였다 — 세어 본 결과이고 그 수도 이 절에 있다. 기본값에서 아무것도 못 찾는 후보가 하나 있다.*

- **celecoxib 예산별 solved 경로 수**: 100 21, 300 50, 1000 118, 3000 233, 10000 421  <sub>experiment/celecoxib/raw/aizynth_ladder_*.json / 잰 방법 — iteration_limit 만 바꾸고 나머지 설정은 고정</sub>
- **imatinib 예산별 solved 경로 수**: 100 86, 300 218, 1000 623, 3000 1,767, 10000 4,882  <sub>experiment/imatinib/raw/aizynth_ladder_*.json / 잰 방법 — iteration_limit 만 바꾸고 나머지 설정은 고정</sub>
- **lapatinib 예산별 solved 경로 수**: 100 47, 300 135, 1000 462, 3000 1,225, 10000 3,339  <sub>experiment/lapatinib/raw/aizynth_ladder_*.json / 잰 방법 — iteration_limit 만 바꾸고 나머지 설정은 고정</sub>
- **valsartan 예산별 solved 경로 수**: 100 0, 300 0, 1000 2, 3000 26, 10000 123  <sub>experiment/valsartan/raw/aizynth_ladder_*.json / 잰 방법 — iteration_limit 만 바꾸고 나머지 설정은 고정</sub>
- **acetaminophen 예산별 solved 경로 수**: 100 23, 300 27, 1000 39, 3000 66, 10000 82  <sub>experiment/acetaminophen/raw/aizynth_ladder_*.json / 잰 방법 — iteration_limit 만 바꾸고 나머지 설정은 고정</sub>
- **기본 예산에서 경로를 못 찾은 후보 수**: 1  <sub>experiment/*/raw/aizynth_ladder_100.json / 잰 방법 — aizynthfinder 4.4.1 기본 iteration_limit 100</sub>
- **예산을 올렸을 때 최상위 경로 단계 수가 바뀐 후보 수**: 0 종  <sub>experiment/*/raw/aizynth_ladder_*.json / 잰 방법 — 경로를 찾은 예산 단에서만 비교했다. 아무것도 못 찾은 단은 셀 단계가 없다</sub>
- **예산 배수**: 100 배  <sub>scripts/launch_ladder.sh / 잰 방법 — 100회에서 10,000회까지</sub>

## 반응 추출

*뒤따르는 조건, 수율, 독성 모델은 모두 이 반응 집합을 입력으로 받는다.*

- **celecoxib 추출 반응 수**: 3  <sub>experiment/celecoxib/raw/reactions.json / 잰 방법 — 경로 3개에서 중복 제거</sub>
- **imatinib 추출 반응 수**: 8  <sub>experiment/imatinib/raw/reactions.json / 잰 방법 — 경로 3개에서 중복 제거</sub>
- **lapatinib 추출 반응 수**: 9  <sub>experiment/lapatinib/raw/reactions.json / 잰 방법 — 경로 3개에서 중복 제거</sub>
- **valsartan 추출 반응 수**: 9  <sub>experiment/valsartan/raw/reactions.json / 잰 방법 — 경로 3개에서 중복 제거</sub>
- **acetaminophen 추출 반응 수**: 3  <sub>experiment/acetaminophen/raw/reactions.json / 잰 방법 — 경로 3개에서 중복 제거</sub>
- **전체 반응 수**: 32  <sub>experiment/*/raw/reactions.json / 잰 방법 — 후보 5종의 선별을 지난 경로, 중복 제거 후</sub>

## 반응 조건 (ASKCOS)

*23건 전부 조건을 받았다. 커플링 반응의 추천 온도가 실제 공정보다 낮게 나오고, 시약, 용매 칸이 비어 있는 조건도 섞여 있다.*

- **질의 반응 수**: 23  <sub>experiment/condition/askcos.json / 잰 방법 — http://localhost:9901/api/v2/condition/FP</sub>
- **실패 수**: 0  <sub>experiment/condition/askcos.json</sub>
- **반응당 요청 조건 수**: 10  <sub>experiment/condition/askcos.json / 잰 방법 — 5 미만으로 요청하면 최고점 후보가 빠진다는 것을 미리 확인해 10으로 고정</sub>
- **질의 1건 평균 소요**: 2.2 초  <sub>experiment/condition/askcos.json</sub>
- **상위 3개 조건 온도 최저**: -33.9 ℃  <sub>experiment/condition/askcos.json / 잰 방법 — API 반환값은 켈빈이며 섭씨로 변환해 기록</sub>
- **상위 3개 조건 온도 최고**: 148.7 ℃  <sub>experiment/condition/askcos.json</sub>
- **상위 3개 조건 온도 중앙값**: 32.3 ℃  <sub>experiment/condition/askcos.json</sub>
- **상위 3개 조건 수**: 69  <sub>experiment/condition/askcos.json</sub>
- **ASKCOS 조건 가운데 시약, 용매 제안이 빈 것**: 6  <sub>experiment/condition/askcos.json / 잰 방법 — agents 중 role 이 REACTANT 가 아닌 항목이 하나도 없는 조건</sub>
- **celecoxib 1순위 조건**: reaction_smiles CC(=O)c1ccc(C)cc1.CCOC(=O)C(F)(F)F.NNc1ccc(S(N)(=O)=O)cc1>>Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1, temperature_celsius 31.75, score 0.0535, agents CO  <sub>experiment/condition/askcos.json / 잰 방법 — 제안한 경로(route_rank 2)의 가장 바깥 반응, 점수 1위 조건. 정방향으로는 마지막 단계다</sub>
- **celecoxib 1순위 조건에서 새로 생기는 것**: 새로 생기는 결합 , 늘어난 고리 수 1, 정방향 몇 번째 단계 1, 그 경로의 단계 수 1  <sub>experiment/condition/askcos.json / 잰 방법 — 반응식의 반응물과 생성물에서 부분 구조를 RDKit 으로 세어 늘어난 것만 적었다. 반응 이름이 아니다. 이것은 정방향 마지막 단계에서 일어난다</sub>
- **imatinib 1순위 조건**: reaction_smiles CN1CCN(Cc2ccc(C(=O)O)cc2)CC1.Cc1ccc(N)cc1Nc1nccc(-c2cccnc2)n1>>Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1, temperature_celsius 7.82, score 0.0156, agents CN(C)C=O, O, CCN(C(C)C)C(C)C, CN(C)[P+](On1nnc2ccccc21)(N(C)C)N(C)C.F[P-](F)(F)(F)(F)F  <sub>experiment/condition/askcos.json / 잰 방법 — 제안한 경로(route_rank 0)의 가장 바깥 반응, 점수 1위 조건. 정방향으로는 마지막 단계다</sub>
- **imatinib 1순위 조건에서 새로 생기는 것**: 새로 생기는 결합 아마이드 결합, 늘어난 고리 수 0, 정방향 몇 번째 단계 2, 그 경로의 단계 수 2  <sub>experiment/condition/askcos.json / 잰 방법 — 반응식의 반응물과 생성물에서 부분 구조를 RDKit 으로 세어 늘어난 것만 적었다. 반응 이름이 아니다. 이것은 정방향 마지막 단계에서 일어난다</sub>
- **lapatinib 1순위 조건**: reaction_smiles O=Cc1ccc(-c2ccc3ncnc(Nc4ccc(O)c(Cl)c4)c3c2)o1.OCc1cccc(F)c1>>O=Cc1ccc(-c2ccc3ncnc(Nc4ccc(OCc5cccc(F)c5)c(Cl)c4)c3c2)o1, temperature_celsius 32.27, score 0.0188, agents C1CCOC1  <sub>experiment/condition/askcos.json / 잰 방법 — 제안한 경로(route_rank 2)의 가장 바깥 반응, 점수 1위 조건. 정방향으로는 마지막 단계다</sub>
- **valsartan 1순위 조건**: reaction_smiles CC(C)C(NCc1ccc(Br)cc1)C(=O)O.OB(O)c1ccccc1-c1nn[nH]n1>>CC(C)C(NCc1ccc(-c2ccccc2-c2nn[nH]n2)cc1)C(=O)O, temperature_celsius 87.9, score 0.0036, agents O=C(O[Na])O[Na]  <sub>experiment/condition/askcos.json / 잰 방법 — 제안한 경로(route_rank 1)의 가장 바깥 반응, 점수 1위 조건. 정방향으로는 마지막 단계다</sub>
- **acetaminophen 1순위 조건**: reaction_smiles CC(=O)OC(C)=O.Nc1ccc(O)cc1>>CC(=O)Nc1ccc(O)cc1, temperature_celsius 43.65, score 0.1131, agents   <sub>experiment/condition/askcos.json / 잰 방법 — 제안한 경로(route_rank 0)의 가장 바깥 반응, 점수 1위 조건. 정방향으로는 마지막 단계다</sub>
- **acetaminophen 1순위 조건에서 새로 생기는 것**: 새로 생기는 결합 아마이드 결합, 늘어난 고리 수 0, 정방향 몇 번째 단계 1, 그 경로의 단계 수 1  <sub>experiment/condition/askcos.json / 잰 방법 — 반응식의 반응물과 생성물에서 부분 구조를 RDKit 으로 세어 늘어난 것만 적었다. 반응 이름이 아니다. 이것은 정방향 마지막 단계에서 일어난다</sub>

## 조건 추천

*본문에서 조건을 풀어 쓸 때 쓴다. 표로 만들지 않는다. 이름만 적고 온도, 점수는 넣지 않는다.*

- **celecoxib ASKCOS 상위 3개 조건의 시약, 용매**: rank 1, agents name methanol, kind 용매, verified 그렇다, rank 2, agents name ethanol, kind 용매, verified 그렇다, rank 3, agents name ethanol, kind 용매, verified 그렇다, name hydrogen chloride, kind 산, verified 그렇다  <sub>experiment/condition/askcos.json / 잰 방법 — SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. 이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다</sub>
- **imatinib ASKCOS 상위 3개 조건의 시약, 용매**: rank 1, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name water, kind 용매, verified 그렇다, name N,N-diisopropylethylamine, kind 염기, verified 그렇다, name benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate, kind 커플링 시약, verified 그렇다, rank 2, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name N,N-diisopropylethylamine, kind 염기, verified 그렇다, name benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate, kind 커플링 시약, verified 그렇다, rank 3, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name water, kind 용매, verified 그렇다, name benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate, kind 커플링 시약, verified 그렇다  <sub>experiment/condition/askcos.json / 잰 방법 — SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. 이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다</sub>
- **lapatinib ASKCOS 상위 3개 조건의 시약, 용매**: rank 1, agents name tetrahydrofuran, kind 용매, verified 그렇다, rank 2, agents name tetrahydrofuran, kind 용매, verified 그렇다, name potassium tert-butoxide, kind 염기, verified 그렇다, rank 3, agents name tetrahydrofuran, kind 용매, verified 그렇다, name sodium hydride, kind 염기, verified 그렇다  <sub>experiment/condition/askcos.json / 잰 방법 — SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. 이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다</sub>
- **valsartan ASKCOS 상위 3개 조건의 시약, 용매**: rank 1, agents name sodium carbonate, kind 염기, verified 그렇다, rank 2, agents name sodium carbonate, kind 염기, verified 그렇다, name tetrakis(triphenylphosphine)palladium(0), kind 촉매, verified 아니다, rank 3, agents name potassium carbonate, kind 염기, verified 그렇다  <sub>experiment/condition/askcos.json / 잰 방법 — SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. 이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다</sub>
- **acetaminophen ASKCOS 상위 3개 조건의 시약, 용매**: rank 1, agents , rank 2, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, rank 3, agents name water, kind 용매, verified 그렇다  <sub>experiment/condition/askcos.json / 잰 방법 — SMILES 를 scripts/reagent_names.json 으로 옮긴 이름. 이름은 PubChem 구조와 대조했고 결과는 experiment/env/reagent_name_check.json 에 있다</sub>
- **celecoxib Parrot 상위 3개 조건의 시약, 용매**: rank 1, agents name acetic acid, kind 산, verified 그렇다, name hydrogen chloride, kind 산, verified 그렇다, rank 2, agents name ethanol, kind 용매, verified 그렇다, name hydrogen chloride, kind 산, verified 그렇다, rank 3, agents name acetic acid, kind 산, verified 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — 최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다</sub>
- **imatinib Parrot 상위 3개 조건의 시약, 용매**: rank 1, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name N,N-diisopropylethylamine, kind 염기, verified 그렇다, name benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate, kind 커플링 시약, verified 그렇다, rank 2, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name N,N'-dicyclohexylcarbodiimide, kind 커플링 시약, verified 그렇다, rank 3, agents name N,N-dimethylformamide, kind 용매, verified 그렇다, name triethylamine, kind 염기, verified 그렇다, name benzotriazol-1-yloxytris(dimethylamino)phosphonium hexafluorophosphate, kind 커플링 시약, verified 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — 최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다</sub>
- **lapatinib Parrot 상위 3개 조건의 시약, 용매**: rank 1, agents name tetrahydrofuran, kind 용매, verified 그렇다, name tributylphosphine, kind 포스핀, verified 그렇다, name 1,1'-(azodicarbonyl)dipiperidine, kind 미츠노부 시약, verified 그렇다, rank 2, agents name tetrahydrofuran, kind 용매, verified 그렇다, rank 3, agents name tetrahydrofuran, kind 용매, verified 그렇다, name di-tert-butyl azodicarboxylate, kind 미츠노부 시약, verified 그렇다, name triphenylphosphine, kind 포스핀, verified 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — 최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다</sub>
- **valsartan Parrot 상위 3개 조건의 시약, 용매**: rank 1, agents name tetrakis(triphenylphosphine)palladium(0), kind 촉매, verified 그렇다, name 1,4-dioxane, kind 용매, verified 그렇다, name water, kind 용매, verified 그렇다, name potassium carbonate, kind 염기, verified 그렇다, rank 2, agents name tetrakis(triphenylphosphine)palladium(0), kind 촉매, verified 그렇다, name water, kind 용매, verified 그렇다, name 1,4-dioxane, kind 용매, verified 그렇다, name cesium carbonate, kind 염기, verified 그렇다, rank 3, agents name tetrakis(triphenylphosphine)palladium(0), kind 촉매, verified 그렇다, name N,N-dimethylformamide, kind 용매, verified 그렇다, name water, kind 용매, verified 그렇다, name potassium carbonate, kind 염기, verified 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — 최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다</sub>
- **acetaminophen Parrot 상위 3개 조건의 시약, 용매**: rank 1, agents name water, kind 용매, verified 그렇다, rank 2, agents name ethanol, kind 용매, verified 그렇다, rank 3, agents name N,N-dimethylformamide, kind 용매, verified 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — 최상위 경로의 첫 단계 반응. ASKCOS 와 같은 반응이다</sub>
- **AiZynthFinder 기본 설정이 보고하는 경로 수 상한**: 25 개  <sub>envs/aizynth/.../aizynthfinder/context/config.py / 잰 방법 — 설치된 꾸러미의 설정에서 max_routes 값을 읽었다. 이 상한을 풀어야 경로가 전부 나온다</sub>
- **이름을 대조한 시약, 용매 종류 수**: 51  <sub>experiment/env/reagent_name_check.json</sub>
- **구조가 일치한 종류 수**: 50  <sub>experiment/env/reagent_name_check.json / 잰 방법 — PubChem 에서 이름으로 받은 구조와 정규 SMILES 또는 조성식이 같은 것</sub>
- **일치하지 않은 종류 수**: 1  <sub>experiment/env/reagent_name_check.json / 잰 방법 — 이 항목은 보고서에서 이름을 단정하지 않는다</sub>

## 반응 조건 (Parrot)

*ASKCOS 와 같은 반응 23건에 돌렸다. Parrot 은 온도를 돌려주지 않는 대신 시약, 용매 칸을 비워 두지 않는다. 두 모델이 겹치게 제안한 물질이 절반쯤 된다.*

- **질의 반응 수**: 23  <sub>experiment/condition/parrot.json / 잰 방법 — Docker parrot:cpu, --gpu -1, 병렬 처리 해제</sub>
- **실패 수**: 0  <sub>experiment/condition/parrot.json</sub>
- **반응당 후보 조건 수**: 15  <sub>experiment/condition/parrot.json / 잰 방법 — 빔 폭 {'c1': 2, 's1': 3, 's2': 1, 'r1': 3, 'r2': 1}</sub>
- **상위 3개 조건 수**: 69  <sub>experiment/condition/parrot.json</sub>
- **Parrot 조건 가운데 시약, 용매 제안이 빈 것**: 0  <sub>experiment/condition/parrot.json / 잰 방법 — 고정된 다섯 칸이 모두 빈 조건. ASKCOS 와 같은 기준으로 셌다</sub>
- **점수 의미**: 빔 탐색의 로그 확률이다. 음수이며 수율이 아니다. ASKCOS 의 점수와는 단위가 달라 나란히 놓고 비교할 수 없다.  <sub>experiment/condition/parrot.json</sub>
- **온도 출력**: 없음  <sub>experiment/condition/parrot.json / 잰 방법 — use_temperature 가 false 라 온도를 돌려주지 않는다. ASKCOS 는 온도를 돌려준다.</sub>
- **Parrot 상위 3개 시약, 용매 종류 수**: 38  <sub>experiment/condition/parrot.json</sub>
- **ASKCOS 상위 3개 시약, 용매 종류 수**: 34  <sub>experiment/condition/parrot.json</sub>
- **두 모델이 같이 제안한 종류 수**: 21  <sub>experiment/condition/parrot.json / 잰 방법 — 상위 3개 조건끼리 비교</sub>
- **ASKCOS 만 제안한 종류 수**: 13  <sub>experiment/condition/parrot.json / 잰 방법 — ASKCOS 상위 3개의 종류 수에서 두 모델이 같이 제안한 종류 수를 뺀 값이다</sub>
- **Parrot 만 제안한 종류 수**: 17  <sub>experiment/condition/parrot.json / 잰 방법 — Parrot 상위 3개의 종류 수에서 두 모델이 같이 제안한 종류 수를 뺀 값이다</sub>
- **수소 기체가 라벨 집합에 있는가**: 그렇다  <sub>experiment/condition/parrot.json / 잰 방법 — Parrot 출력에 [H][H] 가 시약으로 나온다. ASKCOS 의 상위 3개 조건에는 나오지 않았다</sub>
- **구조 표기가 공개 데이터베이스와 어긋난 종류 수**: 1  <sub>experiment/env/reagent_name_check.json / 잰 방법 — 같은 팔라듐 착물을 Parrot 은 PubChem 과 같게 적고 ASKCOS 는 인마다 수소를 하나씩 더 붙여 적는다</sub>

## 수율 예측

*처음 쓴 두 모델은 좁은 반응군에서만 학습해 이 과제의 반응을 전부 학습 범위 밖으로 표시했다. 그래서 USPTO USPTO 반응 기록으로 같은 구조의 모델을 다시 학습하고, 반응마다 학습 집합 최근접 이웃과의 유사도를 재서 범위 안인 것만 수율로 쓴다. 좁은 두 모델이 낸 값은 범위 밖 표시를 붙여 비교하는 용도로만 싣는다.*

- **Yield-BERT 학습 범위 검증 건수**: 1,188  <sub>experiment/yield/yieldbert_in_domain.json / 잰 방법 — Buchwald-Hartwig FullCV_01 split_2768 체크포인트, 개발자가 나눠 둔 시험 자료</sub>
- **Yield-BERT 학습 범위 MAE**: 4.251 %p  <sub>experiment/yield/yieldbert_in_domain.json</sub>
- **Yield-BERT 학습 범위 r2**: 0.9481  <sub>experiment/yield/yieldbert_in_domain.json</sub>
- **Yield-BERT 체크포인트 자체 기록 r2**: 0.9485  <sub>tools/rxn_yields/trained_models/buchwald_hartwig/FullCV_01_split_2768/.../eval_results.txt / 잰 방법 — 개발자가 남긴 eval_results.txt. 이 보고서의 재현값과 비교용</sub>
- **Yield-BERT 정규화 평균**: 32.71 수율 %  <sub>experiment/yield/yieldbert_in_domain.json / 잰 방법 — 학습 2767행, ddof=1</sub>
- **Yield-BERT 정규화 표준편차**: 27.16 %p  <sub>experiment/yield/yieldbert_in_domain.json</sub>
- **탐색 경로 반응 미등록 토큰 수**: 0  <sub>experiment/yield/yieldbert_our_routes.json / 잰 방법 — 체크포인트 vocab.txt 기준, 원자 단위 정규식 토크나이저. 23건 중 최댓값</sub>
- **탐색 경로 반응 길이 초과 건수**: 0  <sub>experiment/yield/yieldbert_our_routes.json / 잰 방법 — max_seq_length 300</sub>
- **탐색 경로 반응 최대 토큰 수**: 138  <sub>experiment/yield/yieldbert_our_routes.json</sub>
- **Yield-BERT 범위 안 예측 표준편차**: 27.03 %p  <sub>experiment/yield/yieldbert_in_domain.json</sub>
- **탐색 경로 반응 예측 표준편차**: 12.18 %p  <sub>experiment/yield/yieldbert_our_routes.json / 잰 방법 — 범위 안 예측 표준편차와 비교해 쏠림을 본다</sub>
- **DRFP 학습 범위 MAE**: 20.783 %p  <sub>experiment/yield/drfp.json / 잰 방법 — AZ ELN 자료 0, 학습 525행 / 시험 225행, RandomForest 100 트리</sub>
- **DRFP 학습 범위 r2**: 0.2316  <sub>experiment/yield/drfp.json</sub>
- **DRFP 시험 실측 표준편차**: 29.31 %p  <sub>experiment/yield/drfp.json</sub>
- **DRFP 시험 예측 표준편차**: 18.69 %p  <sub>experiment/yield/drfp.json</sub>
- **DRFP 탐색 경로 반응 예측 표준편차**: 6.73 %p  <sub>experiment/yield/drfp.json</sub>
- **DRFP 켜진 비트 평균 (AZ 학습)**: 98.1 개  <sub>experiment/yield/drfp.json / 잰 방법 — 2048비트 접힘, 반지름 0~3, 고리 포함</sub>
- **DRFP 켜진 비트 평균 (탐색 경로 반응)**: 38.8 개  <sub>experiment/yield/drfp.json</sub>
- **acetaminophen 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)**: 단계 수 1, Yield-BERT 33.5, DRFP 47.1 수율 %  <sub>experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json / 잰 방법 — 두 모델 모두 reportable=False 로 기록한 값이다. 표에만 싣고 문장에서 수율로 단정하지 않는다. 학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다</sub>
- **celecoxib 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)**: 단계 수 1, Yield-BERT 34.6, DRFP 34.9 수율 %  <sub>experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json / 잰 방법 — 두 모델 모두 reportable=False 로 기록한 값이다. 표에만 싣고 문장에서 수율로 단정하지 않는다. 학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다</sub>
- **imatinib 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)**: 단계 수 2, Yield-BERT 50.8, 65, DRFP 29.7, 34.9 수율 %  <sub>experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json / 잰 방법 — 두 모델 모두 reportable=False 로 기록한 값이다. 표에만 싣고 문장에서 수율로 단정하지 않는다. 학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다</sub>
- **lapatinib 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)**: 단계 수 3, Yield-BERT 27.2, 26.5, 14.9, DRFP 37.7, 44, 43.7 수율 %  <sub>experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json / 잰 방법 — 두 모델 모두 reportable=False 로 기록한 값이다. 표에만 싣고 문장에서 수율로 단정하지 않는다. 학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다</sub>
- **valsartan 최상위 경로 반응에 두 좁은 모델이 낸 값 (학습 범위 밖이라 수율 값으로 쓰지 않는다)**: 단계 수 3, Yield-BERT 26.5, 37.7, 30.1, DRFP 34.4, 30.7, 32.5 수율 %  <sub>experiment/yield/yieldbert_our_routes.json, experiment/yield/drfp.json / 잰 방법 — 두 모델 모두 reportable=False 로 기록한 값이다. 표에만 싣고 문장에서 수율로 단정하지 않는다. 학습 범위 안 예측이 훨씬 넓게 퍼진다는 것과 함께 읽는다</sub>
- **수율 모델을 새로 만들었는가**: 아니다  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 개발자가 공개한 저장소가 USPTO 수율 자료와 그 학습 스크립트(scripts/training/yield_prediction_uspto.py)를 같이 준다. 도구와 fingerprint 설정은 그대로 두고 학습 자료만 그 USPTO 자료로 옮겼다</sub>
- **다시 학습한 수율 모델의 학습 자료**: USPTO USPTO 반응 기록 60,000건  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 앞서 쓴 AZ ELN 과 Buchwald-Hartwig 체크포인트는 좁은 반응군만 담고 있어 이 과제의 반응이 전부 범위 밖이었다. USPTO 는 일반 유기반응이라 아마이드 결합과 아실화가 그 안에 들어온다</sub>
- **다시 학습한 모델의 시험 MAE**: 19.67 %p  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — USPTO 시험 자료 8,000행, 고른 알고리즘는 RandomForest</sub>
- **다시 학습한 모델의 시험 R2**: 0.1241  <sub>experiment/yield/drfp_uspto.json</sub>
- **학습 범위를 재는 방법**: 학습 자료에서 가장 비슷한 반응과 얼마나 겹치는지를 Tanimoto 유사도로 쟀다. 두 반응의 fingerprint 에서 함께 켜진 비트 비율이고, 1 에 가까울수록 학습 자료에 비슷한 반응이 있다는 뜻이다  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 유사도 0.3 이상을 범위 안으로 본다</sub>
- **이 과제 반응의 최근접 이웃 유사도 구간**: 0.237, 0.867  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 평균 0.493</sub>
- **학습 범위 안에 든 반응 수**: 19 개  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 우리 경로 반응 23개 가운데</sub>
- **학습 범위 밖인 반응 수**: 4 개  <sub>experiment/yield/drfp_uspto.json</sub>
- **알고리즘 7종을 같은 자료에서 비교한 결과**: Ridge R2 0.0729, MAE (%p) 20.48, kNN R2 0.0079, MAE (%p) 20.51, RandomForest R2 0.1241, MAE (%p) 19.67, ExtraTrees R2 -0.5718, MAE (%p) 25.15, HistGradientBoosting R2 0.1007, MAE (%p) 20.28, XGBoost R2 0.1101, MAE (%p) 20.05, MLP R2 0.0541, MAE (%p) 20.51  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 개발자가 USPTO 에 쓴 알고리즘은 XGBoost 하나지만, 같은 저장소가 AstraZeneca 자료에는 XGBoost 와 RandomForest 와 MLP 세 변형을 준다. 개발자가 준 셋은 모두 tree 또는 neural network 계열이라, linear 인 Ridge 와 k-nearest neighbor 를 기준선으로 더해 7종을 같은 fingerprint 로 같은 학습 자료와 시험 자료에서 비교했다. 기준선을 넘지 못하는 알고리즘이 있다면 fingerprint 에 수율로 읽을 신호가 얼마나 있는지도 함께 드러난다</sub>
- **고른 알고리즘**: RandomForest  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 같은 시험 자료에서 R2가 가장 높다</sub>
- **개발자가 공개한 USPTO R2**: above 0.1243, below 0.1977  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 개발자가 공개한 저장소에 남아 있는 실행 결과 (scripts/training/uspto_above_above.csv, uspto_below_below.csv)에서 다시 계산한 값이다. 이 보고서의 R2와 비교하면 설정이 재현됐는지 알 수 있다</sub>
- **학습 범위 안 반응의 수율 예측 구간**: 56.5, 86.6 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 평균 71.5%. 이 값만 수율로 쓴다</sub>
- **수율로 경로를 가를 수 있는가**: 아니다  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 범위 안 예측이 퍼진 폭은 30.1%p 이고 모델의 시험 MAE는 19.7%p 다. 오차가 그 폭의 65% 를 차지하므로 경로 2개의 예측 차이는 오차에 묻힌다. 그래서 수율은 경로를 가르는 근거로 쓰지 않고 제안한 경로에 함께 적기만 한다</sub>
- **lapatinib 제안한 경로 2단계의 수율 예측값**: 없음  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 이 단계는 학습 범위 밖이라 값을 쓰지 않는다. 제안한 경로는 3단계다</sub>
- **valsartan 제안한 경로 1단계의 수율 예측값**: 없음  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 이 단계는 학습 범위 밖이라 값을 쓰지 않는다. 제안한 경로는 3단계다</sub>
- **제안한 경로에서 모든 단계의 수율을 낸 물질 수**: 3 종  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — acetaminophen, celecoxib, imatinib 다. 일부 단계만 낸 것은 lapatinib, valsartan 이고, 한 단계도 내지 못한 것은 없다 다. 값이 없는 단계는 두 가지다. 학습 범위 밖이라 쓰지 않는 단계와, 수율 모델이 채점하지 못해 값 자체가 없는 단계다. 어느 쪽인지는 단계마다 적어 두었으니 그것을 읽는다</sub>
- **acetaminophen 제안한 경로 1단계의 수율 예측값**: 85.7 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.658 로 범위 안이다. 그 이웃의 실제 수율은 86.1% 다</sub>
- **celecoxib 제안한 경로 1단계의 수율 예측값**: 70.2 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.444 로 범위 안이다. 그 이웃의 실제 수율은 94.2% 다</sub>
- **imatinib 제안한 경로 1단계의 수율 예측값**: 62.7 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.339 로 범위 안이다. 그 이웃의 실제 수율은 98.4% 다</sub>
- **imatinib 제안한 경로 2단계의 수율 예측값**: 67.2 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.684 로 범위 안이다. 그 이웃의 실제 수율은 50.2% 다</sub>
- **lapatinib 제안한 경로 1단계의 수율 예측값**: 61.3 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.547 로 범위 안이다. 그 이웃의 실제 수율은 98.9% 다</sub>
- **lapatinib 제안한 경로 3단계의 수율 예측값**: 67.3 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.378 로 범위 안이다. 그 이웃의 실제 수율은 38.8% 다</sub>
- **valsartan 제안한 경로 2단계의 수율 예측값**: 56.5 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.596 로 범위 안이다. 그 이웃의 실제 수율은 58.1% 다</sub>
- **valsartan 제안한 경로 3단계의 수율 예측값**: 68 수율 %  <sub>experiment/yield/drfp_uspto.json / 잰 방법 — 최근접 이웃 유사도 0.333 로 범위 안이다. 그 이웃의 실제 수율은 92.9% 다</sub>

## 변이원성 (Ames)

*독성 도구는 우리가 만든 ReRx 다. ReRx 는 변이원성 예측 도구 7종을 같은 시험 구조에서 비교하고 그중 가장 정확한 자체 모델을 쓴다. 약 자체보다 경로 중간에 다루는 물질이 위험하게 나온다. 양성 중 최종 후보는 하나뿐이다. 무기 시약은 이 축에 들어오지 않는다는 한계가 있다. 채점 대상 수와 채점 성공 수가 하나 다르니 역할별로 쪼갤 때 어느 쪽인지 보고 쓴다.*

- **채점 대상 구조 수**: 41  <sub>experiment/tox/ames.json / 잰 방법 — 후보 + 추출 반응의 출발물질, 시약, 중간체, 중복 제거</sub>
- **채점 성공 수**: 40  <sub>experiment/tox/ames.json / 잰 방법 — ReRx ames_xgboost_balanced, 임계값 0.5, 보정 전 양성 클래스 확률</sub>
- **채점 실패 수**: 1  <sub>experiment/tox/ames.json / 잰 방법 — 무기물은 structure_status=inorganic 으로 제외된다</sub>
- **양성 판정 수**: 9  <sub>experiment/tox/ames.json</sub>
- **채점 대상 역할별 구조 수 (채점 실패 1건 포함)**: 후보 5, 출발물질, 시약 28, 중간체 8  <sub>experiment/tox/ames.json / 잰 방법 — 합이 채점 대상 수와 같다. 채점 성공 수와는 다르다</sub>
- **채점 성공 역할별 구조 수**: 후보 5, 출발물질, 시약 27, 중간체 8  <sub>experiment/tox/ames.json / 잰 방법 — 채점에 성공한 구조만 역할별로 셌다. 본문에서 채점 성공 수를 쪼갤 때는 이 값을 쓴다</sub>
- **양성 역할별 수**: 출발물질, 시약 5, 중간체 3, 후보 1  <sub>experiment/tox/ames.json / 잰 방법 — 양성으로 나온 구조만 역할별로 셌다</sub>
- **양성 #1**: smiles C[Si](C)(C)N=[N+]=[N-], name_ko 없음, role 출발물질, 시약, origin valsartan_r0d3, origin_ko valsartan 경로 1, 2단계 출발물질, 시약, ames_score 0.9639  <sub>experiment/tox/ames.json</sub>
- **양성 #2**: smiles Cc1ccc(N)cc1N, name_ko 없음, role 출발물질, 시약, origin imatinib_r0d3, origin_ko imatinib 경로 1, 2단계 출발물질, 시약, ames_score 0.9137  <sub>experiment/tox/ames.json</sub>
- **양성 #3**: smiles Cc1ccc(N)cc1Nc1nccc(-c2cccnc2)n1, name_ko 없음, role 중간체, origin imatinib_r0d1, origin_ko imatinib 경로 1, 1단계 중간체, ames_score 0.8639  <sub>experiment/tox/ames.json</sub>
- **양성 #4**: smiles CN1CCN(Cc2ccc(C(=O)Cl)cc2)CC1, name_ko 없음, role 중간체, origin imatinib_r1d1, origin_ko imatinib 경로 2, 1단계 중간체, ames_score 0.7139  <sub>experiment/tox/ames.json</sub>
- **양성 #5**: smiles Fc1cccc(CBr)c1, name_ko 없음, role 출발물질, 시약, origin lapatinib_r0d3, origin_ko lapatinib 경로 1, 2단계 출발물질, 시약, ames_score 0.6844  <sub>experiment/tox/ames.json</sub>
- **양성 #6**: smiles O=C(Cl)C(=O)Cl, name_ko 없음, role 출발물질, 시약, origin imatinib_r2d3, origin_ko imatinib 경로 3, 2단계 출발물질, 시약, ames_score 0.6611  <sub>experiment/tox/ames.json</sub>
- **양성 #7**: smiles Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1, name_ko 없음, role 후보, origin imatinib, origin_ko imatinib, ames_score 0.5852  <sub>experiment/tox/ames.json</sub>
- **양성 #8**: smiles O=Cc1ccc(-c2ccc3ncnc(Nc4ccc(O)c(Cl)c4)c3c2)o1, name_ko 없음, role 중간체, origin lapatinib_r0d3, origin_ko lapatinib 경로 1, 2단계 중간체, ames_score 0.5664  <sub>experiment/tox/ames.json</sub>
- **양성 #9**: smiles NNc1ccc(S(N)(=O)=O)cc1, name_ko 없음, role 출발물질, 시약, origin celecoxib_r0d1, origin_ko celecoxib 경로 1, 1단계 출발물질, 시약, ames_score 0.5486  <sub>experiment/tox/ames.json</sub>
- **양성 중 최종 후보 자신인 건수**: 1  <sub>experiment/tox/ames.json</sub>
- **쓴 모델**: ames_xgboost_balanced  <sub>tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md / 잰 방법 — ReRx 가 공개한 모델 2종 가운데 분자 fingerprint 와 기술자를 함께 쓰는 쪽이다</sub>
- **변이원성 모델의 학습 자료 건수**: 22,157 건  <sub>tools/rerx/data/ames/ / 잰 방법 — Ames 실측 자료를 학습 17,717건, 검증 2,246건, 시험 2,194건으로 나눈 것이다. 분할 파일의 줄 수를 세어 얻었다</sub>
- **ReRx 자체 모델의 균형 정확도**: 0.847  <sub>tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md / 잰 방법 — 학습에 쓰지 않은 구조 1,201종에서 잰 값</sub>
- **ReRx 자체 모델이 답한 비율**: 77.7 %  <sub>tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md / 잰 방법 — 같은 1,201종. 염과 혼합물과 무기물은 fingerprint 를 만들지 못해 답하지 않는다</sub>
- **비교한 다른 독성 도구 수**: 6  <sub>tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md / 잰 방법 — ICH M7, Toxtree, OECD QSAR Toolbox, ADMET-AI, EPA TEST, ReRx 의 다른 모델 하나</sub>
- **비교한 도구 가운데 가장 높은 균형 정확도**: 0.847  <sub>tools/rerx/README.md, tools/rerx/evaluation/tool_benchmark_log.md / 잰 방법 — 7종을 같은 1,201종에서 비교했고 이 모델이 1위다</sub>

## 격자 상태

*끊긴 칸이 왜 끊겼는지를 네 가지로 나눈다. 가장 많은 것은 '돌았지만 수치를 쓸 수 없는' 칸이다. 모델이 거부하지 않고 숫자를 돌려주기 때문이다.*

- **격자 칸 수**: 35  <sub>계산 / 잰 방법 — 후보 5 × 모델 7</sub>
- **해당 항목별 수**: ok 20, ok_not_reportable 10, failed 2, ran_for_comparison 3  <sub>experiment/ 아래 각 실행 기록 / 잰 방법 — ok=결과를 쓸 수 있음, ok_not_reportable=돌았지만 학습 범위 밖, ran_for_comparison=돌려서 비교했으나 본 경로로 쓰지 않음, failed=돌리다 멈춤, not_run=아직 안 돌림, blocked_upstream=위 단계가 막힘</sub>
- **결과를 쓸 수 있는 칸 수**: 20  <sub>계산</sub>
- **돌았지만 수치를 쓸 수 없는 칸 수**: 10  <sub>계산 / 잰 방법 — 두 수율 모델이 후보 5종 전부에서 학습 범위 밖 입력을 거부 없이 받았다</sub>
- **아직 돌리지 않은 칸 수**: 0  <sub>계산</sub>
- **비교하려고만 돌린 칸 수**: 3  <sub>계산 / 잰 방법 — SynthEx 를 다섯 물질에 다 돌렸으나 본 경로는 AiZynthFinder 로 정했다</sub>
- **돌리다 멈춘 칸 수**: 2  <sub>계산 / 잰 방법 — SynthEx 가 경로 검토 단계를 끝내지 못한 물질 수</sub>
- **위 단계가 막혀 비어 있는 칸 수**: 0  <sub>계산</sub>
- **돌았지만 수치를 쓸 수 없는 칸의 단계별 수**: 수율 10  <sub>계산 / 잰 방법 — 칸마다 그 모델이 어느 축의 모델인지로 갈라 셌다</sub>
- **끊김이 가장 많은 단계**: 수율  <sub>계산 / 잰 방법 — 돌았지만 수치를 쓸 수 없는 칸이 가장 많은 축</sub>
- **모델이 거부한 입력 건수**: 0  <sub>experiment/yield/*.json / 잰 방법 — 두 수율 모델 모두 범위 밖 입력에 오류나 경고를 내지 않았다</sub>

## 구조 카운트

*검사기의 작은 정수 면제를 좁혀도 추적되도록 보고서 구조에 쓰이는 수를 등록한다.*

- **후보 수**: 5  <sub>scripts/candidates.json</sub>
- **과제가 요구한 필수 모델 수**: 6  <sub>AI 신약 유기합성 기말 프로젝트.txt / 잰 방법 — 여기에 독성 모델을 더해 돌렸으므로 Table 1 의 도구 수와 다르다</sub>
- **예산 사다리 단계 수**: 5  <sub>scripts/launch_ladder.sh</sub>
- **전체 반응 수**: 32  <sub>experiment/*/raw/reactions.json</sub>
- **보고서 그림 수**: 14  <sub>.claude/skills/organic-synthesis-final-report/references/report_outline.md</sub>
- **보고서 최대 장수**: 20 장  <sub>AI 신약 유기합성 기말 프로젝트.txt</sub>
- **기계 검사 게이트 수**: 105  <sub>scripts/check_numbers.py / 잰 방법 — check_numbers.py 의 verdict 에 들어가는 항목 수 (passed 제외)</sub>
- **가상환경 수**: 4 개  <sub>experiment/env/model_versions.json / 잰 방법 — envs/ 아래만 센다. ReRx 의 ames-env 는 도구에 딸려 온 것이라 빼고 센다</sub>
- **연산이 오래 걸리는 모델 수**: 2 개  <sub>experiment/env/model_versions.json</sub>

## 외부 인용

*재검증하지 않은 외부 숫자다. 보고서에 쓸 때는 출처와 측정 조건을 함께 적는다.*

- **OECD GD 39 규칙 적중률 (전체)**: 0.723  <sub>external_document / 잰 방법 — OPERA 물성 입력, 라벨 1,322건 전체</sub>
- **OECD GD 39 규칙 적중률 (AD 통과 부분집합)**: 0.741  <sub>external_document / 잰 방법 — OPERA 물성 입력, 적용영역 통과 부분집합. 부분집합 건수는 원문에 없다</sub>

## 추가 분석

*본체가 끝난 뒤 덧붙인 것이다. 스킬 폴더가 하네스를 바꿔도 같은 보고서를 내는지 잰 것, 조건 모델이 추천한 염기가 쓸 만한 세기인지 양자화학 계산으로 확인한 것, EPI Suite 의 물성값을 흡입독성 판단 규칙에 넣어 본 것, 반응 중심 둘레가 얼마나 트여 있는지를 구조에서 잰 것 넷이다.*

- **비교한 하네스**: feynman, opencode, pi  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 같은 skill 폴더, 같은 모델, 같은 프롬프트다. 바꾼 것은 하네스 하나다. 0절부터 4절까지만 쓰게 했다</sub>
- **하네스마다 쓴 모델 id**: solar-pro-4 (OpenCode 와 Feynman 은 id 표기 solar-pro4)  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — Feynman 의 거부 규칙이 모델 스펙에서 구분자로 둘러싸인 pro 를 막아 solar-pro-4 는 거부되고 공식 id solar-pro4 는 통과한다. OpenCode 도 solar-pro4 를 쓴다. 같은 모델이다.</sub>
- **하네스를 바꿔 돌린 결과**: 하네스 feynman, 걸린 시간 (초) 348.1, 프롬프트 토큰 1,120,594, 모델 호출 횟수 18, 글자 수 12,004, 쪽수 추정 9.2, 하네스 opencode, 걸린 시간 (초) 74.1, 프롬프트 토큰 308,851, 모델 호출 횟수 4, 글자 수 8,566, 쪽수 추정 6.8, 하네스 pi, 걸린 시간 (초) 504.8, 프롬프트 토큰 624,698, 모델 호출 횟수 9, 글자 수 9,730, 쪽수 추정 7.3  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 쪽수는 to_docx 의 estimated_pages 로 쟀다. 0절부터 4절까지만 있는 글이라 보고서 전체 쪽수가 아니다</sub>
- **하네스마다 지킨 것**: 하네스 feynman, 절 제목 수 5, 제자리에 놓인 그림과 표 수 8, 하네스 opencode, 절 제목 수 5, 제자리에 놓인 그림과 표 수 8, 하네스 pi, 절 제목 수 5, 제자리에 놓인 그림과 표 수 8  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 절 제목 5개와 그림 6개, 표 2개가 뼈대가 시킨 자리에 있는지 셌다</sub>
- **하네스마다 어긴 것**: 하네스 feynman, 문장 상한을 넘은 절 3 Materials and Methods, 그 절의 문장 수 42, 그 절의 상한 41, 금지어 수 3, 하네스 opencode, 문장 상한을 넘은 절 1 Introduction, 그 절의 문장 수 27, 그 절의 상한 25, 금지어 수 1, 하네스 pi, 문장 상한을 넘은 절 4 Results, 그 절의 문장 수 88, 그 절의 상한 72, 금지어 수 1  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 상한을 넘은 절이 하네스마다 서로 달랐다</sub>
- **하네스마다 나온 절별 문장 수**: feynman 0 Abstract 6, 1 Introduction 25, 2 Tools and Benchmarks 21, 3 Materials and Methods 42, 4 Results 54, opencode 0 Abstract 6, 1 Introduction 27, 2 Tools and Benchmarks 19, 3 Materials and Methods 27, 4 Results 54, pi 0 Abstract 6, 1 Introduction 25, 2 Tools and Benchmarks 21, 3 Materials and Methods 23, 4 Results 88  <sub>experiment/harness3/harness3_compare.json</sub>
- **하네스마다 나온 글의 sha256 앞 16자**: feynman e891a927e9c1ec29, opencode d4e630e4bc7e8add, pi da40fc64ad4a3ac4  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 셋이 모두 다르다. 같은 스킬로 같은 모델을 돌려도 글자가 같지 않다</sub>
- **하네스끼리 줄 단위 유사도**: feynman-opencode 0.37, feynman-pi 0.38, opencode-pi 0.68  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — 같은 줄이 얼마나 겹치는지를 0 에서 1 로 쟀다</sub>
- **끝까지 가지 못한 실행 수**: 1  <sub>experiment/harness3/harness3_compare.json / 잰 방법 — pi 1회차가 본문 없이 끝났다. 하네스 오류가 아니라 모델 응답이 비어서다. 같은 명령으로 한 번 더 돌려 2회차를 썼다</sub>
- **염기 세기 계산에 쓴 방법**: MOPAC PM6 + COSMO(EPS=78.4)  <sub>experiment/bonus/mopac_bases.json / 잰 방법 — D = ΔHf(B) - ΔHf(BH+), 단위 kcal/mol. 클수록 센 염기다. 양성자 자체의 에너지는 모든 염기에 같게 들어가므로 뺐다</sub>
- **세기를 비교한 염기 수**: 6  <sub>experiment/bonus/mopac_bases.json / 잰 방법 — 앞의 셋은 조건 모델이 실제로 추천한 염기다</sub>
- **계산 순위가 실험 pKa 순위와 맞은 쌍**: 맞은 쌍 13, 전체 쌍 15, 비율 0.867  <sub>experiment/bonus/mopac_bases.json / 잰 방법 — 두 염기를 짝지어 어느 쪽이 센지 계산과 실험이 같은 답을 내는지 셌다</sub>
- **절대 pKa 를 보고하는가**: 아니다  <sub>experiment/bonus/mopac_bases.json / 잰 방법 — PM6 는 절대 pKa 를 낼 정확도가 없다. 순위만 쓴다</sub>
- **염기별 계산값과 실험값 (Figure 13 과 Table 6 의 바탕이다)**: 염기 N,N-diisopropylethylamine, 조건 모델이 추천했는가 예, 계산한 양성자 친화도 (kcal/mol) -81, 실험 짝산 pKa 11.4, 염기 triethylamine, 조건 모델이 추천했는가 예, 계산한 양성자 친화도 (kcal/mol) -85.49, 실험 짝산 pKa 10.75, 염기 piperidine, 조건 모델이 추천했는가 아니오, 계산한 양성자 친화도 (kcal/mol) -85.57, 실험 짝산 pKa 11.12, 염기 N-methylmorpholine, 조건 모델이 추천했는가 아니오, 계산한 양성자 친화도 (kcal/mol) -89.43, 실험 짝산 pKa 7.38, 염기 aniline, 조건 모델이 추천했는가 아니오, 계산한 양성자 친화도 (kcal/mol) -92.02, 실험 짝산 pKa 4.61, 염기 pyridine, 조건 모델이 추천했는가 예, 계산한 양성자 친화도 (kcal/mol) -97.23, 실험 짝산 pKa 5.23  <sub>experiment/bonus/mopac_bases.json / 잰 방법 — 센 쪽부터. ASKCOS 와 Parrot 이 실제로 돌려준 염기인지로 추천을 갈랐다</sub>
- **EPI Suite 로 읽은 녹는점과 끓는점, 그리고 제안한 경로의 1순위 온도에서의 상태**: 물질 celecoxib, 녹는점 (도) 158, 끓는점 (도) 없음, 20도에서의 상태 고체, 물질 acetaminophen, 녹는점 (도) 170, 끓는점 (도) 없음, 20도에서의 상태 고체  <sub>experiment/bonus/episuite_gd39.json / 잰 방법 — EPI_PHYS.DB 와 EXP_MBVP.DB 에서 CAS 로 직접 읽은 실측값이다. 끊는점이 null 인 것은 그 데이터베이스에 값이 없다는 뜻이다. 제안한 경로의 1순위 온도는 모두 이 녹는점보다 훨씬 낮으므로, 반응 자리에서 두 물질은 녹지 않고 고체로 남는다</sub>
- **EPI Suite 에 물성값이 없어 상태를 판단하지 못한 후보 수**: 3 종  <sub>experiment/bonus/episuite_gd39.json / 잰 방법 — 자료가 만들어진 뒤에 쓰인 약이라 데이터베이스에 없다. 이 3종은 상태를 말하지 않는다</sub>
- **접근성을 본 방법**: BIOVIA Discovery Studio 2025 Client  <sub>experiment/bonus/accessibility.json / 잰 방법 — 구조를 열고 반응 중심에 색을 준 뒤 CPK 로 바꾸어 접근 방향에서 보는 순서다. 거리는 같은 좌표로 따로 쟀다</sub>
- **접근성을 본 물질과 반응 중심**: 물질 acetaminophen, 반응 중심 N3, 무엇인가 아마이드 질소. RDKit SMARTS [NX3;H1]([#6])C(=O)[#6] 로 찾았고 일치가 하나뿐이다  <sub>experiment/bonus/accessibility.json</sub>
- **접근성 계산에 쓴 좌표**: FINAL GEOMETRY OBTAINED (MOPAC v23.2.5, PM6)  <sub>experiment/bonus/accessibility.json / 잰 방법 — 반데르발스 반지름은 Bondi 1964, J. Phys. Chem. 68, 441 값이다</sub>
- **고리 평면에 수직으로 본 빈 자리**: 10 Å  <sub>experiment/bonus/accessibility.json / 잰 방법 — 반응 중심의 껍질에서 그 방향으로 나아가며 다른 원자의 껍질에 닿는 데까지 잰 거리다. 10 Å 까지 가도 닿지 않아 거기서 멈췄다. 반대쪽 면도 같다</sub>
- **고리 평면 안에서 본 빈 자리**: 0 Å  <sub>experiment/bonus/accessibility.json / 잰 방법 — 평면 안의 721개 방향을 모두 재었고 가장 큰 값이 이것이다. 어느 방향으로 가도 이웃 원자의 껍질에 바로 걸린다</sub>
- **Discovery Studio 가 그림에 띄운 거리**: 어디서 어디까지 N3 - O2 (카보닐 산소), 거리 (Å) 2.306, 어디서 어디까지 N3 - H (고리의 이웃 수소), 거리 (Å) 2.745, 어디서 어디까지 N3 - H (메틸 수소), 거리 (Å) 2.754  <sub>experiment/bonus/accessibility.json / 잰 방법 — Discovery Studio 의 거리 모니터가 화면에 그린 값을 그대로 옮겼다. 카보닐 산소까지의 값은 같은 좌표로 우리가 잰 2.31 Å 과 맞는다</sub>
- **반응 중심에서 가장 가까운 이웃 원자**: 원자 H14, 거리 (Å) 1.02, 원자 C10, 거리 (Å) 1.41, 원자 C4, 거리 (Å) 1.43  <sub>experiment/bonus/accessibility.json / 잰 방법 — 원자 중심 사이의 거리다. **셋 모두 반응 중심에 결합으로 붙어 있다.** 아마이드 질소의 결합은 셋이고(RDKit 으로 센 이웃이 H14, C10, C4 셋이다), 1.02 Å 은 N-H, 1.41 Å 은 N-카보닐 탄소, 1.43 Å 은 N-방향족 탄소다. 한동안 이 자리가 `앞의 둘은` 이라고 적어 두어 본문이 1.43 Å 을 `결합이 없는` 자리라고 썼는데, 결합이 없는 C-N 접촉은 van der Waals 반지름 합 3.25 Å 이라 1.43 Å 에 있을 수 없다</sub>
- **EPI Suite 로 조회한 출발물질과 시약과 용매 수**: 36 종  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다</sub>
- **조회한 출발물질과 시약과 용매 가운데 EPI Suite 에 물성값이 있는 수**: 23 종  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다</sub>
- **조회한 출발물질과 시약과 용매 가운데 끓는점이 있는 수**: 20 종  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다</sub>
- **출발물질과 시약과 용매의 반응 온도에서의 상태별 수**: 액체 16, 고체 4, 끓어 날아감 1, 판단 못 함 15 종  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다. 녹는점 미만이면 고체, 끓는점 이상이면 끓어 날아감, 그 사이면 액체, 녹는점이나 끓는점이 없으면 판단 못 함이다</sub>
- **반응 온도에서 끓어 날아가는 출발물질과 시약과 용매**: 이름 toluene, 끓는점 (도) 110.6, 반응 온도 (도) 138.53, 어느 경로의 몇 단 valsartan 후보 1의 ASKCOS 1순위 조건  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다</sub>
- **반응 온도에서 고체로 남는 출발물질과 시약과 용매**: 이름 4-aminophenol, 종류 출발물질, 녹는점 (도) 187.5, 반응 온도 (도) 43.65, 어느 경로의 몇 단 acetaminophen 후보 1의 ASKCOS 1순위 조건, 이름 2,4-Diaminotoluene, 종류 출발물질, 녹는점 (도) 99, 반응 온도 (도) 88.22, 어느 경로의 몇 단 imatinib 후보 1의 ASKCOS 1순위 조건, 이름 sodium carbonate, 종류 시약, 녹는점 (도) 851, 반응 온도 (도) 87.9, 어느 경로의 몇 단 valsartan 후보 2의 ASKCOS 1순위 조건, 이름 potassium carbonate, 종류 시약, 녹는점 (도) 891, 반응 온도 (도) 36.32, 어느 경로의 몇 단 lapatinib 후보 1의 ASKCOS 1순위 조건  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다</sub>
- **반응 온도가 끓는점에 가장 가까이 간 액체**: 이름 dichloromethane, 끓는점 (도) 40, 반응 온도 (도) 37.34, 끓는점과의 차이 (도) 2.7, 어느 경로의 몇 단 imatinib 후보 2의 ASKCOS 1순위 조건  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다. 끓어 날아가지 않고 액체로 남은 것 가운데서 고른 값이다</sub>
- **출발물질과 시약과 용매의 물성과 반응 온도에서의 상태 (표에 그대로 쓴다)**: 이름 Acetic anhydride, 종류 출발물질, 녹는점 (도) -73, 끓는점 (도) 139.5, 반응 온도 (도) 43.65, 상태 액체, 이름 4-aminophenol, 종류 출발물질, 녹는점 (도) 187.5, 끓는점 (도) 284, 반응 온도 (도) 43.65, 상태 고체, 이름 2,4-Diaminotoluene, 종류 출발물질, 녹는점 (도) 99, 끓는점 (도) 292, 반응 온도 (도) 88.22, 상태 고체, 이름 3-Methyl-2-oxobutanoic acid, 종류 출발물질, 녹는점 (도) 31.5, 끓는점 (도) 170.5, 반응 온도 (도) 35.8, 상태 액체, 이름 Valeryl chloride, 종류 출발물질, 녹는점 (도) -110, 끓는점 (도) 109, 반응 온도 (도) 9.61, 상태 액체, 이름 N,N-diisopropylethylamine, 종류 시약, 녹는점 (도) 없음, 끓는점 (도) 126.5, 반응 온도 (도) 7.82, 상태 판단 못 함, 이름 sodium carbonate, 종류 시약, 녹는점 (도) 851, 끓는점 (도) 없음, 반응 온도 (도) 87.9, 상태 고체, 이름 potassium carbonate, 종류 시약, 녹는점 (도) 891, 끓는점 (도) 없음, 반응 온도 (도) 36.32, 상태 고체, 이름 triethylamine, 종류 시약, 녹는점 (도) -114.7, 끓는점 (도) 89.3, 반응 온도 (도) 29, 상태 액체, 이름 phosphoryl chloride, 종류 시약, 녹는점 (도) 1.25, 끓는점 (도) 105.8, 반응 온도 (도) 29, 상태 액체, 이름 acetic acid, 종류 시약, 녹는점 (도) 16.6, 끓는점 (도) 117.9, 반응 온도 (도) 33.95, 상태 액체, 이름 dibutyltin oxide, 종류 시약, 녹는점 (도) 없음, 끓는점 (도) 없음, 반응 온도 (도) 138.53, 상태 판단 못 함, 이름 water, 종류 용매, 녹는점 (도) 0, 끓는점 (도) 100, 반응 온도 (도) 43.65, 상태 액체, 이름 methanol, 종류 용매, 녹는점 (도) -97.6, 끓는점 (도) 64.7, 반응 온도 (도) 35.8, 상태 액체, 이름 dichloromethane, 종류 용매, 녹는점 (도) -95.1, 끓는점 (도) 40, 반응 온도 (도) 37.34, 상태 액체, 이름 ethanol, 종류 용매, 녹는점 (도) -114.1, 끓는점 (도) 78.2, 반응 온도 (도) 26.7, 상태 액체, 이름 acetic acid, 종류 용매, 녹는점 (도) 16.6, 끓는점 (도) 117.9, 반응 온도 (도) 31.75, 상태 액체, 이름 N,N-dimethylformamide, 종류 용매, 녹는점 (도) -60.4, 끓는점 (도) 153, 반응 온도 (도) 7.82, 상태 액체, 이름 dimethyl sulfoxide, 종류 용매, 녹는점 (도) 18.5, 끓는점 (도) 189, 반응 온도 (도) 88.22, 상태 액체, 이름 pyridine, 종류 용매, 녹는점 (도) -41.6, 끓는점 (도) 115.2, 반응 온도 (도) 9.61, 상태 액체, 이름 tetrahydrofuran, 종류 용매, 녹는점 (도) -108.44, 끓는점 (도) 65, 반응 온도 (도) 32.27, 상태 액체, 이름 toluene, 종류 용매, 녹는점 (도) -94.9, 끓는점 (도) 110.6, 반응 온도 (도) 138.53, 상태 끓어 날아감, 이름 1,4-dioxane, 종류 용매, 녹는점 (도) 11.8, 끓는점 (도) 101.5, 반응 온도 (도) 87.9, 상태 액체  <sub>experiment/bonus/episuite_reagents.json / 잰 방법 — 녹는점과 끓는점은 EPI Suite 데이터베이스의 실측값이다. 증기압은 추정값이다. 반응 온도는 ASKCOS 1순위 조건에서 가져왔다. EPI Suite 에 값이 있는 것만 모았다. 녹는점이나 끓는점이 null 인 것은 그 데이터베이스에 값이 없다는 뜻이다</sub>
- **acetaminophen 페놀 수소의 계산 pKa**: 9.487  <sub>experiment/extra/ds/acetaminophen_pka.out / 잰 방법 — MOPAC PM6 pKa, 가장 산성인 수소는 20번 원자다. 문헌값은 9.38 에서 9.5 사이다</sub>
- **acetaminophen 의 최고 점유 궤도와 최저 빈 궤도 에너지**: 최고 점유 궤도 (eV) -8.517, 최저 빈 궤도 (eV) -0.066, 간격 (eV) 8.451  <sub>experiment/extra/ds/acetaminophen_graph.out / 잰 방법 — MOPAC PM7 + GRAPHF</sub>
- **형식전하 점검 결과**: acetaminophen_charges 0, aspirin_charges_ours 0, benzocaine_charges 0, caffeine_charges 0, acetaminophen_no_OH_H -1, aspirin_no_OH_H_ours -1  <sub>experiment/extra/ds/*.out / 잰 방법 — MOPAC CHARGES. 중성 원본은 0 이 나오고, 산성 수소를 지운 구조는 -1 이 나와 둘이 갈린다</sub>

## 비용

*여기 수는 모델이 예측한 값이 아니다. 공급자 카탈로그에서 읽은 단가와 미리 정해 둔 전제로 계산했다. 그 전제도 이 절에 항목으로 들어 있으니 다른 파일을 열 필요가 없다. 단가를 못 찾은 물질은 0 원이 아니라 계산 불가다. 단가표는 손으로 적은 것이 아니라 저장해 둔 페이지 원문에서 기계가 뽑았다.*

- **단가 출처**: Sigma-Aldrich, TCI, ChemScene 한국 카탈로그에서 조회한 단가  <sub>experiment/extra/cost/prices.csv / 잰 방법 — 카탈로그 페이지 원문을 먼저 저장하고 그 원문에서 기계가 뽑은 값</sub>
- **최상위 경로 단가 조회일**: 2026-12-15~2026-12-16  <sub>experiment/extra/cost/prices.csv</sub>
- **최상위 경로 출발물질 종수**: 15 종  <sub>experiment/cost/cost.json</sub>
- **최상위 경로에서 단가를 찾은 출발물질 종수**: 12 종  <sub>experiment/cost/cost.json</sub>
- **단가가 있는 물질의 g당 최저가**: 69.7 원/g  <sub>experiment/cost/cost.json</sub>
- **단가가 있는 물질의 g당 최고가**: 299,222 원/g  <sub>experiment/cost/cost.json</sub>
- **g당 최고가와 최저가의 배수**: 4,293 배  <sub>experiment/cost/cost.json / 잰 방법 — 같은 카탈로그, 같은 조회일</sub>
- **출발물질 단가를 전부 찾은 후보 수**: 3 종  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행에서 셌다. 1위 경로로 세면 2 종이 되는데, valsartan 은 제안하는 2위 경로에서 4 종을 모두 찾았으므로 그것은 틀린 수다</sub>
- **단가를 못 찾아 합성 비용을 못 낸 후보 수**: 2 종  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 빠진 물질을 0 원으로 치지 않고 계산 불가로 남긴 결과. 제안하는 경로의 행에서 셌다</sub>
- **가격을 조회한 물질 종수**: 39 종  <sub>experiment/extra/cost/targets.csv / 잰 방법 — 경로의 출발물질과 1순위 조건의 시약을 스크립트가 뽑은 목록</sub>
- **단가를 찾은 물질 종수**: 32 종  <sub>experiment/extra/cost/prices.csv</sub>
- **카탈로그 검색 자체가 0건이던 물질 종수**: 7 종  <sub>experiment/extra/cost/prices.csv / 잰 방법 — 검색 결과 없음 문구를 그대로 받은 건</sub>
- **제품은 있으나 가격이 공개되지 않은 물질 종수**: 3 종  <sub>experiment/extra/cost/prices.csv / 잰 방법 — 페이지에 가격표가 비어 있고 문의 안내만 있는 건</sub>
- **저장한 카탈로그 페이지 원문 수**: 43 건  <sub>experiment/extra/cost/snapshots / 잰 방법 — 단가표를 다시 만들 때 쓰는 원본. 숫자마다 어느 원문에서 왔는지 적혀 있다</sub>
- **단가를 못 받아 시약비가 미완결인 후보 수**: 0 종  <sub>experiment/cost/cost.json</sub>
- **당량 전제**: 1 당량  <sub>experiment/extra/cost/assumptions.json / 잰 방법 — 경로 모델도 조건 모델도 당량을 돌려주지 않아 우리가 정한 값</sub>
- **기준 규모**: 1 mmol  <sub>experiment/extra/cost/assumptions.json</sub>
- **용매를 비용에서 뺐는가**: 그렇다  <sub>experiment/extra/cost/assumptions.json / 잰 방법 — 어느 모델도 용매 부피를 돌려주지 않는다</sub>
- **1순위 조건에서 공정 난이도 가중이 붙은 단계 수**: 0 단계  <sub>experiment/cost/cost.json / 잰 방법 — 0 ℃ 미만 또는 150 ℃ 초과를 센 결과</sub>
- **1순위 조건 온도의 최고값**: 138.53 ℃  <sub>experiment/cost/cost.json</sub>
- **acetaminophen 제안한 경로의 비용**: 출발물질 종수 2, 단가를 찾은 종수 2, 합성비용_원 35.8, 시약비_원 0, 시약비가 완결인가 그렇다, 난이도 가중 1, 생성물 1 g당 합성비용_원 236.8  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다</sub>
- **celecoxib 제안한 경로의 비용**: 출발물질 종수 3, 단가를 찾은 종수 3, 합성비용_원 16,280.6, 시약비_원 0, 시약비가 완결인가 그렇다, 난이도 가중 1, 생성물 1 g당 합성비용_원 46,408.3  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다</sub>
- **imatinib 제안한 경로의 비용**: 출발물질 종수 3, 단가를 찾은 종수 2, 합성비용_원 없음, 시약비_원 2,008.4, 시약비가 완결인가 그렇다, 난이도 가중 1, 생성물 1 g당 합성비용_원 없음  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다</sub>
- **lapatinib 제안한 경로의 비용**: 출발물질 종수 4, 단가를 찾은 종수 3, 합성비용_원 없음, 시약비_원 203.8, 시약비가 완결인가 그렇다, 난이도 가중 1, 생성물 1 g당 합성비용_원 없음  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다</sub>
- **valsartan 제안한 경로의 비용**: 출발물질 종수 4, 단가를 찾은 종수 4, 합성비용_원 66,927.6, 시약비_원 420.1, 시약비가 완결인가 그렇다, 난이도 가중 1, 생성물 1 g당 합성비용_원 없음  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 제안하는 경로의 행이다. 뺀 경로는 종수와 단가 조달이 다르므로 이 수를 다른 경로에 붙여 쓰면 거짓이 된다</sub>
- **합성 비용을 끝까지 낼 수 있었던 후보**: acetaminophen, celecoxib, valsartan  <sub>experiment/cost/cost_by_route.json / 잰 방법 — 출발물질이 모두 공급자 카탈로그에 있고 단가가 공개된 후보다</sub>

## 단가 확보 범위

*단가는 경로를 자르는 데 쓰지 않는다. 값을 찾은 것만 끝에 보이고 못 찾은 것은 못 찾았다고 적는다.*

- **출발물질 종수**: 215 종  <sub>experiment/cost/cost_coverage.json</sub>
- **전체에서 단가를 찾은 출발물질 종수**: 123 종  <sub>experiment/cost/cost_coverage.json</sub>
- **단가를 찾지 못한 출발물질 종수**: 92 종  <sub>experiment/cost/cost_coverage.json</sub>
- **단가를 쓰는 방식**: 쓰지 않는다. 값을 찾은 것만 끝에 보이고 못 찾은 것은 못 찾았다고 적는다  <sub>experiment/cost/cost_coverage.json</sub>
- **제품 주소를 얻은 곳**: PubChem 의 판매처 항목이 물질마다 판매처와 제품 주소를 함께 준다. 그 주소를 그대로 열었다. PubChem 자체는 가격을 주지 않는다  <sub>experiment/cost/cost_coverage.json</sub>
- **전체 단가 조회일**: 2026-12-18  <sub>experiment/cost/cost_coverage.json</sub>
- **단가 출처가 'Enamine 상점' 인 출발물질 종수**: 99 종  <sub>experiment/cost/cost_coverage.json</sub>
- **단가 출처가 '앞서 조회한 것' 인 출발물질 종수**: 23 종  <sub>experiment/cost/cost_coverage.json</sub>
- **단가 출처가 '앞선 과제의 가격표' 인 출발물질 종수**: 1 종  <sub>experiment/cost/cost_coverage.json</sub>
- **1 g 당 가장 싼 값**: 0.48 달러  <sub>experiment/cost/cost_coverage.json / 잰 방법 — 용량별 값 가운데 1 g 당이 가장 싼 것</sub>
- **1 g 당 값의 가운데 값**: 1.09 달러  <sub>experiment/cost/cost_coverage.json</sub>
- **1 g 당 가장 비싼 값**: 2,641.2 달러  <sub>experiment/cost/cost_coverage.json</sub>

## 경로 거르기

*경로를 자르는 선별은 셋이다. 반응 조건 예측은 선별이 아니다. 선별을 지난 경로에 조건을 계산해 뒤에서 비교할 값을 구하는 단계이고 경로를 자르지 않는다. 단가도 선별이 아니다.*

- **전체 경로 수**: 8,900 개  <sub>experiment/route/funnel.json / 잰 방법 — 경로 수 상한을 풀고 꺼낸 경로를 전부 센 값</sub>
- **1차 선별 출발물질을 살 수 있는지와 단계 수를 지난 경로 수**: 3,752 개  <sub>experiment/route/funnel.json</sub>
- **2차 선별 변이원성을 지난 경로 수**: 467 개  <sub>experiment/route/funnel.json / 잰 방법 — ReRx 의 Ames 판정을 경로에 나오는 구조 전부에 돌린 결과</sub>
- **3차 선별 부산물 수를 지난 경로 수**: 467 개  <sub>experiment/route/funnel.json</sub>
- **1차 선별이 거른 경로 수**: 5,148 개  <sub>experiment/route/funnel.json</sub>
- **2차 선별이 거른 경로 수**: 3,285 개  <sub>experiment/route/funnel.json</sub>
- **3차 선별이 거른 경로 수**: 0 개  <sub>experiment/route/funnel.json / 잰 방법 — 원자 수지를 셀 수 없는 반응이 든 경로는 다섯 물질을 통틀어 2개(celecoxib)뿐이고, 그 둘은 2차 선별에서 먼저 빠졌다. 그러므로 3차 선별은 거르는 자리가 아니라 남은 경로의 차례를 내는 자리다. 몇 등까지 남길지는 ASKCOS 와 Parrot 의 실측 처리량이 정한다</sub>
- **경로를 자르는 선별 수**: 3 개  <sub>experiment/route/funnel.json</sub>
- **선별의 차례를 정한 기준**: 경로 하나당 드는 계산 비용이 싼 선별부터 적용한다. 싼 선별이 먼저 많이 걸러 주면 비싼 선별에 들어갈 경로가 줄어든다  <sub>experiment/route/funnel.json</sub>

## 용매

*등급은 CHEM21 용매 지침이 정한 값을 찾아 쓴 것이고 우리가 계산하지 않았다. 경로의 등급은 그 경로가 쓰는 용매 가운데 가장 나쁜 것이다. 더하지 않는다. 용매는 경로를 자르는 데 쓰지 않았다.*

- **용매 등급의 출처**: Prat, D.; Wells, A.; Hayler, J.; Sneddon, H.; McElroy, C. R.; Abou-Shehada, S.; Dunn, P. J. CHEM21 selection guide of classical- and less classical-solvents. Green Chem. 2016, 18, 288-296.  <sub>experiment/route/solvent_chem21.json / 잰 방법 — ACS GCI Pharmaceutical Roundtable 의 교육 자료가 RSC 의 허락을 받아 같은 표를 글자로 재수록한 것에서 옮겼다. https://learning.acsgcipr.org/guides-and-metrics/solvent-selection-guides/the-chem21-solvent-selection-guide/ . 원문 논문은 표가 그림으로 실려 있어 글로 뽑지 못했다</sub>
- **용매 등급 DOI**: 10.1039/C5GC01008J  <sub>experiment/route/solvent_chem21.json</sub>
- **조건이 내놓은 서로 다른 용매 종수**: 17 종  <sub>experiment/route/solvent_chem21.json</sub>
- **그 가운데 CHEM21 지침에 있는 용매 종수**: 15 종  <sub>experiment/route/solvent_chem21.json</sub>
- **경로의 용매 등급을 정한 방법**: 그 경로가 쓰는 용매 가운데 가장 나쁜 것으로 본다. 단계마다 더하지 않는다. 한 단계라도 실험실에서 피해야 하는 용매를 쓰면 그 경로가 그만큼 나쁜 것이지 다른 단계가 안전하다고 상쇄되지 않는다. 지침이 안전과 건강과 환경 세 점수를 더하지 않고 가장 엄한 항목으로 등급을 정하는 것과 같은 방식이다  <sub>experiment/route/solvent_routes.json</sub>
- **용매 등급을 찾은 경로 수**: 467 개  <sub>experiment/route/solvent_routes.json</sub>
- **가장 나쁜 용매 등급이 Recommended 인 경로 수**: 363 개  <sub>experiment/route/solvent_routes.json</sub>
- **가장 나쁜 용매 등급이 Problematic 인 경로 수**: 67 개  <sub>experiment/route/solvent_routes.json</sub>
- **가장 나쁜 용매 등급이 Hazardous 인 경로 수**: 35 개  <sub>experiment/route/solvent_routes.json</sub>
- **가장 나쁜 용매 등급이 Highly hazardous 인 경로 수**: 2 개  <sub>experiment/route/solvent_routes.json</sub>
- **용매 등급이 Hazardous 이거나 Highly hazardous 인 경로 수**: 37 개  <sub>experiment/route/solvent_routes.json / 잰 방법 — CHEM21 의 네 등급 가운데 아래 두 등급이다. 실험실에서도 피해야 하는 쪽을 이 둘로 본다</sub>
- **DME 의 CHEM21 최종 등급**: Hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 7 건강 9 환경 3, 조건에 653번 나왔다</sub>
- **1,4-Dioxane 의 CHEM21 최종 등급**: Hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 7 건강 6 환경 3, 조건에 378번 나왔다</sub>
- **Pyridine 의 CHEM21 최종 등급**: Hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 3 건강 2 환경 3, 조건에 66번 나왔다</sub>
- **Diethyl ether 의 CHEM21 최종 등급**: Highly hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 10 건강 3 환경 7, 조건에 25번 나왔다</sub>
- **DMF 의 CHEM21 최종 등급**: Hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 3 건강 9 환경 5, 조건에 6번 나왔다</sub>
- **DCM 의 CHEM21 최종 등급**: Hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 1 건강 7 환경 7, 조건에 2번 나왔다</sub>
- **CCl4 의 CHEM21 최종 등급**: Highly hazardous  <sub>experiment/route/solvent_chem21.json / 잰 방법 — 안전 2 건강 7 환경 10, 조건에 1번 나왔다</sub>
- **ICH Q3C 에 이름이 오른 용매 종수**: 10 종  <sub>experiment/route/solvent_q3c.json / 잰 방법 — Q3C 표는 이름으로 적혀 있고 조건 단계는 구조로 돌려준다. 이름을 우리가 구조로 옮기면 그 짝이 우리 것이 되므로 PubChem 에 이름을 물어 받은 구조로 짝지었다</sub>
- **Carbon tetrachloride 의 ICH Q3C 등급**: 1  <sub>experiment/route/solvent_q3c.json / 잰 방법 — 1 급은 피해야 하는 용매다. 조건에 1번 나왔다</sub>

## 온도

*EcoScale 의 온도 항목만 낸 값이다. EcoScale 점수가 아니고 원문의 기준선과 비교하지 않는다. 온도는 경로를 자르는 데 쓰지 않았다.*

- **온도 벌점의 근거**: Van Aken, K.; Strekowski, L.; Patiny, L. Beilstein J. Org. Chem. 2006, 2, 3. 원문 Table 1 의 다섯째 항목  <sub>experiment/route/ecoscale_temp.json</sub>
- **온도 항목만 쓰는 이유**: EcoScale 은 온도 말고도 시약의 위험 기호와 설비와 정제를 함께 더해 점수를 낸다. 그 가운데 온도는 이번 자료로 낼 수 있다. 일부만 더해 놓고 EcoScale 점수라고 부르면 원문의 기준선(>75 excellent, >50 acceptable, <50 inadequate)과 비교할 수 있는 값처럼 보이는데 그렇지 않다. 그래서 온도 벌점이라고만 부르고 기준선과 비교하지 않는다  <sub>experiment/route/ecoscale_temp.json</sub>
- **온도 벌점을 범위로 내는 이유**: 원문 표가 실온과 가열에서 반응 시간으로 갈리는데 어느 도구도 반응 시간을 예측해 주지 않는다. 0도와 0도 미만 냉각만 시간과 무관해 값이 하나다  <sub>experiment/route/ecoscale_temp.json</sub>
- **실온의 윗선**: 원문은 실온이 몇 도까지인지를 숫자로 말하지 않는다. 30도로 정했다  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 원문이 숫자로 말하지 않아 우리가 정한 값이다</sub>
- **온도의 출처**: ASKCOS 1순위 조건의 온도. 620개 반응 모두에 값이 있었다  <sub>experiment/route/ecoscale_temp.json</sub>
- **온도 벌점을 낸 반응 수**: 620 개  <sub>experiment/route/ecoscale_temp.json</sub>
- **온도 벌점을 낸 경로 수**: 467 개  <sub>experiment/route/ecoscale_temp.json</sub>
- **0도 미만 냉각이 필요한 경로 수**: 34 개  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 원문 표에서 가장 무거운 온도 벌점이 걸리는 칸</sub>
- **acetaminophen 에서 온도 벌점이 가장 낮은 경로의 벌점**: 0~1  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 경로 acetaminophen-R00004, 1단계, 섭씨 11.9에서 11.9</sub>
- **celecoxib 에서 온도 벌점이 가장 낮은 경로의 벌점**: 0~4  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 경로 celecoxib-R00096, 4단계, 섭씨 12.6에서 25.5</sub>
- **imatinib 에서 온도 벌점이 가장 낮은 경로의 벌점**: 4~7  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 경로 imatinib-R00168, 3단계, 섭씨 24.9에서 80.0</sub>
- **lapatinib 에서 온도 벌점이 가장 낮은 경로의 벌점**: 2~5  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 경로 lapatinib-R00033, 3단계, 섭씨 17.3에서 46.5</sub>
- **valsartan 에서 온도 벌점이 가장 낮은 경로의 벌점**: 0~4  <sub>experiment/route/ecoscale_temp.json / 잰 방법 — 경로 valsartan-R00028, 4단계, 섭씨 11.0에서 24.3</sub>

## 참고문헌

*실제로 근거로 쓴 것만 담는다. 도구 저장소 주소는 '도구 목록' 절에 따로 있고 참고문헌이 아니다. 보고서의 참고문헌 절은 이 목록과 글자 단위로 같아야 하고, 여기 없는 문헌을 더 쓰지 않는다.*

- **참고문헌 1**: 서지 Saigiridharan, L.; Hassen, A. K.; Lai, H.; Torren-Peraire, P.; Engkvist, O.; Genheden, S. AiZynthFinder 4.0: developments based on learnings from 3 years of industrial application. J. Cheminform. 2024, 16, 57., DOI 10.1186/s13321-024-00860-x, 어디에 썼는가 경로를 만든 도구다. 경로 수 상한을 푸는 설정과 풀림 판정이 이 구현을 따른다, 어디서 받았는가 https://pmc.ncbi.nlm.nih.gov/articles/PMC11112899/
- **참고문헌 2**: 서지 Ishida, S.; Terayama, K.; Kojima, R.; Takasu, K.; Okuno, Y. AI-Driven Synthetic Route Design Incorporated with Retrosynthesis Knowledge. J. Chem. Inf. Model. 2022, 62(6), 1357-1367., DOI 10.1021/acs.jcim.1c01074, 어디에 썼는가 경로를 고르는 방식을 여기서 가져왔다. 네 가지 지표를 두되 어느 것도 경로를 자르는 데 쓰지 않고 점수로만 쓴다, 어디서 받았는가 https://github.com/clinfo/ReTReK
- **참고문헌 3**: 서지 Hastedt, F.; Zhang, D.; del Rio Chanona, A. From Feasible to Practical: Pareto-Optimal Synthesis Planning. arXiv:2605.07521, 2026., 어디에 썼는가 축을 더해 하나의 점수로 만들지 않고 나란히 두는 방식을 여기서 가져왔다. 온도와 atom economy을 축으로 삼은 것도 같다. 심사를 거치지 않은 예고본이다, 어디서 받았는가 https://arxiv.org/abs/2605.07521
- **참고문헌 4**: 서지 Prat, D.; Wells, A.; Hayler, J.; Sneddon, H.; McElroy, C. R.; Abou-Shehada, S.; Dunn, P. J. CHEM21 selection guide of classical- and less classical-solvents. Green Chem. 2016, 18, 288-296., DOI 10.1039/C5GC01008J, 어디에 썼는가 용매 등급을 여기서 받았다. 우리가 내지 않고 이 지침이 정한 값을 찾아 썼다, 어디서 받았는가 https://doi.org/10.1039/C5GC01008J
- **참고문헌 5**: 서지 International Council for Harmonisation. Impurities: Guideline for Residual Solvents Q3C(R5). 2011., 어디에 썼는가 용매를 1급과 2급과 3급으로 가른 공식 분류를 여기서 받았다, 어디서 받았는가 https://www.pmda.go.jp/files/000215510.pdf
- **참고문헌 6**: 서지 Van Aken, K.; Strekowski, L.; Patiny, L. EcoScale, a semi-quantitative tool to select an organic preparation based on economical and ecological parameters. Beilstein J. Org. Chem. 2006, 2, 3., DOI 10.1186/1860-5397-2-3, 어디에 썼는가 온도 벌점표를 여기서 그대로 받았다. 온도 항목만 쓰고 전체 점수는 내지 않는다, 어디서 받았는가 https://www.beilstein-journals.org/bjoc/articles/2/3
- **참고문헌 7**: 서지 Trost, B. M. The Atom Economy - A Search for Synthetic Efficiency. Science 1991, 254, 1471-1477., DOI 10.1126/science.1962206, 어디에 썼는가 부산물 수를 보는 근거다. 부산물이 적은 것과 atom economy을 합성 효율의 기준으로 나란히 제시한 논문이다, 어디서 받았는가 doc2
- **참고문헌 8**: 서지 Szymkuc, S.; Gajewska, E. P.; Klucznik, T.; Molga, K.; Dittwald, P.; Startek, M.; Bajczyk, M.; Grzybowski, B. A. Computer-Assisted Synthetic Planning: The End of the Beginning. Angew. Chem. Int. Ed. 2016, 55, 5904-5937., DOI 10.1002/anie.201506101, 어디에 썼는가 한 반응에서 다른 자리가 함께 반응할 수 있다는 것을 점수로 다루는 방식의 근거다, 어디서 받았는가 doc2
- **참고문헌 9**: 서지 Badowski, T.; Molga, K.; Grzybowski, B. A. Selection of cost-effective yet chemically diverse pathways from the networks of computer-generated retrosynthetic plans. Chem. Sci. 2019, 10, 4640-4651., DOI 10.1039/c8sc05611k, 어디에 썼는가 경로의 비용을 재귀로 내는 방식이다. AiZynthFinder 의 RouteCostScorer 가 이것을 구현한다, 어디서 받았는가 https://pmc.ncbi.nlm.nih.gov/articles/PMC6495691
- **참고문헌 10**: 서지 Fromer, J. C.; Coley, C. W. An algorithmic framework for synthetic cost-aware decision making in molecular design. Nat. Comput. Sci. 2024, 4, 440-450., DOI 10.1038/s43588-024-00639-y, 어디에 썼는가 시약, 촉매와 용매의 값을 경로 비용에 넣는 문제가 아직 풀리지 않았다고 적은 자리다. 우리가 단가를 출발물질로만 낸 이유다, 어디서 받았는가 https://arxiv.org/abs/2311.02187
- **확인하지 못해 쓰지 않기로 한 것**: SPARROW 와 RetroScore 와 Gao 2021 과 Lai 의 다목적 탐색은 출판사 쪽이 열리지 않아 결정 규칙을 확인하지 못했다. 경로를 고르는 방식의 근거로 쓰지 않았다, ASKCOS 의 조건 추천 모듈은 개발자가 저장소에 논문을 밝혀 두지 않았다. 제목이 맞아 보이는 논문이 그 모듈을 설명한 것인지 확인되지 않아 저장소 주소로만 가리킨다, CLP 규정의 옛 위험 기호와 지금의 위험 문구를 잇는 공식 대응표를 받지 못했다. 그래서 EcoScale 의 안전 항목을 내지 않고 온도 항목만 썼다  <sub>experiment/refs/route_choice_precedent.json / 잰 방법 — 쪽을 열지 못했거나 서지를 확인하지 못해 뺐다</sub>

## 그림 목록

*캡션은 이 절의 문자열이 유일한 권위다. 보고서의 캡션은 여기와 글자 단위로 같아야 한다. 캡션에는 측정값이나 후보 이름을 넣지 않는다.*

- **fig1_candidates.png**: caption 대상 물질 5종의 구조와 크기, source_data scripts/candidates.json
- **fig6_funnel_concept.png**: caption 경로를 거르는 선별과 그 뒤에 비교하는 축, source_data scripts/make_funnel_figures.py
- **fig9_funnel_counts.png**: caption 선별마다 들어간 경로 수와 나온 경로 수, 그리고 남은 경로의 용매 등급, source_data experiment/route/funnel.json, experiment/route/solvent_routes.json
- **fig_regressor.png**: caption USPTO 수율 자료에서 알고리즘 7종의 R2와 MAE, source_data experiment/yield/drfp_uspto.json
- **fig5_status.png**: caption 탐색 반복 상한에 따라 찾은 경로 수, source_data experiment/*/raw/aizynth_ladder_*.json
- **fig_decision.png**: caption 물질 5종의 경로 15개가 갈린 자리, source_data experiment/recommendation/routes.json
- **fig_route_acetaminophen.png**: caption acetaminophen 에 제안한 경로의 반응식, source_data experiment/recommendation/routes.json, experiment/acetaminophen/raw/reactions.json
- **fig_route_celecoxib.png**: caption celecoxib 에 제안한 경로의 반응식, source_data experiment/recommendation/routes.json, experiment/celecoxib/raw/reactions.json
- **fig_route_imatinib.png**: caption imatinib 에 제안한 경로의 반응식, source_data experiment/recommendation/routes.json, experiment/imatinib/raw/reactions.json
- **fig_route_lapatinib.png**: caption lapatinib 에 제안한 경로의 반응식, source_data experiment/recommendation/routes.json, experiment/lapatinib/raw/reactions.json
- **fig_route_valsartan.png**: caption valsartan 에 제안한 경로의 반응식, source_data experiment/recommendation/routes.json, experiment/valsartan/raw/reactions.json
- **fig6_cost.png**: caption 제안한 경로에 쓰는 물질의 g당 단가와 후보별 단가 조회 결과, source_data experiment/cost/unit_prices.json, experiment/recommendation/routes.json
- **fig_mopac_bases.png**: caption MOPAC 으로 구한 염기 6종의 계산값과 실험 짝산 pKa, source_data experiment/bonus/mopac_bases.json
- **ds_distances.jpg**: caption Discovery Studio 로 본 반응 중심 둘레의 거리, source_data experiment/bonus/accessibility.json
