"""저장해 둔 카탈로그 페이지 원문에서 포장별 가격을 뽑아 `prices.csv` 를 만든다.

`experiment/extra/cost/prices.csv` 는 손으로 쓰는 파일이 아니다. 이 스크립트가 만든다.
원본은 `experiment/extra/cost/snapshots/*.json` 이고, 각 스냅샷은 그 페이지에서 읽은 글을
그대로 담는다. 숫자가 의심스러우면 스냅샷의 `raw_text` 를 열어 보면 된다.

가격을 못 찾은 물질은 행을 빼지 않는다. 가격 칸만 비우고 왜 비었는지 적는다.
행을 빼 버리면 "안 판다" 와 "아직 안 찾아봤다" 가 구분되지 않는다.

    python scripts/cost_parse_snapshots.py
"""

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPS = ROOT / "experiment" / "extra" / "cost" / "snapshots"
TARGETS = ROOT / "experiment" / "extra" / "cost" / "targets.csv"
OUT = ROOT / "experiment" / "extra" / "cost" / "prices.csv"

# 가격표가 시작하고 끝나는 자리. 이 바깥의 ₩ 는 추천 상품 가격이라 우리 것이 아니다.
# 페이지 판에 따라 가격표 머리글이 다르다. 먼저 걸리는 것을 쓴다.
TABLE_STARTS = ("사이즈/SKU", "크기 선택")
TABLE_START = TABLE_STARTS[0]
TABLE_END = "제품정보"

SIZE = re.compile(r"^(\d+(?:\.\d+)?)\s*(mg|g|kg|mL|L)$", re.I)
PACK_OF = re.compile(r"^(\d+)\s*x\s*(\d+(?:\.\d+)?)\s*(mg|g|kg|mL|L)$", re.I)
PRICE = re.compile(r"^₩([\d,]+)$")
# Millipore 는 크기 줄이 없고 SKU 뒤 네 자리가 포장량(g)이다. 예: 8510040025 → 25 g
MM_SKU = re.compile(r"^(\d{6})(\d{4})$")

TO_BASE = {"mg": ("g", 0.001), "g": ("g", 1.0), "kg": ("g", 1000.0),
           "ml": ("mL", 1.0), "l": ("mL", 1000.0)}


def normalise(value: float, unit: str) -> tuple[float, str]:
    base, factor = TO_BASE[unit.lower()]
    return round(value * factor, 4), base


def parse_table(raw: str) -> list[dict]:
    """원문에서 (포장량, 단위, 가격, 재고) 를 순서대로 뽑는다."""
    head = next((h for h in TABLE_STARTS if h in raw), None)
    if head is None:
        return []
    body = raw.split(head, 1)[1]
    body = body.split(TABLE_END, 1)[0]
    lines = [ln.strip() for ln in body.splitlines()]

    rows, pending, stock_text, size_source = [], None, [], "크기 줄"
    for line in lines:
        if not line:
            continue
        m = PACK_OF.match(line)
        if m:
            size, unit = normalise(float(m.group(1)) * float(m.group(2)), m.group(3))
            pending, stock_text, size_source = (size, unit), [], "크기 줄 (묶음 포장)"
            continue
        m = SIZE.match(line)
        if m:
            size, unit = normalise(float(m.group(1)), m.group(2))
            pending, stock_text, size_source = (size, unit), [], "크기 줄"
            continue
        m = MM_SKU.match(line.rstrip("\t"))
        if m and pending is None:
            pending = (float(int(m.group(2))), "g")
            stock_text, size_source = [], "SKU 접미사"
            continue
        m = PRICE.match(line)
        if m and pending is not None:
            joined = " ".join(stock_text)
            in_stock = ("재고 있음" in joined or "오늘 배송" in joined) \
                and "예상 입고일" not in joined
            rows.append({"pack_size": pending[0], "pack_unit": pending[1],
                         "price_krw": int(m.group(1).replace(",", "")),
                         "in_stock": "yes" if in_stock else "order",
                         "size_source": size_source,
                         "stock_text": joined[:60]})
            pending, stock_text = None, []
            continue
        if pending is not None:
            stock_text.append(line)
    return rows


# TCI 는 표 머리글이 "포장단위" 로 시작하고 한 줄이 탭으로 나뉜다.
# 첫 칸이 포장량, 둘째 칸이 가격, 셋째 칸이 당일출고 수량이다.
TCI_HEAD = "포장단위"
TCI_SIZE = re.compile(r"^(\d+(?:\.\d+)?)\s*(MG|G|KG|ML|L)$", re.I)


