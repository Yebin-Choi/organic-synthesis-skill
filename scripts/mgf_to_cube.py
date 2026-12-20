"""MOPAC GRAPHF 가 남긴 .mgf 의 분자궤도를 Gaussian cube 로 옮긴다.

Discovery Studio Visualizer 는 .mgf 를 읽지 못하고 cube 격자는 읽는다.
cube 를 구조와 함께 열면 Structure > Surface > Add 의 'By grid' 가 켜지고,
거기서 궤도 등값면을 띄울 수 있다.

MOPAC 반경험 방법의 기저는 Slater 함수이다. 중원자는 2s 와 2p 네 개,
수소는 1s 한 개를 쓴다. 지수는 원자단위(1/bohr)이고 좌표는 Å 이므로
계산 전에 bohr 로 바꾼다.
"""
import argparse, math, numpy as np

A2B = 1.8897259886

def parse(path):
    L = open(path, encoding="utf-8").read().splitlines()
    n = int(L[0].split()[0])
    Z, xyz = [], []
    for i in range(1, n + 1):
        f = L[i].split()
        Z.append(int(f[0])); xyz.append([float(f[1]), float(f[2]), float(f[3])])
    zeta = [list(map(float, L[1 + n + i].split()))[:3] for i in range(n)]
    orbs, i = [], 1 + 2 * n
    while i < len(L):
        s = L[i].strip()
        if s.startswith("ORBITAL"):
            p = s.split()
            occ, label, ener = int(p[1]), p[2], float(p[3])
            co, i = [], i + 1
            while i < len(L) and not L[i].strip().startswith(("ORBITAL", "INVERSE")):
                row = L[i].replace("D", "E")
                co += [float(row[j:j + 15]) for j in range(0, len(row.rstrip()), 15)]
                i += 1
            orbs.append({"occ": occ, "label": label, "energy": ener,
                         "coef": np.array(co)})
        else:
            if s.startswith("INVERSE"): break
            i += 1
    return np.array(Z), np.array(xyz), zeta, orbs

def basis(Z, zeta):
    """기저함수 목록. (원자번호, 종류, 지수) 를 차례로 돌려준다."""
    out = []
    for a, (zs, zp, _zd) in enumerate(zeta):
        if zp > 0:
            out += [(a, "2s", zs), (a, "2px", zp), (a, "2py", zp), (a, "2pz", zp)]
        else:
            out.append((a, "1s", zs))
    return out

def cube(mgf, which, out, step=0.25, pad=6.0):
    Z, xyz, zeta, orbs = parse(mgf)
    bf = basis(Z, zeta)
    occ = [o for o in orbs if o["occ"] > 0]
    vir = [o for o in orbs if o["occ"] == 0]
    orb = occ[-1] if which == "HOMO" else vir[0]
    if len(orb["coef"]) != len(bf):
        raise SystemExit(f"계수 {len(orb['coef'])}개와 기저 {len(bf)}개가 맞지 않는다")

    R = xyz * A2B
    lo, hi = R.min(0) - pad * A2B, R.max(0) + pad * A2B
    d = step * A2B
    N = np.maximum(((hi - lo) / d).astype(int) + 1, 2)
    gx = lo[0] + d * np.arange(N[0])
    gy = lo[1] + d * np.arange(N[1])
    gz = lo[2] + d * np.arange(N[2])
    X, Y, Zg = np.meshgrid(gx, gy, gz, indexing="ij")

    val = np.zeros(X.shape)
    for c, (a, kind, z) in zip(orb["coef"], bf):
        if c == 0.0:
            continue
        dx, dy, dz = X - R[a, 0], Y - R[a, 1], Zg - R[a, 2]
        r = np.sqrt(dx * dx + dy * dy + dz * dz)
        e = np.exp(-z * r)
        if kind == "1s":
            phi = math.sqrt(z ** 3 / math.pi) * e
        elif kind == "2s":
            phi = math.sqrt(z ** 5 / (3 * math.pi)) * r * e
        else:
            q = {"2px": dx, "2py": dy, "2pz": dz}[kind]
            phi = math.sqrt(z ** 5 / math.pi) * q * e
        val += c * phi

    with open(out, "w", newline="\n", encoding="ascii") as f:
        f.write(f"MOPAC {which} {orb['label']} {orb['energy']:.4f} eV\n")
        f.write("grid for Discovery Studio Visualizer\n")
        f.write(f"{len(Z):5d}{lo[0]:12.6f}{lo[1]:12.6f}{lo[2]:12.6f}\n")
        for k in range(3):
            v = [0.0, 0.0, 0.0]; v[k] = d
            f.write(f"{N[k]:5d}{v[0]:12.6f}{v[1]:12.6f}{v[2]:12.6f}\n")
        for z_, p in zip(Z, R):
            f.write(f"{z_:5d}{float(z_):12.6f}{p[0]:12.6f}{p[1]:12.6f}{p[2]:12.6f}\n")
        flat = val.reshape(N[0] * N[1], N[2])
        for row in flat:
            for j in range(0, N[2], 6):
                f.write("".join(f"{v:13.5E}" for v in row[j:j + 6]) + "\n")
    print(f"{out}: {which} {orb['label']} {orb['energy']:.4f} eV, 격자 {N[0]}x{N[1]}x{N[2]}")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mgf", required=True)
    p.add_argument("--which", choices=["HOMO", "LUMO"], required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--step", type=float, default=0.25)
    p.add_argument("--pad", type=float, default=6.0)
    a = p.parse_args()
    cube(a.mgf, a.which, a.out, a.step, a.pad)
