"""acetaminophen 아마이드 질소의 접근성 계산과 그림 (보고서 7절).

좌표   experiment/extra/ds/acetaminophen_pka.arc 의 FINAL GEOMETRY (MOPAC PM6 최적화)
결합   experiment/extra/ds/acetaminophen.mol (원자 순서가 .arc 와 같은지 원소로 확인)
출력   report/figures/fig_accessibility.png, experiment/bonus/accessibility.json

방법
1. RDKit SMARTS 로 아마이드 질소를 찾는다 (원자 번호를 짐작해 적지 않는다).
2. 질소에서 다른 모든 원자까지 거리를 재고, 두 원자의 반데르발스 반지름(Bondi 1964)
   합을 빼서 껍질 사이의 빈 틈(gap)을 구한다.
3. 질소를 중심으로 피보나치 격자로 구면 위 2000개 방향을 고르게 뿌린다.
   방향마다 질소 반데르발스 표면(반지름 1.55 A)에서 출발해 바깥으로 0.02 A 씩 걸으며,
   다른 원자의 반데르발스 껍질 안에 처음 들어가는 지점까지의 거리(자유 거리)를 잰다.
   10 A 까지 부딪히지 않으면 열린 방향으로 보고 10 A 로 자른다.
4. 자유 거리가 같은 방향이 많으므로(평면 분자의 위아래), 걷는 동안 가장 가까웠던
   껍질까지의 틈(회랑 폭)이 가장 넓은 방향을 가장 열린 방향으로 고른다.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d import proj3d  # noqa: F401
from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "experiment" / "extra" / "ds"
ARC = DS / "acetaminophen_pka.arc"
MOL = DS / "acetaminophen.mol"
OUT_FIG = ROOT / "report" / "figures" / "fig_accessibility.png"
OUT_JSON = ROOT / "experiment" / "bonus" / "accessibility.json"
# 300 이면 인쇄에 충분하다. 2000 은 그림 한 장을 1억 픽셀로 만들어
# 워드 파일을 10 MB 넘게 불렸다
DPI = 300

# Bondi (1964) J. Phys. Chem. 68, 441. 단위 A
VDW = {"H": 1.20, "C": 1.70, "N": 1.55, "O": 1.52}
N_DIR = 2000
STEP = 0.02
CAP = 10.0


def read_arc(path: Path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    start = next(i for i, l in enumerate(lines) if "FINAL GEOMETRY OBTAINED" in l)
    syms, xyz = [], []
    for l in lines[start + 4:]:  # 제목 3줄 뒤부터 좌표
        p = l.split()
        if len(p) < 7 or p[0] not in VDW:
            break
        syms.append(p[0])
        xyz.append([float(p[1]), float(p[3]), float(p[5])])
    return syms, np.array(xyz)


def fibonacci_sphere(n: int) -> np.ndarray:
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    th = np.pi * (1 + 5 ** 0.5) * i
    return np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], 1)


def main() -> None:
    syms, xyz = read_arc(ARC)
    mol = Chem.MolFromMolFile(str(MOL), removeHs=False)
    assert [a.GetSymbol() for a in mol.GetAtoms()] == syms, "원자 순서가 다르다"

    patt = Chem.MolFromSmarts("[NX3;H1]([#6])C(=O)[#6]")  # 아마이드 N
    hits = mol.GetSubstructMatches(patt)
    assert len(hits) == 1, hits
    n_idx = hits[0][0]
    n_pos = xyz[n_idx]
    r_n = VDW["N"]
    rad = np.array([VDW[s] for s in syms])
    others = [i for i in range(len(syms)) if i != n_idx]
    bonded = {nb.GetIdx() for nb in mol.GetAtomWithIdx(n_idx).GetNeighbors()}

    neigh = []
    for i in others:
        d = float(np.linalg.norm(xyz[i] - n_pos))
        neigh.append({"atom_number": i + 1, "element": syms[i],
                      "distance_A": round(d, 3),
                      "gap_A": round(float(d - r_n - rad[i]), 3),
                      "bonded": i in bonded})
    neigh.sort(key=lambda r: r["distance_A"])

    dirs = fibonacci_sphere(N_DIR)
    ts = np.arange(r_n, CAP + STEP, STEP)
    best = None
    res = []
    for d in dirs:
        pts = n_pos + ts[:, None] * d  # (T,3)
        dist = np.linalg.norm(pts[:, None, :] - xyz[others][None], axis=2)  # (T,M)
        clear = dist - rad[others][None]  # 껍질 바깥이면 양수
        min_clear = clear.min(axis=1)
        hit = np.where(min_clear <= 0)[0]
        free = (ts[hit[0]] - r_n) if len(hit) else CAP - r_n
        corridor = float(min_clear.min()) if not len(hit) else 0.0
        # 회랑 폭: 걷는 동안 가장 가까웠던 껍질까지의 틈
        score = (round(free, 2), float(min_clear.min()) if len(hit) == 0 else -1.0)
        if len(hit) == 0:
            tmin = int(np.argmin(min_clear))
            j = int(np.argmin(clear[tmin]))
            who = (others[j], float(min_clear[tmin]), float(ts[tmin]))
        else:
            j = int(np.argmin(clear[hit[0]]))
            who = (others[j], 0.0, float(ts[hit[0]]))
        res.append((score, d, free, who))
    best = max(res, key=lambda r: r[0])
    score, bd, free, (wj, wgap, wt) = best

    # 방향각: 질소 평면 법선(아마이드 평면)에 대한 기울기와 방위
    theta = float(np.degrees(np.arccos(np.clip(bd[2], -1, 1))))  # z 축(분자 평면 법선)에서 잰 극각
    azim = float(np.degrees(np.arctan2(bd[1], bd[0])))
    # 가장 가까운 이웃: 열린 방향 광선이 가장 좁게 지나는 껍질의 원자
    nn_d = float(np.linalg.norm(xyz[wj] - n_pos))
    ray_nearest_gap = wgap

    out = {
        "molecule": "acetaminophen",
        "reaction_center": {
            "atom_number": n_idx + 1, "element": "N",
            "definition": "amide nitrogen, found by RDKit SMARTS [NX3;H1]([#6])C(=O)[#6]",
            "xyz_A": [round(float(v), 4) for v in n_pos]},
        "coordinate_file": str(ARC.relative_to(ROOT)).replace("\\", "/"),
        "coordinate_block": "FINAL GEOMETRY OBTAINED (MOPAC v23.2.5, PM6)",
        "bond_topology_file": str(MOL.relative_to(ROOT)).replace("\\", "/"),
        "vdw_radii_A": {k: v for k, v in VDW.items()},
        "vdw_radii_source": "Bondi 1964, J. Phys. Chem. 68, 441",
        "neighbors_sorted_by_distance": neigh,
        "most_open_direction": {
            "unit_vector": [round(float(v), 4) for v in bd],
            "polar_angle_from_plane_normal_deg": round(theta, 1),
            "azimuth_in_plane_deg": round(azim, 1),
            "free_distance_A": round(float(free), 2),
            "free_distance_capped": bool(free >= CAP - r_n - 1e-6),
            "cap_A": CAP,
            "closest_shell_along_ray": {
                "atom_number": wj + 1, "element": syms[wj],
                "distance_from_N_A": round(nn_d, 3),
                "min_gap_along_ray_A": round(ray_nearest_gap, 3)},
        },
        "method": f"{N_DIR} Fibonacci-sphere directions, ray from N vdW surface, step {STEP} A",
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---------------------------------------------------------------- 그림
    plt.rcParams["savefig.bbox"] = "tight"
    col = {"H": "#d9d9d9", "C": "#555555", "N": "#2a5db0", "O": "#d62728"}
    fig = plt.figure(figsize=(6.6, 5.4))
    ax = fig.add_subplot(111, projection="3d")
    for b in mol.GetBonds():
        i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        ax.plot(*zip(xyz[i], xyz[j]), color="#444444", lw=1.8, zorder=1)
    for i, s in enumerate(syms):
        size = 340 if i == n_idx else (110 if s != "H" else 40)
        ax.scatter(*xyz[i], s=size, color=col[s], edgecolor="black",
                   linewidth=1.6 if i == n_idx else 0.5, depthshade=False, zorder=3)
    # 화살표: 가장 열린 방향 (자유 거리만큼, 최대 4 A 로 그린다)
    L = min(free, 4.0)
    tip = n_pos + bd * (r_n + L)
    ax.plot(*zip(n_pos, tip), color="#c0392b", lw=3, zorder=5)
    ax.scatter(*tip, marker="^", s=90, color="#c0392b", zorder=6, depthshade=False)
    ax.text(*(tip + bd * 0.4), f"most open direction\nfree path >= {free:.2f} Å",
            color="#c0392b", fontsize=8, ha="center")
    # 가장 가까운 이웃 원자와 거리 표시
    # 열린 방향 광선에 가장 가까운 이웃 원자(wj)를 쓴다
    k = wj
    ax.plot(*zip(n_pos, xyz[k]), color="#2a5db0", lw=2.2, ls=":", zorder=6)
    mid = (n_pos + xyz[k]) / 2
    ax.text(*(mid + np.array([0, 0, 1.1])), f"N-{syms[k]}{k + 1}: {nn_d:.2f} Å", color="#2a5db0", fontsize=8, ha="center")
    ax.text(*(n_pos + np.array([0, 0, -1.6])), "reaction center\n(amide N)",
            color="#2a5db0", fontsize=8, ha="center")
    # 열린 광선이 가장 좁게 지나는 이웃과의 틈
    ax.set_xlabel("x (Å)"); ax.set_ylabel("y (Å)"); ax.set_zlabel("z (Å)")
    ax.view_init(elev=8, azim=-80)
    ax.set_box_aspect((np.ptp(xyz[:, 0]), np.ptp(xyz[:, 1]), np.ptp(xyz[:, 0]) * 0.6))
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([0], [0], marker="o", ls="", color=col[e], mec="black", label=e)
                       for e in "CNOH"] +
              [Line2D([0], [0], color="#c0392b", lw=3, label="most open approach path"),
               Line2D([0], [0], color="#2a5db0", ls=":", label="neighbor closest to the path")],
              loc="upper right", fontsize=7)
    OUT_FIG.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_FIG, dpi=DPI)
    print("saved", OUT_FIG, OUT_JSON)
    print("N atom", n_idx + 1, "free", round(float(free), 2), "theta", round(theta, 1),
          "closest shell", syms[wj], wj + 1, round(nn_d, 3), "gap", round(ray_nearest_gap, 3))
    print("nearest:", neigh[:4])


if __name__ == "__main__":
    main()
