#!/usr/bin/env bash
# 5후보 동시 탐색. 선언 예산 10000 iter / 3600 s. 로그는 인자로 받은 디렉터리에.
set -u
cd "$(dirname "$0")/.." || exit 1
LOGDIR="$1"
PY="envs/aizynth/Scripts/python.exe"
CFG="C:/Users/User/DSWU/synthesis/models/aizynth/config.yml"
mkdir -p "$LOGDIR"
pids=()
while IFS=$'\t' read -r key smi; do
  [ -z "$key" ] && continue
  mkdir -p "results/$key/raw"
  "$PY" scripts/aizynth_run.py \
      --key "$key" --smiles "$smi" --config "$CFG" \
      --out "results/$key/raw/aizynth_run.json" \
      --iteration-limit 10000 --time-limit 3600 \
      > "$LOGDIR/aizynth_$key.log" 2>&1 &
  pids+=($!)
  echo "launched $key pid $!"
done < <("$PY" -c "
import json
for c in json.load(open('scripts/candidates.json',encoding='utf-8')):
    print(c['key']+chr(9)+c['smiles'])
")
echo "waiting for ${#pids[@]} processes"
fail=0
for p in "${pids[@]}"; do wait "$p" || fail=$((fail+1)); done
echo "all done, nonzero exits=$fail"
for f in results/*/raw/aizynth_run.json; do
  "$PY" -c "
import json,sys
d=json.load(open(sys.argv[1],encoding='utf-8'))
st=d.get('statistics') or {}
print(f\"{d['candidate']:14s} {str(d['status']):16s} attr={str(d['attribution']):20s} wall={d['wall_seconds']:8.1f}s solved={st.get('number_of_solved_routes')} routes={st.get('number_of_routes')} nodes={st.get('number_of_nodes')} budget_exhausted={d.get('budget_exhausted')}\")
" "$f"
done
