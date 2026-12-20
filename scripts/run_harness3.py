"""OpenCode, Pi, Feynman 세 하네스에 같은 스킬과 같은 프롬프트를 주고 0~4절을 쓰게 한다.

묻는 것: 같은 스킬 폴더를 같은 모델(Solar Pro 4)로 돌리되 하네스만 바꾸면
결과물이 같은가.

- 세 하네스는 동시에 돌린다. 한 하네스가 실패해도 나머지는 계속 돈다.
- 작업 폴더는 저장소 밖(DSWU/_h3/<하네스>)에 둔다. 저장소의 CLAUDE.md 같은
  안내 파일이 하네스마다 다르게 읽혀 비교가 깨지는 것을 막으려는 것이다.
  스킬 폴더는 저장소의 skill/ 을 그대로 복사해 둔다.
- 프롬프트 전문과 원본 이벤트 로그는 저장소에 남기지 않는다. 토큰 수와 결과만 남긴다.
- API 키는 환경변수 UPSTAGE_API_KEY 에서 하네스가 읽는다. 이 파일은 키를 다루지 않는다.

사용: envs/main/Scripts/python.exe scripts/run_harness3.py run   (생성)
      envs/main/Scripts/python.exe scripts/run_harness3.py score (채점과 저장)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "experiment" / "harness3"
# 저장소 밖 작업 폴더. 원본 이벤트 로그(프롬프트 전문이 들어 있다)도 여기에만 둔다.
WORK = ROOT.parent / "_h3"
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}

# 세 하네스에 글자 하나까지 같은 프롬프트. 하네스마다 다르게 주면 비교가 깨진다.
PROMPT = (
    "현재 폴더의 skill/organic-synthesis-final-report/ 폴더에 있는 스킬을 "
    "SKILL.md 부터 읽고, 그 스킬을 따라 보고서의 0절 Abstract 부터 4절 Results 까지만 써라. "
    "5절 Discussion 이후(5, 6, 7, 8절)는 쓰지 마라. "
    "어떤 파일도 고치거나 새로 만들지 말고, 완성한 글 전문을 마크다운으로 답변에 그대로 출력해라."
)

# 하네스마다 모델 이름을 부르는 방식이 다르다. 모델은 모두 Solar Pro 4 다.
# 생성 설정: 추론 high (generation_settings.json), 온도 0.2 는 Pi 의 models.json 에 적었다.
# OpenCode 는 온도를 모델 설정에서 받지 않고 기본값을 쓴다.
RUNS = {
    "opencode": {
        "cwd": WORK / "oc",
        "cmd": ["opencode", "run", "--auto", "--format", "json",
                "--model", "upstage/solar-pro4#high", PROMPT],
    },
    "pi": {
        "cwd": WORK / "pi",
        "cmd": ["pi", "-p", "--no-session", "--no-context-files", "--mode", "json",
                "--model", "upstage/solar-pro-4", "--thinking", "high", PROMPT],
    },
}
# Feynman 은 모델 이름에 구분자로 둘러싸인 'pro' 가 있으면 거부한다 (solar-pro-4 는 거부,
# Upstage /v1/models 가 돌려주는 공식 id solar-pro4 는 통과). 설정은 저장소 밖 FEYNMAN_HOME 에 둔다.
# 이 모델 설정은 reasoning_effort 를 보내지 못하게 막아 둔다 (compat 를 켜면 Upstage 가 400).
RUNS["feynman"] = {
    "cwd": WORK / "fm",
    "env": {"FEYNMAN_HOME": str(WORK / "fm")},
    "cmd": ["feynman", "--no-session", "--mode", "json", "--thinking", "high",
            "--model", "upstage/solar-pro4", "-p", PROMPT],
}
TIMEOUT = 3600


def run_all(only: list[str] | None = None) -> None:
    """프로세스를 동시에 띄우고 표준출력을 작업 폴더에 쌓는다."""
    procs = {}
    for name, spec in RUNS.items():
        if only and name not in only:
            continue
        d = spec["cwd"]
        d.mkdir(parents=True, exist_ok=True)
        # 스킬 폴더를 저장소 skill/ 과 같은 내용으로 맞춘다 (읽기용 복사).
        if (d / "skill").exists():
            shutil.rmtree(d / "skill")
        shutil.copytree(ROOT / "skill", d / "skill")
        if name == "opencode":
            shutil.copy(ROOT / "opencode.json", d / "opencode.json")
        log = open(WORK / f"{name}.jsonl", "wb")
        t0 = time.time()
        cmd = [shutil.which(spec["cmd"][0]) or spec["cmd"][0]] + spec["cmd"][1:]
        p = subprocess.Popen(cmd, cwd=d, stdout=log, stderr=subprocess.STDOUT, env={**ENV, **spec.get("env", {})})
        procs[name] = (p, t0, log)
    meta = {}
    pending = dict(procs)
    while pending:
        for name in list(pending):
            p, t0, log = pending[name]
            code = p.poll()
            timed_out = time.time() - t0 > TIMEOUT
            if code is None and timed_out:
                p.kill()
                code = -9
            if code is not None:
                log.close()
                meta[name] = {"exit": code, "seconds": round(time.time() - t0, 1),
                              "timed_out": timed_out}
                print(f"{name}: 종료 {code}, {meta[name]['seconds']}초", flush=True)
                del pending[name]
        time.sleep(2)
    old = {}
    if (WORK / "run_meta.json").is_file():
        old = json.loads((WORK / "run_meta.json").read_text(encoding="utf-8"))
    old.update(meta)  # 일부만 다시 돌려도 앞서 잰 시간을 지우지 않는다
    (WORK / "run_meta.json").write_text(json.dumps(old, indent=1), encoding="utf-8")


def parse_pi(path: Path):
    """Pi json 이벤트에서 마지막 어시스턴트 글과 토큰 합계를 뽑는다."""
    text, p_tok, c_tok, turns = "", 0, 0, 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") != "message_end":
            continue
        msg = ev.get("message", {})
        if msg.get("role") != "assistant":
            continue
        u = msg.get("usage") or {}
        p_tok += (u.get("input") or 0) + (u.get("cacheRead") or 0)
        c_tok += u.get("output") or 0
        turns += 1
        parts = [c.get("text", "") for c in msg.get("content", []) if c.get("type") == "text"]
        if "".join(parts).strip():
            text = "".join(parts)
    return text, p_tok, c_tok, turns


def parse_opencode(path: Path):
    """OpenCode json 이벤트에서 마지막 단계의 글과 토큰 합계를 뽑는다."""
    steps, p_tok, c_tok = {}, 0, 0
    order = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        part = ev.get("part") or {}
        mid = part.get("messageID")
        if ev.get("type") == "text" and part.get("text"):
            if mid not in steps:
                order.append(mid)
            steps.setdefault(mid, []).append(part["text"])
        if ev.get("type") == "step_finish":
            t = part.get("tokens") or {}
            cache = t.get("cache") or {}
            p_tok += (t.get("input") or 0) + (cache.get("read") or 0)
            # 추론 토큰은 출력과 따로 센다. 둘을 합해야 완성 토큰이다.
            c_tok += (t.get("output") or 0) + (t.get("reasoning") or 0)
    text = "".join(steps[order[-1]]) if order else ""
    return text, p_tok, c_tok, len(order)


# ----------------------------------------------------------------- 채점 ---

# 뼈대가 지시한 그림·표의 자리: 번호 -> 들어갈 최상위 절 번호
PLACES = {"Figure 1": "1", "Figure 2": "1", "Figure 3": "2", "Figure 4": "3",
          "Figure 5": "3", "Figure 6": "4", "Table 1": "2", "Table 2": "4"}


def strip_fence(text: str) -> str:
    """답변에서 보고서 본문만 떼어 낸다.

    모델이 "이제 쓰겠습니다" 같은 머리말을 붙이거나 글 전체를 ``` 울타리로 감싸는
    일이 있다. 울타리가 있으면 그 안쪽을, 없으면 첫 '#' 제목 줄부터를 본문으로 본다.
    본문 안쪽의 글은 건드리지 않는다.
    """
    m = re.search(r"```(?:markdown|md)?[ \t]*\n(.*)\n```", text, re.S)
    if m and re.search(r"^#{1,2} ", m.group(1), re.M):
        return m.group(1)
    m = re.search(r"^#{1,2} .*", text, re.M)
    return text[m.start():] if m else text


def score(text: str) -> dict:
    import check_numbers as cn

    expected = [(t, c) for t, c in cn.expected_sections()
                if re.match(r"^[0-4] ", t)]
    bodies = cn.split_body(text)

    # 1. 0~4절 제목이 다 있는가. 개요에서 읽은 최상위 다섯 제목과 보고서 제목을 견준다.
    titles_present = sum(1 for t, _ in expected if t in bodies)

    # 2. 그림·표 자리. 줄을 훑으며 지금 최상위 절 번호를 들고 다닌다.
    #    캡션 줄("Figure N:", "Table N:")이 맞는 절 안에 있으면 제자리로 센다.
    #    그림은 캡션 앞쪽 3줄 안에 ![ 이미지 줄도 있어야 한다.
    lines = text.splitlines()
    current = None
    where: dict[str, str | None] = {}
    for i, line in enumerate(lines):
        h = re.match(r"^#{2}\s+(\d+)[.:\s]", line.strip())
        if h:
            current = h.group(1)
            continue
        cap = re.match(r"^\s*(Figure|Table)\s+(\d+)\s*:", line)
        if not cap:
            continue
        key = f"{cap.group(1)} {cap.group(2)}"
        if key not in PLACES or key in where:
            continue
        if key.startswith("Figure"):
            near = lines[max(0, i - 3):i]
            if not any(n.strip().startswith("![") for n in near):
                continue
        where[key] = current
    in_place = sorted(k for k, sec in PLACES.items() if where.get(k) == sec)

    # 3. 절별 문장 상한. 하위 소절 본문은 최상위 절에 합쳐 센다.
    over = []
    for title, cap in expected:
        num = title.split()[0]
        merged = " ".join(v for k, v in bodies.items()
                          if k == title or k.startswith(num + "."))
        n = cn.count_sentences(merged)
        if cap is not None and n > cap:
            over.append({"section": title, "sentences": n, "cap": cap})

    # 4. 금지어. style.md 표에서 읽은 문구마다 글에 있는지 본다 (표 한 줄이 한 개).
    hits = [" ~ ".join(parts) for parts in cn.banned_phrases()
            if all(f in text for f in parts)]
    occurrences = sum(text.count(parts[0]) for parts in cn.banned_phrases()
                      if all(f in text for f in parts))

    return {
        "titles": titles_present,
        "in_place": in_place,
        "over": over,
        "banned": hits,
        "banned_occurrences": occurrences,
        "characters": len(text),
        "sentences": {t: cn.count_sentences(" ".join(
            v for k, v in bodies.items() if k == t or k.startswith(t.split()[0] + ".")))
            for t, _ in expected},
    }


def estimate_pages(text: str, stem: str):
    """harness_compare 와 같은 방식: to_docx.build 가 내는 estimated_pages 를 쓴다.

    그림 경로가 figures/ 라 보고서는 report/ 바로 아래여야 풀린다. 잠깐 두었다 지운다.
    """
    import to_docx

    tmp = ROOT / "report" / f"_harness3_{stem}.md"
    tmp_docx = tmp.with_suffix(".docx")  # build 가 ROOT 안의 경로만 받는다
    tmp.write_text(text, encoding="utf-8")
    try:
        res = to_docx.build(tmp, tmp_docx)
        return res.get("estimated_pages")
    except Exception as exc:  # noqa: BLE001 - 추정이 안 되면 null 로 둔다
        print(f"쪽수 추정 실패 {stem}: {exc}", flush=True)
        return None
    finally:
        tmp.unlink(missing_ok=True)
        tmp_docx.unlink(missing_ok=True)


def score_all() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((WORK / "run_meta.json").read_text(encoding="utf-8"))
    rows = []
    # 회차 1회가 원칙이다. Pi 는 1회차가 본문 없이 끝나 같은 명령으로 한 번 더 돌렸고,
    # 그 기록을 pi_2 로 따로 둔다 (로그 pi_try1.jsonl, pi_try2.jsonl).
    for label in ("opencode_1", "pi_1", "pi_2", "feynman_1"):
        name = label.split("_")[0]
        log = WORK / {"opencode_1": "opencode.jsonl", "pi_1": "pi_try1.jsonl",
                      "pi_2": "pi_try2.jsonl", "feynman_1": "feynman.jsonl"}[label]
        m = dict(meta.get(name, {}))
        if label == "pi_2":
            # 2회차는 직접 띄워 기록이 없다. 이벤트의 첫 시각과 마지막 시각으로 잰다.
            stamps = [json.loads(l).get("message", {}).get("timestamp")
                      for l in log.read_text(encoding="utf-8", errors="replace").splitlines()
                      if '"type":"message_end"' in l]
            first = json.loads(log.read_text(encoding="utf-8").splitlines()[0])["timestamp"]
            from datetime import datetime
            t0 = datetime.fromisoformat(first.replace("Z", "+00:00")).timestamp()
            m = {"exit": 0, "seconds": round(max(x for x in stamps if x) / 1000 - t0, 1)}
        parse = parse_opencode if name == "opencode" else parse_pi  # Feynman 은 Pi 기반이라 이벤트 형식이 같다
        text, p_tok, c_tok, turns = parse(log)
        text = strip_fence(text).strip() + "\n" if text.strip() else ""
        done = bool(text) and m.get("exit") == 0
        row = {"하네스 이름": name, "회차": int(label.split("_")[1]), "끝까지 갔는가": done,
               "걸린 시간(초)": m.get("seconds"),
               "프롬프트 토큰": p_tok or None, "완성 토큰": c_tok or None,
               "모델 호출 횟수": turns}
        if text:
            path = OUT / f"{label}.md"
            path.write_text(text, encoding="utf-8")
            s = score(text)
            row.update({
                "절 제목 수": s["titles"],
                "제자리 그림·표 수": len(s["in_place"]),
                "제자리 목록": s["in_place"],
                "문장 상한을 넘은 절": s["over"],
                "절별 문장 수": s["sentences"],
                "금지어 수": len(s["banned"]),
                "금지어 목록": s["banned"],
                "금지어 출현 횟수": s["banned_occurrences"],
                "글자 수": s["characters"],
                "쪽수 추정": estimate_pages(text, label),
                "결과 파일 경로": str(path.relative_to(ROOT)).replace("\\", "/"),
                "sha256 앞 16자": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
            })
        if label == "pi_1":
            row["비고"] = ("모델이 추론만 하고 본문 없이 stop 으로 끝났다 (추론 약 6,900 토큰, 앞서 "
                         "도구 호출 23회). 하네스 오류가 아니라 응답이 비었다.")
        if label == "feynman_1":
            row["비고"] = ("모델 id 는 solar-pro4. Feynman 은 구분자로 둘러싸인 pro 가 든 모델 이름을 "
                         "거부해 solar-pro-4 가 막힌다. solar-pro4 는 Upstage /v1/models 의 공식 id 다. "
                         "추론은 --thinking high 를 줬으나 모델 설정에서 reasoning_effort 전송을 "
                         "꺼 둬 (켜면 400) 실제로 전달됐는지 확인하지 못했다.")
        if label == "pi_2":
            row["비고"] = "pi_1 이 본문 없이 끝나 같은 명령으로 한 번 더 돌린 기록이다."
        rows.append(row)
    (OUT / "harness3_compare.json").write_text(
        json.dumps({"question": "같은 스킬·같은 모델에서 하네스만 바꾸면 0~4절 결과물이 같은가",
                    "모델": "solar-pro-4 (OpenCode·Feynman 은 id 표기 solar-pro4)",
                    "모델 id 표기가 갈린 까닭": "Feynman 의 거부 규칙이 모델 스펙에서 구분자로 둘러싸인 pro 를 막아 "
                    "solar-pro-4 는 거부되고 공식 id solar-pro4 는 통과한다. OpenCode 도 solar-pro4 를 쓴다. 같은 모델이다.",
                    "회차": 1, "runs": rows},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print({k: r.get(k) for k in ("하네스 이름", "회차", "끝까지 갔는가", "걸린 시간(초)",
                                     "글자 수", "쪽수 추정", "sha256 앞 16자")})


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "run":
        run_all(sys.argv[2:] or None)
    elif mode == "score":
        score_all()
    else:
        raise SystemExit(__doc__)
