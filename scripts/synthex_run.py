"""SynthEx 를 테스트 범위로 돌리고 기록을 남긴다.

범위는 개발자가 제공하는 오프라인 데모 하나다. 자격증명 없이 돌고 PASS 를 찍는 것이
개발자가 정한 설치 검증이다. 본 실험(Gemini 호출로 후보 5종 경로 생성)은 이 과제의
필수 6종에 들어가지만 이 저장소에서는 테스트까지만 한다.

Windows 이식 버그를 우회한다. synthex/artifacts.py 는 체크포인트를 쓸 때
`path.write_text(text)` 를 쓰고 해시는 `text` 의 LF 바이트로 계산한다. Windows 에서는
write_text 가 LF 를 CRLF 로 바꿔 저장하므로 다시 읽을 때 해시가 어긋난다. 개발자의
참조 환경이 macOS 와 Ubuntu 라 거기서는 드러나지 않는다. 저장소 파일은 고치지 않고
이 프로세스 안에서만 write_text 가 줄바꿈을 바꾸지 않도록 둔다.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import pathlib
import subprocess
import sys
from contextlib import redirect_stdout
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
SYNTHEX = ROOT / "tools" / "synthex"
OUT = ROOT / "experiment" / "route" / "synthex.json"


def patch_write_text() -> None:
    original = pathlib.Path.write_text

    def write_text(self, data, encoding=None, errors=None, newline=None):
        return original(self, data, encoding=encoding or "utf-8",
                        errors=errors, newline="")

    pathlib.Path.write_text = write_text


def version() -> str:
    import importlib.metadata as md
    try:
        return md.version("synthex")
    except Exception:
        return "unknown"


def commit() -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(SYNTHEX), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=30)
        return r.stdout.strip() or None
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=pathlib.Path, default=OUT)
    args = ap.parse_args()

    patch_write_text()
    sys.path.insert(0, str(SYNTHEX))

    record = {
        "model": "synthex",
        "stage": "route",
        "mode": "offline_demo",
        "version": version(),
        "commit": commit(),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scope_note": "저자 제공 오프라인 데모만 돌렸다. Gemini 호출 본 실험은 하지 않았다.",
        "portability_note": (
            "Windows 에서 synthex/artifacts.py 의 체크포인트 해시가 어긋난다. "
            "write_text 가 LF 를 CRLF 로 바꿔 저장하는데 해시는 LF 기준으로 계산하기 "
            "때문이다. 이 실행에서는 줄바꿈 변환만 끄고 저자 코드는 고치지 않았다."
        ),
    }

    buffer = io.StringIO()
    try:
        demo = SYNTHEX / "demo" / "run_demo.py"
        import runpy
        # 데모는 출력 디렉터리가 이미 있으면 거부한다. 저장소 밖 작업 폴더에 쓴다.
        rundir = ROOT / "experiment" / "route" / "synthex_demo_run"
        import shutil
        if rundir.exists():
            shutil.rmtree(rundir)
        saved = sys.argv
        sys.argv = [str(demo), "--output", str(rundir)]
        with redirect_stdout(buffer):
            runpy.run_path(str(demo), run_name="__main__")
        sys.argv = saved
        text = buffer.getvalue()
        passed = "PASS" in text
        record |= {
            "status": "ok" if passed else "failed",
            "reportable": True,
            "attribution": "none" if passed else "model",
            "demo_output": text.strip().splitlines()[-5:],
            "demo_passed": passed,
        }
    except SystemExit as e:
        # 데모는 정상 종료 때도 SystemExit(0) 을 던진다. 코드 0 은 실패가 아니다.
        text = buffer.getvalue()
        passed = ("PASS" in text) and e.code in (0, None)
        record |= {
            "status": "ok" if passed else "failed",
            "reportable": True,
            "attribution": "none" if passed else "model",
            "exit_code": e.code,
            "demo_output": text.strip().splitlines()[-6:],
            "demo_passed": passed,
        }
        if not passed:
            record["error_category"] = "demo_exit"
            record["error_message"] = f"데모가 종료 코드 {e.code} 로 끝났고 PASS 를 찍지 않았다"
    except Exception as e:
        record |= {
            "status": "failed",
            "reportable": False,
            "attribution": "model",
            "error_category": "runtime_error",
            "error_message": f"{type(e).__name__}: {e}",
            "demo_output": buffer.getvalue().strip().splitlines()[-5:],
            "demo_passed": False,
        }

    record["code_sha256"] = hashlib.sha256(
        pathlib.Path(__file__).read_bytes()).hexdigest()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    print(json.dumps({k: v for k, v in record.items() if k != "code_sha256"},
                     ensure_ascii=False, indent=1))
    return 0 if record["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
