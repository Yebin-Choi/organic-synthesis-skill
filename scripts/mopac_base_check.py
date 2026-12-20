"""추천된 염기가 그 반응에 쓸 만한 세기인지 PM6 + COSMO 로 재 본다.

ASKCOS 와 Parrot 은 염기를 이름으로만 돌려준다. 그 염기가 실제로 그 자리에
맞는 세기인지는 말해 주지 않는다. 여기서는 양자화학 계산으로 염기 세기를
순위로 매기고, 실험으로 알려진 짝산 pKa 순서와 맞는지 확인한다.

재는 값은 용액 상태의 양성자 친화도다.

    D = ΔHf(B) - ΔHf(BH+)

양성자 자체의 에너지는 모든 염기에 똑같이 들어가므로 순위를 내는 데는
빠져도 된다. D 가 클수록 센 염기다.

절대 pKa 를 내놓지 않는다. PM6 는 그만한 정확도가 없다. 순위만 쓴다.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import AllChem

ROOT = Path(__file__).resolve().parents[1]
MOPAC = ROOT / "tools" / "mopac" / "mopac-23.2.5-win" / "bin" / "mopac.exe"
OUT = ROOT / "experiment" / "bonus"

# 짝산 pKa 는 수용액 실험값이다. 계산 결과를 견줄 기준으로만 쓴다.
# 앞의 셋은 ASKCOS·Parrot 이 우리 반응에 실제로 추천한 염기다.
BASES = [
    {"ko": "트라이에틸아민", "en": "triethylamine",
     "smiles": "CCN(CC)CC", "pka_conj_acid": 10.75, "recommended": True},
    {"ko": "다이아이소프로필에틸아민", "en": "N,N-diisopropylethylamine",
     "smiles": "CCN(C(C)C)C(C)C", "pka_conj_acid": 11.4, "recommended": True},
    {"ko": "pyridine", "en": "pyridine",
     "smiles": "c1ccncc1", "pka_conj_acid": 5.23, "recommended": True},
    {"ko": "피페리딘", "en": "piperidine",
     "smiles": "C1CCNCC1", "pka_conj_acid": 11.12, "recommended": False},
    {"ko": "N-메틸모르폴린", "en": "N-methylmorpholine",
     "smiles": "CN1CCOCC1", "pka_conj_acid": 7.38, "recommended": False},
    {"ko": "aniline", "en": "aniline",
     "smiles": "Nc1ccccc1", "pka_conj_acid": 4.61, "recommended": False},
]

HEAT = re.compile(r"FINAL HEAT OF FORMATION\s*=\s*(-?\d+\.\d+)\s*KCAL/MOL")


def protonate(smiles: str) -> str | None:
    """가장 염기성인 질소에 양성자를 붙인다."""
    mol = Chem.MolFromSmiles(smiles)
    target = None
    for atom in mol.GetAtoms():
        if atom.GetSymbol() != "N" or atom.GetFormalCharge():
            continue
        if atom.GetTotalNumHs() + atom.GetDegree() >= 4:
            continue
        # sp3 질소가 방향족 질소보다 세다. 둘 다 있으면 sp3 을 고른다.
        if target is None or (target.GetIsAromatic() and not atom.GetIsAromatic()):
            target = atom
    if target is None:
        return None
    target.SetFormalCharge(1)
    target.SetNumExplicitHs(target.GetTotalNumHs() + 1)
    target.SetNoImplicit(True)
    Chem.SanitizeMol(mol)
    return Chem.MolToSmiles(mol)


def to_xyz(smiles: str) -> list[tuple[str, float, float, float]] | None:
    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    params = AllChem.ETKDGv3()
    params.randomSeed = 20261214
    if AllChem.EmbedMolecule(mol, params) != 0:
        return None
    AllChem.MMFFOptimizeMolecule(mol, maxIters=5000)
    conf = mol.GetConformer()
    return [(a.GetSymbol(), *conf.GetAtomPosition(a.GetIdx()))
            for a in mol.GetAtoms()]


def run_mopac(atoms, charge: int, tag: str, workdir: Path) -> dict:
    """PM6 + COSMO(물) 로 구조를 최적화하고 생성 엔탈피를 돌려준다."""
    job = workdir / f"{tag}.mop"
    body = "\n".join(f"{s:2s} {x:12.5f} 1 {y:12.5f} 1 {z:12.5f} 1"
                     for s, x, y, z in atoms)
    job.write_text(
        f"PM6 EPS=78.4 CHARGE={charge} PRECISE\n"
        f"{tag}\n\n{body}\n", encoding="ascii", newline="\n")
    proc = subprocess.run([str(MOPAC), job.name], cwd=workdir,
                          capture_output=True, text=True, timeout=900)
    out = (workdir / f"{tag}.out")
    text = out.read_text(encoding="latin-1") if out.is_file() else ""
    m = HEAT.search(text)
    return {
        "heat_kcal": float(m.group(1)) if m else None,
        "exit": proc.returncode,
        "ended_normally": "ended normally" in text,
        "n_atoms": len(atoms),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="mopac_base_"))
    rows = []
    try:
        for b in BASES:
            prot = protonate(b["smiles"])
            neutral, cation = to_xyz(b["smiles"]), to_xyz(prot) if prot else None
            if neutral is None or cation is None:
                rows.append({**b, "status": "구조 생성 실패"})
                continue
            tag = b["en"].replace(",", "").replace(" ", "_").replace("-", "_")
            free = run_mopac(neutral, 0, f"{tag}_B", work)
            prot_r = run_mopac(cation, 1, f"{tag}_BH", work)
            d = (None if free["heat_kcal"] is None or prot_r["heat_kcal"] is None
                 else round(free["heat_kcal"] - prot_r["heat_kcal"], 2))
            rows.append({
                "ko": b["ko"], "en": b["en"], "smiles": b["smiles"],
                "protonated_smiles": prot,
                "pka_conj_acid": b["pka_conj_acid"],
                "recommended_by_models": b["recommended"],
                "heat_neutral_kcal": free["heat_kcal"],
                "heat_cation_kcal": prot_r["heat_kcal"],
                "proton_affinity_proxy": d,
                "status": "ok" if d is not None else "계산 실패",
                "mopac": {"neutral": free, "cation": prot_r},
            })
            print(f"  {b['ko']:14s} D={d}  pKaH={b['pka_conj_acid']}", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    good = [r for r in rows if r.get("proton_affinity_proxy") is not None]
    # 순위가 실험값과 맞는지만 본다. 절대값은 쓰지 않는다.
    by_calc = [r["en"] for r in sorted(good, key=lambda r: -r["proton_affinity_proxy"])]
    by_exp = [r["en"] for r in sorted(good, key=lambda r: -r["pka_conj_acid"])]
    n = len(good)
    concordant = sum(
        1
        for i in range(n) for j in range(i + 1, n)
        if ((good[i]["proton_affinity_proxy"] - good[j]["proton_affinity_proxy"]) *
            (good[i]["pka_conj_acid"] - good[j]["pka_conj_acid"])) > 0
    )
    pairs = n * (n - 1) // 2

    record = {
        "model": "MOPAC PM6 + COSMO(EPS=78.4)",
        "stage": "bonus",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "mopac_version": "23.2.5",
        "question": "조건 모델이 추천한 염기가 쓸 만한 세기인지 계산으로 확인할 수 있는가",
        "quantity": "D = ΔHf(B) - ΔHf(BH+), 단위 kcal/mol. 클수록 센 염기다. "
                    "양성자 자체의 에너지는 모든 염기에 같게 들어가므로 뺐다",
        "absolute_pka_reported": False,
        "why_not": "PM6 는 절대 pKa 를 낼 정확도가 없다. 순위만 쓴다",
        "n_bases": n,
        "rank_by_calculation": by_calc,
        "rank_by_experiment": by_exp,
        "concordant_pairs": concordant,
        "total_pairs": pairs,
        "rank_agreement": round(concordant / pairs, 3) if pairs else None,
        "rows": rows,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (OUT / "mopac_bases.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in record.items()
                      if k not in ("rows", "code_sha256")},
                     ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
