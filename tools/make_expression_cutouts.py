#!/usr/bin/env python3
"""腰上立ち絵シート（materials/waist-sheets/）から表情差分を切り出し、
背景を透過して img/character/<name>/<expression>.png に保存する（ADR-0017）。

- 素材は「同じ人物の腰上立ち姿×表情3種を横に並べたシート」。
  設定画（materials/character-sheets/）を参照に画像生成したもの
  （生成経緯・プロンプトは materials/waist-sheets/README.md）。
  バストアップ切り抜きだと胸から下が消えて見えるため腰上にした。
- シートを横に3等分して各表情を切り出す。3体が等間隔でない素材では
  隣の人物が端に写り込むことがあるため、中央の人物とつながっていない
  成分を落として除去する。
- 背景除去は rembg（u2net_human_seg）。アルファはレベル補正で締めて
  輪郭をはっきりさせる。下端フェードはしない（端が透明に溶けると
  幽霊っぽく見えるため、2026-12-15 安田指摘、ADR-0016）。
- ただし藤堂・拓也は平塗り版（ADR-0025）で濃色の服が背景に近く、
  rembgが胴体まで消してしまうため、無地背景との色差＋外周からの
  連結成分で背景を判定する方式を使う。
実行: python3 tools/make_expression_cutouts.py [name ...]
（rembg[cpu]、Pillow、scipy が必要。初回はモデルをダウンロードする。
名前を指定すると、その人物だけ再生成する）
"""
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# name -> シートに左から並ぶ表情の順
EXPRESSIONS = {
    "shinohara": ["normal", "smile", "angry"],
    "kazuko": ["normal", "smile", "angry"],
    "okabe": ["normal", "smile", "serious"],
    "kubota": ["normal", "smile", "angry"],
    "mio": ["smile", "sad", "surprised"],
    "aoi": ["normal", "smile", "surprised"],
    "todo": ["smile", "normal", "angry"],
    "takuya": ["smile", "serious", "sad"],
    "landlady": ["normal", "smile", "sad"],
}

TARGET_HEIGHT = 720  # 表示は高さ300px前後。Retina分を見て約2.4倍

# rembgが濃色の服を消してしまう人物は色差方式で切り抜く（ADR-0025）
CHROMA_NAMES = set(EXPRESSIONS)  # ADR-0026: 白い紙背景のため全員色差方式（未完成の白抜けを残す）


def keep_center_component(alpha):
    """中央付近の人物とつながっていない成分（隣の人物の写り込み）を落とす。"""
    mask = alpha > 40
    h, w = mask.shape
    seed = None
    for y in range(h):
        if mask[y, w // 2]:
            seed = (y, w // 2)
            break
    if seed is None:
        return alpha
    seen = np.zeros_like(mask)
    queue = deque([seed])
    seen[seed] = True
    while queue:
        y, x = queue.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                queue.append((ny, nx))
    near = np.array(Image.fromarray((seen * 255).astype(np.uint8))
                    .filter(ImageFilter.MaxFilter(5))) > 0
    return np.where(near, alpha, 0).astype(np.uint8)


def harden_alpha(alpha, low=48, high=176):
    """アルファのレベルを締め、輪郭のはっきりした切り抜きにする（ADR-0016）。"""
    scaled = (alpha.astype(np.float32) - low) * 255.0 / (high - low)
    return np.clip(scaled, 0, 255).astype(np.uint8)


def chroma_alpha(crop):
    """無地背景との色差でアルファを作る（藤堂・拓也用、ADR-0025）。

    背景色はクロップ外周の中央値。背景候補（色差30未満）のうち
    外周につながる成分だけを背景とし、服の内側の近似色は残す。
    輪郭の色かぶりを落とすため1px侵食してからぼかし、レベルを締める。
    """
    from scipy import ndimage

    arr = np.array(crop).astype(np.float32)
    border = np.concatenate([
        arr[:15].reshape(-1, 3), arr[-15:].reshape(-1, 3),
        arr[:, :15].reshape(-1, 3), arr[:, -15:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    dist = np.sqrt(((arr - bg) ** 2).sum(axis=2))
    lab, _ = ndimage.label(dist < 14)
    border_labels = set(np.unique(np.concatenate(
        [lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    bgmask = np.isin(lab, list(border_labels))
    alpha = np.where(
        bgmask, np.clip((dist - 4) / 12 * 255, 0, 255), 255).astype(np.uint8)
    alpha = np.array(Image.fromarray(alpha).filter(ImageFilter.MinFilter(3)))
    alpha = np.array(Image.fromarray(alpha).filter(
        ImageFilter.GaussianBlur(0.7)))
    alpha = harden_alpha(alpha, low=40, high=200)
    # 最大成分だけ残す（隣の人物の写り込み除去）
    lab2, n2 = ndimage.label(alpha > 40)
    if n2 > 1:
        sizes = ndimage.sum(alpha > 40, lab2, range(1, n2 + 1))
        alpha = np.where(lab2 == int(np.argmax(sizes)) + 1,
                         alpha, 0).astype(np.uint8)
    return alpha


def main():
    targets = sys.argv[1:]
    unknown = [name for name in targets if name not in EXPRESSIONS]
    if unknown:
        raise SystemExit(f"unknown character(s): {', '.join(unknown)}")
    session = None
    if any(n not in CHROMA_NAMES for n in EXPRESSIONS if not targets or n in targets):
        from rembg import new_session
        session = new_session("u2net_human_seg")
    for name, expressions in EXPRESSIONS.items():
        if targets and name not in targets:
            continue
        sheet = Image.open(os.path.join(
            ROOT, "materials/waist-sheets",
            f"{name}-waist-sheet.png")).convert("RGB")
        out_dir = os.path.join(ROOT, "img/character", name)
        os.makedirs(out_dir, exist_ok=True)
        width, height = sheet.size
        for i, expression in enumerate(expressions):
            crop = sheet.crop((width * i // 3, 0,
                               width * (i + 1) // 3, height))
            if name in CHROMA_NAMES:
                arr = np.dstack([np.array(crop), chroma_alpha(crop)])
            else:
                from rembg import remove
                cut = remove(crop, session=session)
                arr = np.array(cut)
                alpha = keep_center_component(arr[:, :, 3])
                arr[:, :, 3] = harden_alpha(alpha)
            img = Image.fromarray(arr, "RGBA")
            bbox = img.getbbox()
            if bbox:
                img = img.crop(bbox)
            padded = Image.new("RGBA", (img.width + 48, img.height + 24),
                               (0, 0, 0, 0))
            padded.paste(img, (24, 24), img)
            img = padded
            if img.height != TARGET_HEIGHT:
                new_w = round(img.width * TARGET_HEIGHT / img.height)
                img = img.resize((new_w, TARGET_HEIGHT), Image.LANCZOS)
            out = os.path.join(out_dir, f"{expression}.png")
            img.save(out, optimize=True)
            print(out, img.size, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
