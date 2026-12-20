"""MOPAC GRAPHF 결과(.mgf)의 분자궤도를 Insight II 격자(.grd)와 짝 구조(.pdb)로 낸다.

Discovery Studio Visualizer 가 읽는 격자 형식은 Gaussian cube 가 아니라
Insight II .grd 이다(설치 문서 supported_files_grd.htm). 격자 좌표는
간격 h 의 정수배로 두어 x_i = h*i 가 되게 한다. 그래야 명세의
x = a * (i / (xend - xstart)) 와 분자 좌표계가 그대로 맞는다.

.mgf 의 좌표는 PM7 이 최적화한 구조이므로 입력 SDF 와 다르다.
격자와 분자가 어긋나지 않도록 구조도 .mgf 에서 꺼내 쓴다.
"""
import argparse, math, numpy as np

SYM = {1: "H", 6: "C", 7: "N", 8: "O", 9: "F", 15: "P", 16: "S", 17: "Cl", 35: "Br"}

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
        if s.startswith("INVERSE"): break
        if s.startswith("ORBITAL"):
            p = s.split(); occ, label, ener = int(p[1]), p[2], float(p[3])
            co, i = [], i + 1
            while i < len(L) and not L[i].strip().startswith(("ORBITAL", "INVERSE")):
                row = L[i].replace("D", "E")
                co += [float(row[j:j + 15]) for j in range(0, len(row.rstrip()), 15)]
                i += 1
            orbs.append({"occ": occ, "label": label, "energy": ener, "coef": np.array(co)})
        else:
            i += 1
    return np.array(Z), np.array(xyz), zeta, orbs

def basis(zeta):
    out = []
    for a, (zs, zp, _zd) in enumerate(zeta):
        if zp > 0:
            out += [(a, "2s", zs), (a, "2px", zp), (a, "2py", zp), (a, "2pz", zp)]
        else:
            out.append((a, "1s", zs))
    return out

def write_pdb(Z, xyz, path):
    cnt, lines = {}, []
    for i, (z, p) in enumerate(zip(Z, xyz), 1):
        el = SYM.get(int(z), "X"); cnt[el] = cnt.get(el, 0) + 1
        lines.append(f"HETATM{i:5d} {el}{cnt[el]:<3}LIG A   1    "
                     f"{p[0]:8.3f}{p[1]:8.3f}{p[2]:8.3f}  1.00  0.00          {el:>2}")
    lines.append("END")
    open(path, "w", newline="\n", encoding="ascii").write("\n".join(lines) + "\n")

def run(mgf, which, stem, h=0.2, pad=5.0):
    A2B = 1.8897259886
    Z, xyz, zeta, orbs = parse(mgf)
    bf = basis(zeta)
    occ = [o for o in orbs if o["occ"] > 0]
    vir = [o for o in orbs if o["occ"] == 0]
    orb = occ[-1] if which == "HOMO" else vir[0]
    if len(orb["coef"]) != len(bf):
        raise SystemExit(f"계수 {len(orb['coef'])}개와 기저 {len(bf)}개가 맞지 않는다")

    i0 = np.floor((xyz.min(0) - pad) / h).astype(int)
    i1 = np.ceil((xyz.max(0) + pad) / h).astype(int)
    n = i1 - i0                                   # 방향별 구간 수
    gx, gy, gz = (h * np.arange(i0[k], i1[k] + 1) for k in range(3))
    X, Y, G = np.meshgrid(gx, gy, gz, indexing="ij")

    val = np.zeros(X.shape)
    R = xyz * A2B                                  # 지수는 원자단위이므로 bohr 로
    for c, (a, kind, z) in zip(orb["coef"], bf):
        if c == 0.0: continue
        dx, dy, dz = X * A2B - R[a, 0], Y * A2B - R[a, 1], G * A2B - R[a, 2]
        r = np.sqrt(dx * dx + dy * dy + dz * dz)
        e = np.exp(-z * r)
        if kind == "1s":   phi = math.sqrt(z ** 3 / math.pi) * e
        elif kind == "2s": phi = math.sqrt(z ** 5 / (3 * math.pi)) * r * e
        else:
            q = {"2px": dx, "2py": dy, "2pz": dz}[kind]
            phi = math.sqrt(z ** 5 / math.pi) * q * e
        val += c * phi

    grd = f"{stem}.grd"
    with open(grd, "w", newline="\n", encoding="ascii") as f:
        f.write(f"MOPAC {which} {orb['label']} {orb['energy']:.4f} eV\n")
        f.write("(6E13.5)\n")
        f.write(f"{h*n[0]:.6f} {h*n[1]:.6f} {h*n[2]:.6f} 90.000000 90.000000 90.000000\n")
        f.write(f"{n[0]} {n[1]} {n[2]}\n")
        f.write(f"1 {i0[0]} {i1[0]} {i0[1]} {i1[1]} {i0[2]} {i1[2]}\n")
        # x 가 가장 빨리 변한다: z 바깥, y 가운데, x 안쪽
        seq = np.transpose(val, (2, 1, 0)).ravel()
        for j in range(0, seq.size, 6):
            f.write("".join(f"{v:13.5E}" for v in seq[j:j + 6]) + "\n")
    write_pdb(Z, xyz, f"{stem}.pdb")
    print(f"{grd}: {which} {orb['label']} {orb['energy']:.4f} eV, "
          f"격자 {n[0]+1}x{n[1]+1}x{n[2]+1} = {seq.size}점, 간격 {h} Å")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mgf", required=True)
    p.add_argument("--which", choices=["HOMO", "LUMO"], required=True)
    p.add_argument("--stem", required=True)
    p.add_argument("--step", type=float, default=0.2)
    p.add_argument("--pad", type=float, default=5.0)
    a = p.parse_args()
    run(a.mgf, a.which, a.stem, a.step, a.pad)
