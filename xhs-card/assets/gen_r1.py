#!/usr/bin/env python3
"""
-R1 砖红生活卡
关键：凹凸贴图打光 → 真实石膏/粗粝墙面质感
"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import os

W, H = 1080, 1440
rng = np.random.default_rng(seed=17)

# ── 1. 分形高度图 ─────────────────────────────────────────
def fractal_heightmap(w, h, base_freq, octaves=7, persistence=0.50):
    """多倍频叠加 value noise → 有机粗粝高度图"""
    result = np.zeros((h, w))
    amp = 1.0
    total = 0.0
    freq = base_freq
    for _ in range(octaves):
        sh = max(2, int(h * freq))
        sw = max(2, int(w * freq))
        small = rng.random((sh, sw))
        tile = np.array(
            Image.fromarray((small * 255).astype(np.uint8), 'L').resize((w, h), Image.BILINEAR),
            dtype=np.float64
        ) / 255.0
        result += tile * amp
        total += amp
        amp *= persistence
        freq *= 2.0
    result /= total
    # 归一化到 [0,1]
    result = (result - result.min()) / (result.max() - result.min())
    return result

# 基础频率 0.015 → 大颗粒 ~15px；叠加细节
hmap = fractal_heightmap(W, H, base_freq=0.32, octaves=6, persistence=0.52)

# ── 2. 法线图（Sobel 梯度求法线） ────────────────────────
# 用 numpy 直接算 Sobel 梯度
gx = np.gradient(hmap, axis=1)
gy = np.gradient(hmap, axis=0)

# 法线向量 (nx, ny, nz) — bump_strength 控制凹凸程度
bump_strength = 42.0
nx = -gx * bump_strength
ny = -gy * bump_strength
nz = np.ones((H, W))
norm = np.sqrt(nx**2 + ny**2 + nz**2)
nx /= norm; ny /= norm; nz /= norm

# ── 3. 打光 ─────────────────────────────────────────────
# 主光：左上方斜射，模拟窗光
lx, ly, lz = 0.35, 0.40, 0.85
llen = np.sqrt(lx**2 + ly**2 + lz**2)
lx /= llen; ly /= llen; lz /= llen

diffuse = nx * lx + ny * ly + nz * lz
diffuse = np.clip(diffuse, 0, 1)

# 环境光 + 漫反射
ambient = 0.48
lighting = ambient + (1.0 - ambient) * diffuse  # [0.52, 1.0]

# ── 4. 合成到砖红底色 ─────────────────────────────────────
base_r, base_g, base_b = 175, 48, 53  # #AF3035

r = np.clip(base_r * lighting, 0, 255).astype(np.uint8)
g = np.clip(base_g * lighting, 0, 255).astype(np.uint8)
b = np.clip(base_b * lighting, 0, 255).astype(np.uint8)

img_arr = np.stack([r, g, b], axis=-1)
img = Image.fromarray(img_arr, 'RGB')

# ── 5. 暗角 ──────────────────────────────────────────────
vignette = Image.new('L', (W, H), 0)
vd = ImageDraw.Draw(vignette)
cx, cy = int(W * 0.55), int(H * 0.28)
steps = 300
for i in range(steps, 0, -1):
    r_ell = int(W * 1.1 * i / steps)
    alpha = int((1 - i / steps) ** 1.5 * 42)
    vd.ellipse([cx - r_ell, cy - r_ell, cx + r_ell, cy + r_ell], fill=alpha)

dark = Image.new('RGB', (W, H), (30, 0, 0))
img = Image.composite(dark, img, vignette)

# ── 6. 写字 ───────────────────────────────────────────────
draw = ImageDraw.Draw(img)

font_candidates = [
    '/System/Library/Fonts/STHeiti Medium.ttc',
    '/System/Library/Fonts/STHeiti Light.ttc',
    '/Users/mac/Library/Fonts/Microsoft YaHei UI Light.ttf',
]
font_label = font_body = None
for fp in font_candidates:
    if os.path.exists(fp):
        try:
            font_label = ImageFont.truetype(fp, 36, index=0)
            font_body  = ImageFont.truetype(fp, 72, index=0)
            break
        except:
            continue
if font_label is None:
    font_label = font_body = ImageFont.load_default()

label_text  = "脑子清醒的时候"
body_lines  = ["多看书  多做事", "脑子糊涂的时候  多休息"]

def draw_text_tight(draw, x, y, text, font, fill, spacing=0):
    cx = x
    for ch in text:
        draw.text((cx, y), ch, font=font, fill=fill)
        bb = draw.textbbox((0, 0), ch, font=font)
        cx += (bb[2] - bb[0]) + spacing

bb_l  = draw.textbbox((0, 0), label_text, font=font_label)
bb_b0 = draw.textbbox((0, 0), body_lines[0], font=font_body)
lh  = bb_l[3]  - bb_l[1]
bh  = bb_b0[3] - bb_b0[1]
line_gap = 12

left      = 88
total_h   = lh + 14 + bh * len(body_lines) + line_gap * (len(body_lines) - 1)
block_top = (H - total_h) // 2
label_y   = block_top

draw_text_tight(draw, left, label_y, label_text, font_label, (255,255,255,230), spacing=-2)

by = block_top + lh + 14
for line in body_lines:
    draw_text_tight(draw, left, by, line, font_body, (255,255,255,245), spacing=-3)
    bb = draw.textbbox((0, 0), line, font=font_body)
    by += (bb[3] - bb[1]) + line_gap

# ── 7. 输出 ───────────────────────────────────────────────
out = os.path.expanduser('~/Downloads/脑子清醒多看书多做事.png')
img.save(out, 'PNG')
print(f'OK: {out}')
