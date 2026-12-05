#!/usr/bin/env python3
"""Build the honest VesperOS 1.0.1 trailer (1280×720, 30s, H.264 + AAC).

Visual language matches the OS wallpaper and desktop: dark slate, cool-gray
type, ice-blue accents, thin V monogram, no anime, no fake claims.
"""
from __future__ import annotations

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
SHOT_GRUB = ROOT / "releases/screenshots/vesperos-grub.png"
SHOT_DESKTOP = ROOT / "releases/screenshots/vesperos-1.0.1-desktop.png"
SHOT_FUZZEL = ROOT / "releases/screenshots/vesperos-1.0.1-fuzzel.png"
OUT_MP4 = ROOT / "releases/vesperos-1.0.1-trailer.mp4"

W, H = 1280, 720
FPS = 30
DURATION = 30.0
NFRAMES = int(DURATION * FPS)  # 900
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

# Scene clock (seconds)
T_TITLE, T_BOOT, T_DESK, T_APPS, T_SPECS, T_OUTRO, T_END = 0.0, 4.0, 9.0, 15.0, 21.0, 26.0, 30.0
XFADE = 0.70

# Framed-screenshot layout — smaller cards (~70% × 68%) with generous slate margins
# Card + captions are centered as a group so top/side/bottom breathing room stays even.
FRAME_W, FRAME_H = 896, 488
FRAME_X = (W - FRAME_W) // 2
_CAPTION_GAP = 26
_CAPTION_BLOCK = _CAPTION_GAP + 30 + 22  # gap + line2 offset + descent/bottom pad
FRAME_Y = (H - FRAME_H - _CAPTION_BLOCK) // 2
CAP_Y1 = FRAME_Y + FRAME_H + _CAPTION_GAP
CAP_Y2 = CAP_Y1 + 30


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
    # Horizontal anchor
    if "m" in anchor[0] or anchor in ("mm", "ms", "mt", "md"):
        start = x - total / 2
    elif "r" in anchor[0]:
        start = x - total
    else:
        start = x
    # Vertical: use a one-shot reference at the first glyph, then slide
    # We draw with anchor 'lt'/'lm'/'ls' after computing the left edge.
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


def monogram_alpha(width: int, height: int, scale: float = 1.0, stroke: float = 2.0) -> np.ndarray:
    """Soft thin V, geometry scaled from the 1920×1080 wallpaper into this frame."""
    # Wallpaper reference (1920×1080): cx, cy=0.5w, 0.46h; arms ±150, -170/+150
    sx = width / 1920.0
    sy = height / 1080.0
    cx, cy = width * 0.5, height * 0.46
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


def composite_monogram(bg: Image.Image, scale: float, opacity: float, strength: float = 0.42) -> Image.Image:
    if opacity <= 0.001:
        return bg.copy()
    a = monogram_alpha(W, H, scale=scale)
    a *= opacity * strength
    arr = np.array(bg, dtype=np.float32)
    line = np.array(LINE, dtype=np.float32)
    # A hint of brighter ice at the core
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
    # plate was sized at zoom_max contain; at zoom z we show a zoom_max/z window
    # then letterbox onto tw×th
    vw = pw * (zoom / zoom_max)
    vh = ph * (zoom / zoom_max)
    # Actually: larger zoom = crop tighter on the plate, then scale up to fit
    # contain at z means displayed size = plate * (z / zoom_max), centered on tw×th
    dw = pw * (zoom / zoom_max)
    dh = ph * (zoom / zoom_max)
    # If zoom < zoom_max, the image is smaller than the plate and sits centered.
    # Easier path: crop the plate to the zoom window then letterbox.
    cw, ch = pw * (zoom / zoom_max) / (zoom / zoom_max), ph  # unused
    # Crop around center of plate: window is (pw, ph) * (zoom / zoom_max)? No.
    # plate == image at zoom_max. Window at zoom z is plate * (z/zoom_max) smaller? 
    # At z=zoom_max, we use the full plate letterboxed into tw×th.
    # At z < zoom_max, image is smaller (more margin). At z I want displayed
    # size = (contain size at z=1) * z.
    contain_w = tw  # not necessarily
    # Recompute from plate: displayed = (pw, ph) * (zoom / zoom_max)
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
    rec = Image.new("L", (w, h), 0)
    ImageDraw.Draw(rec).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=opacity)
    sh.paste(Image.new("RGBA", (w, h), (0, 0, 0, 255)), (pad, pad + offset_y))
    # replace alpha with rounded
    arr = np.array(sh)
    # rebuild cleanly
    sh = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, opacity))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    layer.putalpha(mask)
    # multiply opacity into alpha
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


