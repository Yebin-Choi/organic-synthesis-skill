"""보고서 생성이 제 시간에 끝나는지 지켜본다.

왜 필요한가. `run_solar_report.py` 는 도중에 아무것도 찍지 않는다. 모델이 오래
생각하는 것과 멈춰 버린 것이 로그에서 똑같이 보인다. 게이트가 76개로 늘어
고쳐 쓰기가 길어지면서 한 판이 30분을 넘기는 일이 생겼다. 그래서 시간을 재고,
넘으면 말한다.

찍는 줄은 이것뿐이다. 한 줄이 알림 하나다.
- `ALIVE ...`  : 상한을 넘겼고 아직 돌고 있다. 5분마다 되풀이한다
- `STALLED ...`: 상한을 넘겼는데 그 사이 출력이 한 줄도 안 늘었다
- `DONE ...`   : 생성 프로세스가 사라졌다. 출력 파일과 판정을 함께 알린다

    envs/main/Scripts/python.exe scripts/watch_generation.py \
        --log <생성 로그> --output report/report.new.md --limit-min 30
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent


def generation_is_alive() -> bool:
    """run_solar_report.py 를 돌리고 있는 파이썬이 있는지 본다."""
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"Name like '%python%'\" |"
             " Where-Object { $_.CommandLine -like '*run_solar_report*' }"
             " | Measure-Object).Count"],
            capture_output=True, text=True, timeout=60)
        return int((out.stdout or "0").strip() or 0) > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        # 세는 데 실패한 것을 끝난 것으로 읽으면 안 된다. 살아 있다고 본다.
        return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--output", type=Path, default=ROOT / "report/report.md")
    ap.add_argument("--limit-min", type=float, default=30.0)
    ap.add_argument("--poll-sec", type=float, default=60.0)
    ap.add_argument("--say-every-min", type=float, default=5.0)
    args = ap.parse_args()

    started = (os.path.getctime(args.log) if args.log.exists() else time.time())
    last_size = args.log.stat().st_size if args.log.exists() else 0
    grew_at = started
    said_at = 0.0

    while True:
        time.sleep(args.poll_sec)
        now = time.time()
        elapsed = (now - started) / 60.0
        size = args.log.stat().st_size if args.log.exists() else 0
        if size != last_size:
            last_size, grew_at = size, now

        if not generation_is_alive():
            verdict = "판정 없음"
            gate = args.output.with_name(args.output.stem + ".gate.json")
            if gate.exists():
                try:
                    graded = json.loads(gate.read_text(encoding="utf-8"))
                    marks = {k: v for k, v in (graded.get("verdict") or {}).items()
                             if isinstance(v, bool) and k != "passed"}
                    failed = [k for k, v in marks.items() if not v]
                    verdict = (f"게이트 {len(marks)}개 중 {len(failed)}개 떨어짐"
                               + (f" ({', '.join(failed[:4])})" if failed else " — 전원 통과"))
                except (OSError, ValueError):
                    verdict = "판정 파일을 읽지 못했다"
            size_txt = (f"{args.output.stat().st_size:,} 바이트"
                        if args.output.exists() else "출력 파일 없음")
            print(f"DONE {elapsed:.0f}분 만에 끝났다. {args.output.name}: "
                  f"{size_txt}. {verdict}", flush=True)
            return 0

        if elapsed < args.limit_min:
            continue
        if (now - said_at) / 60.0 < args.say_every_min:
            continue
        said_at = now
        quiet = (now - grew_at) / 60.0
        head = "STALLED" if quiet >= args.limit_min else "ALIVE"
        print(f"{head} {elapsed:.0f}분째 돌고 있다 (상한 {args.limit_min:.0f}분). "
              f"로그가 {quiet:.0f}분째 안 늘었다. 로그 {size:,} 바이트", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
