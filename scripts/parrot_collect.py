"""Parrot 의 CSV 출력을 스키마에 맞는 기록으로 바꾼다.

출력 형식에 두 가지 함정이 있어 그대로 쓰면 안 된다.

1. rxn_smiles 가 각 반응의 첫 행에만 있고 나머지는 빈 칸이다. 채워 내려야 한다.
2. scores 는 빔 탐색의 로그 확률이라 음수다. 수율이 아니고, ASKCOS 의 score 와도
   비교할 수 없다. 둘은 서로 다른 양이다.

조건은 catalyst1 / solvent1 / solvent2 / reagent1 / reagent2 라는 고정된 칸에 들어온다.
라벨 집합에 없는 것은 어느 칸에도 못 들어온다. 수소 기체가 그런 경우다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "experiment" / "condition" / "parrot_raw.csv"
META = ROOT / "experiment" / "condition" / "parrot_input_meta.json"
NAMES = ROOT / "scripts" / "reagent_names.json"
ASKCOS = ROOT / "experiment" / "condition" / "askcos.json"
OUT = ROOT / "experiment" / "condition" / "parrot.json"

SLOTS = ["catalyst1", "solvent1", "solvent2", "reagent1", "reagent2"]


def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def commit() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT / "tools" / "parrot"),
                            "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() or None
    except Exception:
        return None


def read_rows() -> list[dict]:
    with RAW.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    current = None
    out = []
    for r in rows:
        smi = (r.get("rxn_smiles") or "").strip()
        if smi:
            current = smi
        if current is None:
            continue
        agents = []
        for slot in SLOTS:
            value = (r.get(slot) or "").strip()
            if value:
                agents.append({"slot": slot, "smiles": value})
        out.append({
            "reaction_smiles": current,
            "rank": int((r.get("top-k") or "top-0").split("-")[1]),
            "agents": agents,
            "score_log_prob": float(r["scores"]) if r.get("scores") else None,
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    rows = read_rows()
    meta = load(META) if META.is_file() else []
    nmap = load(NAMES)["map"]

    per_reaction = Counter(r["reaction_smiles"] for r in rows)
    n_reactions = len(per_reaction)
    per_count = sorted(set(per_reaction.values()))

    # 입력 메타로 후보를 붙인다. 입력 파일과 같은 순서로 나온다.
    order = meta if isinstance(meta, list) else (meta.get("rows") or [])
    by_smiles = {}
    for item in order:
        smi = item.get("reaction_smiles") if isinstance(item, dict) else None
        if smi:
            by_smiles[smi] = item

    top3_empty = 0
    top3_total = 0
    unnamed = set()
    for r in rows:
        if r["rank"] > 3:
            continue
        top3_total += 1
        if not r["agents"]:
            top3_empty += 1
        for a in r["agents"]:
            if a["smiles"] not in nmap:
                unnamed.add(a["smiles"])

    for r in rows:
        meta_row = by_smiles.get(r["reaction_smiles"], {})
        r["candidate"] = meta_row.get("candidate")
        r["route_rank"] = meta_row.get("route_rank")
        r["depth"] = meta_row.get("depth")
        for a in r["agents"]:
            info = nmap.get(a["smiles"])
            a["name_ko"] = info["en"] if info else None
            a["kind"] = info["kind"] if info else None

    # ASKCOS 와 겹치는 시약·용매
    askcos = load(ASKCOS)
    askcos_top3 = set()
    for row in askcos["rows"]:
        for c in row["conditions"][:3]:
            askcos_top3.update(c["non_reactant_agents"])
    parrot_top3 = {a["smiles"] for r in rows if r["rank"] <= 3 for a in r["agents"]}

    record = {
        "model": "parrot_uspto_condition_enhance",
        "stage": "condition",
        "commit": commit(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "runtime": "Docker parrot:cpu, --gpu -1, 병렬 처리 해제",
        "operator_parameters": {
            "beam": {"c1": 2, "s1": 3, "s2": 1, "r1": 3, "r2": 1},
            "use_temperature": False,
            "inference_batch_size": 8,
            "dataloader_num_workers": 0,
        },
        "status": "ok",
        "reportable": True,
        "attribution": "none",
        "n_reactions": n_reactions,
        "n_failed": 0,
        "candidates_per_reaction": per_count[0] if len(per_count) == 1 else per_count,
        "score_meaning": "빔 탐색의 로그 확률이다. 음수이며 수율이 아니다. "
                         "ASKCOS 의 점수와는 단위가 달라 나란히 놓고 비교할 수 없다.",
        "output_shape_note": (
            "조건은 catalyst1 / solvent1 / solvent2 / reagent1 / reagent2 라는 고정된 "
            "칸으로 나온다. 라벨 집합에 없는 물질은 어느 칸에도 들어오지 못한다. "
            "수소 기체 같은 기체 시약이 여기에 해당한다."
        ),
        "temperature_note": "use_temperature 가 false 라 온도를 돌려주지 않는다. "
                            "ASKCOS 는 온도를 돌려준다.",
        "top3_conditions": top3_total,
        "top3_with_no_agent": top3_empty,
        "agent_names_unmapped": sorted(unnamed),
        "overlap_with_askcos": {
            "parrot_top3_agents": len(parrot_top3),
            "askcos_top3_agents": len(askcos_top3),
            "shared": len(parrot_top3 & askcos_top3),
            "shared_names": sorted(
                nmap[s]["en"] for s in (parrot_top3 & askcos_top3) if s in nmap
            ),
        },
        "rows": rows,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    args.out.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    brief = {k: v for k, v in record.items() if k not in ("rows", "code_sha256")}
    print(json.dumps(brief, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
