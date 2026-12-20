"""보고서 그림 5종을 report/figures/ 에 만든다.

그림은 raw 기록에서만 만든다. 숫자를 손으로 적지 않는다.
캡션은 이 스크립트가 쓰지 않는다. 캡션은 .claude/skills/organic-synthesis-final-report/references/facts.json 의 "그림 목록" 절에 있다.

  fig1_candidates.png  후보 분자 구조와 크기 지표
  fig2_routes.png       후보별 최상위 합성 경로 (정방향)
  fig3_yields.png       수율 모델의 학습 범위 안과 밖
  fig4_tox.png          역할별 변이원성 점수
  fig5_status.png       예산별 탐색 성공 경로 수
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib import font_manager
from PIL import Image
from rdkit import Chem, RDLogger
from rdkit.Chem import rdChemReactions
from rdkit.Chem import Draw
from rdkit.Chem.Draw import rdMolDraw2D

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "figures"
ORDER = ["celecoxib", "imatinib", "lapatinib", "valsartan", "acetaminophen"]
RUNGS = [100, 300, 1000, 3000, 10000]
# 300 이면 인쇄에 충분하다. 2000 은 그림 한 장을 1억 픽셀로 만들어
# 워드 파일을 10 MB 넘게 불렸다
DPI = 300

KO_FONT = Path("C:/Windows/Fonts/malgun.ttf")


def setup_font() -> None:
    if KO_FONT.is_file():
        font_manager.fontManager.addfont(str(KO_FONT))
        name = font_manager.FontProperties(fname=str(KO_FONT)).get_name()
        plt.rcParams["font.family"] = name
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["savefig.bbox"] = "tight"
    plt.rcParams["figure.dpi"] = DPI


def load(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def candidates() -> dict:
    return {c["key"]: c for c in load(ROOT / "scripts" / "candidates.json")}


# ---------------------------------------------------------------- 그림 1
def fig1(cands: dict) -> Path:
    """후보 5종의 구조만 그린다.

    한 줄에 다섯을 놓으면 쪽 너비에 맞출 때 분자 하나가 2.6 cm 로 줄어 글자가
    뭉갠다. 3 + 2 로 나누어 두 줄로 쌓으면 같은 너비에서 분자가 두 배 커진다.

    아랫줄은 둘뿐이라 세 칸짜리 판에 놓으면 왼쪽으로 쏠린다. 칸 수를 분자 수에
    맞추고 쌓을 때 가운데로 맞춘다.
    """
    def plate(keys: list[str], out: Path) -> Path:
        mols, legends = [], []
        for key in keys:
            c = cands[key]
            m = Chem.MolFromSmiles(c["smiles"])
            Chem.rdDepictor.Compute2DCoords(m)
            mols.append(m)
            legends.append(f"{c['key']}   {c['formula']}   MW {c['mw']}")
        # 칸을 키워도 범례 글꼴은 따라 커지지 않아 이름이 보이지 않았다.
        opts = Draw.rdMolDraw2D.MolDrawOptions()
        opts.legendFontSize = 72
        opts.legendFraction = 0.12
        grid = Draw.MolsToGridImage(mols, molsPerRow=len(keys),
                                    subImgSize=(1680, 1380),
                                    legends=legends, useSVG=False,
                                    drawOptions=opts)
        grid.save(out)
        return out

    # 큰 것부터 작은 것 차례로 놓는다. 그래야 그림 설명이 그림과 맞는다.
    order = sorted(ORDER, key=lambda k: -cands[k]["heavy_atoms"])
    top = plate(order[:3], OUT / "_fig1_top.png")
    bottom = plate(order[3:], OUT / "_fig1_bottom.png")
    return stack([top, bottom], OUT / "fig1_candidates.png")


def stack(paths: list[Path], out: Path) -> Path:
    # 좁은 쪽을 넓은 쪽 너비로 늘려 붙이면 아랫줄 분자 둘이 윗줄 셋보다 커진다.
    # 크기는 그대로 두고 가운데로 맞춘다.
    imgs = [Image.open(p).convert("RGB") for p in paths]
    width = max(i.width for i in imgs)
    total = sum(i.height for i in imgs)
    canvas = Image.new("RGB", (width, total), "white")
    y = 0
    for i in imgs:
        canvas.paste(i, ((width - i.width) // 2, y))
        y += i.height
    canvas.save(out)
    for p in paths:
        p.unlink(missing_ok=True)
    return out


# ---------------------------------------------------------------- 그림 2
def route_steps(key: str) -> list[str]:
    """최상위 경로(route_rank 0)의 반응을 정방향 순서로 돌려준다."""
    rxn = load(ROOT / "experiment" / key / "raw" / "reactions.json")
    top = [r for r in rxn["reactions"] if r.get("route_rank") == 0]
    top.sort(key=lambda r: -r.get("depth", 0))   # 깊은 쪽이 먼저 일어나는 반응
    return [r["reaction_smiles"] for r in top]


def draw_reaction(rxn_smiles: str, width: int = 1400, height: int = 240) -> Image.Image:
    rxn = rdChemReactions.ReactionFromSmarts(rxn_smiles, useSmiles=True)
    drawer = rdMolDraw2D.MolDraw2DCairo(width, height)
    opts = drawer.drawOptions()
    opts.bondLineWidth = 2
    drawer.DrawReaction(rxn)
    drawer.FinishDrawing()
    png = OUT / "_tmp_rxn.png"
    png.write_bytes(drawer.GetDrawingText())
    img = Image.open(png).convert("RGB").copy()
    png.unlink(missing_ok=True)
    return img


def fig2(cands: dict) -> Path:
    from PIL import ImageDraw, ImageFont
    try:
        font = ImageFont.truetype(str(KO_FONT), 26)
    except Exception:
        font = ImageFont.load_default()

    blocks = []
    for key in ORDER:
        steps = route_steps(key)
        label = f"{cands[key]['key']}: {len(steps)}단계"
        head = Image.new("RGB", (1400, 44), "white")
        ImageDraw.Draw(head).text((12, 8), label, fill="black", font=font)
        blocks.append(head)
        for i, s in enumerate(steps, start=1):
            img = draw_reaction(s)
            d = ImageDraw.Draw(img)
            d.text((8, 6), f"{i}", fill="#777777", font=font)
            blocks.append(img)
        sep = Image.new("RGB", (1400, 10), "white")
        ImageDraw.Draw(sep).line([(20, 5), (1380, 5)], fill="#cccccc", width=2)
        blocks.append(sep)

    tmp = []
    for n, b in enumerate(blocks):
        p = OUT / f"_fig2_{n:03d}.png"
        b.save(p)
        tmp.append(p)
    return stack(tmp, OUT / "fig2_routes.png")


# ---------------------------------------------------------------- 그림 3
def fig3() -> Path:
    yb_in = load(ROOT / "experiment" / "yield" / "yieldbert_in_domain.json")
    yb_our = load(ROOT / "experiment" / "yield" / "yieldbert_our_routes.json")
    drfp = load(ROOT / "experiment" / "yield" / "drfp.json")

    true_key = next((k for k in ("yield_true_percent", "y_true", "true")
                     if k in yb_in["rows"][0]), None)
    pred_key = next((k for k in ("yield_pred_percent", "y_pred", "pred")
                     if k in yb_in["rows"][0]), None)
    t = [r[true_key] for r in yb_in["rows"]]
    p = [r[pred_key] for r in yb_in["rows"]]
    our_yb = [r["yield_pred_percent"] for r in yb_our["rows"]]
    our_drfp = [r["yield_pred_percent"] for r in drfp["our_routes"]["rows"]]

    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.3))

    ax = axes[0]
    ax.scatter(t, p, s=8, alpha=0.35, color="#2e7fd4", edgecolors="none")
    ax.plot([0, 100], [0, 100], color="#999999", lw=1, ls="--")
    ax.set_xlabel("실측 수율 (%)")
    ax.set_ylabel("예측 수율 (%)")
    ax.set_title(f"Yield-BERT, 학습 범위 안 (n={yb_in['n']})", fontsize=10)
    ax.text(3, 93, f"MAE {yb_in['mae']:.3f}\nr² {yb_in['r2']:.4f}", fontsize=9, va="top")
    ax.set_xlim(-3, 103)
    ax.set_ylim(-3, 103)

    ax = axes[1]
    data = [p, our_yb]
    ax.boxplot(data, tick_labels=["학습 범위 안\n예측", "탐색으로 얻은\n경로 예측"], widths=0.5)
    for i, d in enumerate(data, start=1):
        ax.scatter([i] * len(d), d, s=6, alpha=0.25, color="#2e7fd4", edgecolors="none")
    mean = yb_in["normalization"]["mean"]
    ax.axhline(mean, color="#e8613c", lw=1.2, ls="--")
    ax.text(2.42, mean + 1.5, f"학습 평균 {mean:.2f}", fontsize=8,
            color="#e8613c", ha="right",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2))
    ax.set_ylabel("예측 수율 (%)")
    ax.set_title(f"Yield-BERT 예측의 퍼짐 (표준편차 "
                 f"{statistics.stdev(p):.2f} → {statistics.stdev(our_yb):.2f})", fontsize=10)

    ax = axes[2]
    # 좁은 두 모델이 전부 범위 밖을 내서 수율 축이 비었다. USPTO 로 다시 학습한
    # 모델에서 반응마다 학습 집합 최근접 이웃과의 유사도를 재고, 그 선으로 가른다.
    up = load(ROOT / "experiment" / "yield" / "drfp_uspto.json")
    cut = up["domain_check"]["cutoff"]
    sims = sorted((r["nearest_train_tanimoto"], r["in_domain"]) for r in up["rows"])
    xs = range(1, len(sims) + 1)
    ax.bar(xs, [v for v, _ in sims], width=0.78,
           color=["#2e7fd4" if ok else "#e8613c" for _, ok in sims])
    ax.axhline(cut, color="#555555", lw=1.2, ls="--")
    ax.text(1, cut + 0.03, f"범위 경계 {cut}", fontsize=8,
            color="#555555", ha="left",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2))
    n_in = up["domain_check"]["n_in_domain"]
    ax.text(1, 0.93, f"범위 안 {n_in}개 / 밖 {len(sims) - n_in}개", fontsize=9, va="top")
    ax.set_xlabel("우리 경로의 반응 (유사도 순)")
    ax.set_ylabel("학습 반응과의 Tanimoto 유사도")
    ax.set_title("USPTO 로 다시 학습한 모델의 적용 범위", fontsize=10)
    ax.set_ylim(0, 1.0)
    ax.set_xticks([])

    out = OUT / "fig3_yields.png"
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


# ---------------------------------------------------------------- 그림 4
def fig4() -> Path:
    tox = load(ROOT / "experiment" / "tox" / "ames.json")
    rows = [r for r in tox["rows"] if r.get("ames_score") is not None]
    roles = ["후보", "중간체", "출발물질·시약"]
    colors = {"후보": "#2e7fd4", "중간체": "#3fa66a", "출발물질\u00b7시약": "#e8613c"}
    # 자료의 역할 이름에는 가운뎃점이 박혀 있다. 그림에는 쉼표로 바꿔 쓴다.
    shown = {r: r.replace("\u00b7", ", ") for r in roles}

    fig, ax = plt.subplots(figsize=(8, 3.8))
    rng = __import__("random").Random(42)
    for y, role in enumerate(roles):
        vals = [r["ames_score"] for r in rows if r["role"] == role]
        ys = [y + rng.uniform(-0.16, 0.16) for _ in vals]
        ax.scatter(vals, ys, s=46, alpha=0.75, color=colors[role],
                   edgecolors="white", linewidths=0.6,
                   label=f"{shown[role]} (n={len(vals)})")
    ax.axvline(float(tox["threshold"]), color="#555555", lw=1.2, ls="--")
    ax.text(float(tox["threshold"]) + 0.01, 2.42, f"임계값 {tox['threshold']}",
            fontsize=9, color="#555555")
    ax.set_yticks(range(len(roles)))
    ax.set_yticklabels([shown[r] for r in roles])
    ax.set_xlabel("Ames 점수 (보정 전 양성 클래스 확률, 순위로만 읽는다)")
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.6, 2.6)
    ax.invert_yaxis()
    # 오른쪽 아래에 두면 점수가 가장 높은 양성 두 점을 덮는다. 축 밖으로 뺀다.
    ax.legend(fontsize=9, loc="upper left", bbox_to_anchor=(1.01, 1.0),
              framealpha=1.0, borderaxespad=0.0)
    ax.grid(axis="x", alpha=0.25)

    out = OUT / "fig4_tox.png"
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


# ---------------------------------------------------------------- 그림 5
def fig5(cands: dict) -> Path:
    series = {}
    for key in ORDER:
        vals = []
        for n in RUNGS:
            if n == 10000:
                rec = load(ROOT / "experiment" / key / "raw" / "aizynth_run.json")
            else:
                rec = load(ROOT / "experiment" / key / "raw" / f"aizynth_ladder_{n}.json")
            vals.append(rec["statistics"]["number_of_solved_routes"])
        series[key] = vals

    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    palette = ["#2e7fd4", "#e8613c", "#3fa66a", "#8c5bd4", "#e0a52b"]

    # 경로 수는 상한을 올려도 수렴하지 않는다. 읽어야 할 것은 수렴이 아니라
    # valsartan 이 낮은 상한에서 경로를 하나도 못 찾았다는 점이다.
    for (key, vals), color in zip(series.items(), palette):
        ax.plot(RUNGS, [max(v, 0.5) for v in vals], marker="o", ms=4.5,
                color=color, lw=1.6, label=key)
        for x, v in zip(RUNGS, vals):
            if v == 0:
                ax.scatter([x], [0.5], marker="x", s=64, color=color, zorder=5)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("탐색 반복 상한 (회)")
    ax.set_ylabel("찾은 경로 수")
    ax.set_xticks(RUNGS); ax.set_xticklabels([f"{n:,}" for n in RUNGS])
    ax.set_yticks([0.5, 1, 10, 100, 1000])
    ax.set_yticklabels(["0", "1", "10", "100", "1,000"])
    ax.annotate("valsartan: 경로 0", xy=(300, 0.5), xytext=(330, 3.2),
                fontsize=8.5, color="#8c5bd4",
                arrowprops=dict(arrowstyle="->", color="#8c5bd4", lw=1.1))
    ax.legend(fontsize=8, frameon=False)
    ax.grid(alpha=0.22, which="both")

    out = OUT / "fig5_status.png"
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return out


# ---------------------------------------------------------------- 회귀기 비교
def fig_regressor() -> Path:
    """같은 지문과 같은 분할로 회귀기 일곱 가지를 견준 결과.

    개발자가 공개한 저장소는 USPTO 에 XGBoost 하나만 쓰지만 AZ 에는 XGBoost, RandomForest,
    MLP 세 변형을 준다. 어느 쪽이 USPTO 에서 나은지는 적혀 있지 않아 방식이
    다른 것을 넓게 깔고 직접 쟀다. 고른 근거를 숫자로 남기려는 그림이다.
    """
    up = load(ROOT / "experiment" / "yield" / "drfp_uspto.json")
    cmp = up["regressor_comparison"]
    chosen = up["regressor_chosen"]
    order = sorted(cmp, key=lambda n: cmp[n]["r2"])

    picked, author, plain = "#2e7fd4", "#8fb8e3", "#c9d2dc"

    def colour(n):
        if n == chosen:
            return picked
        return author if cmp[n].get("from_author_repo") else plain

    # 위아래로 쌓았더니 세로로 길어져 쪽을 많이 먹었다. 작게 나오던 까닭은
    # 배치가 아니라 `to_docx.py` 의 높이 상한이었고 그것을 풀었으므로, 칸 둘은
    # 본디대로 좌우에 나란히 둔다.
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.6))
    for ax, key, title, fmt in (
        (axes[0], "r2", "R²", "{:.3f}"),
        (axes[1], "mae", "MAE (%p)", "{:.1f}"),
    ):
        vals = [cmp[n][key] for n in order]
        ax.barh(range(len(order)), vals, height=0.62,
                color=[colour(n) for n in order])
        # R2 는 음수가 나올 수 있다. 음수 막대가 축 범위 밖으로 뻗으면
        # 저장할 때 그림이 통째로 늘어나므로, 범위를 양쪽으로 잡는다.
        lo, hi = min(min(vals), 0.0), max(vals)
        pad = (hi - lo) * 0.22
        for i, v in enumerate(vals):
            ax.text(v, i, " " + fmt.format(v) if v >= 0 else fmt.format(v) + " ",
                    va="center", ha="left" if v >= 0 else "right", fontsize=8)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([n for n in order], fontsize=8)
        ax.set_xlim(lo - (pad if lo < 0 else 0), hi + pad)
        if lo < 0:
            ax.axvline(0, color="#888888", linewidth=0.8)
        ax.set_title(title, fontsize=10)
        ax.tick_params(labelsize=8)
        ax.grid(axis="x", alpha=0.22)
        ax.set_axisbelow(True)

    handles = [Patch(facecolor=picked, label=f"수율 예측에 쓴 {chosen}"),
               Patch(facecolor=author, label="개발자가 공개한 저장소가 쓴 알고리즘"),
               Patch(facecolor=plain, label="비교를 위해 추가한 알고리즘")]
    # 범례는 두 축 아래 가운데에 하나만 둔다. 축 안에 두면 잘린다.
    for ax in axes:
        leg = ax.get_legend()
        if leg is not None:
            leg.remove()
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=8.5,
               bbox_to_anchor=(0.5, 0.0), frameon=False)

    ref = up.get("author_reference") or {}
    if ref:
        # 저자 값은 자료를 above 와 below 둘로 나눈 두 결과이지 한 구간이 아니다.
        line = " / ".join(f"{v['r2']:.3f}" for v in ref.values())
        axes[0].set_xlabel(f"개발자가 USPTO 자료에서 보고한 R²: {line} (자료를 둘로 나눈 두 결과)",
                           fontsize=7.5, color="#555555")

    out = OUT / "fig_regressor.png"
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(out)
    plt.close(fig)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    setup_font()
    cands = candidates()
    made = [fig1(cands), fig_regressor(), fig2(cands), fig3(), fig4(), fig5(cands)]
    for p in made:
        img = Image.open(p)
        print(f"{p.relative_to(ROOT).as_posix()}  {img.width}x{img.height}  "
              f"{p.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
