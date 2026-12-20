"""경로를 관문에 차례로 먹여 거른다.

관문의 차례는 경로 하나당 드는 계산 비용이 싼 쪽부터다. 싼 관문이 먼저 많이
걸러 주면 비싼 관문에 들어갈 경로가 줄어든다.

  관문 1 출발물질을 살 수 있는지  경로 파일에 이미 있다. 더 계산할 것이 없다
  관문 2 변이원성      ReRx 를 한 번 돌려 둔 결과를 구조별로 찾아 쓴다
  관문 3 원자 경제성    RDKit 으로 센 원자 수지. 결정적이라 한 번만 센다
  관문 4 반응 조건      ASKCOS 와 Parrot. Docker 를 거쳐야 해서 가장 느리다
  단가는 관문이 아니다. 단가가 공개된 출발물질과 그렇지 않은 출발물질이
  섞여 있어, 단가로 자르면 경로의 좋고 나쁨이 아니라 자료가 있고 없고로
  잘린다. 그래서 끝에 함께 보이기만 한다

관문 1 과 2 는 통과 여부가 둘 중 하나로 갈린다. 기준을 우리가 정한 것이
아니라서 몇 개를 왜 뺐는지가 그대로 선다.
  1 은 AiZynthFinder 자신의 solved 정의다. 경로의 잎을 모두 살 수 있는지 본다.
    all_routes 를 켜면 number_of_solved_routes 가 꺼낸 경로 수를 그대로 따라가
    풀렸는지를 말해 주지 않으므로, 잎을 직접 본다
  2 는 ReRx Ames 모델의 임계값 0.5 다. 가는 길에 손대는 구조 가운데 하나라도
    양성이면 그 경로는 뺀다. 실제로 합성하려면 그 구조를 손으로 다뤄야 한다.
    여기서 후보 물질 자신은 빼고 센다. 최종 물질은 과제가 정해 준 것이라 경로를
    바꿔서 피할 수 있는 대상이 아니고, 모든 경로에 똑같이 들어 있어 경로를 가르지도
    못한다. 실제로 imatinib 은 자신이 양성으로 예측돼, 넣고 세면 경로 4,885개가
    한꺼번에 사라진다. 후보 자신의 판정은 약의 성질이므로 따로 적는다

관문 3 에서 원자 경제성은 순위를 내는 값이지 자르는 값이 아니다. 몇 등까지
남길지를 우리가 정하면 그것이 곧 임의의 기준이 된다. 그래서 여기서 빼는 것은
원자 수지를 셀 수 없는 반응이 든 경로뿐이다. 템플릿이 시약을 빠뜨려 무엇이
더 떨어져 나가는지 알 수 없는 경로이고, 알 수 없는 것을 0 으로 두면 그 경로가
공짜로 유리해진다. 남은 경로의 차례는 매기되, 관문 4 에 몇 개를 넣을지는
ASKCOS 와 Parrot 의 실측 처리량이 정한다.

선택성 대리 지표(ReTReK STScore)는 관문으로 쓰지 않는다. 반응 6,603건 가운데
90.6% 에서 템플릿이 생성물을 하나만 내놓아 값이 1 로 같았다. 근거는
experiment/route/byproducts_summary.json 에 있다.
"""
import argparse, csv, gzip, json, time
from pathlib import Path

from rdkit import Chem, RDLogger

RDLogger.DisableLog("rdApp.*")
ROOT = Path(__file__).resolve().parent.parent
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]


def canon(smi):
    m = Chem.MolFromSmiles(smi)
    if m is None:
        return None
    for a in m.GetAtoms():
        a.SetAtomMapNum(0)
    return Chem.MolToSmiles(m)


def load_ames(path):
    """구조 하나에 판정 하나. 구조만 보는 예측이라 경로마다 다시 돌릴 것이 없다."""
    pos, scored = {}, set()
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["structure_status"] != "valid":
                continue
            c = canon(r["canonical_smiles"]) or r["canonical_smiles"]
            scored.add(c)
            if r["ames_prediction"] == "1":
                pos[c] = float(r["ames_score"])
    return pos, scored


