"""CHEM21 용매 지침의 부속 엑셀에서 고전 용매 53종의 점수와 등급을 뽑는다.

Prat 외, Green Chem. 2016, 18, 288-296 (DOI 10.1039/C5GC01008J) 의 Electronic
Supplementary Information. 본문 Table 7 이 그림으로 실려 글로 뽑을 수 없었는데,
같은 값이 이 엑셀의 Results 시트에 들어 있다.

점수는 안전과 건강과 환경을 각각 1~10 으로 매기고 10 이 가장 위험하다. 최종 등급은
세 점수를 더하지 않고 가장 엄한 항목이 정한다.

엑셀은 내려받은 자료라 건드리지 않고 경로로만 읽는다.
"""
import argparse, json, sys
from pathlib import Path

import openpyxl

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent


def clean(v):
    if v is None:
        return None
    s = str(v).replace("\xa0", " ").strip()
    return s or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", default=str(ROOT / "refs" / "chem21" / "chem21_esi.xlsx"))
    ap.add_argument("--out", default=str(ROOT / "refs" / "chem21" / "chem21_solvents.json"))
    a = ap.parse_args()

    ws = openpyxl.load_workbook(a.xlsx, data_only=True)["Results "]
    rows = [[clean(c) for c in r] for r in ws.iter_rows(values_only=True)]

    # 머리글 줄을 찾는다. CAS 와 Ranking 이 같은 줄에 있는 줄이다.
    head_i = next(i for i, r in enumerate(rows)
                  if any(c == "CAS" for c in r if c)
                  and any(c and c.startswith("Ranking") for c in r))
    head = rows[head_i]
    col = {}
    for j, c in enumerate(head):
        if not c:
            continue
        key = c.strip()
        if key == "CAS":
            col["CAS"] = j
        elif key.startswith("Safety"):
            col.setdefault("안전", j)
        elif key.startswith("Health"):
            col.setdefault("건강", j)
        elif key.startswith("Environment"):
            col.setdefault("환경", j)
        elif key.startswith("Ranking"):
            col["등급"] = j
    assert {"CAS", "안전", "건강", "환경", "등급"} <= set(col), f"열을 못 찾았다: {col}"

    # 이름 열은 머리글이 비어 있다. CAS 열 왼쪽에서 글자가 든 열을 고른다.
    name_j = next(j for j in range(col["CAS"] - 1, -1, -1)
                  if sum(1 for r in rows[head_i + 1:] if r[j]) > 20)

    out = []
    for r in rows[head_i + 1:]:
        name = r[name_j]
        if not name:
            continue
        def num(k):
            v = r[col[k]]
            try:
                return int(float(v))
            except (TypeError, ValueError):
                return None
        out.append({"용매": name, "CAS": r[col["CAS"]],
                    "안전": num("안전"), "건강": num("건강"), "환경": num("환경"),
                    "등급": r[col["등급"]]})

    rec = {
     "무엇인가": "CHEM21 용매 지침이 고전 용매 53종에 매긴 안전과 건강과 환경 점수와 최종 등급",
     "서지": ("Prat, D.; Wells, A.; Hayler, J.; Sneddon, H.; McElroy, C. R.; "
            "Abou-Shehada, S.; Dunn, P. J. CHEM21 selection guide of classical- and "
            "less classical-solvents. Green Chem. 2016, 18, 288-296."),
     "DOI": "10.1039/C5GC01008J",
     "어디서 왔는가": "위 논문의 부속자료(ESI) 엑셀, Results 시트. 본문 Table 7 과 같은 값이다",
     "이용 조건": "Open Access, CC BY-NC 3.0",
     "점수의 뜻": "안전과 건강과 환경을 각각 1~10 으로 매기고 10 이 가장 위험하다",
     "등급의 뜻": {
       "recommended": "먼저 시험해 볼 용매",
       "problematic": "실험실에서는 쓸 수 있으나 공장 규모로 올리려면 따로 조치가 필요하다",
       "hazardous": "규모를 올리기가 매우 어렵다. 공정 개발에서 바꾸는 것이 우선이다",
       "highly hazardous": "실험실에서도 피해야 한다"},
     "등급을 어떻게 정하는가": ("세 점수를 더하지 않는다. 더하면 큰 문제 하나가 묻힌다. "
                   "가장 엄한 항목이 등급을 정한다"),
     "짝짓는 열쇠": "CAS 번호. 이름도 함께 싣는다",
     "용매 수": len(out),
     "용매": out,
    }
    Path(a.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"용매 {len(out)}종")
    from collections import Counter
    for k, n in Counter(x["등급"] for x in out).most_common():
        print(f"  {k}: {n}")


if __name__ == "__main__":
    main()
