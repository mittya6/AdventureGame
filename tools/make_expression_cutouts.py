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
実行: python3 tools/make_expression_cutouts.py [name ...]
（rembg[cpu] と Pillow が必要。初回はモデルをダウンロードする。
名前を指定すると、その人物だけ再生成する）
"""
import os
import sys
from collections import deque

import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove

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
}

TARGET_HEIGHT = 720  # 表示は高さ300px前後。Retina分を見て約2.4倍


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


def main():
    targets = sys.argv[1:]
    unknown = [name for name in targets if name not in EXPRESSIONS]
    if unknown:
        raise SystemExit(f"unknown character(s): {', '.join(unknown)}")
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
            cut = remove(crop, session=session)
            arr = np.array(cut)
            alpha = keep_center_component(arr[:, :, 3])
            alpha = harden_alpha(alpha)
            arr[:, :, 3] = alpha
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
