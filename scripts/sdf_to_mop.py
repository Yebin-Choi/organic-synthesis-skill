"""SDF 한 개를 MOPAC CHARGES 입력으로 바꾼다.

강의자료(week4-2-mopac-input-output-pka.pdf 5쪽)의 네 줄 구성을 그대로 따른다.
    1줄 키워드 / 2줄 제목 / 3줄 설명 / 4줄부터 '원소 x 1 y 1 z 1'
--drop 으로 원자 하나를 빼면 교수님 실습의 'H 제거본'과 같은 짝이 나온다.
남은 원자의 좌표와 순서는 원본과 같게 둔다.
"""
import argparse

p = argparse.ArgumentParser()
p.add_argument("--sdf", required=True)
p.add_argument("--out", required=True)
p.add_argument("--title", required=True)
p.add_argument("--keyword", default="CHARGES")
p.add_argument("--drop", type=int, default=None, help="뺄 원자 번호(1부터)")
a = p.parse_args()

lines = open(a.sdf, encoding="utf-8").read().splitlines()
n_atom = int(lines[3][0:3])
rows = []
for i in range(n_atom):
    f = lines[4 + i].split()
    if a.drop is not None and i + 1 == a.drop:
        continue
    rows.append(f"{f[3]} {float(f[0]):.4f} 1 {float(f[1]):.4f} 1 {float(f[2]):.4f} 1")

body = [a.keyword, a.title, a.out.rsplit("/", 1)[-1].rsplit(".", 1)[0]] + rows
open(a.out, "w", newline="\r\n", encoding="utf-8").write("\n".join(body) + "\n")
print(f"{a.out}: 원자 {len(rows)}개")
