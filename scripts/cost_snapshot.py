"""카탈로그 페이지에서 읽은 글을 그대로 스냅샷으로 저장한다.

가격을 CSV 에 바로 타이핑하지 않는 이유는 하나다. 그러면 "가격이 바뀌었다" 와
"내가 잘못 옮겼다" 를 나중에 구분할 수 없다. 원문을 먼저 저장하고, 거기서
기계가 숫자를 뽑게 하면 둘이 구분된다.

본문은 표준입력으로 받는다.

    python scripts/cost_snapshot.py --cas 108-24-7 --product sial/320102 \
        --url https://... < page.txt

제품이 아예 없을 때:

    python scripts/cost_snapshot.py --cas 456-41-7 --url <검색주소> --not-found \
        --note "검색 결과 0건"
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPS = ROOT / "experiment" / "extra" / "cost" / "snapshots"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cas", required=True)
    ap.add_argument("--product", default="", help="공급자 제품 번호 (브랜드/번호)")
    ap.add_argument("--url", required=True)
    ap.add_argument("--supplier", default="Sigma-Aldrich KR")
    ap.add_argument("--method", default="browser_capture",
                    help="어떻게 받았는지. 스크립트 조회가 막혀 브라우저로 읽었으면 browser_capture")
    ap.add_argument("--not-found", action="store_true",
                    help="그 CAS 로 파는 제품이 없다")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    # 윈도에서 sys.stdin 은 cp949 로 읽어 한글이 깨진다. 바이트로 받아 UTF-8 로 푼다.
    raw = "" if args.not_found else sys.stdin.buffer.read().decode("utf-8")
    slug = args.product.replace("/", "_") or "search"
    name = f"{args.cas}__{slug}.json"

    record = {
        "cas": args.cas,
        "supplier": args.supplier,
        "product_no": args.product,
        "url": args.url,
        "found": not args.not_found,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "method": args.method,
        "note": args.note,
        "raw_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "raw_chars": len(raw),
        "raw_text": raw,
        "snapshot_file": f"experiment/extra/cost/snapshots/{name}",
    }
    SNAPS.mkdir(parents=True, exist_ok=True)
    (SNAPS / name).write_text(json.dumps(record, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(f"experiment/extra/cost/snapshots/{name}  ({len(raw)}자)")


if __name__ == "__main__":
    main()
