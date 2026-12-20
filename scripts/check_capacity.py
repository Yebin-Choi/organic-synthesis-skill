"""절마다 쓸 자리가 남아 있는지 잰다.

쓸 것을 더하면서 문장 상한을 그대로 두면, 모델은 항목 하나를 넣으려고 다른 항목을
버린다. 버린 자리는 아무 데도 기록되지 않고 보고서에서 그냥 빠진다. 실제로 다섯 절이
상한과 정확히 같은 채로 돌고 있었고, 빠진 자리가 그대로 지적으로 돌아왔다.

검사기는 상한을 넘었는지만 본다. 꽉 찬 것과 여유 있는 것을 가르지 않는다. 그래서
"넘지 않았으니 통과" 와 "쓸 자리가 없어 버렸다" 가 같은 얼굴로 지나갔다.

쓰는 법:
    envs/main/Scripts/python.exe scripts/check_capacity.py report/v36.md
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.stdout.reconfigure(encoding="utf-8")

import check_numbers as c  # noqa: E402

# 여유가 이보다 적으면 다음에 항목을 더할 때 무언가 밀려난다.
TIGHT = 2


def main() -> int:
    if len(sys.argv) < 2:
        print("보고서 파일을 인자로 준다", file=sys.stderr)
        return 2
    report = Path(sys.argv[1]).read_text(encoding="utf-8")
    body = c.split_body(report)
    caps = dict(c.expected_sections())

    rows, tight = [], []
    for name, cap in caps.items():
        if cap is None:
            continue
        key = next((k for k in body if k.split()[0] == name.split()[0]), None)
        used = c.count_sentences(body[key]) if key else 0
        rows.append((name, cap, used, cap - used))
        if cap - used <= TIGHT:
            tight.append(name)

    width = max(len(r[0]) for r in rows) + 2
    print(f"{'절':<{width}}{'상한':>5}{'쓴 것':>7}{'여유':>6}")
    for name, cap, used, left in rows:
        mark = "  ← 꽉 참" if left <= TIGHT else ""
        print(f"{name:<{width}}{cap:>5}{used:>7}{left:>6}{mark}")

    total_cap = sum(r[1] for r in rows)
    total_used = sum(r[2] for r in rows)
    print(f"\n합계 {total_used}/{total_cap}문장")

    if tight:
        print(f"\n여유가 {TIGHT}문장 이하인 절: {', '.join(tight)}")
        print("이 절에 쓸 것을 더하려면 상한을 먼저 올린다. 그러지 않으면 모델이")
        print("다른 항목을 버리고, 버린 자리는 아무 데도 남지 않는다.")
        return 1
    print("\n모든 절에 쓸 자리가 남아 있다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
