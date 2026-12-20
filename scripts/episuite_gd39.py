"""EPI Suite 의 물성값을 OECD GD 39 의 흡입독성 판단에 넣어 본다.

GD 39 는 급성 흡입독성 시험을 설계할 때 포화 증기 농도를 먼저 따지라고 한다.
증기로 만들 수 있는 최대 농도가 분류 경계보다 낮으면 증기 시험으로는 그 경계에
닿을 수 없고, 분진이나 에어로졸로 시험해야 한다. 이 판단에 필요한 값이
증기압, 녹는점, 분자량이다.

증기압은 EPI Suite 가 들고 있는 값을 쓴다. GUI 를 거치지 않고 EPI Suite 의
데이터 파일에서 직접 읽는다. 파일은 NUL 로 필드를 가르고 레코드 앞에 두 바이트
표식이 붙는다.

포화 증기 농도는 이상기체로 환산한다.

    C [mg/L] = P [atm] * M [g/mol] / (R * T) * 1000,   R = 0.082057, T = 293.15 K

데이터베이스에 없는 후보는 없다고 적는다. 지어내지 않는다. 2008~2010년 자료라
그 뒤에 나온 약은 빠져 있고, 그 빠짐 자체가 도구의 적용 범위에 대한 결과다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import Descriptors

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "tools" / "episuite" / "app"
OUT = ROOT / "experiment" / "bonus"

# GHS 급성 흡입독성 구분 경계. 단위는 mg/L, 4시간 노출 기준이다.
GHS_VAPOUR = [(0.5, 1), (2.0, 2), (10.0, 3), (20.0, 4)]
GHS_DUST = [(0.05, 1), (0.5, 2), (1.0, 3), (5.0, 4)]
# 증기 시험으로 닿아야 하는 가장 바깥 경계
VAPOUR_LIMIT_MG_L = 20.0

R_L_ATM = 0.082057
T_K = 293.15  # 20 도. GD 39 가 상온 조건으로 쓰는 온도다.

# EPI_PHYS.DB 의 필드 차례
PHYS_FIELDS = [
    "CAS", "FORMULA", "MOLWT", "NAME", "WS", "WS_TEMP", "WS_TYPE", "WS_REF",
    "KOW", "KOW_TEMP", "KOW_TYPE", "KOW_REF", "VP", "VP_TEMP", "VP_TYPE",
    "VP_REF", "PKA", "PKA_TEMP", "PKA_TYPE", "PKA_REF", "HLC", "HLC_TEMP",
    "HLC_TYPE", "HLC_REF", "OH", "OH_TEMP", "OH_TYPE", "OH_REF", "BP_PRESS",
    "MP", "BP", "TYPE",
]
# EXP_MBVP.DB 의 필드 차례
MBVP_FIELDS = [
    "CASNO", "NAME", "EXP_MP", "EXP_BP", "EXP_BPPR", "EXP_VP", "EXP_VPTEMP",
    "EXP_VPTYPE", "EXP_VPREF", "TYPE",
]


def pad_cas(cas: str) -> str:
    head, mid, tail = cas.split("-")
    return f"{int(head):06d}-{mid}-{tail}"


def lookup(db: Path, fields: list[str], padded: str) -> dict | None:
    """NUL 로 가른 필드에서 CAS 로 레코드 하나를 찾는다."""
    if not db.is_file():
        return None
    parts = [f.decode("latin-1") for f in db.read_bytes().split(b"\x00")]
    for i, f in enumerate(parts):
        # 레코드 앞 두 바이트 표식 때문에 정확히 같지는 않다
        if f.endswith(padded) and len(f) <= len(padded) + 3:
            return dict(zip(fields, parts[i:i + len(fields)]))
    return None


def to_float(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def classify(conc: float | None, table) -> int | None:
    if conc is None:
        return None
    for bound, category in table:
        if conc <= bound:
            return category
    return None


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    candidates = json.loads((ROOT / "scripts" / "candidates.json")
                            .read_text(encoding="utf-8"))
    rows_in = candidates["candidates"] if isinstance(candidates, dict) else candidates

    rows = []
    for c in rows_in:
        cas = c.get("cas")
        mol = Chem.MolFromSmiles(c["smiles"])
        mw = round(Descriptors.MolWt(mol), 2)
        record = {
            "name_en": c.get("key") or c["chembl_id"],
            "name_ko": c.get("name_ko"),
            "chembl_id": c["chembl_id"],
            "cas": cas,
            "molecular_weight_rdkit": mw,
        }
        if not cas:
            record["found_in_epi_suite"] = False
            record["why"] = "CAS 번호가 후보 목록에 없다"
            rows.append(record)
            continue

        padded = pad_cas(cas)
        phys = lookup(APP / "EPI_PHYS.DB", PHYS_FIELDS, padded)
        mbvp = lookup(APP / "EXP_MBVP.DB", MBVP_FIELDS, padded)
        if phys is None and mbvp is None:
            record["found_in_epi_suite"] = False
            record["why"] = ("EPI Suite 가 들고 있는 물성 데이터베이스에 이 CAS 가 없다. "
                             "자료가 2008~2010년이라 그 뒤에 쓰인 약은 빠져 있다")
            rows.append(record)
            continue

        source = phys or {}
        mp = to_float(source.get("MP")) if phys else to_float(mbvp.get("EXP_MP"))
        bp = to_float(source.get("BP")) if phys else to_float(mbvp.get("EXP_BP"))
        vp = to_float(source.get("VP")) if phys else to_float(mbvp.get("EXP_VP"))
        vp_type = (source.get("VP_TYPE") if phys else mbvp.get("EXP_VPTYPE")) or ""
        vp_temp = (source.get("VP_TEMP") if phys else mbvp.get("EXP_VPTEMP")) or ""
        vp_ref = (source.get("VP_REF") if phys else mbvp.get("EXP_VPREF")) or ""

        svc = None
        if vp is not None:
            raw = vp / 760.0 * mw / (R_L_ATM * T_K) * 1000.0
            # 10의 -8 제곱 언저리까지 내려가므로 소수점 자리로 반올림하면 0 으로
            # 보인다. 유효숫자 세 자리로 남긴다.
            svc = float(f"{raw:.3g}")

        record.update({
            "found_in_epi_suite": True,
            "epi_suite_name": (source.get("NAME") if phys else mbvp.get("NAME")),
            "melting_point_c": mp,
            "boiling_point_c": bp,
            "vapour_pressure_mmhg": vp,
            "vapour_pressure_kind": "측정값" if vp_type.upper() == "EXP" else
                                    ("추정값" if vp_type.upper() == "EST" else vp_type),
            "vapour_pressure_temp_c": to_float(vp_temp),
            "vapour_pressure_reference": vp_ref,
            "physical_form_at_20c": (None if mp is None else
                                     ("고체" if mp > 20 else "액체")),
            "saturated_vapour_concentration_mg_per_l": svc,
            "svc_reaches_the_vapour_limit": (None if svc is None
                                             else svc >= VAPOUR_LIMIT_MG_L),
            "ghs_category_if_tested_as_vapour": classify(svc, GHS_VAPOUR),
            "gd39_route": (None if svc is None else (
                "증기로 시험할 수 있다" if svc >= VAPOUR_LIMIT_MG_L
                else "증기로는 분류 경계에 닿지 못한다. 분진이나 에어로졸로 시험해야 한다")),
        })
        rows.append(record)

    found = [r for r in rows if r.get("found_in_epi_suite")]
    dust_only = [r for r in found if r.get("svc_reaches_the_vapour_limit") is False]

    result = {
        "model": "EPI Suite 4.11 물성 데이터베이스 + OECD GD 39 판단 규칙",
        "stage": "bonus",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "question": "EPI Suite 의 물성값을 GD 39 에 넣으면 흡입독성 시험을 어느 쪽으로 해야 하는가",
        "rule_applied": (
            "포화 증기 농도 C = P*M/(R*T). P 는 EPI Suite 의 증기압, M 은 분자량, "
            f"T 는 {T_K} K. 이 값이 GHS 급성 흡입독성 증기 구분의 바깥 경계인 "
            f"{VAPOUR_LIMIT_MG_L} mg/L 에 닿는지로 시험 방식을 가른다"),
        "thresholds_mg_per_l": {"증기 구분 경계": [b for b, _ in GHS_VAPOUR],
                                "분진 구분 경계": [b for b, _ in GHS_DUST]},
        "how_values_were_read": (
            "EPI Suite 의 EPI_PHYS.DB 와 EXP_MBVP.DB 에서 CAS 로 직접 읽었다. "
            "GUI 를 거치지 않았다. MPBPWIN 의 추정값은 화면에서 단추를 눌러야 나오므로 "
            "쓰지 않았다"),
        "n_candidates": len(rows),
        "n_found_in_epi_suite": len(found),
        "n_missing_from_epi_suite": len(rows) - len(found),
        "coverage_note": (
            f"후보 {len(rows)}종 가운데 {len(found)}종만 EPI Suite 데이터베이스에 있다. "
            "없는 쪽은 자료가 만들어진 뒤에 쓰인 약이다"),
        "n_that_cannot_be_tested_as_vapour": len(dust_only),
        "rows": rows,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (OUT / "episuite_gd39.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    for r in rows:
        if r.get("found_in_epi_suite"):
            print(f"  {r['name_en']:15s} MP={r['melting_point_c']} "
                  f"VP={r['vapour_pressure_mmhg']} ({r['vapour_pressure_kind']}) "
                  f"SVC={r['saturated_vapour_concentration_mg_per_l']} mg/L "
                  f"-> {r['gd39_route']}")
        else:
            print(f"  {r['name_en']:15s} 데이터베이스에 없음")
    print(f"\n{len(found)}/{len(rows)} 종이 데이터베이스에 있다")
    print(OUT / "episuite_gd39.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
