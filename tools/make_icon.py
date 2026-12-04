"""Generate assets/app.ico with no third-party dependencies.

Draws a rounded cyan-to-blue tile with a lightning bolt, encodes 16/32/48 px BMP
entries plus a 256 px PNG entry, and packs them into a Windows .ico file.
"""
from __future__ import annotations

import math
import os
import struct
import zlib


def in_rounded(x: float, y: float, w: float, h: float, r: float) -> bool:
    if x < 0 or y < 0 or x >= w or y >= h:
        return False
    cx = min(max(x, r), w - r)
    cy = min(max(y, r), h - r)
    dx = x - cx
    dy = y - cy
    return dx * dx + dy * dy <= r * r


def in_bolt(x: float, y: float, w: float, h: float) -> bool:
    poly = [(0.56, 0.08), (0.20, 0.50), (0.43, 0.50), (0.36, 0.92),
            (0.80, 0.40), (0.53, 0.40), (0.62, 0.08)]
    pts = [(px * w, py * h) for px, py in poly]
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def lerp(a, b, t):
    return a + (b - a) * t


def render_pixels(size: int) -> bytes:
    """Top-down BGRA rows for *size*."""
    rows = []
    for yy in range(size):
        row = bytearray()
        for xx in range(size):
            x, y = xx + 0.5, yy + 0.5
            if not in_rounded(x, y, size, size, size * 0.20):
                row += b"\x00\x00\x00\x00"
                continue
            t = y / size
            r = int(lerp(34, 59, t))
            g = int(lerp(211, 130, t))
            b = int(lerp(238, 246, t))
            if in_bolt(x, y, size, size):
                r, g, b = 7, 16, 24
            a = 255
            # subtle top highlight
            if y < size * 0.08 and not in_bolt(x, y, size, size):
                r = min(255, r + 30)
                g = min(255, g + 24)
                b = min(255, b + 20)
            row += bytes((b, g, r, a))
        rows.append(bytes(row))
    return b"".join(rows)


def png_bytes(width: int, height: int, bgra_rows: bytes) -> bytes:
    def chunk(tag: bytes, payload: bytes) -> bytes:
        data = tag + payload
        return struct.pack(">I", len(payload)) + data + struct.pack(">I", zlib.crc32(data))

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = bytearray()
    for yy in range(height):
        raw.append(0)
        start = yy * width * 4
        # render_pixels() returns BGRA rows; PNG stores RGBA.
        for xx in range(width):
            i = start + xx * 4
            b, g, r, a = bgra_rows[i:i + 4]
            raw += bytes((r, g, b, a))
    idat = zlib.compress(bytes(raw), 9)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def bmp_dib(size: int, rgba_rows: bytes) -> bytes:
    """32-bit BMP DIB (BGRA, bottom-up) with 40-byte header."""
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                         size * size * 4, 2835, 2835, 0, 0)
    body = bytearray()
    for yy in range(size - 1, -1, -1):
        start = yy * size * 4
        body += rgba_rows[start:start + size * 4]
    return header + bytes(body)


def build_ico(sizes=(16, 32, 48, 256)) -> bytes:
    images = []
    for size in sizes:
        rgba = render_pixels(size)
        if size >= 256:
            data = png_bytes(size, size, rgba)
        else:
            data = bmp_dib(size, rgba)
        images.append((size, data))
    header = struct.pack("<HHH", 0, 1, len(images))
    entries = b""
    offset = 6 + 16 * len(images)
    for size, data in images:
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBhhII", w, w, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return header + entries + b"".join(d for _, d in images)


def main():
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "app.ico")
    ico = build_ico()
    with open(out_path, "wb") as fh:
        fh.write(ico)
    print("wrote %s (%d bytes)" % (os.path.abspath(out_path), len(ico)))


if __name__ == "__main__":
    main()