def make_caption_overlay(line1: str, line2: str | None) -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f1 = inter(26, 500)
    f2 = inter(18, 400, italic=True)
    # Soft dark wash behind the two caption lines so they stay crisp
    wash = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wash)
    top = CAP_Y1 - 26
    wd.rectangle((0, top, W, H), fill=(8, 12, 16, 0))
    # gradient-ish solid is enough because the area below the frame is already slate
    ov.alpha_composite(wash)
    text_shadow(d, (W / 2, CAP_Y1), line1, f1, TEXT, anchor="mm")
    if line2:
        text_shadow(d, (W / 2, CAP_Y2), line2, f2, MUTED, anchor="mm")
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
            "694 MiB Hybrid BIOS + UEFI ISO",
            "GRUB 2.12  ·  Safe-graphics fallback",
        )
        self.cap_desk = make_caption_overlay(
            "Hyprland 0.54.3 + Clickable Waybar",
            "Dark slate, zero config errors, ready out of the box",
        )
        self.cap_apps = make_caption_overlay(
            "fuzzel  ·  Firefox (Wayland)  ·  Thunar  ·  PipeWire  ·  NetworkManager",
            None,
        )
        self.specs = make_specs_card()
        self.title_text = make_title_text_overlay()
        self.outro_text = make_outro_text_overlay()

        # Precompute monogram layers at a few scales for title/outro animation
        # (exact scale is interpolated from nearest by rendering on the fly —
        #  monogram_alpha is cheap in numpy.)


def make_title_text_overlay() -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f_title = inter(66, 400)
    f_sub = inter(21, 400, italic=True)
    # Title sits clearly below the monogram tip (~y 431)
    draw_tracked(d, (W / 2, 518), "VesperOS 1.0.1", f_title, TEXT, tracking=1.6, anchor="mm")
    # Re-draw with shadow: do a manual pass
    # (draw_tracked doesn't include a shadow; add a subtle one underneath)
    # Redraw cleanly:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # shadow pass
    ds = ImageDraw.Draw(ov)
    draw_tracked(ds, (W / 2, 515), "VesperOS 1.0.1", f_title, (0, 0, 0, 140), tracking=1.6, anchor="mm")
    draw_tracked(ds, (W / 2, 514), "VesperOS 1.0.1", f_title, TEXT, tracking=1.6, anchor="mm")
    # thin ice rule — clearly between title and tagline, not an underline
    rule_w, rule_y = 72, 570
    ds.rectangle((W / 2 - rule_w / 2, rule_y, W / 2 + rule_w / 2, rule_y + 1), fill=ICE + (150,))
    text_shadow(ds, (W / 2, 602), "Alpine Linux + Hyprland. Clean, minimal, no bloat.", f_sub, MUTED, anchor="mm")
    return ov


