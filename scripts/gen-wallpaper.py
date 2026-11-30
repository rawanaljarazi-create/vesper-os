#!/usr/bin/env python3
"""Generate a clean dark-slate / ice-blue VesperOS wallpaper (no external deps)."""
from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_png(path: Path, width: int, height: int, rgb_rows) -> None:
    raw = b"".join(b"\x00" + row for row in rgb_rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")
    path.write_bytes(png)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(v: float) -> int:
    return max(0, min(255, int(v + 0.5)))


def generate(path: Path, width: int = 1920, height: int = 1080) -> None:
    # Dark slate vertical wash + soft ice-blue horizon glow + faint V monogram
    top = (11, 15, 19)
    bot = (16, 22, 28)
    glow = (36, 74, 96)
    line = (143, 180, 212)
    cx, cy = width * 0.5, height * 0.46
    rx, ry = width * 0.55, height * 0.38

    rows = []
    for y in range(height):
        ty = y / (height - 1)
        # slightly heavier toward the bottom
        base = [lerp(top[i], bot[i], ty ** 0.85) for i in range(3)]
        # horizon band
        horizon = math.exp(-((ty - 0.48) ** 2) / (2 * 0.035 ** 2))
        buf = bytearray(width * 3)
        for x in range(width):
            tx = x / (height - 1)  # keep radial in px-ish space
            dx = (x - cx) / rx
            dy = (y - cy) / ry
            radial = math.exp(-(dx * dx + dy * dy) * 1.15)
            # faint vignette
            vx = (x / (width - 1) - 0.5) * 2
            vy = (ty - 0.5) * 2
            vig = 1.0 - 0.18 * min(1.0, (vx * vx + vy * vy) ** 0.9)

            # faint V monogram (two diagonal strokes)
            # left stroke: from (cx-140, cy-160) to (cx, cy+140)
            # right stroke: from (cx+140, cy-160) to (cx, cy+140)
            mono = 0.0
            for sx, sy, ex, ey in (
                (cx - 150, cy - 170, cx, cy + 150),
                (cx + 150, cy - 170, cx, cy + 150),
            ):
                dxs, dys = ex - sx, ey - sy
                length = math.hypot(dxs, dys) or 1
                t = ((x - sx) * dxs + (y - sy) * dys) / (length * length)
                if 0 <= t <= 1:
                    dist = abs((x - sx) * dys - (y - sy) * dxs) / length
                    # stroke width ~ 3px with soft edges
                    mono = max(mono, math.exp(-(dist ** 2) / (2 * 2.4 ** 2)) * (1.0 - 0.15 * t))

            r = (base[0] + glow[0] * radial * 0.55 + line[0] * horizon * 0.18 + line[0] * mono * 0.28) * vig
            g = (base[1] + glow[1] * radial * 0.55 + line[1] * horizon * 0.18 + line[1] * mono * 0.28) * vig
            b = (base[2] + glow[2] * radial * 0.55 + line[2] * horizon * 0.18 + line[2] * mono * 0.28) * vig
            i = x * 3
            buf[i] = clamp(r)
            buf[i + 1] = clamp(g)
            buf[i + 2] = clamp(b)
        rows.append(bytes(buf))
    write_png(path, width, height, rows)
    print(f"wrote {path} ({width}x{height}, {path.stat().st_size} bytes)")


if __name__ == "__main__":
    import sys

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/workspace/vesper-os/overlay/usr/share/vesper/wallpaper.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    generate(out)
