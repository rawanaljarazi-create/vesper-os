#!/usr/bin/env python3
"""Build the honest long VesperOS trailer (1280×720, ~96s, H.264 + AAC).

Visual language matches the OS wallpaper, logo, and desktop: dark slate,
cool-gray type, ice-blue accents, thin V monogram. No anime, no Ken Burns,
no fake claims. Screenshot cards are static 896×488 plates with generous
dark-slate margins.
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------------------
# Paths & output spec
# ---------------------------------------------------------------------------
ROOT = Path("/workspace/vesper-os")
WALLPAPER = ROOT / "overlay/usr/share/vesper/wallpaper.png"
LOGO = ROOT / "assets/vesperos-logo.jpg"
SHOT_GRUB = ROOT / "releases/screenshots/vesperos-grub.png"
SHOT_DESKTOP = ROOT / "releases/screenshots/vesperos-1.0.1-desktop.png"
SHOT_FUZZEL = ROOT / "releases/screenshots/vesperos-1.0.1-fuzzel.png"
OUT_MP4 = ROOT / "releases/vesperos-long-trailer.mp4"
PREVIEW_DIR = Path("/tmp/vesper-long-trailer-preview")

W, H = 1280, 720
FPS = 30
DURATION = 96.0
NFRAMES = int(DURATION * FPS)  # 2880
SR = 44100

# Palette — wallpaper + desktop
SLATE = (12, 17, 23)          # #0c1117
SLATE_2 = (20, 26, 32)        # #141a20
TEXT = (226, 234, 242)        # #e2eaf2
MUTED = (159, 177, 196)       # #9fb1c4
ICE = (125, 211, 252)         # #7dd3fc
ICE_2 = (110, 198, 255)       # #6ec6ff
LINE = (143, 180, 212)        # wallpaper monogram stroke
GLOW = (36, 74, 96)

INTER = "/usr/share/fonts/truetype/sand-box/google/Inter/Inter-VariableFont_opsz,wght.ttf"
INTER_IT = "/usr/share/fonts/truetype/sand-box/google/Inter/Inter-Italic-VariableFont_opsz,wght.ttf"
PLEX_REG = "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Regular.ttf"
PLEX_MED = "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Medium.ttf"
PLEX_LT = "/usr/share/fonts/truetype/sand-box/google/IBM Plex Mono/IBMPlexMono-Light.ttf"

# Scene clock (seconds) — 96s, six acts
T_TITLE = 0.0
T_BOOT = 12.0
T_DESK = 19.5
T_APPS = 27.0
T_STATE = 34.0
T_ROAD = 54.0
T_QA1 = 74.0
T_QA2 = 82.0
T_OUTRO = 90.0
T_END = 96.0
XFADE = 0.80

# Framed-screenshot layout — 896×488 (~70% × 68%) with generous slate margins.
# Caption block is sized for up to three lines so the apps plate stays unclipped.
FRAME_W, FRAME_H = 896, 488
FRAME_X = (W - FRAME_W) // 2
_CAPTION_GAP = 24
_CAPTION_BLOCK = _CAPTION_GAP + 32 + 26 + 20  # gap + 3 caption lines + pad
FRAME_Y = (H - FRAME_H - _CAPTION_BLOCK) // 2
CAP_Y1 = FRAME_Y + FRAME_H + _CAPTION_GAP
CAP_Y2 = CAP_Y1 + 32
CAP_Y3 = CAP_Y2 + 26

# Mid-scene stills for the typography sanity check (after fades have settled)
PREVIEW_TIMES = (
    ("01-opening", 8.0),
    ("02-desktop", 23.0),
    ("03-current-state", 44.0),
    ("04-roadmap", 64.0),
    ("05-qa", 78.0),
    ("06-outro", 93.0),
)


# ---------------------------------------------------------------------------
# Fonts, easing, typography helpers
# ---------------------------------------------------------------------------
_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}


def inter(size: int, weight: int = 400, italic: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, weight, italic)
    if key not in _FONT_CACHE:
        path = INTER_IT if italic else INTER
        font = ImageFont.truetype(path, size=size)
        opsz = float(min(32, max(14, size * 0.45)))
        font.set_variation_by_axes([opsz, float(weight)])
        _FONT_CACHE[key] = font
    return _FONT_CACHE[key]


def plex(size: int, weight: str = "regular") -> ImageFont.FreeTypeFont:
    key = ("plex", size, weight)
    if key not in _FONT_CACHE:
        path = {"light": PLEX_LT, "medium": PLEX_MED}.get(weight, PLEX_REG)
        _FONT_CACHE[key] = ImageFont.truetype(path, size=size)
    return _FONT_CACHE[key]


def clamp01(t: float) -> float:
    return 0.0 if t <= 0 else 1.0 if t >= 1 else float(t)


def smooth(t: float) -> float:
    t = clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out(t: float) -> float:
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def fade(t: float, t0: float, t1: float) -> float:
    if t1 <= t0:
        return 0.0 if t < t0 else 1.0
    return smooth((t - t0) / (t1 - t0))


def xfade_w(t: float, boundary: float, span: float = XFADE) -> float:
    """0 before a scene boundary, 1 after the crossfade completes."""
    return fade(t, boundary, boundary + span)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def draw_tracked(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill,
    tracking: float = 0.0,
    anchor: str = "mm",
) -> tuple[float, float]:
    """Center-drawn text with added letter-spacing. Returns (width, height)."""
    if not text:
        return 0.0, 0.0
    widths = [font.getlength(ch) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    bbox = font.getbbox(text)
    height = bbox[3] - bbox[1]
    x, y = xy
    if "m" in anchor[0] or anchor in ("mm", "ms", "mt", "md"):
        start = x - total / 2
    elif "r" in anchor[0]:
        start = x - total
    else:
        start = x
    vanchor = "l" + (anchor[1] if len(anchor) > 1 else "t")
    cx = start
    for ch, cw in zip(text, widths):
        draw.text((cx, y), ch, font=font, fill=fill, anchor=vanchor)
        cx += cw + tracking
    return total, height


def text_shadow(draw, xy, text, font, fill, anchor="mm", shadow=(0, 0, 0, 110)):
    x, y = xy
    draw.text((x, y + 1), text, font=font, fill=shadow, anchor=anchor)
    draw.text(xy, text, font=font, fill=fill, anchor=anchor)


def overlay_opacity(overlay: Image.Image, opacity: float) -> Image.Image:
    if opacity >= 0.999:
        return overlay
    if opacity <= 0.001:
        return Image.new("RGBA", overlay.size, (0, 0, 0, 0))
    arr = np.array(overlay)
    arr[:, :, 3] = (arr[:, :, 3].astype(np.float32) * opacity).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


# ---------------------------------------------------------------------------
# Background + V monogram (same construction as scripts/gen-wallpaper.py)
# ---------------------------------------------------------------------------
def make_slate_bg(with_glow: bool = True) -> Image.Image:
    """Dark-slate vertical wash + soft ice-blue horizon (no monogram)."""
    top = np.array([11, 15, 19], dtype=np.float32)
    bot = np.array([16, 22, 28], dtype=np.float32)
    glow = np.array(GLOW, dtype=np.float32)
    line = np.array(LINE, dtype=np.float32)

    ys = np.arange(H, dtype=np.float32)[:, None]
    xs = np.arange(W, dtype=np.float32)[None, :]
    ty = ys / (H - 1)
    base = top[None, None, :] + (bot - top)[None, None, :] * (ty[:, :, None] ** 0.85)

    horizon = np.exp(-((ty - 0.48) ** 2) / (2 * 0.035 ** 2)) if with_glow else 0.0
    cx, cy = W * 0.5, H * 0.46
    rx, ry = W * 0.55, H * 0.38
    dx = (xs - cx) / rx
    dy = (ys - cy) / ry
    radial = np.exp(-(dx * dx + dy * dy) * 1.15)[:, :, None]

    vx = (xs / (W - 1) - 0.5) * 2
    vy = (ty - 0.5) * 2
    vig = (1.0 - 0.18 * np.minimum(1.0, (vx * vx + vy * vy) ** 0.9))[:, :, None]

    rgb = base
    if with_glow:
        rgb = rgb + glow[None, None, :] * radial * 0.55 + line[None, None, :] * horizon[:, :, None] * 0.18
    rgb = rgb * vig
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")


def monogram_alpha(
    width: int,
    height: int,
    scale: float = 1.0,
    stroke: float = 2.0,
    cy_shift: float = 0.0,
) -> np.ndarray:
    """Soft thin V, geometry scaled from the 1920×1080 wallpaper into this frame."""
    sx = width / 1920.0
    sy = height / 1080.0
    cx, cy = width * 0.5, height * 0.46 + cy_shift
    x0, y0 = 150 * sx, 170 * sy
    y1 = 150 * sy

    xs = np.arange(width, dtype=np.float32)[None, :]
    ys = np.arange(height, dtype=np.float32)[:, None]

    def arm(ax: float, ay: float, bx: float, by: float) -> np.ndarray:
        ax = cx + (ax - cx) * scale
        ay = cy + (ay - cy) * scale
        bx = cx + (bx - cx) * scale
        by = cy + (by - cy) * scale
        dxs, dys = bx - ax, by - ay
        length = math.hypot(dxs, dys) or 1.0
        tt = ((xs - ax) * dxs + (ys - ay) * dys) / (length * length)
        dist = np.abs((xs - ax) * dys - (ys - ay) * dxs) / length
        width_px = stroke * ((sx + sy) * 0.5) * (0.85 + 0.15 * scale)
        mono = np.exp(-(dist ** 2) / (2 * (width_px * 1.15) ** 2)) * (1.0 - 0.15 * np.clip(tt, 0, 1))
        return np.where((tt >= 0) & (tt <= 1), mono, 0.0)

    a = np.maximum(
        arm(cx - x0, cy - y0, cx, cy + y1),
        arm(cx + x0, cy - y0, cx, cy + y1),
    )
    return a.astype(np.float32)


def composite_monogram(
    bg: Image.Image,
    scale: float,
    opacity: float,
    strength: float = 0.42,
    cy_shift: float = 0.0,
) -> Image.Image:
    if opacity <= 0.001:
        return bg.copy()
    a = monogram_alpha(W, H, scale=scale, cy_shift=cy_shift)
    a *= opacity * strength
    arr = np.array(bg, dtype=np.float32)
    line = np.array(LINE, dtype=np.float32)
    ice = np.array(ICE, dtype=np.float32)
    color = line * 0.72 + ice * 0.28
    arr += color[None, None, :] * a[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


# ---------------------------------------------------------------------------
# Screenshot plates (static fit — no Ken Burns / zoom)
# ---------------------------------------------------------------------------
def prep_cover_plate(im: Image.Image, tw: int, th: int, zoom_max: float) -> Image.Image:
    if im.mode != "RGB":
        im = im.convert("RGB")
    sw, sh = im.size
    scale = max(tw / sw, th / sh) * zoom_max
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


def crop_cover(plate: Image.Image, tw: int, th: int, zoom: float, zoom_max: float, anchor: str = "top") -> Image.Image:
    pw, ph = plate.size
    vw = tw * zoom_max / zoom
    vh = th * zoom_max / zoom
    left = (pw - vw) / 2.0
    if anchor == "top":
        top = 0.0
    elif anchor == "center":
        top = (ph - vh) / 2.0
    else:
        top = ph - vh
    box = (left, top, left + vw, top + vh)
    cropped = plate.crop(box)
    if cropped.size != (tw, th):
        cropped = cropped.resize((tw, th), Image.Resampling.BILINEAR)
    return cropped


def prep_contain_plate(im: Image.Image, tw: int, th: int, zoom_max: float) -> Image.Image:
    if im.mode != "RGB":
        im = im.convert("RGB")
    sw, sh = im.size
    scale = min(tw / sw, th / sh) * zoom_max
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))
    return im.resize((nw, nh), Image.Resampling.LANCZOS)


def crop_contain(plate: Image.Image, tw: int, th: int, zoom: float, zoom_max: float, fill) -> Image.Image:
    pw, ph = plate.size
    dw = pw * (zoom / zoom_max)
    dh = ph * (zoom / zoom_max)
    if abs(dw - tw) < 0.6 and abs(dh - th) < 0.6:
        return plate.resize((tw, th), Image.Resampling.BILINEAR) if plate.size != (tw, th) else plate.copy()
    resized = plate.resize((max(1, int(round(dw))), max(1, int(round(dh)))), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (tw, th), fill)
    rw, rh = resized.size
    canvas.paste(resized, ((tw - rw) // 2, (th - rh) // 2))
    return canvas


def rounded_shot(im: Image.Image, radius: int = 8) -> Image.Image:
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=radius, fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0))
    out.putalpha(mask)
    return out


def make_shadow(w: int, h: int, radius: int = 8, blur: int = 26, pad: int = 42, offset_y: int = 10, opacity: int = 150) -> Image.Image:
    W_, H_ = w + pad * 2, h + pad * 2 + offset_y
    sh = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, opacity))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    layer.putalpha(mask)
    a = np.array(layer)
    a[:, :, 3] = (a[:, :, 3].astype(np.float32) * (opacity / 255.0)).astype(np.uint8)
    layer = Image.fromarray(a, "RGBA")
    sh.alpha_composite(layer, (pad, pad + offset_y))
    return sh.filter(ImageFilter.GaussianBlur(blur))


def frame_image(canvas: Image.Image, shot: Image.Image, shadow: Image.Image, pad: int = 42, offset_y: int = 10) -> None:
    """Paste drop shadow + rounded screenshot + thin ice-blue border onto canvas."""
    x, y = FRAME_X, FRAME_Y
    canvas.alpha_composite(shadow, (x - pad, y - pad))
    rounded = rounded_shot(shot, radius=8)
    canvas.alpha_composite(rounded, (x, y))
    border = Image.new("RGBA", (FRAME_W, FRAME_H), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle(
        (0, 0, FRAME_W - 1, FRAME_H - 1),
        radius=8,
        outline=ICE + (72,),
        width=1,
    )
    canvas.alpha_composite(border, (x, y))


def make_caption_overlay(line1: str, line2: str | None, line3: str | None = None) -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f1 = inter(26, 500)
    f2 = inter(18, 400, italic=True)
    text_shadow(d, (W / 2, CAP_Y1), line1, f1, TEXT, anchor="mm")
    if line2:
        text_shadow(d, (W / 2, CAP_Y2), line2, f2, MUTED, anchor="mm")
    if line3:
        text_shadow(d, (W / 2, CAP_Y3), line3, f2, MUTED, anchor="mm")
    return ov


# ---------------------------------------------------------------------------
# Shared info-card chrome
# ---------------------------------------------------------------------------
def build_card(cw: int, ch: int) -> tuple[Image.Image, Image.Image, ImageDraw.ImageDraw, int, int]:
    """Create a shadowed full-frame overlay and a drawable card (not yet pasted)."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cx, cy = (W - cw) // 2, (H - ch) // 2

    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=16, fill=255)

    sh = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
    block = Image.new("RGBA", (cw, ch), (0, 0, 0, 160))
    block.putalpha(mask)
    a = np.array(block)
    a[:, :, 3] = (a[:, :, 3].astype(np.float32) * 0.55).astype(np.uint8)
    sh.alpha_composite(Image.fromarray(a, "RGBA"), (40, 48))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    ov.alpha_composite(sh, (cx - 40, cy - 40))

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    fill = Image.new("RGBA", (cw, ch), SLATE_2 + (245,))
    fill.putalpha(mask)
    card.alpha_composite(fill)
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=16, outline=ICE + (70,), width=1)
    d.rectangle((48, 0, cw - 48, 2), fill=ICE + (160,))
    return ov, card, d, cx, cy


