"""Yield-BERT 추론. 학습 범위 안(Buchwald-Hartwig)과 밖(우리 경로)을 같은 코드로 돌린다.

토크나이저는 rxnfp의 SmilesTokenizer와 같은 원자 단위 정규식을 쓴다.
BertTokenizerFast로 읽으면 토큰 수가 달라져(실측 142 vs 203) 예측이 바뀐다.
rxnfp가 envs/yield에 없으므로 정규식과 체크포인트 vocab.txt로 직접 만든다.
"""
import argparse, json, re, sys
from pathlib import Path
import numpy as np, torch
from transformers import BertForSequenceClassification

CKPT = "tools/rxn_yields/trained_models/buchwald_hartwig/FullCV_01_split_2768/checkpoint-1730-epoch-10"
# FullCV_01 상위 2767행(ddof=1)에서 역추적한 정규화 상수. 폴더 이름의 2768이 아니라 2767이다.
MEAN, STD = 32.70961316731369, 27.16249916116750
MAXLEN = 300
SMI_REGEX = re.compile(
    r"(\[[^\]]+]|Br?|Cl?|N|O|S|P|F|I|b|c|n|o|s|p|\(|\)|\.|=|#|-|\+|\\\\|\/|:|~|@|\?|>>?|\*|\$|\%[0-9]{2}|[0-9])")

def load_vocab(path):
    toks = Path(path).read_text(encoding="utf-8").splitlines()
    return {t: i for i, t in enumerate(toks)}

def encode(rxn, vocab):
    pieces = [p for p in SMI_REGEX.findall(rxn) if p]
    ids = [vocab["[CLS]"]] + [vocab.get(p, vocab["[UNK]"]) for p in pieces] + [vocab["[SEP]"]]
    unknown = sum(1 for p in pieces if p not in vocab)
    truncated = len(ids) > MAXLEN
    ids = ids[:MAXLEN]
    return ids, unknown, len(pieces), truncated

def predict(rxns, model, vocab, batch=32):
    out = []
    for i in range(0, len(rxns), batch):
        chunk = rxns[i:i+batch]
        enc = [encode(r, vocab) for r in chunk]
        n = max(len(e[0]) for e in enc)
        ids = torch.zeros(len(chunk), n, dtype=torch.long)
        mask = torch.zeros(len(chunk), n, dtype=torch.long)
        for j, (e, *_rest) in enumerate(enc):
            ids[j, :len(e)] = torch.tensor(e); mask[j, :len(e)] = 1
        with torch.no_grad():
            logits = model(input_ids=ids, attention_mask=mask).logits.squeeze(-1)
        for j, r in enumerate(chunk):
            _, unk, ntok, trunc = enc[j]
            out.append({"reaction_smiles": r,
                        "yield_pred_percent": float(logits[j].item() * STD + MEAN),
                        "unknown_tokens": unk, "n_tokens": ntok, "truncated": trunc})
    return out

P = argparse.ArgumentParser()
P.add_argument("--mode", choices=["in_domain", "our_routes"], required=True)
P.add_argument("--out", required=True)
P.add_argument("--limit", type=int, default=0)
a = P.parse_args()

vocab = load_vocab(f"{CKPT}/vocab.txt")
model = BertForSequenceClassification.from_pretrained(CKPT, num_labels=1)
model.eval()

rec = {"model": "yieldbert_buchwald_hartwig_FullCV_01", "stage": "yield",
       "mode": a.mode, "max_seq_length": MAXLEN,
       "normalization": {"mean": MEAN, "std": STD, "train_rows": 2767, "ddof": 1},
       "checkpoint_eval": {"r2": 0.9485352411687722, "eval_loss": 0.052964638243585625},
       "status": None, "reportable": False, "attribution": None}

if a.mode == "in_domain":
    import pandas as pd
    from rdkit import Chem
    from rdkit.Chem import rdChemReactions
    sys.path.insert(0, "scripts")
    from bh_rxns import generate_buchwald_hartwig_rxns
    df = pd.read_excel("tools/rxn_yields/data/Buchwald-Hartwig/Dreher_and_Doyle_input_data.xlsx", sheet_name=0)
    test = df.iloc[2767:].reset_index(drop=True)      # FullCV_01의 학습은 상위 2767행
    if a.limit: test = test.iloc[:a.limit]
    rxns = generate_buchwald_hartwig_rxns(test)
    preds = predict(rxns, model, vocab)
    y_true = test["Output"].to_numpy(dtype=float)
    y_pred = np.array([p["yield_pred_percent"] for p in preds])
    mae = float(np.mean(np.abs(y_true - y_pred)))
    ss_res = float(np.sum((y_true - y_pred) ** 2)); ss_tot = float(np.sum((y_true - y_true.mean()) ** 2))
    rec.update({"n": len(preds), "mae": mae, "r2": 1 - ss_res / ss_tot,
                "status": "ok", "reportable": True, "attribution": "none",
                "rows": [{**p, "yield_true_percent": float(t)} for p, t in zip(preds, y_true)]})
else:
    import glob
    rxns, meta = [], []
    for f in sorted(glob.glob("experiment/*/raw/reactions.json")):
        d = json.load(open(f, encoding="utf-8"))
        for r in d["reactions"]:
            rxns.append(r["reaction_smiles"]); meta.append(r)
    preds = predict(rxns, model, vocab)
    rec.update({"n": len(preds),
                "status": "ok", "reportable": False, "attribution": "model",
                "error_category": "out_of_training_distribution",
                "error_message": ("이 체크포인트는 Buchwald-Hartwig 단일 반응군(아릴할라이드 + 메틸aniline, "
                                  "Pd 촉매 고정)에서 학습됐다. 우리 경로의 반응은 그 반응군이 아니므로 "
                                  "출력 숫자를 수율로 보고하지 않는다."),
                "rows": [{**p, "candidate": m["candidate"], "route_rank": m["route_rank"], "depth": m["depth"]}
                         for p, m in zip(preds, meta)]})

Path(a.out).parent.mkdir(parents=True, exist_ok=True)
Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"[{a.mode}] n={rec['n']} status={rec['status']} reportable={rec['reportable']}"
      + (f" MAE={rec['mae']:.3f} R2={rec['r2']:.4f}" if a.mode == "in_domain" else ""))
