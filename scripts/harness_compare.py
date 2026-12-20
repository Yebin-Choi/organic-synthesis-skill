"""같은 skill 폴더를 하네스만 바꿔 여러 번 돌리고 결과가 재현되는지 센다.

재현성은 한 번 통과했다고 증명되지 않는다. 같은 입력으로 여러 번 돌려
매번 같은 수준이 나와야 한다. 두 하네스를 비교한다.

- paste: 참고 파일을 전부 프롬프트에 붙여 넣는다. 모델이 파일을 찾지 않는다.
- tools: 모델이 도구로 폴더를 열어 스스로 읽는다. 검사기 재생성 고리가 붙는다.

채점은 양쪽 모두 같은 검사기로 한다.
"""
from __future__ import annotations

import argparse
import os
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = str(ROOT / "envs" / "main" / "Scripts" / "python.exe")
WORK = ROOT / "experiment" / "harness"
# 보고서 안의 그림 경로가 figures/ 라서 report/ 밖에 쓰면 풀리지 않는다.
# 보고서만 report/ 에 두고 영수증과 채점 결과는 WORK 에 둔다.
# 그림 경로가 figures/ 라 보고서는 report/ 바로 아래여야 한다.
# 한 단계라도 깊으면 ../results 가 report/results 가 되어 그림이 풀리지 않는다.
REPORTS = ROOT / "report"
# 하위 프로세스가 한글을 콘솔 코드페이지로 내보내면 깨진다.
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def one_run(mode: str, n: int) -> dict:
    stem = f"{mode}_{n:02d}"
    report = REPORTS / f"_harness_{stem}.md"
    receipt = WORK / f"{stem}_receipt.json"
    gate = WORK / f"{stem}_gate.json"

    t0 = time.time()
    proc = subprocess.run(
        [PY, str(ROOT / "scripts" / "run_solar_report.py"), "--mode", mode,
         "--output", str(report), "--receipt", str(receipt)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=ENV,
    )
    elapsed = round(time.time() - t0, 1)
    if not report.is_file():
        err = (proc.stderr or proc.stdout or "")[-600:]
        print(f"  !! {mode} #{n} 보고서 없음: {err}", flush=True)
        return {"mode": mode, "run": n, "ok": False, "seconds": elapsed, "error": err}

    subprocess.run(
        [PY, str(ROOT / "scripts" / "check_numbers.py"),
         "--report", str(report), "--json-out", str(gate)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV,
    )
    graded = json.loads(gate.read_text(encoding="utf-8"))
    verdict = graded["verdict"]

    pages = subprocess.run(
        [PY, str(ROOT / "scripts" / "to_docx.py"), "--source", str(report),
         "--target", str(REPORTS / f"_harness_{stem}.docx")],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV,
    ).stdout
    est = None
    for line in pages.splitlines():
        if '"estimated_pages"' in line:
            try:
                est = float(line.split(":", 1)[1].strip().rstrip(","))
            except ValueError:
                est = None

    rec = json.loads(receipt.read_text(encoding="utf-8")) if receipt.is_file() else {}
    text = report.read_text(encoding="utf-8")
    return {
        "mode": mode, "run": n, "ok": True, "seconds": elapsed,
        "passed": verdict["passed"],
        "gates_passed": sum(1 for k, v in verdict.items() if k != "passed" and v),
        # 게이트 수는 검사기가 정한다. 여기 숫자를 적어 두면 검사기에 게이트를
        # 더했을 때 이 파일만 옛날 수를 들고 있게 된다.
        "gates_total": sum(1 for k in verdict if k != "passed"),
        "gates_failed": [k for k, v in verdict.items() if k != "passed" and not v],
        "prompt_tokens": (rec.get("usage") or {}).get("prompt_tokens"),
        "completion_tokens": (rec.get("usage") or {}).get("completion_tokens"),
        "revisions": rec.get("revisions"),
        "read_check_all_present": (rec.get("read_check") or {}).get("all_present"),
        "estimated_pages": est,
        "characters": len(text),
        "report_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--modes", nargs="+", default=["paste", "tools"])
    args = ap.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    runs = []
    for mode in args.modes:
        for n in range(1, args.repeats + 1):
            r = one_run(mode, n)
            runs.append(r)
            print(f"{mode} #{n}: 통과 {r.get('gates_passed')}/"
                  f"{r.get('gates_total')}, "
                  f"{r.get('estimated_pages')}쪽, {r['seconds']}초", flush=True)

    summary = {}
    for mode in args.modes:
        rows = [r for r in runs if r["mode"] == mode and r["ok"]]
        if not rows:
            continue
        gp = [r["gates_passed"] for r in rows]
        summary[mode] = {
            "runs": len(rows),
            "all_gates": sum(1 for r in rows if r["passed"]),
            "gates_passed_min": min(gp), "gates_passed_max": max(gp),
            "distinct_reports": len({r["report_sha256"] for r in rows}),
            "pages_min": min((r["estimated_pages"] for r in rows
                              if r["estimated_pages"] is not None), default=None),
            "pages_max": max((r["estimated_pages"] for r in rows
                              if r["estimated_pages"] is not None), default=None),
            "prompt_tokens_mean": round(
                sum(r["prompt_tokens"] or 0 for r in rows) / len(rows)),
            "seconds_mean": round(sum(r["seconds"] for r in rows) / len(rows), 1),
            "failed_gates_seen": sorted({g for r in rows for g in r["gates_failed"]}),
        }

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "question": "같은 skill 폴더를 하네스만 바꿔 돌려도 보고서가 재현되는가",
        "scored_with": (f"scripts/check_numbers.py 의 게이트 "
                        f"{max((r.get('gates_total') or 0) for r in runs)}개"),
        "summary": summary,
        "runs": runs,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (WORK / "harness_compare.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
