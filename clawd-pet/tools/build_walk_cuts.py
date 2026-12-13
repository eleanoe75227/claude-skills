#!/usr/bin/env python3
"""遛狗進出邊緣用的裁切圖（clawd-pet 0.4.3）。

遛狗照 Pixel Buddy 原作機制：assets/walk（往右）、assets/walk_left（往左，tools/flip_walk.py 翻轉）各 16 張，
每張 448×192＝14 欄×3 列，第 i 張的人狗在圖裡已往行進方向偏 (i%4)×8px；每 4 張用 paddingLeft 整欄移 1 欄。
人狗走到側欄邊緣時，圖有一部分在側欄外，所以預先裁好：
  assets/walk_cut/<walk|walk_left>/NNN_L<k>.png：去掉左邊 k 欄（左緣外有 k 欄），寬 14−k 欄
  assets/walk_cut/<walk|walk_left>/NNN_R<k>.png：只留左邊 k 欄（右緣外有 14−k 欄），寬 k 欄
  assets/walk_cut/blank.png：1 欄寬全透明（人狗整個在側欄外時）
k＝1～13。高一律 192px（3 列），每欄 32px，不縮放、不重畫像素。

用法：python3 tools/build_walk_cuts.py（會先清掉 assets/walk_cut 裡舊的 png 再產）
"""
from pathlib import Path

from PIL import Image

COL = 32
COLS = 14
H = 192


def main():
    root = Path(__file__).resolve().parent.parent / 'assets'
    out = root / 'walk_cut'
    out.mkdir(exist_ok=True)
    for old in out.rglob('*.png'):
        old.unlink()
    Image.new('RGBA', (COL, H), (0, 0, 0, 0)).save(out / 'blank.png')
    n = 1
    for scene in ('walk', 'walk_left'):
        (out / scene).mkdir(exist_ok=True)
        for i in range(16):
            im = Image.open(root / scene / f'{i:03d}.png').convert('RGBA')
            assert im.size == (COLS * COL, H), im.size
            for k in range(1, COLS):
                im.crop((k * COL, 0, COLS * COL, H)).save(out / scene / f'{i:03d}_L{k}.png', optimize=True)
                im.crop((0, 0, k * COL, H)).save(out / scene / f'{i:03d}_R{k}.png', optimize=True)
                n += 2
    print(n, 'files')


if __name__ == '__main__':
    main()
