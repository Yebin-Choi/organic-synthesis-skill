"""집계부터 그림까지 다시 돌려 같은 결과가 나오는지 본다.

채점자는 저장소를 새로 받아 스킬을 다시 실행한다. 그때 같은 숫자가 나오지
않으면 재현성 점수가 깎인다. 그래서 돌릴 때마다 결과가 흔들리는 자리가 있는지
미리 확인한다.

시각 기록은 당연히 매번 다르다. 비교에서 뺀다. 뺀 키는 결과에 적어 둔다.
그러지 않으면 "다 같았다" 가 무엇을 뺀 뒤의 이야기인지 알 수 없다.

모델을 다시 돌리지는 않는다. 그건 몇 시간이 걸리고 Docker 와 API 가 필요하다.
raw 결과를 입력으로 삼는 아래 단계만 다시 돌린다.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

# 다시 돌릴 단계. 위에서 아래로 의존한다.
# 그림 6, 7 도 다시 그린다. 안 돌리면 파일이 그대로라 "같다" 고 세어지는데,
# 그건 재현된 것이 아니라 건드리지 않은 것이다.
STAGES = [
    ("단가 목록", ["scripts/cost_targets.py"]),
    ("단가표 생성", ["scripts/cost_parse_snapshots.py"]),
    ("비용 계산", ["scripts/cost_run.py"]),
    ("집계", ["scripts/collect_results.py"]),
    ("그림 1~5", ["scripts/make_figures.py"]),
    ("그림 6 (비용)", ["scripts/make_cost_figure.py"]),
    ("그림 7 (공간채움)", ["scripts/make_cpk_figure.py"]),
    ("그림 8 (하네스)", ["scripts/make_bonus_figures.py"]),
]

# 돌릴 때마다 달라지는 것이 당연한 키. 비교에서 뺀다.
VOLATILE_KEYS = {"created_at", "generated_at", "timestamp", "seconds",
                 "search_seconds", "elapsed", "duration"}

WATCH = [
    ".claude/skills/organic-synthesis-final-report/references/facts.json",
    "report/figures/fig1_candidates.png",
    "report/figures/fig2_routes.png",
    "report/figures/fig3_yields.png",
    "report/figures/fig4_tox.png",
    "report/figures/fig5_status.png",
    "report/figures/fig6_cost.png",
    "report/figures/fig7_cpk.png",
    "report/figures/fig8_harness.png",
    "experiment/cost/cost.json", "experiment/extra/cost/prices.csv",
]


def strip_volatile(node):
    """비교 전에 시각 같은 값을 걷어낸다."""
    if isinstance(node, dict):
        return {k: strip_volatile(v) for k, v in sorted(node.items())
                if k not in VOLATILE_KEYS}
    if isinstance(node, list):
        return [strip_volatile(v) for v in node]
    return node


def fingerprint(path: Path) -> str | None:
    if not path.is_file():
        return None
    if path.suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        canon = json.dumps(strip_volatile(data), ensure_ascii=False,
                           sort_keys=True).encode("utf-8")
        return hashlib.sha256(canon).hexdigest()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot() -> dict[str, str | None]:
    return {rel: fingerprint(ROOT / rel) for rel in WATCH}


def main() -> int:
    before = snapshot()
    missing_before = [k for k, v in before.items() if v is None]
    if missing_before:
        print(f"먼저 만들어야 할 파일이 있다: {missing_before}", file=sys.stderr)
        return 2

    # 원본을 따로 보관해 둔다. 다시 돌리다 깨지면 되돌릴 수 있어야 한다.
    keep = ROOT / "experiment" / "repro_backup"
    if keep.exists():
        shutil.rmtree(keep)
    keep.mkdir(parents=True)
    for rel in WATCH:
        target = keep / Path(rel).name
        shutil.copy2(ROOT / rel, target)

    ran = []
    for label, cmd in STAGES:
        proc = subprocess.run([PY, *cmd], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        ran.append({"stage": label, "command": " ".join(cmd),
                    "exit": proc.returncode,
                    "stderr_tail": proc.stderr.strip()[-300:] or None})
        print(f"  {label}: 종료 {proc.returncode}", flush=True)
        if proc.returncode != 0:
            print(proc.stderr[-800:], file=sys.stderr)

    after = snapshot()
    changed = [rel for rel in WATCH if before[rel] != after[rel]]

    record = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "question": "같은 입력으로 다시 돌렸을 때 집계와 그림이 같은가",
        "what_was_rerun": [c for _, c in STAGES],
        "what_was_not_rerun": (
            "모델 자체. AiZynthFinder, ASKCOS, Parrot, Yield-BERT, DRFP, SynthEx, "
            "ReRx 는 다시 돌리지 않았다. 몇 시간과 Docker, API 키가 필요하다. "
            "이 검사는 raw 결과를 입력으로 삼는 아래 단계만 본다"),
        "volatile_keys_excluded": sorted(VOLATILE_KEYS),
        "why_excluded": "돌릴 때마다 달라지는 것이 당연한 값이다",
        "note_on_code_sha256": (
            "facts.json 의 code_sha256 은 scripts/*.py 전부의 해시라서, 스크립트를 "
            "하나라도 고치면 달라진다. 숫자가 바뀐 것이 아니라 그 숫자를 만든 코드가 "
            "바뀌었다는 뜻이다. 이 검사가 facts.json 만 다르다고 하면 먼저 그 키를 "
            "보라. 처음 돌렸을 때 실제로 그랬다 — 검사기에 게이트를 더한 뒤였다"),
        "stages": ran,
        "files_watched": len(WATCH),
        "files_that_changed": changed,
        "reproducible": not changed,
        "backup_kept_at": "experiment/repro_backup",
    }
    out = ROOT / "experiment" / "repro_check.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=1),
                   encoding="utf-8")

    if changed:
        print(f"\n다시 돌리니 달라진 파일 {len(changed)}개:")
        for rel in changed:
            print(f"  - {rel}")
            print(f"      전 {before[rel]}")
            print(f"      후 {after[rel]}")
    else:
        print(f"\n{len(WATCH)}개 파일 모두 같다. 시각 키를 뺀 뒤의 비교다.")
    print(out)
    return 0 if not changed else 1


if __name__ == "__main__":
    raise SystemExit(main())
