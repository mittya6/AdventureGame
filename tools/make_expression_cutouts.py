#!/usr/bin/env python3
"""設定画（materials/character-sheets/）の表情差分バストアップを切り出し、
背景を透過して img/character/<name>/<expression>.png に保存する（ADR-0016）。

- 切り出し範囲は設定画の構成（左に全身、右に表情差分3つ）に合わせた固定比率。
  設定画を作り直したら BOXES の見直しと目視確認が必要。
- 背景除去は rembg（u2net_human_seg）。隣の表情差分が端に写り込む場合は、
  中央の人物とつながっていない成分を落として除去する。
- アルファはレベル補正で締めて輪郭をはっきりさせる。下端フェードは
  しない（端が透明に溶けると幽霊っぽく見えるため、2026-12-15 安田指摘）。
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

# name -> [(expression, (x0, y0, x1, y1) 比率), ...]（設定画の表情差分の並び順）
BOXES = {
    "shinohara": [("normal", (.585, .02, .895, .335)),
                  ("smile", (.585, .345, .895, .655)),
                  ("angry", (.585, .665, .895, .985))],
    "kubota": [("normal", (.605, .02, .915, .335)),
               ("smile", (.605, .345, .915, .655)),
               ("angry", (.605, .665, .915, .985))],
    "kazuko": [("normal", (.30, .20, .50, .72)),
               ("smile", (.54, .20, .74, .72)),
               ("angry", (.78, .20, .98, .72))],
    "aoi": [("normal", (.30, .24, .505, .77)),
            ("smile", (.54, .24, .745, .77)),
            ("surprised", (.78, .24, .985, .77))],
    "todo": [("smile", (.30, .23, .505, .72)),
             ("normal", (.54, .23, .745, .72)),
             ("angry", (.78, .23, .985, .72))],
    "mio": [("smile", (.295, .17, .51, .67)),
            ("sad", (.535, .17, .75, .67)),
            ("surprised", (.775, .17, .995, .67))],
    # 岡部は帽子・肩が広い。帽子全体が入るよう切り出しを広めに取る
    # （隣の写り込みは成分除去で落とす。2026-12-15、余白追加だけでは
    # 切り抜き自体で欠けた帽子の左側が戻らなかったため再生成した）
    "okabe": [("normal", (.25, .06, .535, .72)),
              ("smile", (.50, .06, .79, .72)),
              ("serious", (.755, .06, 1.0, .72))],
    "takuya": [("smile", (.285, .20, .515, .78)),
               ("serious", (.535, .20, .76, .78)),
               ("sad", (.78, .20, 1.0, .78))],
}

TARGET_HEIGHT = 560  # 表示は高さ300px前後。Retina分を見て約2倍


def keep_center_component(alpha):
    """中央付近の人物とつながっていない成分（隣の差分の写り込み）を落とす。"""
    mask = alpha > 40
    h, w = mask.shape
    # 中央列で最も上にある不透明ピクセル（頭部）を種にする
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
    # 成分の外は完全透過。境界の半透明は成分の近傍だけ残す
    near = np.array(Image.fromarray((seen * 255).astype(np.uint8))
                    .filter(ImageFilter.MaxFilter(5))) > 0
    return np.where(near, alpha, 0).astype(np.uint8)


def harden_alpha(alpha, low=48, high=176):
    """アルファのレベルを締め、輪郭のはっきりした切り抜きにする。

    rembg のアルファは縁で数pxかけて緩やかに落ちるため、そのままだと
    設定画の暗い背景色が半透明に残り、端が溶けた幽霊っぽい見た目になる。
    low 以下を完全透過、high 以上を完全不透明に寄せて半透明帯を狭める。
    アンチエイリアスとして中間値は残す（完全な二値化はしない）。
    """
    scaled = (alpha.astype(np.float32) - low) * 255.0 / (high - low)
    return np.clip(scaled, 0, 255).astype(np.uint8)


def main():
    targets = sys.argv[1:]
    unknown = [name for name in targets if name not in BOXES]
    if unknown:
        raise SystemExit(f"unknown character(s): {', '.join(unknown)}")
    session = new_session("u2net_human_seg")
    for name, expressions in BOXES.items():
        if targets and name not in targets:
            continue
        sheet = Image.open(os.path.join(
            ROOT, "materials/character-sheets", f"{name}-sheet.png")).convert("RGB")
        out_dir = os.path.join(ROOT, "img/character", name)
        os.makedirs(out_dir, exist_ok=True)
        width, height = sheet.size
        for expression, (x0, y0, x1, y1) in expressions:
            crop = sheet.crop((int(x0 * width), int(y0 * height),
                               int(x1 * width), int(y1 * height)))
            cut = remove(crop, session=session)  # RGBA
            arr = np.array(cut)
            alpha = keep_center_component(arr[:, :, 3])
            alpha = harden_alpha(alpha)
            arr[:, :, 3] = alpha
            img = Image.fromarray(arr, "RGBA")
            bbox = img.getbbox()
            if bbox:
                img = img.crop(bbox)
            # 透明余白を足す。帽子など幅の広い部分が画像端に張り付くと、
            # 風景の左端で切れて見えるため（岡部で発生、2026-12-15）
            padded = Image.new("RGBA", (img.width + 88, img.height + 22),
                               (0, 0, 0, 0))
            padded.paste(img, (44, 22), img)
            img = padded
            if img.height != TARGET_HEIGHT:
                new_w = round(img.width * TARGET_HEIGHT / img.height)
                img = img.resize((new_w, TARGET_HEIGHT), Image.LANCZOS)
            out = os.path.join(out_dir, f"{expression}.png")
            img.save(out, optimize=True)
            print(out, img.size, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