def parse_tci(raw: str) -> list[dict]:
    """TCI 한국 사이트의 포장별 가격표를 읽는다."""
    if TCI_HEAD not in raw:
        return []
    body = raw.split(TCI_HEAD, 1)[1]
    rows = []
    for line in body.splitlines():
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) < 3:
            continue
        m = TCI_SIZE.match(cells[0])
        price = PRICE.match(cells[1])
        if not (m and price):
            continue
        size, unit = normalise(float(m.group(1)), m.group(2))
        same_day = cells[2].strip()
        in_stock = same_day.isdigit() and int(same_day) > 0
        rows.append({"pack_size": size, "pack_unit": unit,
                     "price_krw": int(price.group(1).replace(",", "")),
                     "in_stock": "yes" if in_stock else "order",
                     "size_source": "포장단위 줄",
                     "stock_text": f"당일출고 {same_day}개"})
    return rows


def packs_of(snapshot: dict) -> list[dict]:
    """공급자마다 가격표 모양이 달라 해석기를 갈아 끼운다."""
    raw = snapshot["raw_text"]
    return parse_table(raw) or parse_tci(raw)


def main() -> None:
    with TARGETS.open(encoding="utf-8") as fh:
        targets = list(csv.DictReader(fh))

    snaps: dict[str, list[dict]] = {}
    for path in sorted(SNAPS.glob("*.json")):
        s = json.loads(path.read_text(encoding="utf-8"))
        snaps.setdefault(s["cas"], []).append(s)

    out_rows, found, absent, nosnap = [], 0, 0, 0
    for t in targets:
        cas = t["cas"]
        got = snaps.get(cas) or []
        if not got:
            nosnap += 1
            out_rows.append({
                "cas": cas, "name_en": t["name_en"], "role": t["role"],
                "status": "no_snapshot",
                "supplier": "", "product_no": "", "url": "",
                "pack_size": "", "pack_unit": "", "price_krw": "",
                "in_stock": "", "size_source": "", "fetched_at": "",
                "snapshot": "", "note": "스냅샷이 없다 — 아직 조회하지 않았다",
            })
            continue
        for s in got:
            if not s.get("found", True):
                absent += 1
                out_rows.append({
                    "cas": cas, "name_en": t["name_en"], "role": t["role"],
                    "status": "not_listed",
                    "supplier": s["supplier"], "product_no": "", "url": s["url"],
                    "pack_size": "", "pack_unit": "", "price_krw": "",
                    "in_stock": "none", "size_source": "",
                    "fetched_at": s["fetched_at"], "snapshot": s["snapshot_file"],
                    "note": s.get("note") or "카탈로그 검색 결과 없음",
                })
                continue
            packs = packs_of(s)
            if not packs:
                out_rows.append({
                    "cas": cas, "name_en": t["name_en"], "role": t["role"],
                    "status": "listed_no_price",
                    "supplier": s["supplier"], "product_no": s["product_no"],
                    "url": s["url"], "pack_size": "", "pack_unit": "",
                    "price_krw": "", "in_stock": "none", "size_source": "",
                    "fetched_at": s["fetched_at"], "snapshot": s["snapshot_file"],
                    "note": s.get("note") or "제품은 있으나 가격표가 비어 있다",
                })
                continue
            found += 1
            for p in packs:
                out_rows.append({
                    "cas": cas, "name_en": t["name_en"], "role": t["role"],
                    "status": "priced",
                    "supplier": s["supplier"], "product_no": s["product_no"],
                    "url": s["url"], "pack_size": p["pack_size"],
                    "pack_unit": p["pack_unit"], "price_krw": p["price_krw"],
                    "in_stock": p["in_stock"], "size_source": p["size_source"],
                    "fetched_at": s["fetched_at"], "snapshot": s["snapshot_file"],
                    "note": p["stock_text"],
                })

    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    priced = len({r["cas"] for r in out_rows if r["price_krw"]})
    print(f"{OUT.relative_to(ROOT)}: {len(out_rows)}행")
    print(f"  단가가 있는 물질 {priced}종 / 목록 {len(targets)}종")
    print(f"  가격표가 있는 제품 {found}건, 카탈로그에 없음 {absent}건, "
          f"스냅샷 없음 {nosnap}건")


if __name__ == "__main__":
    main()
