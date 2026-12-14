"""Make the Project Nebula application icon.

The icon is drawn from code, so it can be rebuilt at any time and matches the
3D nebula in the window. Run it from the repository root:

    python installer/make_icon.py

It writes ``nebula/ui/assets/nebula.ico`` (Windows icon, 16 to 256 px) and
``nebula/ui/assets/nebula.png`` (512 px, for the README and the GitHub page).
"""

from __future__ import annotations

import math
import os
import random
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QPainter,  # noqa: E402
                           QPen, QRadialGradient)

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "nebula" / "ui" / "assets"
SIZES = (256, 128, 64, 48, 32, 16)


def _star_points(count: int = 150, seed: int = 3):
    """Return the 3D points of a small spiral nebula."""
    rnd = random.Random(seed)
    points = []
    for index in range(count):
        radius = rnd.random() ** 0.6
        arm = index % 3
        angle = radius * 5.0 + arm * (2 * math.pi / 3) + rnd.gauss(0.0, 0.28)
        spread = 0.035 + 0.09 * (1.0 - radius)
        x = math.cos(angle) * radius + rnd.gauss(0.0, spread)
        z = math.sin(angle) * radius + rnd.gauss(0.0, spread)
        y = rnd.gauss(0.0, 0.05 + 0.16 * (1.0 - radius))
        points.append((x, y, z, min(1.0, math.hypot(x, z))))
    return points


POINTS = _star_points()


def _colour(distance: float) -> QColor:
    """Return the glow colour of a point at a radius."""
    core = QColor(244, 240, 255)
    violet = QColor(168, 128, 255)
    cyan = QColor(90, 200, 250)
    if distance < 0.45:
        amount = distance / 0.45
        return QColor(int(core.red() + (violet.red() - core.red()) * amount),
                      int(core.green() + (violet.green() - core.green()) * amount),
                      int(core.blue() + (violet.blue() - core.blue()) * amount))
    amount = min(1.0, (distance - 0.45) / 0.55)
    return QColor(int(violet.red() + (cyan.red() - violet.red()) * amount),
                  int(violet.green() + (cyan.green() - violet.green()) * amount),
                  int(violet.blue() + (cyan.blue() - violet.blue()) * amount))


def render(size: int) -> QImage:
    """Draw the icon at one size."""
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)

    # Rounded dark tile with a violet rim.
    margin = max(1.0, size * 0.015)
    tile = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = size * 0.23
    background = QRadialGradient(size * 0.5, size * 0.45, size * 0.62)
    background.setColorAt(0.0, QColor(44, 20, 84))
    background.setColorAt(0.62, QColor(17, 9, 34))
    background.setColorAt(1.0, QColor(7, 4, 14))
    painter.setPen(Qt.NoPen)
    painter.setBrush(background)
    painter.drawRoundedRect(tile, radius, radius)

    rim = QColor(167, 139, 250, 150)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(rim, max(1.0, size * 0.018)))
    painter.drawRoundedRect(tile, radius, radius)

    # Orbit rings behind the cloud.
    centre = QPointF(size / 2, size / 2)
    painter.setPen(QPen(QColor(120, 90, 220, 120), max(1.0, size * 0.012)))
    for index, scale in enumerate((0.40, 0.47, 0.36)):
        painter.save()
        painter.translate(centre)
        painter.rotate(-22 - index * 8)
        painter.drawEllipse(QPointF(0, 0), size * scale,
                            size * scale * 0.30)
        painter.restore()

    # Signed distance to the edge, so a small size stays legible.
    painter.setCompositionMode(QPainter.CompositionMode_Plus)
    spin, pitch = 0.6, 0.55
    cos_spin, sin_spin = math.cos(spin), math.sin(spin)
    cos_pitch, sin_pitch = math.cos(pitch), math.sin(pitch)
    for x, y, z, distance in POINTS:
        x1 = x * cos_spin + z * sin_spin
        z1 = -x * sin_spin + z * cos_spin
        y1 = y * cos_pitch - z1 * sin_pitch
        z2 = y * sin_pitch + z1 * cos_pitch
        factor = 1.5 / max(0.4, z2 + 2.6)
        px = centre.x() + x1 * factor * size * 0.52
        py = centre.y() - y1 * factor * size * 0.52
        spread = max(0.7, size * (0.016 + 0.014 * (1.0 - distance)) * factor)
        colour = _colour(distance)
        colour.setAlpha(90)
        glow = QRadialGradient(px, py, spread * 2.6)
        glow.setColorAt(0.0, colour)
        clear = QColor(colour)
        clear.setAlpha(0)
        glow.setColorAt(0.42, QColor(colour.red(), colour.green(),
                                    colour.blue(), 34))
        glow.setColorAt(1.0, clear)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(px, py), spread * 2.6, spread * 2.6)

    # A bright core.
    painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
    core = QRadialGradient(centre.x(), centre.y(), size * 0.085)
    core.setColorAt(0.0, QColor(255, 255, 255, 235))
    core.setColorAt(0.45, QColor(226, 214, 255, 120))
    core.setColorAt(1.0, QColor(168, 128, 255, 0))
    painter.setBrush(core)
    painter.drawEllipse(centre, size * 0.085, size * 0.085)
    painter.end()
    return image


def write_ico(path: Path, images: list[tuple[int, QImage]]) -> None:
    """Write a Windows icon that holds one PNG picture per size."""
    pngs = []
    for size, image in images:
        buffer = _to_png_bytes(image)
        pngs.append((size, buffer))
    count = len(pngs)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = b""
    payload = b""
    for size, data in pngs:
        width = 0 if size >= 256 else size
        height = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32,
                               len(data), offset)
        payload += data
        offset += len(data)
    path.write_bytes(header + entries + payload)


def _to_png_bytes(image: QImage) -> bytes:
    """Return the PNG bytes of an image without a temporary file."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data())


def main() -> int:
    application = QGuiApplication(sys.argv[:1])
    ASSETS.mkdir(parents=True, exist_ok=True)
    images = [(size, render(size)) for size in SIZES]
    ico_path = ASSETS / "nebula.ico"
    write_ico(ico_path, images)
    large = render(512)
    large.save(str(ASSETS / "nebula.png"), "PNG")
    print(f"Wrote {ico_path} ({ico_path.stat().st_size} bytes)")
    print(f"Wrote {ASSETS / 'nebula.png'}")
    application.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