def make_outro_text_overlay() -> Image.Image:
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f_title = inter(54, 400)
    f_url = plex(18, "regular")
    draw_tracked(d, (W / 2, 515), "VesperOS 1.0.1", f_title, (0, 0, 0, 140), tracking=1.4, anchor="mm")
    draw_tracked(d, (W / 2, 514), "VesperOS 1.0.1", f_title, TEXT, tracking=1.4, anchor="mm")
    rule_w, rule_y = 72, 564
    d.rectangle((W / 2 - rule_w / 2, rule_y, W / 2 + rule_w / 2, rule_y + 1), fill=ICE + (150,))
    text_shadow(d, (W / 2, 596), "github.com/rawanaljarazi-create/vesper-os", f_url, ICE, anchor="mm")
    return ov


def make_specs_card() -> Image.Image:
    """Centered dark-slate spec card. All honest copy, wrapped for 720p."""
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cw, ch = 980, 428
    cx, cy = (W - cw) // 2, (H - ch) // 2 - 4

    # Drop shadow
    sh = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
    block = Image.new("RGBA", (cw, ch), (0, 0, 0, 160))
    mask = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=16, fill=255)
    block.putalpha(mask)
    a = np.array(block)
    a[:, :, 3] = (a[:, :, 3].astype(np.float32) * 0.55).astype(np.uint8)
    sh.alpha_composite(Image.fromarray(a, "RGBA"), (40, 48))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    ov.alpha_composite(sh, (cx - 40, cy - 40))

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    body = Image.new("RGBA", (cw, ch), SLATE_2 + (242,))
    body.putalpha(mask)
    # refresh body color with mask
    fill = Image.new("RGBA", (cw, ch), SLATE_2 + (245,))
    fill.putalpha(mask)
    card.alpha_composite(fill)
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=16, outline=ICE + (70,), width=1)
    # top ice accent line
    d.rectangle((48, 0, cw - 48, 2), fill=ICE + (160,))

    # Label
    flab = plex(13, "medium")
    # tracked label
    label = "INSTALL  &  SPECS"
    # compute tracked
    tw = plex(13, "medium").getlength(label)
    d.text(((cw - tw) / 2, 28), label, font=flab, fill=ICE + (200,))

    # Three honest rows
    rows = [
        (
            "Alpine 3.24.4  ·  Linux 6.18 LTS",
            "AMD microcode & Realtek Wi-Fi/BT firmware",
        ),
        (
            "vesper-ctl install",
            "real UEFI GPT / BIOS MBR disk installer",
        ),
        (
            "Honest status:  v1.0.1",
            "QEMU verified (serial + safe graphics);  real hardware testing next",
        ),
    ]
    f_pri = inter(22, 500)
    f_sec = inter(17, 400)
    # Use mono for the command name on row 2
    f_cmd = plex(20, "medium")

    top = 78
    gap = 104
    left = 72
    bar_x = 48
    for i, (pri, sec) in enumerate(rows):
        y = top + i * gap
        # ice accent bar
        d.rounded_rectangle((bar_x, y + 4, bar_x + 3, y + 54), radius=1, fill=ICE + (200,))
        if i == 1:
            d.text((left, y), pri, font=f_cmd, fill=TEXT)
        else:
            d.text((left, y), pri, font=f_pri, fill=TEXT)
        d.text((left, y + 30), sec, font=f_sec, fill=MUTED)

    ov.alpha_composite(card, (cx, cy))
    return ov


def paint_title(t: float, assets: Assets) -> Image.Image:
    # Glow bg fades in; V scales 0.90→1.00 and fades; typography follows
    bg_op = fade(t, 0.00, 0.45)
    v_op = fade(t, 0.18, 1.35)
    v_sc = lerp(0.90, 1.00, ease_out(fade(t, 0.18, 1.55)))
    text_op = fade(t, 0.85, 1.70)
    # Tagline is already on the same overlay; the overlay fades as a unit once
    # the title is mid-way in. (Both lines live on title_text.)
    # Split: fade the whole overlay together starting 0.85 — tagline is below
    # and will appear with the title, which is fine and reads cleanly at 2s.

    base = Image.new("RGB", (W, H), (0, 0, 0))
    bg = composite_monogram(assets.bg_rgb, scale=v_sc, opacity=v_op, strength=0.50)
    if bg_op < 1:
        arr = (np.array(bg, dtype=np.float32) * bg_op).astype(np.uint8)
        bg = Image.fromarray(arr, "RGB")
    frame = bg.convert("RGBA")
    if text_op > 0:
        frame.alpha_composite(overlay_opacity(assets.title_text, text_op))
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
    # During inbound xfade the previous scene is still blending; keep captions
    # from arriving before this scene is the one on screen.
    cap_op *= fade(t, t0, t0 + 0.35)
    if cap_op > 0:
        frame.alpha_composite(overlay_opacity(caption, cap_op))
    return frame.convert("RGB")


