"""단가를 모르는 출발물질의 판매가를 Enamine 상점에서 받아 온다.

사용자가 앞선 과제에서 만든 가격표(refs/prev_work/97f63daa/doc4.csv)가 Enamine 을
쓰고 용량과 가격과 재고를 같은 모양으로 적어 두었다. 여기서도 같은 판매처를 써서
표기를 맞춘다.

경로를 거르는 데 쓰지 않는다. 사용자가 단가는 마지막에 보여 주는 역할로만 두라고
정했다. 값을 찾은 것만 보이고 못 찾은 것은 못 찾았다고 적는다.

제품 주소는 우리가 지어내지 않는다. PubChem 의 판매처 항목이 물질마다 판매처와
제품 주소를 함께 주므로 그 주소를 그대로 연다. PubChem 자체는 가격을 주지 않는다.

받아 온 쪽에 부담을 주지 않도록 동시에 던지는 요청 수를 적게 두고 실패하면
쉬었다 다시 던진다.
"""
import argparse, csv, json, re, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
PUBCHEM_WORKERS = 5
STORE_WORKERS = 4

# "0.05 g - $19 - In stock - UA, EU, US, DE" 또는 "250 mg - $25 - ..."
OPT = re.compile(
    r">\s*([\d.]+)\s*(mg|g|kg)\s*-\s*\$([\d,.]+)\s*-\s*([^<]{0,60}?)\s*</option>",
    re.I)
TO_G = {"mg": 0.001, "g": 1.0, "kg": 1000.0}


def fetch(url, tries=3, as_json=False):
    for k in range(tries):
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=UA), timeout=45) as fh:
                raw = fh.read()
            return json.loads(raw) if as_json else raw.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < tries - 1:
                time.sleep(2.0 * (k + 1))
                continue
            return None
        except (urllib.error.URLError, OSError, ValueError):
            if k < tries - 1:
                time.sleep(1.5 * (k + 1))
                continue
            return None
    return None


def enamine_url(cid):
    d = fetch("https://pubchem.ncbi.nlm.nih.gov/rest/pug_view/categories/"
              f"compound/{cid}/JSON", as_json=True)
    if not d:
        return None, None
    try:
        cats = d["SourceCategories"]["Categories"]
    except (KeyError, TypeError):
        return None, None
    n = 0
    hit = None
    for c in cats:
        if c.get("Category") != "Chemical Vendors":
            continue
        n = len(c.get("Sources", []))
        for s in c["Sources"]:
            if s.get("SourceName", "").lower().startswith("enamine"):
                hit = (s.get("SourceRecordURL"), s.get("RegistryID"))
                break
    return hit, n


def parse_packs(html):
    out = []
    for size, unit, price, note in OPT.findall(html):
        try:
            grams = float(size) * TO_G[unit.lower()]
            usd = float(price.replace(",", ""))
        except ValueError:
            continue
        if grams <= 0:
            continue
        out.append({"용량": f"{size} {unit}", "그램": round(grams, 4),
                    "달러": usd, "1 g 당 달러": round(usd / grams, 2),
                    "재고": note.strip()})
    # 같은 용량이 여러 번 나오면 한 번만 둔다
    seen, uniq = set(), []
    for p in out:
        k = (p["용량"], p["달러"])
        if k not in seen:
            seen.add(k)
            uniq.append(p)
    return uniq


def one(row):
    cid = (row.get("cid") or "").strip()
    base = {"smiles": row.get("smiles"), "name_en": row.get("name_en"),
            "cas": row.get("cas"), "cid": cid or None}
    if not cid:
        return {**base, "상태": "CID 가 없어 판매처를 찾지 못했다"}
    hit, n_vendors = enamine_url(cid)
    base["PubChem 이 적은 판매처 수"] = n_vendors
    if not hit or not hit[0]:
        return {**base, "상태": "PubChem 의 판매처 목록에 Enamine 이 없다"}
    url, reg = hit
    base["Enamine 제품번호"] = reg
    base["제품 주소"] = url
    html = fetch(url)
    if not html:
        return {**base, "상태": "제품 쪽을 열지 못했다"}
    packs = parse_packs(html)
    if not packs:
        return {**base, "상태": "제품 쪽에 값이 적혀 있지 않다"}
    cheap = min(packs, key=lambda p: p["1 g 당 달러"])
    return {**base, "상태": "값을 받았다", "용량별 값": packs,
            "1 g 당 가장 싼 값 달러": cheap["1 g 당 달러"],
            "그 용량": cheap["용량"], "그 재고": cheap["재고"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "experiment" / "cost" / "enamine_prices.json"))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    rows = list(csv.DictReader(
        (ROOT / "experiment" / "cost" / "cost_targets_all.csv").open(encoding="utf-8-sig")))
    todo = [r for r in rows
            if (r.get("단가를 이미 아는가") or "").strip() in ("", "아니오", "False", "false")]
    if a.limit:
        todo = todo[:a.limit]

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=STORE_WORKERS) as ex:
        got = list(ex.map(one, todo))
    secs = round(time.time() - t0, 1)

    ok = [g for g in got if g["상태"] == "값을 받았다"]
    from collections import Counter
    rec = {
     "무엇을 한 것인가": "단가를 모르던 출발물질의 판매가를 Enamine 상점에서 받았다",
     "왜 Enamine 인가": ("사용자가 앞선 과제에서 만든 가격표가 Enamine 을 쓰고 용량과 "
                  "가격과 재고를 같은 모양으로 적어 두었다. 표기를 맞추려고 같은 "
                  "판매처를 썼다"),
     "제품 주소를 어디서 얻었는가": ("PubChem 의 판매처 항목이 물질마다 판매처와 제품 "
                       "주소를 함께 준다. 그 주소를 그대로 열었다. PubChem "
                       "자체는 가격을 주지 않는다"),
     "거르는 데 쓰는가": ("쓰지 않는다. 값을 찾은 것만 마지막에 보이고 못 찾은 것은 "
                 "못 찾았다고 적는다"),
     "받아 본 물질 수": len(todo),
     "값을 받은 물질 수": len(ok),
     "상태별 수": dict(Counter(g["상태"] for g in got)),
     "걸린 시간 초": secs,
     "조회일": time.strftime("%Y-%m-%d"),
     "물질": got,
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(todo)}종 가운데 값을 받은 것 {len(ok)}종, {secs}초")
    for k, v in rec["상태별 수"].items():
        print(f"  {k}: {v}")
    for g in sorted(ok, key=lambda x: x["1 g 당 가장 싼 값 달러"])[:8]:
        print(f'  ${g["1 g 당 가장 싼 값 달러"]:9.2f}/g  {g["그 용량"]:9s} '
              f'{(g.get("name_en") or "")[:34]}')


if __name__ == "__main__":
    main()
