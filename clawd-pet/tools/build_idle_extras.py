#!/usr/bin/env python3
"""待命時偶爾播的兩段小動畫（clawd-pet 自繪，2026-12-13）：
  assets/butterfly/  跳起來抓蝴蝶：蝴蝶從右邊飛進來 → 蹲 → 跳起來（手舉高）→ 落地 → 蝴蝶停在頭上、開心瞇眼
  assets/stretch/    伸懶腰打哈欠：手慢慢舉高、閉眼張嘴打哈欠 → 放下手、睜眼
角色不重畫：直接取 Pixel Buddy（MIT）assets/idle/000.png 的像素，只做平移／壓扁、蓋掉手臂與眼睛再補上新的。
新加的部分（手、眼、嘴、蝴蝶）一律用硬邊矩形，不抗鋸齒。蝴蝶 0.4.3 重畫（上下兩對翅、觸角、色階＋斑點、3 個拍翅姿勢）。高 192px、每欄 32px、透明背景、每張 33ms。
跑完會更新 assets/frames.json。重產：
    python3 tools/build_idle_extras.py
"""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent.parent / 'assets'
H = 192
COL = 32
ORANGE = (217, 119, 87, 255)
INK = (38, 38, 38, 255)
MOUTH = (90, 40, 30, 255)
CLEAR = (0, 0, 0, 0)

base = Image.open(root / 'idle' / '000.png').convert('RGBA')  # 256×192
# 角色幾何（從 idle/000.png 量出）：身體 x31–193、y50–158；手臂 y104–130（左 x4–30、右 x194–220）；
# 眼洞 x58–71／153–166、y77–103；腳 y159–184；地上的影子 y≥185
GROUND = 185
EYES = [(58, 77, 71, 103), (153, 77, 166, 103)]
ARMS = [(4, 104, 30, 130), (194, 104, 220, 130)]
U = 13  # 角色的一格（約 13.5px）


def body_layer() -> Image.Image:
    """角色本體（不含影子）"""
    b = base.copy()
    ImageDraw.Draw(b).rectangle((0, GROUND, b.width, H), fill=CLEAR)
    return b


def shadow_layer() -> Image.Image:
    s = Image.new('RGBA', base.size, CLEAR)
    s.paste(base.crop((0, GROUND, base.width, H)), (0, GROUND))
    return s


def rect(img, box, color):
    ImageDraw.Draw(img).rectangle(box, fill=color)


def arms(img, lift: float):
    """手臂往上舉：lift 0＝原位、1＝舉過頭（手臂往上延伸成直條）"""
    for (x0, y0, x1, y1) in ARMS:
        # 原手臂連同外圍 2px 的抗鋸齒邊一起擦掉（貼著身體那一側不擦）
        left = x0 < 100
        rect(img, (x0 - 3 if left else x0, y0 - 3, x1 if left else x1 + 3, y1 + 3), CLEAR)
        top = round(y0 - lift * 80)
        rect(img, (x0, top, x1, top + (y1 - y0)), ORANGE)
        # 舉高時跟身體之間補一段，看起來是連著的手
        if lift > 0.3:
            rect(img, (x0 + 8 if x0 < 100 else x0, top, x1 - 8 if x0 > 100 else x1, y1 - 14), ORANGE)


def eyes(img, kind: str):
    """open 原樣（眼洞）／closed 閉眼一條線／happy 開心 ^ ^"""
    if kind == 'open':
        return
    for (x0, y0, x1, y1) in EYES:
        rect(img, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), ORANGE)  # 連眼洞的抗鋸齒邊一起蓋掉
        if kind == 'closed':
            rect(img, (x0 - 3, y0 + 15, x1 + 3, y0 + 19), INK)
        else:  # happy
            cx = (x0 + x1) // 2
            for i in range(4):
                rect(img, (cx - 9 + i * 3, y0 + 12 - i * 3, cx - 6 + i * 3, y0 + 18 - i * 3), INK)
                rect(img, (cx + 6 - i * 3, y0 + 12 - i * 3, cx + 9 - i * 3, y0 + 18 - i * 3), INK)