def paint_specs(t: float, assets: Assets) -> Image.Image:
    # Faint static monogram behind the card
    bg = composite_monogram(assets.bg_rgb, scale=1.0, opacity=0.35, strength=0.32).convert("RGBA")
    op = fade(t, T_SPECS, T_SPECS + 0.45)
    # tiny scale-in: render card slightly and paste — card is already composed
    # on a full-frame overlay, so we fade it only
    if op > 0:
        bg.alpha_composite(overlay_opacity(assets.specs, op))
    return bg.convert("RGB")


def paint_outro(t: float, assets: Assets) -> Image.Image:
    v_op = fade(t, T_OUTRO, T_OUTRO + 0.70)
    v_sc = lerp(0.94, 1.00, ease_out(fade(t, T_OUTRO, T_OUTRO + 0.90)))
    text_op = fade(t, T_OUTRO + 0.25, T_OUTRO + 0.90)
    bg = composite_monogram(assets.bg_rgb, scale=v_sc, opacity=max(0.15, v_op), strength=0.50)
    frame = bg.convert("RGBA")
    if text_op > 0:
        frame.alpha_composite(overlay_opacity(assets.outro_text, text_op))
    # Gentle fade to black in the last half-second
    img = frame.convert("RGB")
    end_fade = fade(t, 29.45, 30.0)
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
    # Paint the scene that is current, and crossfade at each boundary.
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
        b = paint_shot_scene(t, T_APPS, T_SPECS, assets.fuzz_shot, assets.cap_apps, assets)
        return mix_rgb(a, b, xfade_w(t, T_APPS))
    if t < T_SPECS + XFADE:
        a = paint_shot_scene(t, T_APPS, T_SPECS, assets.fuzz_shot, assets.cap_apps, assets)
        if t < T_SPECS:
            return a
        b = paint_specs(t, assets)
        return mix_rgb(a, b, xfade_w(t, T_SPECS))
    if t < T_OUTRO + XFADE:
        a = paint_specs(t, assets)
        if t < T_OUTRO:
            return a
        b = paint_outro(t, assets)
        return mix_rgb(a, b, xfade_w(t, T_OUTRO))
    return paint_outro(t, assets)


