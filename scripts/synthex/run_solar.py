"""SynthEx 를 Solar Pro 4 로 돌린다. 저자 코드는 고치지 않는다.

Windows 에서 저자 코드가 막히는 자리 두 곳을 실행하는 프로세스 안에서만 비켜
간다. 하나는 파일을 플랫폼 기본 인코딩으로 읽고 쓰는 것이고(cp949 에 없는 글자가
오면 멈춘다), 하나는 체크포인트를 CRLF 로 적으면서 해시는 LF 로 세는 것이다.

쓰는 법:
    envs/synthex/Scripts/python.exe scripts/synthex/run_solar.py \
        plan "CC(=O)Nc1ccc(O)cc1" --config scripts/synthex/gemini_only_ascii.yml \
        --output runs/acetaminophen-solar
    (tools/synthex 안에서 돌린다)
"""

from __future__ import annotations

import pathlib
import sys

_write_text = pathlib.Path.write_text
_read_text = pathlib.Path.read_text


def write_text(self, data, encoding=None, errors=None, newline=None):  # noqa: ANN001
    return _write_text(self, data, encoding=encoding or "utf-8", errors=errors, newline="")


def read_text(self, encoding=None, errors=None, newline=None):  # noqa: ANN001
    return _read_text(self, encoding=encoding or "utf-8", errors=errors)


pathlib.Path.write_text = write_text
pathlib.Path.read_text = read_text

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import synthex.application as application  # noqa: E402
from solar_client import SolarClient  # noqa: E402

_MODEL = "solar-pro-4"


def _solar(**kwargs):  # noqa: ANN003
    # 저자 설정 파일의 provider 칸은 gemini 밖에 받지 않는다. 모델 이름만
    # 여기서 갈아 끼우고 나머지 인자는 저자가 주는 그대로 넘긴다.
    kwargs["model"] = _MODEL
    return SolarClient(**kwargs)


application.GeminiClient = _solar

if __name__ == "__main__":
    sys.argv = ["synthex"] + sys.argv[1:]
    from synthex.cli import main

    raise SystemExit(main())