def mouth(img, open_: float):
    """打哈欠的嘴：open_ 0～1，從一條縫張成橢圓"""
    if open_ <= 0:
        return
    h = max(3, round(26 * open_))
    w = max(10, round(24 * min(1, open_ * 1.4)))
    cx, top = 112, 118
    rect(img, (cx - w // 2, top, cx + w // 2, top + h), MOUTH)


def squash(img: Image.Image, amount: float) -> Image.Image:
    """蹲：身體上下壓扁 amount（0～0.2），腳底貼地。用最近鄰縮放，邊緣維持硬邊"""
    if amount <= 0:
        return img
    box = img.crop((0, 0, img.width, GROUND))
    nh = round(GROUND * (1 - amount))
    small = box.resize((img.width, nh), Image.NEAREST)
    out = Image.new('RGBA', img.size, CLEAR)
    out.paste(small, (0, GROUND - nh))
    return out


# 蝴蝶（0.4.3 重畫）：4px 一格的像素圖，寬 19 格（翼展 76px）、高 14 格；上翅大、下翅小、左右對稱，
# 身體細長深色、兩根觸角；翅膀橘＋淺黃兩個色階、深色翅緣、白色小斑點。三個姿勢：全開／半開／收起（側面）。
# 下面是左半邊（第 0～8 格），第 9 格是身體，右半邊鏡射。字元：K 翅緣、O 橘、Y 淺黃、W 白斑、A 觸角、. 透明
BF_COLORS = {
    'K': (60, 32, 18, 255),
    'O': (245, 140, 20, 255),
    'Y': (253, 214, 90, 255),
    'W': (255, 250, 235, 255),
    'A': (150, 95, 55, 255),
}
BF_BODY = (130, 80, 45, 255)
BF_HALF = {
    'open': [
        '......A..',
        '.......A.',
        '........A',
        '.KKKK....',
        'KOOOOKK..',
        'KWOYYOOK.',
        'KOOYYYOOK',
        'KWOOYYOOK',
        '.KKOOOOOK',
        '...KKKKOK',
        '....KOYOK',
        '...KOOYOK',
        '...KWOOK.',
        '....KKK..',
    ],
    'half': [
        '......A..',
        '.......A.',
        '........A',
        '....KKK..',
        '...KOOOK.',
        '...KWYOK.',
        '...KOYOOK',
        '...KOYOOK',
        '....KKOOK',
        '.....KKOK',
        '.....KYOK',
        '....KOOOK',
        '....KKKK.',
        '.........',
    ],
    'closed': [
        '......A..',
        '.......A.',
        '........A',
        '.......KK',
        '......KOO',
        '......KYO',
        '......KYO',
        '......KOO',
        '.......KO',
        '.......KO',
        '........K',
        '.........',
        '.........',
        '.........',
    ],
}
BF_P = 4
BF_W = 19 * BF_P  # 76px
BF_H = 14 * BF_P  # 56px


def butterfly(canvas: Image.Image, x: int, y: int, pose: str):
    """在 canvas 的 (x, y)（左上角）畫一隻蝴蝶；pose＝open／half／closed"""
    rows = BF_HALF[pose]
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            if ch == '.':
                continue
            for cc in (c, 18 - c):  # 左半＋鏡射到右半
                rect(canvas, (x + cc * BF_P, y + r * BF_P, x + (cc + 1) * BF_P - 1, y + (r + 1) * BF_P - 1), BF_COLORS[ch])
    # 身體：第 9 格，頭在第 3 列，細長到第 12 列
    rect(canvas, (x + 9 * BF_P, y + 3 * BF_P, x + 10 * BF_P - 1, y + 13 * BF_P - 1), BF_BODY)


# 拍翅循環：全開→半開→收起→半開
FLAP = ('open', 'half', 'closed', 'half')


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))