# ---------------------------------------------------------------------------
# Audio — warm, quiet dark-ambient pad
# ---------------------------------------------------------------------------
def fft_lowpass(x: np.ndarray, cutoff: float, sr: int, order: int = 6) -> np.ndarray:
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    X = np.fft.rfft(x)
    # Avoid divide-by-zero at f=0; DC passes through.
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
            # cosine attack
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
        # band-limited-ish triangle
        tri = 2.0 * np.abs(2.0 * np.mod(ph / (2 * np.pi), 1.0) - 1.0) - 1.0
        return 0.74 * sine + 0.26 * tri

    # Slow minor-key pads. Overlapping ~2.4s crossfades. Quiet sub throughout.
    chords = [
        # Am add9
        (0.0, 8.0, 2.2, 2.5, [55.00, 110.00, 164.81, 220.00, 261.63, 329.63, 392.00],
         [0.42, 0.33, 0.26, 0.14, 0.22, 0.10, 0.11]),
        # Fmaj7
        (7.0, 15.3, 2.4, 2.5, [43.65, 87.31, 130.81, 174.61, 220.00, 261.63, 329.63],
         [0.38, 0.32, 0.26, 0.18, 0.20, 0.10, 0.12]),
        # Dm9
        (14.2, 22.0, 2.4, 2.6, [36.71, 73.42, 110.00, 146.83, 174.61, 220.00, 293.66],
         [0.40, 0.32, 0.24, 0.16, 0.20, 0.16, 0.11]),
        # Am add9 reprise
        (21.0, 28.4, 2.5, 2.2, [55.00, 110.00, 164.81, 196.00, 246.94, 261.63, 329.63],
         [0.40, 0.32, 0.24, 0.12, 0.16, 0.20, 0.10]),
    ]

    for start, hold_end, attack, release, freqs, amps in chords:
        env = envelope(start, hold_end, attack, release)
        for i, (freq, amp) in enumerate(zip(freqs, amps)):
            phase = i * 0.7
            l = voice(freq, detune_cents=-5.0, phase=phase) * amp * env
            r = voice(freq, detune_cents=+5.0, phase=phase + 1.1) * amp * env
            left += l
            right += r

    # Gentle stereo widening: a short Haas-style delay on one side, very quiet
    delay = int(0.011 * sr)
    delayed = np.zeros_like(right)
    delayed[delay:] = right[:-delay]
    right = 0.88 * right + 0.12 * delayed

    # Warm low-pass (dark, not dull) + slightly darker on the very low end
    left = fft_lowpass(left, 2100, sr, order=6)
    right = fft_lowpass(right, 2150, sr, order=6)

    # Master fade in / fade out
    master = np.ones(n, dtype=np.float64)
    fade_in = int(1.8 * sr)
    fade_out = int(2.2 * sr)
    master[:fade_in] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, fade_in, endpoint=False))
    master[-fade_out:] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, fade_out, endpoint=False))
    left *= master
    right *= master

    # Normalize to a quiet bed (~-18 dBFS peak)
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
# Encode
# ---------------------------------------------------------------------------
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
            if i % 90 == 0 or i == NFRAMES - 1:
                print(f"  frame {i + 1:>3}/{NFRAMES}  t={t:5.2f}s", flush=True)
        proc.stdin.close()
        rc = proc.wait()
    except BrokenPipeError:
        proc.stdin.close()
        rc = proc.wait()
        raise RuntimeError(f"ffmpeg pipe broke (exit {rc})") from None
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit {rc}")


def main() -> int:
    for p in (WALLPAPER, SHOT_GRUB, SHOT_DESKTOP, SHOT_FUZZEL):
        if not p.is_file():
            print(f"missing asset: {p}", file=sys.stderr)
            return 1

    print("VesperOS 1.0.1 trailer")
    print("  preparing assets…", flush=True)
    assets = Assets()
    # Quick typography width sanity checks
    for label, font, text, limit in (
        ("title", inter(66, 400), "VesperOS 1.0.1", 1100),
        ("boot1", inter(26, 500), "694 MiB Hybrid BIOS + UEFI ISO", 1200),
        ("desk2", inter(18, 400, True), "Dark slate, zero config errors, ready out of the box", 1200),
        ("apps", inter(26, 500), "fuzzel  ·  Firefox (Wayland)  ·  Thunar  ·  PipeWire  ·  NetworkManager", 1200),
        ("url", plex(18), "github.com/rawanaljarazi-create/vesper-os", 1200),
        ("specs3", inter(17, 400), "QEMU verified (serial + safe graphics);  real hardware testing next", 860),
    ):
        tw = font.getlength(text)
        print(f"  text[{label}]  {tw:.0f}px  (limit {limit})", flush=True)
        if tw > limit:
            print(f"WARNING: {label} is {tw:.0f}px wide (limit {limit})", file=sys.stderr)

    with tempfile.TemporaryDirectory(prefix="vesper-trailer-") as td:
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