def route_structures(route, target=None):
    """가는 길에 손대는 구조를 모은다. 출발물질과 중간체와 전구체를 센다.

    target 을 주면 그 구조는 뺀다. 최종 물질은 경로를 바꿔서 피할 수 있는 대상이
    아니고 모든 경로에 똑같이 들어 있어 경로를 가르지도 못한다.
    """
    out = set()
    for smi in route["starting_materials"]:
        c = canon(smi)
        if c:
            out.add(c)
    for st in route["steps"]:
        rs = st.get("rsmi") or ""
        if ">>" not in rs:
            continue
        for part in rs.replace(">>", ".").split("."):
            c = canon(part)
            if c:
                out.add(c)
    out.discard(target)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ames", default=str(ROOT / "experiment" / "tox" / "ames_raw_all.csv"))
    ap.add_argument("--out", default=str(ROOT / "experiment" / "route" / "funnel.json"))
    a = ap.parse_args()

    t0 = time.perf_counter()
    ames_pos, ames_scored = load_ames(a.ames)
    targets = {c["key"]: canon(c["smiles"]) for c in json.loads(
        (ROOT / "scripts" / "candidates.json").read_text(encoding="utf-8"))}
    cand_ames = {k: {"양성인가": c in ames_pos,
                     "양성 확률": round(ames_pos[c], 3) if c in ames_pos else None}
                 for k, c in targets.items()}
    per_cand = []

    for key in ORDER:
        routes = json.load(gzip.open(
            ROOT / "experiment" / key / "raw" / "aizynth_all_routes.json.gz",
            "rt", encoding="utf-8"))["routes"]
        bp = {r["route_id"]: r for r in json.load(gzip.open(
            ROOT / "experiment" / key / "raw" / "byproducts.json.gz",
            "rt", encoding="utf-8"))["routes"]}

        rec = {"물질": key, "들어간 경로 수": len(routes), "관문": []}

        # 관문 1 출발물질을 살 수 있는지
        g1_in = list(routes)
        g1_out = [r for r in g1_in if r["all_leaves_in_stock"]]
        g1_cut = [r for r in g1_in if not r["all_leaves_in_stock"]]
        rec["관문"].append({
            "번호": 1, "이름": "출발물질을 살 수 있는지",
            "기준": "경로의 잎이 모두 구매 가능 물질 목록에 있는가. AiZynthFinder 자신의 solved 정의",
            "들어간 경로 수": len(g1_in), "남은 경로 수": len(g1_out),
            "뺀 경로 수": len(g1_cut),
            "마지막으로 뺀 경로": ({
                "경로": g1_cut[-1]["route_id"], "단계 수": g1_cut[-1]["n_steps"],
                "잎": f'{g1_cut[-1]["leaves_in_stock"]}/{g1_cut[-1]["leaves_total"]}',
                "뺀 까닭": "출발물질 가운데 카탈로그에 없는 것이 있다",
            } if g1_cut else None)})

        # 관문 2 변이원성
        g2_out, g2_cut = [], []
        for r in g1_out:
            hit = sorted(s for s in route_structures(r, targets[key]) if s in ames_pos)
            (g2_cut if hit else g2_out).append((r, hit))
        rec["관문"].append({
            "번호": 2, "이름": "변이원성",
            "기준": ("가는 길에 손대는 구조 가운데 ReRx Ames 양성(확률 0.5 이상)이 "
                   "하나라도 있으면 뺀다. 후보 물질 자신은 빼고 센다"),
            "후보 자신을 빼고 세는 까닭": (
                "최종 물질은 과제가 정해 준 것이라 경로를 바꿔서 피할 수 있는 대상이 "
                "아니고, 모든 경로에 똑같이 들어 있어 경로를 가르지도 못한다. "
                "실제로 imatinib 은 자신이 양성으로 예측돼 넣고 세면 경로 4,885개가 "
                "한꺼번에 사라진다"),
            "들어간 경로 수": len(g1_out), "남은 경로 수": len(g2_out),
            "뺀 경로 수": len(g2_cut),
            "마지막으로 뺀 경로": ({
                "경로": g2_cut[-1][0]["route_id"], "단계 수": g2_cut[-1][0]["n_steps"],
                "양성 구조": g2_cut[-1][1][0],
                "양성 확률": round(ames_pos[g2_cut[-1][1][0]], 3),
                "뺀 까닭": "이 구조를 손으로 다뤄야 하는데 변이원성 양성으로 예측됐다",
            } if g2_cut else None)})
        g2_out = [r for r, _ in g2_out]

        # 관문 3 원자 경제성
        g3_out, g3_cut = [], []
        for r in g2_out:
            b = bp.get(r["route_id"])
            ok = b and b["steps_countable"] == b["steps_total"]
            (g3_out if ok else g3_cut).append(r)
        rec["관문"].append({
            "번호": 3, "이름": "원자 경제성",
            "기준": ("경로의 모든 반응에서 원자 수지를 셀 수 있는가. 셀 수 없는 반응은 "
                   "템플릿이 시약을 빠뜨린 것이라 무엇이 더 떨어져 나가는지 알 수 없다. "
                   "알 수 없는 것을 0 으로 두면 그 경로가 공짜로 유리해진다"),
            "들어간 경로 수": len(g2_out), "남은 경로 수": len(g3_out),
            "뺀 경로 수": len(g3_cut),
            "마지막으로 뺀 경로": ({
                "경로": g3_cut[-1]["route_id"], "단계 수": g3_cut[-1]["n_steps"],
                "셀 수 있던 반응": (f'{bp[g3_cut[-1]["route_id"]]["steps_countable"]}/'
                             f'{bp[g3_cut[-1]["route_id"]]["steps_total"]}'),
                "뺀 까닭": "원자 수지를 셀 수 없는 반응이 들어 있다",
            } if g3_cut else None)})

        # 남은 경로의 차례. 자르지 않고 매기기만 한다
        ranked = sorted(
            ({"경로": r["route_id"], "단계 수": r["n_steps"],
              "공동 생성물 무거운 원자 수": bp[r["route_id"]]["coproduct_heavy_atoms_total"]}
             for r in g3_out),
            key=lambda x: (x["공동 생성물 무거운 원자 수"], x["단계 수"]))
        rec["관문 3 까지 남은 경로의 차례"] = ranked
        rec["관문 3 까지 남은 경로 수"] = len(ranked)
        per_cand.append(rec)
        print(f'{key:14s} {len(routes):5d} -> {len(g1_out):5d} -> '
              f'{len(g2_out):5d} -> {len(g3_out):5d}')

    tot = {f"관문 {i} 까지 남은 경로 수": sum(c["관문"][i - 1]["남은 경로 수"]
                                      for c in per_cand) for i in (1, 2, 3)}
    tot["전수 경로 수"] = sum(c["들어간 경로 수"] for c in per_cand)
    out = {
        "관문의 차례를 정한 기준": (
            "경로 하나당 드는 계산 비용이 싼 관문부터 먹인다. 싼 관문이 먼저 많이 "
            "걸러 주면 비싼 관문에 들어갈 경로가 줄어든다"),
        "관문 1~3 을 전수 경로에 먹일 수 있는 까닭": (
            "셋 다 이 컴퓨터 안에서 끝난다. 1 은 경로 파일에 이미 있는 값이고, "
            "2 는 구조마다 한 번만 예측하면 되며, 3 은 RDKit 으로 세는 결정적인 값이다"),
        "관문으로 쓰지 않은 지표": {
            "이름": "ReTReK STScore (선택성 대리 지표)",
            "쓰지 않은 까닭": ("반응 6,603건 가운데 90.6% 에서 템플릿이 생성물을 하나만 "
                         "내놓아 값이 1 로 같았다. 경로를 가르지 못한다"),
            "근거": "experiment/route/byproducts_summary.json"},
        "관문 3 이 실제로 거른 경로 수": 0,
        "관문 3 이 아무것도 거르지 않은 까닭": (
            "원자 수지를 셀 수 없는 반응이 든 경로는 다섯 물질을 통틀어 2개(celecoxib)뿐이고, "
            "그 둘은 관문 2 에서 먼저 빠졌다. 그러므로 관문 3 은 거르는 자리가 아니라 "
            "남은 경로의 차례를 내는 자리다. 몇 등까지 남길지는 ASKCOS 와 Parrot 의 "
            "실측 처리량이 정한다"),
        "합계": tot, "물질별": per_cand,
        "후보 자신의 변이원성 판정": cand_ames,
        "변이원성 판정에 쓴 구조 수": len(ames_scored),
        "변이원성 양성 구조 수": len(ames_pos),
        "실행 시간 초": None,
    }
    out["실행 시간 초"] = round(time.perf_counter() - t0, 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("합계", json.dumps(tot, ensure_ascii=False))


if __name__ == "__main__":
    main()