def build_butterfly():
    cols, n = 12, 90
    W = cols * COL
    frames = []
    for f in range(n):
        c = Image.new('RGBA', (W, H), CLEAR)
        c.alpha_composite(shadow_layer(), (0, 0))
        body = body_layer()
        dy, sq, lift, eye = 0, 0.0, 0.0, 'open'
        if 30 <= f < 38:  # 蹲
            sq = 0.12 * ease((f - 30) / 7)
        elif 38 <= f < 54:  # 跳：拋物線
            t = (f - 38) / 15
            dy = -round(20 * 4 * t * (1 - t))  # 跳 20px：頭頂剛好碰到蝴蝶下緣、不擋到眼睛
            lift = 0.55
        elif 54 <= f < 60:  # 落地壓一下再彈回
            sq = 0.10 * (1 - (f - 54) / 5)
            lift = max(0.0, 0.55 * (1 - (f - 54) / 5))
        if f >= 60:
            eye = 'happy'
        arms(body, lift)
        eyes(body, eye)
        body = squash(body, sq)
        # 蝴蝶路線（左上角座標）；角色身體中線 x≈112，頭頂 y≈50
        cx = 112 - BF_W // 2
        if f < 38:  # 從右邊外飛進來，小幅上下飄，翅膀每 2 張換一個姿勢（快拍）
            t = f / 37
            bx = round(W + 4 - t * (W + 4 - cx - 30))
            by = round(6 + 5 * math.sin(f / 2.5))
            pose = FLAP[(f // 2) % 4]
        elif f < 54:  # 在頭頂上方盤旋，被跳起來的手碰到
            t = (f - 38) / 15
            bx = round(cx + 30 - 30 * ease(t))
            by = 0
            pose = FLAP[(f // 2) % 4]
        else:  # 慢慢降落停在頭上，停著時翅膀慢慢開合（每 6 張換一個姿勢）
            t = min(1.0, (f - 54) / 12)
            bx = cx
            by = 0
            pose = FLAP[(f // 2) % 4] if f < 66 else FLAP[((f - 66) // 6) % 4]
        bl = Image.new('RGBA', c.size, CLEAR)
        butterfly(bl, bx, by, pose)
        c.alpha_composite(body, (0, dy))
        c.alpha_composite(bl)
        frames.append(c)
    return 'butterfly', cols, frames


def build_stretch():
    cols, n = 8, 75
    frames = []
    for f in range(n):
        c = Image.new('RGBA', (cols * COL, H), CLEAR)
        c.alpha_composite(shadow_layer(), (0, 0))
        body = body_layer()
        if f < 15:
            lift, yawn, eye, up = ease(f / 14), 0.0, 'open', 0
        elif f < 50:
            k = (f - 15) / 34
            lift = 1.0
            yawn = ease(min(1, k * 2.5)) if k < 0.7 else ease((1 - k) / 0.3)
            eye = 'closed'
            up = 6 if 18 <= f < 46 else 3  # 踮腳往上伸
        else:
            lift, yawn, eye, up = 1 - ease((f - 50) / 14), 0.0, 'open', 0
        arms(body, lift)
        eyes(body, eye)
        mouth(body, yawn)
        c.alpha_composite(body, (0, -up))
        frames.append(c)
    return 'stretch', cols, frames


def main():
    meta_path = root / 'frames.json'
    meta = json.loads(meta_path.read_text())
    for name, cols, frames in (build_butterfly(), build_stretch()):
        d = root / name
        d.mkdir(exist_ok=True)
        for old in d.glob('*.png'):
            old.unlink()
        for i, im in enumerate(frames):
            im.save(d / f'{i:03d}.png', optimize=True)
        meta[name] = {'frames': len(frames), 'ms': 33, 'columns': cols}
        print(f'{name}: {len(frames)} 張、{cols} 欄 → {d}')
    meta_path.write_text(json.dumps(meta, ensure_ascii=False))


if __name__ == '__main__':
    main()
