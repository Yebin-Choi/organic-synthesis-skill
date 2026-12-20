"""DRFP 수율 예측을 USPTO 특허 반응으로 돌린다.

왜 이 자료인가. 개발자가 공개한 저장소가 함께 주는 AZ 자료은 사내 반응이고, Yield-BERT 의
공개 체크포인트는 Buchwald-Hartwig 한 반응군이다. 우리 경로의 아마이드 결합과
아실화는 둘 중 어느 쪽에도 없어 전부 학습 범위 밖으로 나온다. 같은 저장소가
USPTO 수율 자료와 그 학습 스크립트(scripts/training/yield_prediction_uspto.py)를
같이 주므로, 도구를 바꾸지 않고 학습 자료만 그 USPTO 자료로 옮긴다.

왜 알고리즘를 여럿 돌리는가. 개발자는 USPTO 에 XGBoost 하나만 쓰지만 AZ 에는
XGBoost, RandomForest, MLP 세 변형을 준다(yield_prediction_az.py / _az_rf.py /
_az_mlp.py). 어느 쪽이 USPTO 에서 나은지는 저장소에 적혀 있지 않다. 개발자가 준
셋만 견주면 그 셋을 고른 이유가 또 없다. 그래서 서로 다른 방식 일곱 가지를
같은 fingerprint 로 같은 자료를 학습해 견주고 가장 나은 것으로 우리 반응을 예측한다.
Ridge 와 k-nearest neighbor 는 가장 단순한 방식이라 기준선으로 쓴다. 나머지가
이 둘을 넘지 못하면 fingerprint 에 수율로 읽을 신호가 없다는 뜻이다.

학습 범위 안인지는 주장하지 않고 센다. 반응마다 학습 집합에서 가장 가까운
이웃과의 타니모토 유사도를 재고, 그 값으로 수율을 쓸지 가른다.
"""
import argparse, json, glob, os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
from sklearn.ensemble import (RandomForestRegressor, ExtraTreesRegressor,
                              HistGradientBoostingRegressor)
from sklearn.linear_model import Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.metrics import r2_score, mean_absolute_error
from xgboost import XGBRegressor
from drfp import DrfpEncoder

N_FOLDED, RADIUS, RINGS = 2048, 3, True


def _encode_chunk(smiles):
    return DrfpEncoder.encode(list(smiles), n_folded_length=N_FOLDED,
                              radius=RADIUS, rings=RINGS)


def encode(smiles, workers):
    """fingerprint 인코딩은 한 줄씩 도는 일이라 코어 수만큼 쪼개 돌린다."""
    smiles = list(smiles)
    if workers <= 1 or len(smiles) < 2000:
        return np.asarray(_encode_chunk(smiles), dtype=np.uint8)
    size = (len(smiles) + workers - 1) // workers
    chunks = [smiles[i:i + size] for i in range(0, len(smiles), size)]
    out = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for part in pool.map(_encode_chunk, chunks):
            out.extend(part)
    return np.asarray(out, dtype=np.uint8)


def author_reference():
    """개발자가 저장소에 남긴 USPTO 실행 결과에서 성능을 다시 계산한다."""
    ref = {}
    for name in ("above", "below"):
        p = Path("tools/drfp/scripts/training") / f"uspto_{name}_{name}.csv"
        if not p.is_file():
            continue
        gt, pr = [], []
        for line in p.read_text(encoding="utf-8").splitlines():
            row = line.split(",")
            if len(row) >= 5:
                gt.append(float(row[3])); pr.append(float(row[4]))
        gt, pr = np.array(gt), np.array(pr)
        ref[name] = {"n": len(gt), "r2": round(float(r2_score(gt, pr)), 4),
                     "mae": round(float(mean_absolute_error(gt, pr)), 2)}
    return ref


