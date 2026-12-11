"""Generate assets/app.ico (and a 256 px preview PNG) in the 7vx amber style.

Design "hex core": a graphite rounded tile with a thin amber rim, an amber
hexagon frame and a glowing amber lightning bolt in the middle. Every size is
drawn separately with anti-aliasing. Tiny sizes (24 px and below) switch to a
solid amber tile with a bold dark bolt so they stay crisp in the taskbar.

Run:  py tools\\make_icon.py
"""
from __future__ import annotations

import math
import os
import struct
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)

ACCENT_HI = QColor("#FFD54D")
ACCENT = QColor("#FFC61A")
ACCENT_LO = QColor("#F2A60C")
INK = QColor("#17140A")
GRAPHITE_HI = QColor("#2A2A2F")
GRAPHITE_LO = QColor("#111114")


def _bolt(rect: QRectF, bold: float) -> QPainterPath:
    """Lightning bolt inside *rect*; *bold* widens it for tiny sizes."""
    x, y, w, h = rect.left(), rect.top(), rect.width(), rect.height()
    pts = [(0.60, 0.13), (0.25 - bold, 0.565), (0.475, 0.565),
           (0.40, 0.87), (0.76 + bold, 0.435), (0.525, 0.435)]
    path = QPainterPath()
    path.moveTo(x + pts[0][0] * w, y + pts[0][1] * h)
    for px, py in pts[1:]:
        path.lineTo(x + px * w, y + py * h)
    path.closeSubpath()
    return path


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)

    small = size <= 24
    inset = 0.5 if small else size * 0.035
    tile = QRectF(inset, inset, size - 2 * inset, size - 2 * inset)
    radius = tile.width() * (0.22 if small else 0.24)
    shape = QPainterPath()
    shape.addRoundedRect(tile, radius, radius)

    if small:
        # solid amber tile + bold ink bolt: the only thing that reads at 16 px
        body = QLinearGradient(tile.topLeft(), tile.bottomRight())
        body.setColorAt(0.0, ACCENT_HI)
        body.setColorAt(1.0, ACCENT_LO)
        p.fillPath(shape, body)
        p.setPen(QPen(QColor(90, 52, 0, 110), 0.8))
        p.drawPath(shape)
        p.fillPath(_bolt(tile, 0.05), INK)
        p.end()
        return img

    # graphite body with a faint warm glow in the middle
    body = QLinearGradient(tile.topLeft(), tile.bottomLeft())
    body.setColorAt(0.0, GRAPHITE_HI)
    body.setColorAt(1.0, GRAPHITE_LO)
    p.fillPath(shape, body)
    p.save()
    p.setClipPath(shape)
    glow = QRadialGradient(tile.center(), tile.width() * 0.48)
    glow.setColorAt(0.0, QColor(255, 198, 26, 70))
    glow.setColorAt(1.0, QColor(255, 198, 26, 0))
    p.fillRect(tile, glow)
    sheen = QLinearGradient(tile.topLeft(), tile.bottomLeft())
    sheen.setColorAt(0.0, QColor(255, 255, 255, 26))
    sheen.setColorAt(0.45, QColor(255, 255, 255, 0))
    p.fillRect(tile, sheen)
    p.restore()

    # thin amber rim so the dark tile still stands out on a dark taskbar
    rim_w = max(1.0, size * 0.022)
    p.setPen(QPen(ACCENT_LO, rim_w))
    p.setBrush(Qt.NoBrush)
    half = rim_w / 2
    p.drawRoundedRect(tile.adjusted(half, half, -half, -half), radius, radius)

    # amber hexagon frame (pointy top), slightly open at the sides
    c = tile.center()
    r = tile.width() * 0.36
    hexagon = QPainterPath()
    for i in range(6):
        ang = math.radians(-90 + 60 * i)
        pt = QPointF(c.x() + r * math.cos(ang), c.y() + r * math.sin(ang))
        hexagon.moveTo(pt) if i == 0 else hexagon.lineTo(pt)
    hexagon.closeSubpath()
    hex_pen = QPen(ACCENT, max(1.6, size * 0.045))
    hex_pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(hex_pen)
    p.drawPath(hexagon)

    # glowing amber bolt in the middle
    inner = tile.width() * 0.25
    bolt = _bolt(QRectF(c.x() - inner, c.y() - inner, inner * 2, inner * 2), 0.04)
    p.save()
    p.translate(QPointF(0, size * 0.016))
    p.fillPath(bolt, QColor(0, 0, 0, 110))
    p.restore()
    fill = QLinearGradient(QPointF(c.x(), c.y() - inner), QPointF(c.x(), c.y() + inner))
    fill.setColorAt(0.0, ACCENT_HI)
    fill.setColorAt(1.0, ACCENT_LO)
    p.fillPath(bolt, fill)
    p.end()
    return img


def _png(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(data)


def _bmp_dib(img: QImage) -> bytes:
    """32-bit bottom-up BGRA DIB plus the (empty) AND mask an ICO expects."""
    size = img.width()
    img = img.convertToFormat(QImage.Format_ARGB32)  # little-endian BGRA in memory
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                         size * size * 4, 2835, 2835, 0, 0)
    stride = img.bytesPerLine()
    raw = bytes(img.constBits())
    body = bytearray()
    for y in range(size - 1, -1, -1):
        body += raw[y * stride:y * stride + size * 4]
    mask_row = ((size + 31) // 32) * 4
    return header + bytes(body) + b"\x00" * (mask_row * size)


def build_ico(images: dict[int, QImage]) -> bytes:
    blobs = [(s, _png(img) if s >= 64 else _bmp_dib(img)) for s, img in images.items()]
    out = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries, payload = b"", b""
    for size, data in blobs:
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        payload += data
    return out + entries + payload


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
    os.makedirs(out_dir, exist_ok=True)
    images = {s: render(s) for s in SIZES}
    ico = build_ico(images)
    ico_path = os.path.abspath(os.path.join(out_dir, "app.ico"))
    with open(ico_path, "wb") as fh:
        fh.write(ico)
    images[256].save(os.path.join(out_dir, "app_icon.png"), "PNG")
    images[256].save(os.path.join(out_dir, "icon.png"), "PNG")  # README header
    print("wrote %s (%d bytes, %d sizes)" % (ico_path, len(ico), len(images)))


if __name__ == "__main__":
    main()