def card_header(d: ImageDraw.ImageDraw, cw: int, label: str, right: str | None = None, y: int = 30) -> None:
    flab = plex(13, "medium")
    tw = flab.getlength(label)
    d.text(((cw - tw) / 2 if right is None else 56, y), label, font=flab, fill=ICE + (210,))
    if right is not None:
        fr = plex(13, "medium")
        rw = fr.getlength(right)
        d.text((cw - 56 - rw, y), right, font=fr, fill=ICE + (210,))
    d.rectangle((56, y + 26, cw - 56, y + 27), fill=ICE + (130,))


# ---------------------------------------------------------------------------
# Title, outro, and informational cards
# ---------------------------------------------------------------------------
def make_title_text_overlay() -> Image.Image:
    """Wordmark + tagline, sitting clearly below the raised monogram."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(ov)
    f_title = inter(72, 400)
    f_sub = inter(21, 400, italic=True)
    # Monogram tip sits near y=287 (scale 0.66, cy_shift -110); title below it.
    draw_tracked(ds, (W / 2, 359), "VesperOS", f_title, (0, 0, 0, 140), tracking=1.8, anchor="mm")
    draw_tracked(ds, (W / 2, 358), "VesperOS", f_title, TEXT, tracking=1.8, anchor="mm")
    rule_w, rule_y = 80, 412
    ds.rectangle((W / 2 - rule_w / 2, rule_y, W / 2 + rule_w / 2, rule_y + 1), fill=ICE + (150,))
    text_shadow(ds, (W / 2, 444), "Alpine Linux + Hyprland.", f_sub, MUTED, anchor="mm")
    text_shadow(
        ds,
        (W / 2, 474),
        "Built around BusyBox, zero bloat, and honest defaults.",
        f_sub,
        MUTED,
        anchor="mm",
    )
    return ov


def make_philosophy_overlay() -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = inter(18, 400)
    lines = (
        "~694 MiB hybrid BIOS + UEFI x86_64 ISO",
        "musl + BusyBox PID 1 + OpenRC services",
        "Clean dark-slate Wayland desktop",
    )
    # Subtle divider above the three facts
    d.rectangle((W / 2 - 40, 508, W / 2 + 40, 509), fill=ICE + (90,))
    ys = (538, 574, 610)
    gap = 16
    max_tw = max(font.getlength(text) for text in lines)
    x = (W - (gap + max_tw)) / 2
    r = 2.5
    for y, text in zip(ys, lines):
        cy_b = y + 11
        d.ellipse((x, cy_b - r + 1, x + 2 * r, cy_b + r + 1), fill=(0, 0, 0, 110))
        d.ellipse((x, cy_b - r, x + 2 * r, cy_b + r), fill=ICE + (220,))
        d.text((x + gap, y + 1), text, font=font, fill=(0, 0, 0, 110), anchor="lt")
        d.text((x + gap, y), text, font=font, fill=MUTED, anchor="lt")
    return ov


def make_outro_text_overlay() -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f_title = inter(54, 400)
    f_url = plex(18, "regular")
    f_sub = inter(18, 400, italic=True)
    # Monogram tip ~386 with scale 0.90, cy_shift -40
    draw_tracked(d, (W / 2, 469), "VesperOS", f_title, (0, 0, 0, 140), tracking=1.4, anchor="mm")
    draw_tracked(d, (W / 2, 468), "VesperOS", f_title, TEXT, tracking=1.4, anchor="mm")
    rule_w, rule_y = 72, 518
    d.rectangle((W / 2 - rule_w / 2, rule_y, W / 2 + rule_w / 2, rule_y + 1), fill=ICE + (150,))
    text_shadow(d, (W / 2, 554), "github.com/rawanaljarazi-create/vesper-os", f_url, ICE, anchor="mm")
    text_shadow(d, (W / 2, 590), "Open source · Alpine + BusyBox + Hyprland", f_sub, MUTED, anchor="mm")
    return ov


def make_current_state_card() -> Image.Image:
    cw, ch = 1020, 520
    ov, card, d, cx, cy = build_card(cw, ch)
    card_header(d, cw, "CURRENT STATE", "v1.0.2", y=28)

    d.text((56, 76), "Working now", font=inter(16, 600), fill=ICE + (220,))

    items = [
        "Hybrid BIOS + UEFI live boot & disk installer (vesper-install)",
        "BusyBox /sbin/init PID 1 + OpenRC",
        "doas / sudo + vesper-power reboot/shutdown",
        "ACPI + acpid + upower",
        "Hyprland 0.54.3 via start-hyprland",
        "Waybar, foot, Firefox, Wi-Fi/BT, audio",
    ]
    f_item = inter(20, 400)
    top, gap = 112, 40
    for i, item in enumerate(items):
        y = top + i * gap
        d.rounded_rectangle((56, y + 5, 59, y + 23), radius=1, fill=ICE + (200,))
        d.text((76, y), item, font=f_item, fill=TEXT)

    last = top + (len(items) - 1) * gap + 36
    d.rectangle((56, last + 16, cw - 56, last + 17), fill=ICE + (50,))
    d.text((56, last + 34), "Status", font=inter(16, 600), fill=ICE + (220,))
    d.text(
        (56, last + 64),
        "Verified on both QEMU/KVM and bare metal.",
        font=inter(19, 400),
        fill=MUTED,
    )
    ov.alpha_composite(card, (cx, cy))
    return ov


def make_roadmap_card() -> Image.Image:
    cw, ch = 1020, 520
    ov, card, d, cx, cy = build_card(cw, ch)
    card_header(d, cw, "ROADMAP", y=28)

    milestones = [
        (
            "v1.0.2  (Now)",
            "Broader hardware compatibility across more AMD/Intel systems,",
            "Wi-Fi/firmware polish, installer edge cases.",
        ),
        (
            "v1.1",
            "Guided TUI/GUI installer improvements, mirror/package",
            "setup helper, power & sleep/suspend tuning.",
        ),
        (
            "v1.2+",
            "Expanded hardware profiles, optional curated app bundles,",
            "and reproducible CI ISO builds.",
        ),
    ]
    f_ver = inter(22, 600)
    f_desc = inter(18, 400)
    title_ys = (86, 216, 346)
    line_x = 68
    dot_r = 5
    # Vertical ice spine connecting the three dots
    d.rectangle((line_x - 0.5, title_ys[0] + 12, line_x + 1.5, title_ys[-1] + 12), fill=ICE + (90,))
    for y, (ver, l1, l2) in zip(title_ys, milestones):
        d.ellipse((line_x - dot_r, y + 6, line_x + dot_r, y + 6 + 2 * dot_r), fill=ICE + (230,))
        d.text((line_x + 24, y), ver, font=f_ver, fill=TEXT)
        d.text((line_x + 24, y + 36), l1, font=f_desc, fill=MUTED)
        d.text((line_x + 24, y + 62), l2, font=f_desc, fill=MUTED)

    ov.alpha_composite(card, (cx, cy))
    return ov


def make_qa_card(pairs: list[tuple[str, tuple[str, str]]]) -> Image.Image:
    """Two Q&A pairs with large, uncramped type."""
    cw, ch = 1060, 500
    ov, card, d, cx, cy = build_card(cw, ch)
    card_header(d, cw, "Q  &  A", y=28)

    f_qmark = inter(26, 600)
    f_q = inter(26, 600)
    f_a = inter(21, 400)
    # Two generously spaced blocks
    q_ys = (96, 270)
    for y, (question, (a1, a2)) in zip(q_ys, pairs):
        d.text((56, y), "Q", font=f_qmark, fill=ICE + (230,))
        d.text((96, y), question, font=f_q, fill=TEXT)
        d.text((96, y + 48), a1, font=f_a, fill=MUTED)
        d.text((96, y + 80), a2, font=f_a, fill=MUTED)

    ov.alpha_composite(card, (cx, cy))
    return ov


# ---------------------------------------------------------------------------
# Scene painters
# ---------------------------------------------------------------------------
class Assets:
    def __init__(self) -> None:
        self.bg = make_slate_bg(with_glow=True).convert("RGBA")
        self.bg_rgb = self.bg.convert("RGB")
        self.shadow = make_shadow(FRAME_W, FRAME_H)

        grub = Image.open(SHOT_GRUB).convert("RGB")
        desk = Image.open(SHOT_DESKTOP).convert("RGB")
        fuzz = Image.open(SHOT_FUZZEL).convert("RGB")

        # Static 896×488 plates — no Ken Burns / zoom. GRUB uses contain
        # (full menu, never cropped); desktop and fuzzel use top-aligned cover.
        self.grub_shot = crop_contain(
            prep_contain_plate(grub, FRAME_W, FRAME_H, 1.0),
            FRAME_W, FRAME_H, 1.0, 1.0, (8, 10, 12),
        )
        self.desk_shot = crop_cover(
            prep_cover_plate(desk, FRAME_W, FRAME_H, 1.0),
            FRAME_W, FRAME_H, 1.0, 1.0, anchor="top",
        )
        self.fuzz_shot = crop_cover(
            prep_cover_plate(fuzz, FRAME_W, FRAME_H, 1.0),
            FRAME_W, FRAME_H, 1.0, 1.0, anchor="top",
        )

        self.cap_boot = make_caption_overlay(
            "Hybrid BIOS + UEFI boot",
            "GRUB 2.12  ·  Normal & Safe-Graphics modes",
        )
        self.cap_desk = make_caption_overlay(
            "Hyprland 0.54.3 + Clickable Waybar",
            "Dark-slate aesthetic, zero config warnings",
        )
        self.cap_apps = make_caption_overlay(
            "Ready out of the box",
            "fuzzel  ·  foot  ·  Firefox (Wayland)  ·  Thunar  ·  PipeWire",
            "NetworkManager + iwd  ·  BlueZ  ·  vesper-ctl  ·  vesper-install",
        )
        self.title_text = make_title_text_overlay()
        self.philosophy = make_philosophy_overlay()
        self.outro_text = make_outro_text_overlay()
        self.state = make_current_state_card()
        self.roadmap = make_roadmap_card()
        self.qa1 = make_qa_card(
            [
                (
                    "Why Alpine + BusyBox instead of Arch or Debian?",
                    (
                        "Tiny ~694 MiB footprint, fast musl/OpenRC boot,",
                        "and full control with zero systemd bloat.",
                    ),
                ),
                (
                    "Can I install it to disk, or is it live-only?",
                    (
                        "Both — boot live from USB or VM, then run",
                        "vesper-install for a full UEFI GPT or BIOS MBR install.",
                    ),
                ),
            ]
        )
        self.qa2 = make_qa_card(
            [
                (
                    "What hardware does it need?",
                    (
                        "Any 64-bit x86_64 PC or VM with 2 GB RAM",
                        "(4 GB recommended) and 8 GB disk.",
                    ),
                ),
                (
                    "Is it ready as a daily driver?",
                    (
                        "It's an early, honest v1.0.2 release — verified on VMs",
                        "and bare metal, with more hardware polish still ahead.",
                    ),
                ),
            ]
        )


def paint_title(t: float, assets: Assets) -> Image.Image:
    bg_op = fade(t, 0.00, 0.50)
    v_op = fade(t, 0.20, 1.50)
    v_sc = lerp(0.58, 0.66, ease_out(fade(t, 0.20, 1.70)))
    text_op = fade(t, 0.90, 1.90)
    phil_op = fade(t, 3.20, 4.60)

    bg = composite_monogram(
        assets.bg_rgb, scale=v_sc, opacity=v_op, strength=0.50, cy_shift=-110.0
    )
    if bg_op < 1:
        arr = (np.array(bg, dtype=np.float32) * bg_op).astype(np.uint8)
        bg = Image.fromarray(arr, "RGB")
    frame = bg.convert("RGBA")
    if text_op > 0:
        frame.alpha_composite(overlay_opacity(assets.title_text, text_op))
    if phil_op > 0:
        frame.alpha_composite(overlay_opacity(assets.philosophy, phil_op))
    return frame.convert("RGB")


def paint_shot_scene(
    t: float,
    t0: float,
    t1: float,
    shot: Image.Image,
    caption: Image.Image,
    assets: Assets,
    cap_delay: float = 0.15,
) -> Image.Image:
    # Screenshots stay completely static at 896×488; only captions fade in.
    frame = assets.bg.copy()
    frame_image(frame, shot, assets.shadow)
    cap_op = fade(t, t0 + cap_delay, t0 + cap_delay + 0.40)
    cap_op *= fade(t, t0, t0 + 0.35)
    if cap_op > 0:
        frame.alpha_composite(overlay_opacity(caption, cap_op))
    return frame.convert("RGB")


def paint_card(t: float, t0: float, card: Image.Image, assets: Assets) -> Image.Image:
    bg = composite_monogram(
        assets.bg_rgb, scale=1.0, opacity=0.32, strength=0.30
    ).convert("RGBA")
    op = fade(t, t0, t0 + 0.50)
    if op > 0:
        bg.alpha_composite(overlay_opacity(card, op))
    return bg.convert("RGB")


def paint_outro(t: float, assets: Assets) -> Image.Image:
    v_op = fade(t, T_OUTRO, T_OUTRO + 0.70)
    v_sc = lerp(0.84, 0.92, ease_out(fade(t, T_OUTRO, T_OUTRO + 0.90)))
    text_op = fade(t, T_OUTRO + 0.25, T_OUTRO + 0.95)
    bg = composite_monogram(
        assets.bg_rgb, scale=v_sc, opacity=max(0.15, v_op), strength=0.50, cy_shift=-40.0
    )
    frame = bg.convert("RGBA")
    if text_op > 0:
        frame.alpha_composite(overlay_opacity(assets.outro_text, text_op))
    img = frame.convert("RGB")
    end_fade = fade(t, T_END - 0.55, T_END)
    if end_fade > 0:
        arr = (np.array(img, dtype=np.float32) * (1.0 - end_fade)).astype(np.uint8)
        img = Image.fromarray(arr, "RGB")
    return img


def mix_rgb(a: Image.Image, b: Image.Image, t: float) -> Image.Image:
    t = clamp01(t)
    if t <= 0:
        return a
    if t >= 1:
        return b
    aa = np.array(a, dtype=np.float32)
    bb = np.array(b, dtype=np.float32)
    out = aa * (1.0 - t) + bb * t
    return Image.fromarray(out.astype(np.uint8), "RGB")


def render_frame(t: float, assets: Assets) -> Image.Image:
    """Paint the current scene and crossfade at each act boundary."""
    if t < T_BOOT + XFADE:
        a = paint_title(t, assets)
        if t < T_BOOT:
            return a
        b = paint_shot_scene(t, T_BOOT, T_DESK, assets.grub_shot, assets.cap_boot, assets)
        return mix_rgb(a, b, xfade_w(t, T_BOOT))
    if t < T_DESK + XFADE:
        a = paint_shot_scene(t, T_BOOT, T_DESK, assets.grub_shot, assets.cap_boot, assets)
        if t < T_DESK:
            return a
        b = paint_shot_scene(t, T_DESK, T_APPS, assets.desk_shot, assets.cap_desk, assets)
        return mix_rgb(a, b, xfade_w(t, T_DESK))
    if t < T_APPS + XFADE:
        a = paint_shot_scene(t, T_DESK, T_APPS, assets.desk_shot, assets.cap_desk, assets)
        if t < T_APPS:
            return a
        b = paint_shot_scene(t, T_APPS, T_STATE, assets.fuzz_shot, assets.cap_apps, assets)
        return mix_rgb(a, b, xfade_w(t, T_APPS))
    if t < T_STATE + XFADE:
        a = paint_shot_scene(t, T_APPS, T_STATE, assets.fuzz_shot, assets.cap_apps, assets)
        if t < T_STATE:
            return a
        b = paint_card(t, T_STATE, assets.state, assets)
        return mix_rgb(a, b, xfade_w(t, T_STATE))
    if t < T_ROAD + XFADE:
        a = paint_card(t, T_STATE, assets.state, assets)
        if t < T_ROAD:
            return a
        b = paint_card(t, T_ROAD, assets.roadmap, assets)
        return mix_rgb(a, b, xfade_w(t, T_ROAD))
    if t < T_QA1 + XFADE:
        a = paint_card(t, T_ROAD, assets.roadmap, assets)
        if t < T_QA1:
            return a
        b = paint_card(t, T_QA1, assets.qa1, assets)
        return mix_rgb(a, b, xfade_w(t, T_QA1))
    if t < T_QA2 + XFADE:
        a = paint_card(t, T_QA1, assets.qa1, assets)
        if t < T_QA2:
            return a
        b = paint_card(t, T_QA2, assets.qa2, assets)
        return mix_rgb(a, b, xfade_w(t, T_QA2))
    if t < T_OUTRO + XFADE:
        a = paint_card(t, T_QA2, assets.qa2, assets)
        if t < T_OUTRO:
            return a
        b = paint_outro(t, assets)
        return mix_rgb(a, b, xfade_w(t, T_OUTRO))
    return paint_outro(t, assets)


# ---------------------------------------------------------------------------
# Audio — warm, quiet dark-ambient pad (extended for 96s)
# ---------------------------------------------------------------------------
def fft_lowpass(x: np.ndarray, cutoff: float, sr: int, order: int = 6) -> np.ndarray:
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    X = np.fft.rfft(x)
    with np.errstate(divide="ignore"):
        h = 1.0 / (1.0 + (freqs / max(cutoff, 1.0)) ** order)
    h[0] = 1.0
    return np.fft.irfft(X * h, n=n)


def render_pad(path: Path, duration: float = DURATION, sr: int = SR) -> None:
    n = int(sr * duration)
    t = np.arange(n, dtype=np.float64) / sr
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    def envelope(start: float, hold_end: float, attack: float, release: float) -> np.ndarray:
        e = np.zeros(n, dtype=np.float64)
        a0 = int(max(0, start) * sr)
        a1 = int(min(duration, start + attack) * sr)
        h1 = int(min(duration, hold_end) * sr)
        r1 = int(min(duration, hold_end + release) * sr)
        if a1 > a0:
            e[a0:a1] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, a1 - a0, endpoint=False))
        if h1 > a1:
            e[a1:h1] = 1.0
        if r1 > h1:
            e[h1:r1] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, r1 - h1, endpoint=False))
        return e

    def voice(freq: float, detune_cents: float, phase: float) -> np.ndarray:
        f = freq * (2.0 ** (detune_cents / 1200.0))
        inst = f * (1.0 + 0.0018 * np.sin(2 * np.pi * 0.07 * t + phase))
        ph = np.cumsum(2 * np.pi * inst / sr) + phase
        sine = np.sin(ph)
        tri = 2.0 * np.abs(2.0 * np.mod(ph / (2 * np.pi), 1.0) - 1.0) - 1.0
        return 0.74 * sine + 0.26 * tri

    chords = [
        # Am add9
        (0.0, 14.0, 2.4, 2.6, [55.00, 110.00, 164.81, 220.00, 261.63, 329.63, 392.00],
         [0.42, 0.33, 0.26, 0.14, 0.22, 0.10, 0.11]),
        # Fmaj7
        (12.5, 26.0, 2.5, 2.6, [43.65, 87.31, 130.81, 174.61, 220.00, 261.63, 329.63],
         [0.38, 0.32, 0.26, 0.18, 0.20, 0.10, 0.12]),
        # Dm9
        (24.5, 38.0, 2.5, 2.6, [36.71, 73.42, 110.00, 146.83, 174.61, 220.00, 293.66],
         [0.40, 0.32, 0.24, 0.16, 0.20, 0.16, 0.11]),
        # Cadd9
        (36.5, 50.0, 2.5, 2.6, [65.41, 130.81, 164.81, 196.00, 261.63, 329.63, 392.00],
         [0.38, 0.30, 0.22, 0.16, 0.20, 0.12, 0.10]),
        # Am add9
        (48.5, 62.0, 2.5, 2.6, [55.00, 110.00, 164.81, 196.00, 246.94, 261.63, 329.63],
         [0.40, 0.32, 0.24, 0.12, 0.16, 0.20, 0.10]),
        # Fmaj7
        (60.5, 74.0, 2.5, 2.6, [43.65, 87.31, 130.81, 174.61, 220.00, 261.63, 349.23],
         [0.38, 0.32, 0.26, 0.18, 0.18, 0.12, 0.11]),
        # Dm9
        (72.5, 84.0, 2.5, 2.6, [36.71, 73.42, 110.00, 146.83, 174.61, 220.00, 293.66],
         [0.40, 0.32, 0.24, 0.16, 0.20, 0.16, 0.11]),
        # Am add9 resolve
        (82.5, 94.2, 2.6, 2.4, [55.00, 110.00, 164.81, 220.00, 261.63, 329.63, 392.00],
         [0.42, 0.33, 0.26, 0.14, 0.22, 0.10, 0.11]),
    ]

    for start, hold_end, attack, release, freqs, amps in chords:
        env = envelope(start, hold_end, attack, release)
        for i, (freq, amp) in enumerate(zip(freqs, amps)):
            phase = i * 0.7
            l = voice(freq, detune_cents=-5.0, phase=phase) * amp * env
            r = voice(freq, detune_cents=+5.0, phase=phase + 1.1) * amp * env
            left += l
            right += r

    delay = int(0.011 * sr)
    delayed = np.zeros_like(right)
    delayed[delay:] = right[:-delay]
    right = 0.88 * right + 0.12 * delayed

    left = fft_lowpass(left, 2100, sr, order=6)
    right = fft_lowpass(right, 2150, sr, order=6)

    master = np.ones(n, dtype=np.float64)
    fade_in = int(2.0 * sr)
    fade_out = int(3.0 * sr)
    master[:fade_in] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade_in, endpoint=False))
    master[-fade_out:] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade_out, endpoint=False))
    left *= master
    right *= master

    peak = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-9)
    gain = (10 ** (-18.0 / 20.0)) / peak
    left = np.clip(left * gain, -1.0, 1.0)
    right = np.clip(right * gain, -1.0, 1.0)

    pcm = np.stack((left, right), axis=1)
    pcm_i16 = (pcm * 32767.0).astype(np.int16)
    with wave.open(str(path), "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm_i16.tobytes())


# ---------------------------------------------------------------------------
# Preview stills + encode
# ---------------------------------------------------------------------------
def write_previews(assets: Assets, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, t in PREVIEW_TIMES:
        frame = render_frame(t, assets)
        path = dest / f"{name}-t{t:.0f}s.png"
        frame.save(path, "PNG")
        paths.append(path)
        print(f"  preview {path.name}", flush=True)
    return paths


def encode(assets: Assets, wav_path: Path, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "pipe:0",
        "-i", str(wav_path),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-ar", str(SR), "-ac", "2",
        "-t", f"{DURATION:.2f}",
        "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for i in range(NFRAMES):
            t = i / FPS
            frame = render_frame(t, assets)
            proc.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())
            if i % 150 == 0 or i == NFRAMES - 1:
                print(f"  frame {i + 1:>4}/{NFRAMES}  t={t:5.2f}s", flush=True)
        proc.stdin.close()
        rc = proc.wait()
    except BrokenPipeError:
        proc.stdin.close()
        rc = proc.wait()
        raise RuntimeError(f"ffmpeg pipe broke (exit {rc})") from None
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit {rc}")


def typography_checks() -> None:
    checks = (
        ("title", inter(72, 400), "VesperOS", 1100),
        ("tag2", inter(21, 400, True), "Built around BusyBox, zero bloat, and honest defaults.", 1180),
        ("phil1", inter(18, 400), "~694 MiB hybrid BIOS + UEFI x86_64 ISO", 1100),
        ("boot1", inter(26, 500), "Hybrid BIOS + UEFI boot", 1200),
        ("desk1", inter(26, 500), "Hyprland 0.54.3 + Clickable Waybar", 1200),
        ("apps2", inter(18, 400, True), "fuzzel  ·  foot  ·  Firefox (Wayland)  ·  Thunar  ·  PipeWire", 1200),
        ("apps3", inter(18, 400, True), "NetworkManager + iwd  ·  BlueZ  ·  vesper-ctl  ·  vesper-install", 1200),
        ("state1", inter(20, 400), "Hybrid BIOS + UEFI live boot & disk installer (vesper-install)", 900),
        ("status", inter(19, 400), "Verified on both QEMU/KVM and bare metal.", 900),
        ("road3", inter(18, 400), "Expanded hardware profiles, optional curated app bundles,", 860),
        ("q1", inter(26, 600), "Why Alpine + BusyBox instead of Arch or Debian?", 900),
        ("a2", inter(21, 400), "vesper-install for a full UEFI GPT or BIOS MBR install.", 900),
        ("url", plex(18), "github.com/rawanaljarazi-create/vesper-os", 1200),
        ("outro", inter(18, 400, True), "Open source · Alpine + BusyBox + Hyprland", 1200),
    )
    for label, font, text, limit in checks:
        tw = font.getlength(text)
        print(f"  text[{label}]  {tw:.0f}px  (limit {limit})", flush=True)
        if tw > limit:
            print(f"WARNING: {label} is {tw:.0f}px wide (limit {limit})", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the long VesperOS trailer.")
    parser.add_argument("--preview-only", action="store_true", help="Write mid-scene PNG stills and exit.")
    args = parser.parse_args()

    for p in (WALLPAPER, LOGO, SHOT_GRUB, SHOT_DESKTOP, SHOT_FUZZEL):
        if not p.is_file():
            print(f"missing asset: {p}", file=sys.stderr)
            return 1

    print("VesperOS long trailer  (96s, 1280×720, 30fps)")
    print("  preparing assets…", flush=True)
    assets = Assets()
    typography_checks()

    print("  writing mid-scene previews…", flush=True)
    write_previews(assets, PREVIEW_DIR)

    if args.preview_only:
        print(f"  previews in {PREVIEW_DIR}", flush=True)
        return 0

    with tempfile.TemporaryDirectory(prefix="vesper-long-trailer-") as td:
        wav = Path(td) / "pad.wav"
        print("  synthesizing pad…", flush=True)
        render_pad(wav)
        print("  rendering & encoding…", flush=True)
        encode(assets, wav, OUT_MP4)

    size = OUT_MP4.stat().st_size
    print(f"  wrote {OUT_MP4}  ({size / (1024 * 1024):.2f} MiB)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