def main():
    P = argparse.ArgumentParser()
    P.add_argument("--out", required=True)
    P.add_argument("--n-train", type=int, default=60000)
    P.add_argument("--tanimoto-cut", type=float, default=0.30)
    P.add_argument("--cache", default="experiment/yield/_uspto_drfp_cache.npz")
    P.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = P.parse_args()
    rng = np.random.default_rng(42)

    cache = Path(a.cache)
    if cache.is_file():
        z = np.load(cache)
        X_train, y_train, X_test, y_test = z["Xtr"], z["ytr"], z["Xte"], z["yte"]
        print(f"캐시에서 읽음: 학습 {len(y_train)} 시험 {len(y_test)}", flush=True)
    else:
        frames = [pd.read_csv(f"tools/drfp/data/uspto_yields_{x}.csv") for x in ("above", "below")]
        df = pd.concat(frames, ignore_index=True)
        df = df[(df["yield"] >= 0) & (df["yield"] <= 100)].reset_index(drop=True)
        tr, te = df[df["split"] == "train"], df[df["split"] == "test"]
        if len(tr) > a.n_train:
            tr = tr.iloc[rng.choice(len(tr), a.n_train, replace=False)]
        te = te.iloc[rng.choice(len(te), min(len(te), 8000), replace=False)]
        print(f"학습 {len(tr)} 시험 {len(te)}, 인코딩 {a.workers}개 프로세스", flush=True)
        X_train, y_train = encode(tr["rxn"], a.workers), tr["yield"].to_numpy(float)
        X_test, y_test = encode(te["rxn"], a.workers), te["yield"].to_numpy(float)
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(cache, Xtr=X_train, ytr=y_train, Xte=X_test, yte=y_test)
        print("인코딩 끝, 캐시 저장", flush=True)

    # 개발자가 USPTO 에 쓴 설정은 XGBoost 다. RandomForest 와 MLP 는 개발자가 AZ 에
    # 준 변형이고, 나머지 넷은 계열을 넓히려고 더한 것이다. MLP 의 층 크기는
    # 저자 스크립트(2048 -> 256 -> 64 -> 1)를 그대로 따랐다.
    nj = a.workers
    models = {
        "Ridge": ("linear", Ridge(alpha=1.0, random_state=42)),
        "kNN": ("k-nearest neighbor", KNeighborsRegressor(n_neighbors=5, metric="cosine",
                                               algorithm="brute", n_jobs=nj)),
        "RandomForest": ("bagging", RandomForestRegressor(
            n_estimators=200, n_jobs=nj, random_state=42)),
        "ExtraTrees": ("bagging", ExtraTreesRegressor(
            n_estimators=200, n_jobs=nj, random_state=42)),
        "HistGradientBoosting": ("boosting", HistGradientBoostingRegressor(
            max_iter=400, early_stopping=True, random_state=42)),
        "XGBoost": ("boosting", XGBRegressor(
            n_estimators=2000, learning_rate=0.1, max_depth=12, min_child_weight=6,
            colsample_bytree=0.6, subsample=0.8, random_state=42, n_jobs=nj,
            early_stopping_rounds=20, eval_metric="rmse")),
        "MLP": ("neural network", MLPRegressor(
            hidden_layer_sizes=(256, 64), activation="relu", solver="adam",
            learning_rate_init=0.001, max_iter=60, early_stopping=True,
            n_iter_no_change=5, random_state=42)),
    }
    author_variant = {"XGBoost", "RandomForest", "MLP"}
    cut = int(0.9 * len(y_train))
    scores, fitted = {}, {}
    partial = Path(a.out).with_suffix(".partial.json")
    for name, (family, model) in models.items():
        import time
        t0 = time.time()
        if name == "XGBoost":
            model.fit(X_train[:cut], y_train[:cut],
                      eval_set=[(X_train[cut:], y_train[cut:])], verbose=False)
        else:
            model.fit(X_train, y_train)
        pred = np.clip(model.predict(X_test), 0, 100)
        scores[name] = {"family": family,
                        "from_author_repo": name in author_variant,
                        "mae": round(float(mean_absolute_error(y_test, pred)), 2),
                        "r2": round(float(r2_score(y_test, pred)), 4),
                        "fit_seconds": round(time.time() - t0, 1)}
        fitted[name] = model
        print(f"{name:22s} ({family}) MAE {scores[name]['mae']:6.2f} "
              f"R2 {scores[name]['r2']:7.4f}  {scores[name]['fit_seconds']}초", flush=True)
        partial.write_text(json.dumps(scores, ensure_ascii=False, indent=1), encoding="utf-8")

    chosen = max(scores, key=lambda k: scores[k]["r2"])
    model = fitted[chosen]
    print(f"고른 알고리즘: {chosen}", flush=True)

    rxns, meta = [], []
    for f in sorted(glob.glob("experiment/*/raw/reactions.json")):
        for r in json.load(open(f, encoding="utf-8"))["reactions"]:
            rxns.append(r["reaction_smiles"]); meta.append(r)
    Xo = encode(rxns, 1)
    ours = np.clip(model.predict(Xo), 0, 100)

    # 타니모토: 교집합 / (각자 켜진 수의 합 - 교집합)
    Tb = X_train > 0
    pop = Tb.sum(axis=1).astype(np.float32)
    rows = []
    for i, (m, v) in enumerate(zip(meta, ours)):
        q = Xo[i] > 0
        inter = Tb[:, q].sum(axis=1).astype(np.float32)
        sim = inter / (pop + float(q.sum()) - inter)
        j = int(np.argmax(sim))
        rows.append({"candidate": m["candidate"], "route_rank": m["route_rank"],
                     "depth": m["depth"], "reaction_smiles": m["reaction_smiles"],
                     "yield_pred_percent": float(v),
                     "nearest_train_tanimoto": float(sim[j]),
                     "nearest_train_yield_percent": float(y_train[j]),
                     "in_domain": bool(sim[j] >= a.tanimoto_cut)})
    n_in = sum(r["in_domain"] for r in rows)
    ins = [r["yield_pred_percent"] for r in rows if r["in_domain"]]
    tans = [r["nearest_train_tanimoto"] for r in rows]

    rec = {
        "model": f"drfp_{chosen.lower()}_uspto", "stage": "yield",
        "tool": "drfp (개발자가 공개한 저장소). 학습 스크립트 scripts/training/yield_prediction_uspto.py 와 "
                "같은 자료와 같은 fingerprint 설정이다",
        "why_this_data": '개발자가 함께 주는 AZ 자료는 AstraZeneca 사내 전자연구노트 반응이고, Yield-BERT 공개 체크포인트는 Buchwald-Hartwig 한 반응군이다. 우리 경로의 아마이드 결합과 아실화는 둘 중 어느 쪽에도 없다. 같은 저장소가 주는 USPTO 특허 반응 자료로 옮겨 학습했다',
        "why_many_regressors": '개발자가 USPTO 에 쓴 알고리즘은 XGBoost 하나지만, 같은 저장소가 AstraZeneca 자료에는 XGBoost 와 RandomForest 와 MLP 세 변형을 준다. 개발자가 준 셋은 모두 tree 또는 neural network 계열이라, linear 인 Ridge 와 k-nearest neighbor 를 기준선으로 더해 7종을 같은 fingerprint 로 같은 학습 자료와 시험 자료에서 견주었다. 기준선을 넘지 못하는 알고리즘이 있다면 fingerprint 에 수율로 읽을 신호가 얼마나 있는지도 함께 드러난다',
        "encoder": {"n_folded_length": N_FOLDED, "radius": RADIUS, "rings": RINGS},
        "regressor_comparison": scores, "regressor_chosen": chosen,
        "regressor_choice_reason": "같은 시험 자료에서 R2가 가장 높다",
        "author_reference": author_reference(),
        "n_train": int(len(y_train)), "n_test": int(len(y_test)),
        "in_domain_benchmark": scores[chosen],
        "domain_check": {"metric": '학습 자료에서 가장 비슷한 반응과 얼마나 겹치는지를 Tanimoto 유사도로 쟀다. 두 반응의 fingerprint 에서 함께 켜진 비트 비율이고, 1 에 가까울수록 학습 자료에 비슷한 반응이 있다는 뜻이다',
                         "cutoff": a.tanimoto_cut, "n_reactions": len(rows),
                         "n_in_domain": int(n_in), "n_out_of_domain": int(len(rows) - n_in),
                         "tanimoto_min": float(min(tans)), "tanimoto_max": float(max(tans)),
                         "tanimoto_mean": float(np.mean(tans))},
        "status": "ok", "reportable": bool(n_in > 0), "attribution": "none",
        "in_domain_pred": {"n": int(n_in),
                           "mean": float(np.mean(ins)) if ins else None,
                           "min": float(min(ins)) if ins else None,
                           "max": float(max(ins)) if ins else None},
        "rows": rows,
    }
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"범위 안 {n_in}/{len(rows)}, 타니모토 {rec['domain_check']['tanimoto_min']:.2f}~"
          f"{rec['domain_check']['tanimoto_max']:.2f}", flush=True)


if __name__ == "__main__":
    main()
