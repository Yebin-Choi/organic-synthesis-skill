"""Parrot 의 inference.py 를 병렬 처리 없이 실행하는 진입점.

inference.py 는 반응 SMILES 정규화에 pandarallel 의 parallel_apply 를 쓴다. 컨테이너
안에서 그 워커 풀이 멈춘다 — 측정: CPU 0.00% 로 3시간 35분, 공유메모리를 2 GB 로 올려도
22분째 같은 자리. 입력이 23건이라 정규화는 직렬로 1초도 안 걸린다. 그래서 pandarallel 을
무력화하고 같은 함수를 그대로 돌린다.

개발자가 공개한 저장소 파일은 고치지 않는다. 이 파일은 저장소 밖에 있고 컨테이너에 따로 붙인다.
"""
import runpy
import sys

import yaml

import pandas as pd
from pandarallel import pandarallel

# 초기화를 없앤다. 워커를 만들지 않으면 멈출 것도 없다.
pandarallel.initialize = lambda *args, **kwargs: None

# inference.py 가 부르는 이름을 직렬 버전으로 채워 둔다.
pd.DataFrame.parallel_apply = pd.DataFrame.apply
pd.Series.parallel_apply = pd.Series.apply
pd.core.groupby.DataFrameGroupBy.parallel_apply = pd.core.groupby.DataFrameGroupBy.apply

# 빔 탐색이 멈추는 두 번째 자리. simpletransformers 는 DataLoader 워커 수를
# 기본으로 (코어 수 - 2) 로 잡는다. 이 기계에서는 22개이고, 컨테이너 안에서 그
# 워커들이 올라오지 못해 CPU 0% 로 멈춘다. 설정을 읽는 길목에서 직렬로 바꾼다.
_yaml_load = yaml.load


def _serial_yaml_load(stream, *args, **kwargs):
    config = _yaml_load(stream, *args, **kwargs)
    if isinstance(config, dict) and isinstance(config.get("model_args"), dict):
        config["model_args"].update({
            "dataloader_num_workers": 0,
            "use_multiprocessing": False,
            "use_multiprocessing_for_evaluation": False,
            "process_count": 1,
            "thread_count": 1,
            "silent": False,
        })
    return config


yaml.load = _serial_yaml_load

if __name__ == "__main__":
    # 이 파일이 /entry 에 있어 /app 이 모듈 경로에 없다. inference.py 가
    # models.parrot_model 을 import 하므로 /app 을 앞에 넣는다.
    sys.path.insert(0, "/app")
    # sys.argv[0] 을 inference.py 로 바꿔 argparse 가 평소처럼 읽게 한다.
    sys.argv = ["inference.py"] + sys.argv[1:]
    runpy.run_path("/app/inference.py", run_name="__main__")
