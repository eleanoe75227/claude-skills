#!/usr/bin/env python3
"""產生往左走的遛狗圖：assets/walk/NNN.png 水平翻轉 → assets/walk_left/NNN.png。
原圖來自 Pixel Buddy（MIT，見 assets/LICENSE-pixel-buddy）。換了 walk 圖之後重跑一次：
    python3 tools/flip_walk.py
"""
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent.parent / 'assets'
src, dst = root / 'walk', root / 'walk_left'
dst.mkdir(exist_ok=True)
n = 0
for f in sorted(src.glob('*.png')):
    Image.open(f).transpose(Image.Transpose.FLIP_LEFT_RIGHT).save(dst / f.name, optimize=True)
    n += 1
print(f'{n} 張 → {dst}')
