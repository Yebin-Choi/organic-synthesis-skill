# -*- coding: utf-8 -*-
"""반응 중심 둘레의 빈 자리를 방향별로 잰다.

좌표는 MOPAC PM6 로 최적화한 acetaminophen 의 최종 구조이고, 반지름은 Bondi
1964 의 반데르발스 값이다. 반응 중심의 껍질에서 출발해 한 방향으로 나아가며
다른 원자의 껍질에 닿는 지점까지의 거리를 잰다. 10 Å 까지 가도 닿지 않으면
거기서 멈춘다.
"""
import json, math, re, sys
from pathlib import Path
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
ARC = ROOT / "experiment" / "extra" / "ds" / "acetaminophen_pka.arc"
OUT = ROOT / "experiment" / "bonus" / "accessibility.json"
CAP, STEP = 10.0, 0.02
RADII = {"H": 1.20, "C": 1.70, "N": 1.55, "O": 1.52}

lines = ARC.read_text(errors="ignore").splitlines()
i = next(k for k, l in enumerate(lines) if "FINAL GEOMETRY OBTAINED" in l)
num = r"(-?\d+\.\d+)\s*[+-]?\d*"
pat = re.compile(rf"^\s*([A-Z][a-z]?)\s+{num}\s+{num}\s+{num}\s*$")
els, xyz = [], []
for l in lines[i:]:
    m = pat.match(l)
    if m:
        els.append(m.group(1))
        xyz.append([float(m.group(j)) for j in (2, 3, 4)])
xyz = np.array(xyz)
rad = np.array([RADII[e] for e in els])

N = 2  # 아마이드 질소, 3번 원자
c, rc = xyz[N], rad[N]


def free(d):
    d = np.asarray(d, float)
    d = d / np.linalg.norm(d)
    t = 0.0
    while t < CAP:
        p = c + d * (rc + t)
        gap = np.linalg.norm(xyz - p, axis=1) - rad
        gap[N] = 1e9
        if gap.min() <= 0:
            return round(t, 2), False
        t += STEP
    return CAP, True


cen = xyz - xyz.mean(axis=0)
_, _, vt = np.linalg.svd(cen)
e1, e2, normal = vt[0], vt[1], vt[2] / np.linalg.norm(vt[2])

f_up, cap_up = free(normal)
f_dn, cap_dn = free(-normal)
in_plane = [free(math.cos(a) * e1 + math.sin(a) * e2)[0]
            for a in np.linspace(0, 2 * math.pi, 721, endpoint=False)]

near = []
for j, (e, r) in enumerate(zip(els, rad)):
    if j == N:
        continue
    dist = float(np.linalg.norm(xyz[j] - c))
    near.append({"atom_number": j + 1, "element": e,
                 "distance_A": round(dist, 2),
                 "gap_A": round(dist - rc - r, 2)})
near.sort(key=lambda x: x["distance_A"])

out = {
    "molecule": "acetaminophen",
    "reaction_center": {"atom_number": N + 1, "element": els[N],
                        "definition": "아마이드 질소. RDKit SMARTS [NX3;H1]([#6])C(=O)[#6] 로 찾았고 일치가 하나뿐이다",
                        "xyz_A": [round(v, 4) for v in xyz[N]]},
    "coordinate_file": "experiment/extra/ds/acetaminophen_pka.arc",
    "coordinate_block": "FINAL GEOMETRY OBTAINED (MOPAC v23.2.5, PM6)",
    "vdw_radii_A": RADII,
    "vdw_radii_source": "Bondi 1964, J. Phys. Chem. 68, 441",
    "cap_A": CAP,
    "step_A": STEP,
    "perpendicular_to_ring_plane": {
        "free_distance_A": f_up, "capped": cap_up,
        "other_face_free_distance_A": f_dn, "other_face_capped": cap_dn,
    },
    "within_ring_plane": {
        "directions_tested": len(in_plane),
        "max_free_distance_A": round(max(in_plane), 2),
        "median_free_distance_A": round(float(np.median(in_plane)), 2),
    },
    "neighbors_sorted_by_distance": near[:6],
    "viewer": "BIOVIA Discovery Studio 2025 Client",
    # 그림에 뜬 세 값이다. Discovery Studio 의 거리 모니터가 화면에 그린 숫자를
    # 그대로 옮겼고, 아래 computed_A 는 같은 좌표로 우리가 따로 잰 값이다.
    "distance_monitors": [
        {"from": "N3", "to": "O2", "무엇인가": "카보닐 산소", "ds_A": 2.306, "computed_A": 2.31},
        {"from": "N3", "to": "H", "무엇인가": "고리의 이웃 수소", "ds_A": 2.745, "computed_A": None},
        {"from": "N3", "to": "H", "무엇인가": "메틸 수소", "ds_A": 2.754, "computed_A": None},
    ],
}
OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("평면 수직:", f_up, "Å (상한에 걸림)" if cap_up else "Å")
print("평면 안 최대:", round(max(in_plane), 2), "Å / 방향", len(in_plane), "개")
print("가장 가까운 이웃:", near[:3])
print("썼다:", OUT)
