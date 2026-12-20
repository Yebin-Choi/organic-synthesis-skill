"""조건 단계가 내놓은 용매에 CHEM21 용매 지침의 점수와 등급을 붙인다.

CHEM21 은 용매의 안전과 건강과 환경을 각각 1~10 으로 매기고(10 이 가장 위험하다)
최종 등급을 Recommended / Problematic / Hazardous / Highly hazardous 로 매긴다.
그 값을 우리가 계산하지 않는다. 개발자가 매긴 값을 CAS 번호로 찾아 쓴다.

처음에는 논문의 점수표를 PubChem 의 GHS 위험문구에 적용해 우리가 점수를 내려고
했는데, 맞출 수 있는 자리에서 틀렸다. 부속 자료의 ethanol 은 건강 3 인데 우리가 낸
값은 10 이었다. 출처가 다르기 때문이다. CHEM21 은 REACh 등록 자료를 쓰고 PubChem 이
주는 것은 ECHA 신고를 모아 놓은 집계라 신고자마다 다른 문구가 함께 실린다. 그래서
우리가 내지 않고 개발자가 낸 값을 그대로 쓴다.

조건 단계는 용매를 구조로 돌려주고 지침은 CAS 로 적혀 있다. CAS 를 우리가 구조로
옮기면 그 짝이 우리 것이 되므로 PubChem 에 CAS 를 물어 받은 구조로 짝짓는다.
"""
import argparse, csv, json, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "coursework-reference-check"}

# PubChem 은 초당 요청 수를 제한한다. 열 갈래로 던졌더니 요청이 조용히 실패해
# 자료가 비고 점수가 기본값으로 깔렸다. 더 던진다고 빨라지지 않는다.
PUBCHEM_WORKERS = 5


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    return Chem.MolToSmiles(m) if m else None


def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=UA), timeout=45) as fh:
                return json.loads(fh.read())
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < tries - 1:
                time.sleep(1.5 * (k + 1))
                continue
            return None
        except (urllib.error.URLError, OSError, ValueError):
            if k < tries - 1:
                time.sleep(1.0 * (k + 1))
                continue
            return None
    return None


def smiles_for_cas(cas):
    d = get("https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/"
            f"{urllib.parse.quote(cas, safe='')}/property/SMILES,CanonicalSMILES/JSON")
    try:
        props = d["PropertyTable"]["Properties"][0]
    except (TypeError, KeyError, IndexError):
        return None
    for k in ("SMILES", "CanonicalSMILES"):
        if props.get(k):
            return canon(props[k])
    return None


def condition_solvents():
    seen = {}
    with (ROOT / "experiment" / "condition" / "parrot_raw_all.csv").open(
            encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            for slot in ("solvent1", "solvent2"):
                v = (r.get(slot) or "").strip()
                if not v:
                    continue
                c = canon(v)
                if c:
                    seen[c] = seen.get(c, 0) + 1
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "solvent_chem21.json"))
    ap.add_argument("--workers", type=int, default=PUBCHEM_WORKERS)
    a = ap.parse_args()
    workers = max(1, min(a.workers, PUBCHEM_WORKERS))

    guide = json.loads((ROOT / "refs" / "chem21" / "chem21_guide.json")
                       .read_text(encoding="utf-8"))
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        smis = list(ex.map(smiles_for_cas, [g["CAS"] for g in guide["용매"]]))

    table, unresolved = {}, []
    for g, smi in zip(guide["용매"], smis):
        if smi:
            table.setdefault(smi, g)
        else:
            unresolved.append({"용매": g["용매"], "CAS": g["CAS"]})

    seen = condition_solvents()
    hits, misses = [], []
    for smi, n in sorted(seen.items(), key=lambda x: -x[1]):
        g = table.get(smi)
        if g:
            hits.append({"구조": smi, "나온 횟수": n, **g})
        else:
            misses.append({"구조": smi, "나온 횟수": n})
    secs = round(time.time() - t0, 1)

    rec = {
     "무엇을 한 것인가": "조건 단계가 내놓은 용매에 CHEM21 용매 지침의 점수와 등급을 붙였다",
     "서지": guide["서지"], "DOI": guide["DOI"],
     "어디서 옮겼는가": guide["어디서 옮겼는가"],
     "정정 공고": guide["정정 공고"],
     "점수의 뜻": guide["점수의 뜻"],
     "등급을 어떻게 정하는가": guide["등급을 어떻게 정하는가"],
     "등급의 뜻": guide["등급의 뜻"],
     "기본 등급과 최종 등급이 다른 까닭": guide["기본 등급과 최종 등급이 다른 까닭"],
     "우리가 점수를 내지 않은 까닭": (
       "처음에는 논문의 점수표를 PubChem 의 GHS 위험문구에 적용해 우리가 점수를 "
       "내려고 했는데 맞출 수 있는 자리에서 틀렸다. 부속 자료의 ethanol 은 건강 3 인데 "
       "우리가 낸 값은 10 이었다. CHEM21 은 REACh 등록 자료를 쓰고 PubChem 이 주는 "
       "것은 ECHA 신고 집계라 출처가 다르다. 그래서 개발자가 낸 값을 그대로 쓴다"),
     "짝짓는 법": ("지침은 CAS 로 적혀 있고 조건 단계는 구조로 돌려준다. CAS 를 우리가 "
              "구조로 옮기면 그 짝이 우리 것이 되므로 PubChem 에 물어 받은 구조로 짝지었다"),
     "지침 용매 가운데 구조를 받은 수": len(table),
     "구조를 받지 못한 용매": unresolved,
     "조건에 나온 서로 다른 용매 수": len(seen),
     "그 가운데 지침에 있는 용매": hits,
     "지침에 없는 용매": misses,
     "동시에 던진 요청 수": workers,
     "걸린 시간 초": secs,
    }
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"지침 {len(table)}/{len(guide['용매'])}종 구조 확보 | "
          f"조건 용매 {len(seen)}종 중 {len(hits)}종이 지침에 있다 | {secs}초")
    for h in hits:
        print(f'  {h["최종 등급"]:17s} S{h["안전"]:2d} H{h["건강"]:2d} E{h["환경"]:2d}  '
              f'{h["나온 횟수"]:5d}회  {h["용매"]}')
    if misses:
        print("  지침에 없음:", ", ".join(f'{m["구조"]}({m["나온 횟수"]})' for m in misses))


if __name__ == "__main__":
    main()
