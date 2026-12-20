"""추천 경로 그림과 판정 요약 그림을 만든다.

  fig_route_<물질>.png  물질마다 제안한 경로의 반응식 (5장)
  fig_decision.png      경로 15개를 어떻게 갈랐는지

숫자를 손으로 적지 않는다. experiment/recommendation/routes.json 과
experiment/*/raw/reactions.json 에서만 읽는다.
캡션은 여기서 쓰지 않는다. facts.json 의 "그림 목록" 절에 있다.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle
from PIL import Image, ImageChops, ImageDraw, ImageFont
from rdkit import RDLogger
from rdkit.Chem import rdChemReactions
from rdkit.Chem.Draw import rdMolDraw2D

RDLogger.DisableLog("rdApp.*")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "figures"
ORDER = ["acetaminophen", "celecoxib", "imatinib", "lapatinib", "valsartan"]
# 300 이면 인쇄에 충분하다. 2000 으로 두면 그림 한 장이 2억 픽셀이 되어
# 워드 파일이 10 MB 를 넘고, 워드가 줄여 그리느라 글씨가 뭉갰다.
DPI = 300
KO_FONT = Path("C:/Windows/Fonts/malgun.ttf")


def setup_font() -> None:
    if KO_FONT.is_file():
        font_manager.fontManager.addfont(str(KO_FONT))
        plt.rcParams["font.family"] = font_manager.FontProperties(
            fname=str(KO_FONT)).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["savefig.bbox"] = "tight"
    plt.rcParams["figure.dpi"] = DPI


def load(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def draw_reaction(smiles: str, width: int, height: int) -> Image.Image:
    rxn = rdChemReactions.ReactionFromSmarts(smiles, useSmiles=True)
    drawer = rdMolDraw2D.MolDraw2DCairo(width, height)
    o = drawer.drawOptions()
    # 7500px 짜리 판에 선 굵기 2 를 주면 머리카락처럼 얇아져 인쇄하면
    # 흐릿하게 나온다. 판 크기에 맞춰 굵힌다.
    o.bondLineWidth = 10
    o.scaleBondWidth = False
    # 테두리 여백이 없어 가운데 구조가 잘린 판이 있었다.
    o.padding = 0.08
    drawer.DrawReaction(rxn)
    drawer.FinishDrawing()
    tmp = OUT / "_tmp_rec.png"
    tmp.write_bytes(drawer.GetDrawingText())
    img = Image.open(tmp).convert("RGB").copy()
    tmp.unlink(missing_ok=True)
    # RDKit 은 받은 판 한가운데에 반응식을 놓는다. 판이 반응식보다 훨씬 높으면
    # 위아래가 통째로 흰 띠가 되어 그림 한 장이 쪽의 절반을 잡아먹는다.
    # 흰 테두리를 잘라 내고 숨 쉴 만큼만 남긴다.
    box = ImageChops.difference(img, Image.new("RGB", img.size, "white")).getbbox()
    if box:
        pad = 40
        left = max(0, box[0] - pad)
        top = max(0, box[1] - pad)
        right = min(img.width, box[2] + pad)
        bottom = min(img.height, box[3] + pad)
        img = img.crop((left, top, right, bottom))
    return img


def fig_route(rec, key: str) -> Path:
    """한 물질이 제안받은 경로의 반응식을 그린다. 물질마다 그림 한 장이다."""
    try:
        head = ImageFont.truetype(str(KO_FONT), 150)
        sub = ImageFont.truetype(str(KO_FONT), 115)
    except Exception:
        head = sub = ImageFont.load_default()

    v = {c["candidate"]: c for c in rec["candidates"]}[key]
    rank = v["recommended_route_rank"]
    rxns = [r for r in load(f"experiment/{key}/raw/reactions.json")["reactions"]
            if int(r["route_rank"]) == rank]
    rxns.sort(key=lambda r: -int(r["depth"]))   # 출발물질 쪽부터 그린다

    # 구조 이미지가 배점에 든다. 확대해도 선이 뭉개지지 않게 다섯 배로 그린다.
    W, RXN_H, GAP = 7500, 1560, 140
    # 경로 번호는 1 부터 센다. 저장된 자료는 0 부터 세므로 여기서 1 을 더한다.
    # 제목에 단계 수를 적지 않는다. 적으면 반응 한 번으로 끝나는 물질에서
    # `1단계` 가 제목과 줄 이름에 두 번 찍힌다.
    title = f"{key}   후보 {rank + 1}"
    imgs = [draw_reaction(r["reaction_smiles"], W, RXN_H) for r in rxns]
    # 잘라 내고 나면 줄마다 너비가 다르다. 가장 넓은 줄에 판을 맞추고
    # 나머지는 가운데로 놓는다.
    cw = max(i.width for i in imgs)
    h = 230 + sum(i.height for i in imgs) + GAP * len(imgs)
    canvas = Image.new("RGB", (cw, h), "white")
    d = ImageDraw.Draw(canvas)
    d.text((50, 40), title, fill="black", font=head)
    y = 230
    for n, im in enumerate(imgs, 1):
        # 반응 한 번으로 끝나면 줄 이름을 달지 않는다. 달 것이 하나뿐이라
        # 이름이 가리키는 것이 없고, 제목과 겹쳐 읽힌다.
        if len(imgs) > 1:
            d.text((60, y), f"{n}단계", fill="#555555", font=sub)
        canvas.paste(im, ((cw - im.width) // 2, y + GAP))
        y += im.height + GAP
    p = OUT / f"fig_route_{key}.png"
    canvas.save(p)
    return p


def fig_decision(rec) -> Path:
    """경로 15개가 어떻게 갈렸는지를 한 장에 놓는다."""
    fig, ax = plt.subplots(figsize=(9.6, 5.4))
    by_cand = {v["candidate"]: v for v in rec["candidates"]}

    # 원래 쓰던 #1b5e20 과 #b71c1c 는 너무 어두워 넉 장이 다 칙칙해 보였다.
    # 흰 글씨가 읽히는 선에서 한 단계씩 밝게 올렸다.
    colours = {"추천": "#2f9e5e", "독성으로 제외": "#d6453f",
               "조건으로 제외": "#e8862a", "남았으나 미채택": "#a8aeb5"}

    for row, key in enumerate(ORDER):
        v = by_cand[key]
        for r in sorted(v["routes"], key=lambda x: x["route_rank"]):
            col = r["route_rank"]
            axes = {e["axis"] for e in r["exclusion_reasons"]}
            if r["recommended"]:
                label = "추천"
            elif "독성" in axes:
                label = "독성으로 제외"
            elif "조건" in axes:
                label = "조건으로 제외"
            else:
                label = "남았으나 미채택"
            ax.add_patch(Rectangle((col - 0.44, row - 0.38), 0.88, 0.76,
                                   facecolor=colours[label], edgecolor="white",
                                   linewidth=2))
            # 두 줄을 row 를 가운데 두고 위아래로 똑같이 벌린다.
            tox = r["tox_positive"]
            ax.text(col, row - 0.15, f"변이원성 {tox}건",
                    ha="center", va="center", color="white", fontsize=9.5)
            ax.text(col, row + 0.15, f"{r['steps']}단계",
                    ha="center", va="center", color="white", fontsize=12.5,
                    fontweight="bold")

    ax.set_xlim(-0.6, 2.6)
    ax.set_ylim(-0.6, len(ORDER) - 0.4)
    ax.set_xticks(range(3))
    ax.set_xticklabels([f"후보 {i + 1}" for i in range(3)],
                       fontsize=12, fontweight="bold")
    ax.set_yticks(range(len(ORDER)))
    # 화합물 이름이 이 그림에서 가장 먼저 읽혀야 할 글이다
    ax.set_yticklabels(ORDER, fontsize=12.5, fontweight="bold")
    ax.invert_yaxis()
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)
    handles = [Rectangle((0, 0), 1, 1, facecolor=c) for c in colours.values()]
    ax.legend(handles, colours.keys(), loc="upper center",
              bbox_to_anchor=(0.5, 1.12), ncol=4, frameon=False, fontsize=11)
    fig.tight_layout()
    p = OUT / "fig_decision.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def main() -> None:
    setup_font()
    OUT.mkdir(parents=True, exist_ok=True)
    rec = load("experiment/recommendation/routes.json")
    made = [fig_decision(rec)] + [fig_route(rec, k) for k in ORDER]
    for p in made:
        print(f"  {p.relative_to(ROOT)}  {p.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
