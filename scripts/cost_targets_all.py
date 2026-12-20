"""관문 3 을 지난 경로의 출발물질을 모아 CAS 를 받아 둔다.

cost_targets.py 는 관문을 지난 경로의 잎만 다룬다. 전수 경로를 걸러 467개가 남았고
그 경로들의 서로 다른 출발물질이 215종이라, 단가를 조회하려면 먼저 215종의 CAS
가 있어야 한다. CAS 조회는 순위와 상관없이 미리 해 둘 수 있다.

215종을 사람이 다 조회할 수는 없다. 그래서 단가가 마지막 관문이고, 그 관문에는
앞선 축으로 추린 경로의 출발물질만 넣는다. 여기서 만드는 것은 그 조회를 하기
위한 짝 자료다.
"""
import argparse, csv, gzip, json, time
from pathlib import Path

from rdkit import Chem, RDLogger

from cost_targets import identify

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    return Chem.MolToSmiles(m) if m else None


def survivors():
    funnel = json.loads((ROOT / "experiment" / "route" / "funnel.json")
                        .read_text(encoding="utf-8"))
    keep = {c["물질"]: {r["경로"] for r in c["관문 3 까지 남은 경로의 차례"]}
            for c in funnel["물질별"]}
    out = {}
    for key in ORDER:
        for r in json.load(gzip.open(
                ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
                "rt", encoding="utf-8"))["routes"]:
            if r["route_id"] not in keep[key]:
                continue
            for smi in r["starting_materials"]:
                c = canon(smi)
                if c:
                    out.setdefault(c, set()).add(key)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "cost" / "cost_targets_all.csv"))
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()

    out = Path(a.out)
    known = {}
    if out.is_file() and not a.refresh:
        with out.open(encoding="utf-8") as fh:
            known = {r["smiles"]: r for r in csv.DictReader(fh)
                     if r.get("cas") or r.get("cas_source")}
    # 이미 값을 아는 것은 다시 묻지 않는다
    priced = json.loads((ROOT / "experiment" / "cost" / "cost.json")
                        .read_text(encoding="utf-8"))["unit_prices"]

    table = survivors()
    rows, asked = [], 0
    for smi, cands in sorted(table.items()):
        prev = known.get(smi)
        if prev:
            ident = {"cid": prev.get("cid") or None, "name": prev.get("name_en"),
                     "cas": prev.get("cas"), "cas_source": prev.get("cas_source")}
        else:
            ident = identify(smi)
            asked += 1
            time.sleep(0.3)
        cas = ident.get("cas") or ""
        rows.append({
            "smiles": smi, "candidates": " ".join(sorted(cands)),
            "cid": ident.get("cid") or "", "name_en": ident.get("name") or "",
            "cas": cas, "cas_source": ident.get("cas_source") or "",
            "단가를 이미 아는가": "예" if cas and cas in priced else "아니오",
        })
        if asked and asked % 25 == 0:
            print(f"  조회 {asked}건", flush=True)

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    no_cas = [r for r in rows if not r["cas"]]
    have = [r for r in rows if r["단가를 이미 아는가"] == "예"]
    print(f"출발물질 {len(rows)}종 | 새로 조회 {asked}건 | CAS 없음 {len(no_cas)}종 "
          f"| 단가 이미 있음 {len(have)}종")


if __name__ == "__main__":
    main()
