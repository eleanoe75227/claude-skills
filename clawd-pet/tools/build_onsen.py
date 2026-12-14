#!/usr/bin/env python3
"""泡溫泉（clawd-pet 0.5.0 自繪，2026-12-14；0.5.1 PNG 改 128 色共用調色盤瘦身；0.5.2 水豚改回 0.5.0 的正面造型）：Clawd 頭頂白毛巾，跟水豚一起泡溫泉。
  assets/onsen/NNN.png  150 張（每張 33ms，一輪約 5 秒，首尾接得上）、384×192（12 欄×3 列）、透明背景

畫法：
- 水豚、水面、石頭、熱氣是「平滑插畫」：在 4 倍超取樣畫布上用橢圓／圓角／弧線畫，位移用小數座標（¼px 精度），
  再用 LANCZOS 縮回原尺寸，邊緣柔順。描邊深咖啡，身體 1～2 階陰影。水豚是自己設計的原創造型（正面吐司形寬頭、小圓耳、寬鈍鼻口、
  深色鼻、Y 字嘴、腮紅、閉眼；0.5.1 試過 3/4 側臉版，0.5.2 改回正面），不照描任何現成角色。
- 檔案：150 張共用一組 128 色調色盤（預乘 alpha 的 k-means，只用 numpy），8-bit PNG，合計約 1.3MB。
- Clawd 維持像素風：取 Pixel Buddy（MIT）assets/idle/000.png 的角色像素，最近鄰縮成一半，在原尺寸上貼（整數 px），
  不平滑化——像素 Clawd 配平滑水豚是刻意的對比。毛巾也用硬邊矩形畫。
動畫（t＝0…149，所有週期都是整數圈，首尾接得上）：
- 兩隻跟著水波上下浮（正弦，週期 75 張，水豚振幅 3px、Clawd 2.5px，相位錯開約 ⅓ 圈）
- 水面波紋連續往右流、水面亮紋流動；身邊有隨浮動擴散的小漣漪
- 熱氣：彎曲半透明白煙往上飄、淡出
- 小動作：水豚 70～100 張睜眼往左看 Clawd 一下；Clawd 30、92 張眨眼；水面冒 3 次小泡泡（鼓起→破掉成小圈）
重產（會更新 assets/frames.json 的 onsen）：
    python3 tools/build_onsen.py
另產放大 3 倍的關鍵幀連拍（驗收用）：
    python3 tools/build_onsen.py --sheet /路徑/onsen_keyframes.png
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

root = Path(__file__).resolve().parent.parent / 'assets'
OUT_DIR = root / 'onsen'
N = 150
COLS = 12
W, H = COLS * 32, 192
S = 4  # 超取樣倍數
TAU = math.tau

# ── 色票 ──
INK = (78, 50, 36, 255)  # 深咖啡描邊
FUR = (196, 142, 98, 255)
FUR_HI = (214, 165, 120, 255)
FUR_SH = (172, 118, 80, 255)
MUZ = (160, 106, 72, 255)
MUZ_HI = (178, 124, 88, 255)
NOSE = (86, 56, 40, 255)
EAR_IN = (150, 96, 66, 255)
BLUSH = (240, 140, 140, 150)
YUZU = (244, 190, 58, 255)
YUZU_HI = (252, 222, 120, 255)
YUZU_SH = (222, 158, 40, 255)
LEAF = (112, 172, 82, 255)
WATER = (104, 170, 204, 255)
WATER_DEEP = (82, 144, 184, 255)
WATER_HI = (176, 218, 238, 255)
ROCKS = [(128, 124, 118, 255), (110, 106, 100, 255), (142, 138, 130, 255)]
ROCK_INK = (70, 66, 62, 255)
# Clawd（像素）
ORANGE = (217, 119, 87, 255)
DARK = (38, 38, 38, 255)
TOWEL = (246, 246, 240, 255)
TOWEL_SH = (206, 208, 204, 255)

WATERLINE = 128.0  # 水面平均高度（原尺寸 px）
BOB_PERIOD = 75


def wave_y(x: float, t: int) -> float:
    """水面高度：兩道往不同方向流的波（每輪都是整數圈）"""
    return WATERLINE + 1.4 * math.sin(TAU * (x / 96 - 2 * t / N)) + 0.8 * math.sin(TAU * (x / 41 + 3 * t / N))


def capy_bob(t: int) -> float:
    return 3.0 * math.sin(TAU * t / BOB_PERIOD)


def clawd_bob(t: int) -> float:
    return 2.5 * math.sin(TAU * t / BOB_PERIOD + 2.1)


def smooth(a: float) -> float:
    a = min(1.0, max(0.0, a))
    return a * a * (3 - 2 * a)


# ── 4 倍畫布小工具（座標一律用原尺寸 px，乘 S 後畫）──
def sc(*v):
    return [round(x * S) for x in v]


def ellipse(d, cx, cy, rx, ry, fill, ink=None, w=2.0):
    if ink:
        d.ellipse(sc(cx - rx - w, cy - ry - w, cx + rx + w, cy + ry + w), fill=ink)
    d.ellipse(sc(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill)


def arc_line(d, pts, color, w):
    d.line([(round(x * S), round(y * S)) for x, y in pts], fill=color, width=max(1, round(w * S)), joint='curve')
    r = w * S / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=color)


def down(img: Image.Image) -> Image.Image:
    return img.resize((W, H), Image.LANCZOS)


# ── 水豚 ──
CX = 262.0  # 頭中心 x
HEAD_TOP = 34.0


def capybara(t: int) -> Image.Image:
    """原創水豚：橫向的「吐司形」大頭（寬＞高、頂部平圓）、耳朵小而靠兩側、寬大的鈍鼻口部；下半泡在水裡被水面蓋住"""
    img = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    b = capy_bob(t)
    top = HEAD_TOP + b
    x0, x1, y1 = CX - 82, CX + 82, top + 140
    # 耳朵（頭後面，小小圓圓的）
    for sx in (-1, 1):
        ex, ey = CX + sx * 62, top + 7
        ellipse(d, ex, ey, 9.5, 8.5, FUR_SH, INK, 2.2)
        ellipse(d, ex + sx * 0.5, ey + 1, 4.5, 4.2, EAR_IN)
    # 頭：描邊→底色→下緣陰影→頂部亮面
    w = 2.4
    d.rounded_rectangle(sc(x0 - w, top - w, x1 + w, y1 + w), radius=round((56 + w) * S), fill=INK)
    d.rounded_rectangle(sc(x0, top, x1, y1), radius=round(56 * S), fill=FUR)
    sh = Image.new('L', img.size, 0)
    ImageDraw.Draw(sh).rounded_rectangle(sc(x0, top, x1, y1), radius=round(56 * S), fill=255)
    cut = Image.new('L', img.size, 0)
    ImageDraw.Draw(cut).rounded_rectangle(sc(x0 - 8, top - 16, x1 - 5, y1 - 14), radius=round(56 * S), fill=255)
    shade = Image.composite(Image.new('L', img.size, 0), sh, cut)
    img.paste(Image.new('RGBA', img.size, FUR_SH), (0, 0), shade.filter(ImageFilter.GaussianBlur(3 * S)).point(lambda v: min(v, 200)))
    hi = Image.new('L', img.size, 0)
    ImageDraw.Draw(hi).ellipse(sc(CX - 58, top + 6, CX + 20, top + 28), fill=120)
    img.paste(Image.new('RGBA', img.size, FUR_HI), (0, 0), hi.filter(ImageFilter.GaussianBlur(6 * S)))
    d = ImageDraw.Draw(img)
    # 柚子（頭頂，稍微往左歪）
    yx, yy = CX - 8, top - 9
    ellipse(d, yx, yy, 14, 12.5, YUZU, INK, 2.0)
    ellipse(d, yx + 3, yy + 3, 10, 8.5, YUZU_SH)
    ellipse(d, yx - 1, yy - 1, 10.5, 9, YUZU)
    ellipse(d, yx - 5, yy - 5, 3.5, 2.6, YUZU_HI)
    d.polygon([tuple(sc(yx + 1, yy - 11)), tuple(sc(yx + 13, yy - 19)), tuple(sc(yx + 8, yy - 10))], fill=INK)
    d.polygon([tuple(sc(yx + 2, yy - 11.5)), tuple(sc(yx + 11.5, yy - 17.5)), tuple(sc(yx + 8, yy - 11.5))], fill=LEAF)
    # 鼻口部：寬大的鈍方圓形（水豚特徵），比臉深一階
    mx, my = CX + 2, top + 70
    d.rounded_rectangle(sc(mx - 44 - 1.6, my - 22 - 1.6, mx + 44 + 1.6, my + 24 + 1.6), radius=round(24 * S), fill=INK)
    d.rounded_rectangle(sc(mx - 44, my - 22, mx + 44, my + 24), radius=round(22 * S), fill=MUZ)
    ellipse(d, mx - 10, my - 12, 24, 6.5, MUZ_HI)
    # 鼻子（橫的深色鼻斑）＋Y 字嘴
    d.rounded_rectangle(sc(mx - 13, my - 12, mx + 13, my - 3), radius=round(4.5 * S), fill=NOSE)
    arc_line(d, [(mx, my - 3), (mx, my + 4)], INK, 1.8)
    arc_line(d, [(mx - 7, my + 9), (mx - 3.5, my + 6.5), (mx, my + 4), (mx + 3.5, my + 6.5), (mx + 7, my + 9)], INK, 1.8)
    # 腮紅
    for sx in (-1, 1):
        bl = Image.new('RGBA', img.size, BLUSH[:3] + (0,))  # 透明處也用腮紅色，模糊時邊緣才不會變黑圈
        ImageDraw.Draw(bl).ellipse(sc(CX + sx * 62 - 9, top + 54, CX + sx * 62 + 9, top + 61), fill=BLUSH)
        img.alpha_composite(bl.filter(ImageFilter.GaussianBlur(1.2 * S)))
    d = ImageDraw.Draw(img)
    # 眼睛：閉眼（放鬆的 ‿ 弧線）／睜眼往左看 Clawd（眼睛小、在頭的上半、距離寬）
    o = eye_open(t)
    for sx in (-1, 1):
        ex, ey = CX + sx * 44 - 2, top + 36
        if o <= 0.05:
            pts = [(ex - 8 + i, ey - 0.045 * (i - 8) ** 2 + 1.5) for i in range(0, 17, 2)]
            arc_line(d, pts, INK, 2.2)
        else:
            h = 0.8 + 4.6 * o
            ellipse(d, ex, ey + 1, 5.2, h, (40, 26, 20, 255))
            look = -1.8 * o
            r = 1.5 * o + 0.3
            ellipse(d, ex - 1 + look, ey + 1 - h * 0.35, r, r, (255, 255, 255, 255))
            # 慵懶的上眼皮弧線
            arc_line(d, [(ex - 7, ey - h + 2.5), (ex, ey - h + 0.8), (ex + 7, ey - h + 2.5)], INK, 1.8)
    return img


def eye_open(t: int) -> float:
    """70～100 張：睜眼看 Clawd（76～94 全開）"""
    if 70 <= t < 76:
        return smooth((t - 70) / 6)
    if 76 <= t < 94:
        return 1.0
    if 94 <= t < 100:
        return 1 - smooth((t - 94) / 6)
    return 0.0


# ── Clawd（像素）──
_base = Image.open(root / 'idle' / '000.png').convert('RGBA')
_crop = _base.crop((3, 47, 222, 185))  # 不含地上的影子
CLAWD = _crop.resize((_crop.width // 2, _crop.height // 2), Image.NEAREST)  # 109×69
# 手臂泡在水裡：擦掉（浮上來時才不會在水面露出兩條橘色）
ImageDraw.Draw(CLAWD).rectangle((0, 24, 13, CLAWD.height), fill=(0, 0, 0, 0))
ImageDraw.Draw(CLAWD).rectangle((96, 24, CLAWD.width, CLAWD.height), fill=(0, 0, 0, 0))
# 縮半後：身體 x14–95、y1–55；眼洞 x27–34／75–81、y15–28
CL_EYES = [(27, 15, 34, 28), (75, 15, 81, 28)]
CLAWD_X = 34
CLAWD_Y = 99  # 身體頂端約在 y100；水面 128±2、眼睛 y114～127 → 眼睛整個露出水面


def clawd_layer(t: int) -> Image.Image:
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    c = CLAWD.copy()
    d = ImageDraw.Draw(c)
    if t in (30, 31, 32, 92, 93, 94):  # 眨眼
        for (x0, y0, x1, y1) in CL_EYES:
            d.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=ORANGE)
            d.rectangle((x0 - 1, y0 + 8, x1 + 1, y0 + 10), fill=DARK)
    y = CLAWD_Y + round(clawd_bob(t))
    img.alpha_composite(c, (CLAWD_X, y))
    # 頭頂折好的白毛巾（硬邊，像素風）
    tw = ImageDraw.Draw(img)
    tx0, tx1, ty = CLAWD_X + 30, CLAWD_X + 76, y - 6
    tw.rectangle((tx0, ty, tx1, ty + 7), fill=TOWEL)
    tw.rectangle((tx0, ty + 5, tx1, ty + 7), fill=TOWEL_SH)
    tw.rectangle((tx0 + 14, ty, tx0 + 15, ty + 7), fill=TOWEL_SH)
    tw.rectangle((tx0 + 30, ty, tx0 + 31, ty + 7), fill=TOWEL_SH)
    return img


# ── 水（前景，蓋住泡在水裡的部分）──
BUBBLES = [(8, 176.0), (44, 330.0), (118, 150.0)]  # （開始張數、x）
BUBBLE_LIFE = 22


def water(t: int) -> Image.Image:
    img = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    xs = [x / 2 for x in range(-8, 2 * W + 9)]
    top = [(x * S, wave_y(x, t) * S) for x in xs]
    d.polygon(top + [(W * S + 40, H * S), (-40, H * S)], fill=WATER)
    # 深一點的下半
    deep = [(x * S, (wave_y(x, t) + 18) * S) for x in xs]
    d.polygon(deep + [(W * S + 40, H * S), (-40, H * S)], fill=WATER_DEEP)
    # 水面亮邊
    d.line(top, fill=WATER_HI, width=round(1.6 * S))
    # 半透明的東西畫在另一層再疊上去（直接畫在水上會把水挖成半透明、露出底下的角色）
    ov = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # 流動的亮紋（往右飄，每輪 1 圈）
    for k in range(7):
        x0 = (k * 61 + 384 * t / N) % (W + 60) - 30
        y0 = WATERLINE + 8 + (k * 7) % 13
        ln = 10 + (k * 5) % 9
        a = int(120 + 80 * math.sin(TAU * (t / N + k / 7)) ** 2)
        d.line([(x0 * S, y0 * S), ((x0 + ln) * S, y0 * S)], fill=WATER_HI[:3] + (a,), width=round(1.4 * S))
    # 身邊漣漪：跟著浮動一圈圈擴散
    for cx, half, bob in ((CLAWD_X + 55, 48, clawd_bob), (CX, 78, capy_bob)):
        for r in range(2):
            p = ((t / BOB_PERIOD) + r * 0.5) % 1
            rx = half + 4 + 22 * p
            a = int(150 * (1 - p))
            y = WATERLINE + 6 + bob(t) * 0.3  # 壓在水面下，不會凸出水面外變灰線
            d.arc(sc(cx - rx, y - 3 - 3 * p, cx + rx, y + 3 + 3 * p), 15, 165, fill=(220, 240, 250, a), width=round(1.3 * S))
    # 泡泡：鼓起→破掉成小圈
    for start, bx in BUBBLES:
        k = (t - start) % N
        if k >= BUBBLE_LIFE:
            continue
        by = wave_y(bx, t)
        if k < 14:
            r = 1.5 + 3.5 * smooth(k / 14)
            d.ellipse(sc(bx - r, by - r * 1.6, bx + r, by + r * 0.2), outline=(235, 248, 255, 230), width=round(1.2 * S), fill=(190, 228, 245, 150))
            d.ellipse(sc(bx - r * 0.5, by - r * 1.3, bx - r * 0.1, by - r * 0.9), fill=(255, 255, 255, 230))
            # 旁邊再冒一顆小的
            if k > 5:
                r2 = 1.6 * smooth((k - 5) / 8)
                d.ellipse(sc(bx + 7 - r2, by - r2 * 1.5, bx + 7 + r2, by + r2 * 0.2), outline=(235, 248, 255, 220), width=round(1.0 * S))
        else:
            p = (k - 14) / (BUBBLE_LIFE - 14)
            rr = 4 + 9 * p
            d.arc(sc(bx - rr, by - 2 - 2 * p, bx + rr, by + 2 + 2 * p), 0, 360, fill=(235, 248, 255, int(220 * (1 - p))), width=round(1.2 * S))
            for j in range(4):  # 水花小點
                ang = TAU * j / 4 + 0.6
                sx, sy = bx + math.cos(ang) * (3 + 6 * p), by - 3 - 6 * p * abs(math.sin(ang)) - 2
                rs = 0.9 * (1 - p)
                if rs > 0.15:
                    d.ellipse(sc(sx - rs, sy - rs, sx + rs, sy + rs), fill=(240, 250, 255, int(230 * (1 - p))))
    img.alpha_composite(ov)
    return img


# ── 前景石頭池邊（靜態，算一次）──
def rocks() -> Image.Image:
    img = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    stones = []
    x, i = -6.0, 0
    while x < W + 6:
        w = 30 + (i * 13) % 14
        h = 15 + (i * 7) % 6
        stones.append((x, w, h, ROCKS[i % 3]))
        x += w - 6
        i += 1
    for (x, w, h, col) in stones:
        y1 = H + 3
        y0 = y1 - h - 9
        d.rounded_rectangle(sc(x - 1.6, y0 - 1.6, x + w + 1.6, y1 + 1.6), radius=round(9 * S), fill=ROCK_INK)
        d.rounded_rectangle(sc(x, y0, x + w, y1), radius=round(8 * S), fill=col)
        hi = tuple(min(255, c + 22) for c in col[:3]) + (255,)
        d.rounded_rectangle(sc(x + 4, y0 + 2.5, x + w * 0.55, y0 + 6), radius=round(2 * S), fill=hi)
    return img


# ── 熱氣：彎曲的白煙往上飄、淡出 ──
WISPS = [(24.0, 0.00), (140.0, 0.30), (205.0, 0.62), (352.0, 0.15), (300.0, 0.80), (92.0, 0.48)]


def steam(t: int) -> Image.Image:
    img = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 0))
    for wx, off in WISPS:
        for rep in (0.0, 0.5):  # 每道同時有兩縷（相隔半圈），一輪各升 2 次
            p = ((2 * t / N) + off + rep) % 1  # 0→1 生命
            base_y = WATERLINE - 4 - 70 * p
            length = 26
            alpha = 135 * smooth(p / 0.25) * (1 - smooth((p - 0.55) / 0.45))
            if alpha < 2:
                continue
            layer = Image.new('RGBA', img.size, (255, 255, 255, 0))  # 透明處用白色，模糊時邊緣才不會發灰
            d = ImageDraw.Draw(layer)
            pts = []
            for j in range(14):
                q = j / 13
                y = base_y - length * q
                x = wx + 5 * math.sin(TAU * (y / 34 + off)) * (0.5 + q)
                pts.append((x, y))
            for j in range(len(pts) - 1):
                q = j / 13
                wdt = 3.4 - 1.8 * q
                a = int(alpha * (1 - 0.6 * q))
                x0, y0 = pts[j]
                x1, y1 = pts[j + 1]
                d.line([(x0 * S, y0 * S), (x1 * S, y1 * S)], fill=(255, 255, 255, a), width=round(wdt * S))
                r = wdt * S / 2
                d.ellipse((x1 * S - r, y1 * S - r, x1 * S + r, y1 * S + r), fill=(255, 255, 255, a))
            img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(1.6 * S)))
    return img


def frame(t: int, rock_img: Image.Image) -> Image.Image:
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    out.alpha_composite(down(capybara(t)))
    out.alpha_composite(clawd_layer(t))
    front = water(t)
    front.alpha_composite(rock_img)
    out.alpha_composite(down(front))
    out.alpha_composite(down(steam(t)))
    return out


KEYFRAMES = [  # 放大 3 倍連拍：（張數、說明）
    (0, '起點'), (56, '浮上（水豚最高）'), (19, '浮下（水豚最低）'), (31, 'Clawd 眨眼'),
    (84, '水豚睜眼看 Clawd'), (54, '冒泡→破'), (13, '泡泡鼓起'), (110, '熱氣上升'),
]


def sheet(frames: list, path: str):
    k = 3
    cols = 2
    rows = math.ceil(len(KEYFRAMES) / cols)
    pad = 12
    bg = (37, 37, 37, 255)
    sh = Image.new('RGBA', (cols * (W * k + pad) + pad, rows * (H * k + pad) + pad), (20, 20, 20, 255))
    for i, (t, _label) in enumerate(KEYFRAMES):
        tile = Image.new('RGBA', (W, H), bg)
        tile.alpha_composite(frames[t])
        x = pad + (i % cols) * (W * k + pad)
        y = pad + (i // cols) * (H * k + pad)
        sh.paste(tile.resize((W * k, H * k), Image.NEAREST), (x, y))
        ImageDraw.Draw(sh).text((x + 8, y + 6), f'#{t:03d}', fill=(255, 255, 255, 255))
    sh.save(path)
    print('連拍：', path, '；', '、'.join(f'#{t} {lab}' for t, lab in KEYFRAMES))


def build_palette(frames: list, k: int = 127, iters: int = 14, sample: int = 160_000):
    """150 張共用一組調色盤：在「預乘 alpha」空間做 k-means（半透明的熱氣、腮紅才不會被配到深色、出現黑邊）。
    第 0 色保留給全透明。只用 numpy，不需另裝 pngquant。"""
    import numpy as np
    rng = np.random.default_rng(7)
    px = np.concatenate([np.asarray(f, dtype=np.float32).reshape(-1, 4) for f in frames[::3]])
    px = px[px[:, 3] > 0]
    px = px[rng.choice(len(px), min(sample, len(px)), replace=False)]
    pm = _premul(px)
    c = pm[rng.choice(len(pm), k, replace=False)].copy()
    for _ in range(iters):
        lab = _nearest(pm, c)
        for j in range(k):
            sel = pm[lab == j]
            c[j] = sel.mean(0) if len(sel) else pm[rng.integers(len(pm))]
    return c


def _premul(px):
    import numpy as np
    a = px[:, 3:4] / 255
    return np.concatenate([px[:, :3] * a, px[:, 3:4]], 1)


def _nearest(pm, c):
    import numpy as np
    out = np.empty(len(pm), dtype=np.int32)
    cc = (c ** 2).sum(1)
    for i in range(0, len(pm), 65536):
        x = pm[i:i + 65536]
        out[i:i + 65536] = np.argmin(cc[None, :] - 2 * x @ c.T, 1)
    return out


def save_paletted(f: Image.Image, centers, path):
    """把一張 RGBA 依共用調色盤存成 8-bit PNG（調色盤＋每色 alpha）"""
    import numpy as np
    arr = np.asarray(f, dtype=np.float32).reshape(-1, 4)
    idx = np.zeros(len(arr), dtype=np.uint8)
    vis = arr[:, 3] > 0
    idx[vis] = _nearest(_premul(arr[vis]), centers) + 1
    a = np.clip(centers[:, 3], 1, 255)
    rgb = np.clip(centers[:, :3] / (a[:, None] / 255), 0, 255)
    pal = [0, 0, 0] + [int(round(v)) for v in rgb.reshape(-1)]
    alpha = bytes([0] + [int(round(v)) for v in a])
    im = Image.frombytes('P', f.size, idx.tobytes())
    im.putpalette(pal)
    im.save(path, optimize=True, transparency=alpha)


def main():
    rock_img = rocks()
    OUT_DIR.mkdir(exist_ok=True)
    frames = []
    for t in range(N):
        frames.append(frame(t, rock_img))
    # 瘦身（0.5.1）：150 張共用 256 色調色盤（預乘 alpha 的 k-means，熱氣半透明保得住），存 8-bit PNG
    centers = build_palette(frames)
    for t, f in enumerate(frames):
        save_paletted(f, centers, OUT_DIR / f'{t:03d}.png')
    frames = [Image.open(OUT_DIR / f'{t:03d}.png').convert('RGBA') for t in range(N)]
    meta_path = root / 'frames.json'
    meta = json.loads(meta_path.read_text())
    meta['onsen'] = {'frames': N, 'ms': 33, 'columns': COLS}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False))
    print(f'onsen：{N} 張、{W}×{H}（{COLS} 欄）→ {OUT_DIR}')
    if '--sheet' in sys.argv:
        sheet(frames, sys.argv[sys.argv.index('--sheet') + 1])


if __name__ == '__main__':
    main()
