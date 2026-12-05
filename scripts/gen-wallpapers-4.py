#!/usr/bin/env python3
"""VesperOS 4.0 wallpapers: clean abstract evening shapes (numpy + Pillow)."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

W, H = 2560, 1600
OUT = Path(__file__).resolve().parent.parent / "overlay/usr/share/vesper"
rng = np.random.default_rng(4)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
u, v = xx / W, yy / H

def hexc(h):
    h = h.lstrip("#"); return np.array([int(h[i:i+2], 16) for i in (0, 2, 4)], np.float32)

BG0, BG1, BG2 = hexc("0c1117"), hexc("141a20"), hexc("1c252c")
ACC, DUSK, FG = hexc("7dd3fc"), hexc("9fb4ff"), hexc("d7dee6")

def base():
    t = np.clip(v * 0.9 + u * 0.1, 0, 1)[..., None]
    return BG0 * (1 - t) + BG1 * t

def glow(img, cx, cy, rx, ry, col, a):
    d = ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2
    m = np.exp(-d)[..., None] * a
    return img * (1 - m) + col * m

def finish(img, name, grain=1.6):
    img = img + rng.normal(0, grain, img.shape).astype(np.float32)  # dither, no banding
    Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(OUT / "wallpapers" / name, quality=92, subsampling=0)

# 1 Dusk: soft horizon light with layered ridges
img = base()
img = glow(img, 0.62, 0.78, 0.55, 0.22, hexc("1f4a60"), 0.75)
img = glow(img, 0.70, 0.74, 0.18, 0.07, ACC, 0.18)
for k, (amp, off, col, a) in enumerate([(0.035, 0.80, BG2, 0.9), (0.05, 0.86, BG1, 0.95), (0.06, 0.93, BG0, 1.0)]):
    ridge = off + amp * np.sin(u * (3.1 + k) * np.pi + k * 1.7) * np.cos(u * 1.3 * np.pi + k)
    m = np.clip((v - ridge) * H / 3.0, 0, 1)[..., None] * a
    img = img * (1 - m) + col * m
finish(img, "dusk.jpg")

# 2 Aurora: two silk ribbons, blurred
img = base()
rib = np.zeros((H, W), np.float32)
for ph, amp, y0, w in [(0.0, 0.10, 0.42, 0.030), (1.9, 0.07, 0.50, 0.018)]:
    c = y0 + amp * np.sin(u * 2.2 * np.pi + ph) + 0.03 * np.sin(u * 7 * np.pi + ph)
    rib += np.exp(-((v - c) / w) ** 2) * (0.35 + 0.65 * u)
rib = np.array(Image.fromarray((np.clip(rib, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(42)), np.float32) / 255
col = ACC * (1 - u[..., None]) + DUSK * u[..., None]
m = (rib * 0.75)[..., None]
img = img * (1 - m) + col * m
img = glow(img, 0.5, 0.5, 0.9, 0.8, BG0, 0.0)
finish(img, "aurora.jpg")

# 3 Contours: quiet topographic lines
img = base()
f = (np.sin(u * 3.0 + np.cos(v * 2.4) * 1.3) + np.cos(v * 3.6 + np.sin(u * 2.1) * 1.1)
     + 0.6 * np.sin((u + v) * 5.0 + 0.8))
lines = np.abs(np.sin(f * 11.0))
m = (np.clip(1 - lines / 0.035, 0, 1) * (0.10 + 0.22 * np.exp(-(((u - 0.72) / 0.35) ** 2 + ((v - 0.35) / 0.4) ** 2))))[..., None]
img = img * (1 - m) + ACC * m
finish(img, "contours.jpg")

# 4 Glass: overlapping soft orbs
img = base()
for cx, cy, r, c, a in [(0.30, 0.38, 0.30, ACC, 0.10), (0.66, 0.62, 0.36, DUSK, 0.09), (0.80, 0.25, 0.16, ACC, 0.07)]:
    d = np.sqrt(((u - cx) * W / H) ** 2 + (v - cy) ** 2)
    inner = np.clip((r - d) / 0.004, 0, 1)
    rim = np.exp(-((d - r) / 0.004) ** 2) * 0.6
    m = (inner * a * (1 - d / r * 0.6) + rim * a * 1.6)[..., None]
    img = img * (1 - m) + c * m
finish(img, "glass.jpg")

# default wallpaper = dusk; lock background = blurred, darkened dusk
dusk = Image.open(OUT / "wallpapers/dusk.jpg")
dusk.resize((1920, 1200), Image.LANCZOS).save(OUT / "wallpaper.png", optimize=True)
lock = dusk.resize((1920, 1200), Image.LANCZOS).filter(ImageFilter.GaussianBlur(28))
la = np.array(lock, np.float32) * 0.62
Image.fromarray(np.clip(la + rng.normal(0, 1.4, la.shape), 0, 255).astype(np.uint8)).save(OUT / "lock.png", optimize=True)
print("ok")
