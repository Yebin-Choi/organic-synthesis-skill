"""후보 분자의 CPK(공간채움) 그림을 그린다.

Discovery Studio 가 없으므로 RDKit 으로 3차원 좌표를 만들고 원자를 반데르발스
반지름의 원으로 그린다. 깊이 순으로 겹쳐 그리면 공간채움 모형과 같은 그림이 된다.
막대 모형은 결합을 보여주고 CPK 는 분자가 실제로 차지하는 부피를 보여준다.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties
from rdkit import Chem
from rdkit.Chem import AllChem

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiment" / "figures_bonus"
KO = FontProperties(fname="C:/Windows/Fonts/malgun.ttf")

# 반데르발스 반지름 (Å) 과 CPK 관습 색. Bondi 1964 값을 쓴다.
VDW = {"H": 1.20, "C": 1.70, "N": 1.55, "O": 1.52,
       "F": 1.47, "S": 1.80, "Cl": 1.75}
CPK = {"H": "#ffffff", "C": "#2b2b2b", "N": "#2f5fd0",
       "O": "#d62728", "F": "#3fbf7f", "S": "#e8c547", "Cl": "#3fbf7f"}


def embed(smiles: str):
    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    params = AllChem.ETKDGv3()
    params.randomSeed = 0xF00D          # 같은 그림이 다시 나오게 고정한다
    if AllChem.EmbedMolecule(mol, params) != 0:
        return None
    AllChem.MMFFOptimizeMolecule(mol, maxIters=2000)
    return mol


def principal_view(coords: np.ndarray) -> np.ndarray:
    """가장 넓게 퍼진 두 축을 화면으로 쓴다. 분자가 납작하게 보이지 않게 한다."""
    centered = coords - coords.mean(axis=0)
    _, _, vt = np.linalg.svd(centered, full_matrices=False)
    return centered @ vt.T          # 열 0,1 이 화면, 2 가 깊이


def draw(ax, mol, title: str, half_span: float | None = None) -> None:
    conf = mol.GetConformer()
    raw = np.array([list(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())])
    view = principal_view(raw)
    symbols = [a.GetSymbol() for a in mol.GetAtoms()]
    order = np.argsort(view[:, 2])      # 뒤에 있는 원자를 먼저 그린다
    for i in order:
        s = symbols[i]
        ax.add_patch(plt.Circle(
            (view[i, 0], view[i, 1]), VDW.get(s, 1.6),
            facecolor=CPK.get(s, "#b07aa1"),
            edgecolor="#1a1a1a", linewidth=0.5, zorder=float(view[i, 2]),
        ))
    # 패널마다 배율이 다르면 분자 크기를 견줄 수 없다. 가장 큰 분자에 맞춰
    # 모든 패널에 같은 눈금을 준다.
    cx, cy = view[:, 0].mean(), view[:, 1].mean()
    span = half_span if half_span else max(
        np.ptp(view[:, 0]), np.ptp(view[:, 1])) / 2 + 2.2
    ax.set_xlim(cx - span, cx + span)
    ax.set_ylim(cy - span, cy + span)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontproperties=KO, fontsize=11.5, pad=4)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cands = json.loads((ROOT / "scripts" / "candidates.json").read_text(encoding="utf-8"))
    rows = cands["candidates"] if isinstance(cands, dict) else cands

    mols = {c["key"]: embed(c["smiles"]) for c in rows}

    # 모든 패널에 쓸 공통 눈금을 먼저 구한다
    half_span = 0.0
    for mol in mols.values():
        if mol is None:
            continue
        conf = mol.GetConformer()
        raw = np.array([list(conf.GetAtomPosition(i))
                        for i in range(mol.GetNumAtoms())])
        view = principal_view(raw)
        half_span = max(half_span,
                        max(np.ptp(view[:, 0]), np.ptp(view[:, 1])) / 2 + 2.4)

    fig, axes = plt.subplots(1, len(rows), figsize=(3.2 * len(rows), 3.1))
    record = []
    for ax, c in zip(np.atleast_1d(axes), rows):
        mol = mols[c["key"]]
        if mol is None:
            ax.axis("off")
            record.append({"candidate": c["key"], "embedded": False})
            continue
        draw(ax, mol, f"{c['key']}\n({c['chembl_id']})", half_span)
        record.append({
            "candidate": c["key"], "chembl_id": c["chembl_id"],
            "embedded": True, "n_atoms_with_h": mol.GetNumAtoms(),
            "method": "ETKDGv3 + MMFF94 최적화", "seed": "0xF00D",
        })
    fig.suptitle("후보 분자의 공간채움(CPK) 모형", fontproperties=KO,
                 fontsize=14, y=0.985)
    fig.text(0.5, 0.045,
             f"다섯 패널의 배율이 같다. 한 변 {2 * half_span:.0f} Å. "
             "반지름은 반데르발스 반지름, 색은 CPK 관습을 따른다.",
             ha="center", fontproperties=KO, fontsize=10.5, color="#444444")
    fig.subplots_adjust(top=0.78, bottom=0.12, left=0.01, right=0.99, wspace=0.05)
    path = OUT / "fig_cpk_candidates.png"
    fig.savefig(path, dpi=300, facecolor="white")
    plt.close(fig)

    meta = {
        "panel_half_span_angstrom": round(half_span, 2),
        "figure": path.relative_to(ROOT).as_posix(),
        "note": "Discovery Studio 가 없어 RDKit 으로 3차원 좌표를 만들고 "
                "반데르발스 반지름의 원을 깊이 순으로 겹쳐 그렸다. "
                "색은 CPK 관습을 따르고 반지름은 Bondi 1964 값을 쓴다.",
        "vdw_radii_angstrom": VDW,
        "panel_span_angstrom": None,
        "rows": record,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (OUT / "cpk.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "code_sha256"},
                     ensure_ascii=False, indent=1))
    print("wrote", path, path.stat().st_size // 1024, "KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
