#!/usr/bin/env bash
# 예산 사다리: 시도 횟수를 올려가며 같은 분자를 다시 돌린다.
# 10000은 이미 돌렸으므로 재사용한다.
set -u
cd "$(dirname "$0")/.." || exit 1
LOGDIR="$1"; mkdir -p "$LOGDIR"
PY="envs/aizynth/Scripts/python.exe"
CFG="C:/Users/User/DSWU/synthesis/models/aizynth/config.yml"
pids=()
while IFS=$'\t' read -r key smi; do
  [ -z "$key" ] && continue
  (
    for lim in 100 300 1000 3000; do
      "$PY" scripts/aizynth_run.py --key "$key" --smiles "$smi" --config "$CFG" \
        --out "results/$key/raw/aizynth_ladder_$lim.json" \
        --iteration-limit "$lim" --time-limit 3600 \
        >> "$LOGDIR/ladder_$key.log" 2>&1
    done
  ) &
  pids+=($!)
  echo "launched ladder $key pid $!"
done < <("$PY" -c "
import json
for c in json.load(open('scripts/candidates.json',encoding='utf-8')):
    print(c['key']+chr(9)+c['smiles'])
")
for p in "${pids[@]}"; do wait "$p"; done
echo "ladder done"
