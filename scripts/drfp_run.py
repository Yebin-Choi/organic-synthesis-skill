"""DRFP + RandomForest 수율 예측. 학습 범위(AZ ELN) 안과 밖을 같은 모델로 돌린다.

DRFP는 어휘가 없는 해시 지문이므로 어떤 반응이든 인코딩된다.
그래서 '범위 밖'이 입력 거부로 드러나지 않는다 — 조용히 숫자가 나온다.
그 점이 Yield-BERT와 같고, 보고서에서 같이 다룬다.
"""
import argparse, gzip, json, pickle, glob
from pathlib import Path
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score, mean_absolute_error
from drfp import DrfpEncoder

P = argparse.ArgumentParser()
P.add_argument("--out", required=True)
P.add_argument("--split", type=int, default=0)
P.add_argument("--n-estimators", type=int, default=100)
a = P.parse_args()

# az-2048-3-true: 2048비트 폴딩, 반경 3, 고리 포함
N_FOLDED, RADIUS, RINGS = 2048, 3, True

with gzip.open("tools/drfp/data/az/az-2048-3-true.pkl.gz", "rb") as fh:
    data = pickle.load(fh)
split = data[a.split]
X_train = np.asarray(split["train"]["X"]); y_train = np.asarray(split["train"]["y"])
X_test = np.asarray(split["test"]["X"]); y_test = np.asarray(split["test"]["y"])

model = RandomForestRegressor(n_estimators=a.n_estimators, n_jobs=-1, random_state=42)
model.fit(X_train, y_train)
pred = model.predict(X_test)
mae = float(mean_absolute_error(y_test, pred)); r2 = float(r2_score(y_test, pred))

rxns, meta = [], []
for f in sorted(glob.glob("experiment/*/raw/reactions.json")):
    d = json.load(open(f, encoding="utf-8"))
    for r in d["reactions"]:
        rxns.append(r["reaction_smiles"]); meta.append(r)
fps = np.asarray(DrfpEncoder.encode(rxns, n_folded_length=N_FOLDED, radius=RADIUS, rings=RINGS))
ours = model.predict(fps)

rec = {"model": "drfp_randomforest_az_eln", "stage": "yield",
       "encoder": {"n_folded_length": N_FOLDED, "radius": RADIUS, "rings": RINGS},
       "regressor": {"type": "RandomForestRegressor", "n_estimators": a.n_estimators,
                     "n_jobs": -1, "random_state": 42},
       "split_used": a.split, "n_train": int(len(y_train)), "n_test": int(len(y_test)),
       "in_domain": {"mae": mae, "r2": r2,
                     "y_test_mean": float(y_test.mean()), "y_test_std": float(y_test.std(ddof=1)),
                     "pred_std": float(pred.std(ddof=1))},
       "status": "ok", "reportable": True, "attribution": "none",
       "our_routes": {"n": len(rxns),
                      "reportable": False, "attribution": "model",
                      "error_category": "out_of_training_distribution",
                      "error_message": ("AstraZeneca 사내 전자연구노트 반응 분포에서 학습됐다. DRFP는 어휘가 없어 어떤 반응도 "
                                        "인코딩되므로 범위 밖 입력이 거부되지 않는다. 숫자는 보고하지 않는다."),
                      "pred_mean": float(ours.mean()), "pred_std": float(ours.std(ddof=1)),
                      "rows": [{"candidate": m["candidate"], "route_rank": m["route_rank"],
                                "depth": m["depth"], "reaction_smiles": m["reaction_smiles"],
                                "yield_pred_percent": float(v)} for m, v in zip(meta, ours)]},
       "nonzero_bits": {"az_train_mean": float((X_train > 0).sum(axis=1).mean()),
                        "our_routes_mean": float((fps > 0).sum(axis=1).mean())}}
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print("학습범위 안 (AZ ELN split %d, 시험 %d건): MAE %.4f  R2 %.4f" % (a.split, len(y_test), mae, r2))
print("  실측 수율 표준편차 %.2f / 예측 표준편차 %.2f" % (y_test.std(ddof=1), pred.std(ddof=1)))
print("우리 반응 23건: 평균 %.2f  표준편차 %.2f  (reportable=False)" % (ours.mean(), ours.std(ddof=1)))
print("켜진 비트 평균: AZ 학습 %.1f vs 우리 반응 %.1f" % (rec["nonzero_bits"]["az_train_mean"], rec["nonzero_bits"]["our_routes_mean"]))
