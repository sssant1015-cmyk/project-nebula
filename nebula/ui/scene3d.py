"""Animated 3D scenes for the Nebula command center.

Every scene is a real 3D point cloud with perspective projection, depth
scaling and additive glow. It is painted by Qt, so it needs no graphics driver
feature beyond what the rest of the window already uses. That keeps the
animation smooth on a normal Windows computer, over a remote session, and on a
machine with old drivers.

The scene takes an ``energy`` value from the live hash rate, so the motion and
the glow react to the miner that Nebula runs.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtWidgets import QSizePolicy, QWidget

# Palette used by every scene. 0 is the hot core, the rest are cool.
PALETTE = (
    QColor(240, 236, 255),   # core white
    QColor(196, 160, 255),   # violet light
    QColor(139, 92, 246),    # violet
    QColor(96, 165, 250),    # blue
    QColor(56, 189, 248),    # cyan
    QColor(74, 222, 128),    # green accent
)

Point3 = Tuple[float, float, float]


@dataclass
class ScenePoint:
    """One glowing dot in the scene."""

    position: Point3
    color: int
    size: float


@dataclass
class SceneRing:
    """A closed 3D polyline, drawn as an orbit."""

    points: List[Point3]
    color: int
    width: float = 1.0


@dataclass
class SceneData:
    """Everything one scene draws."""

    points: List[ScenePoint] = field(default_factory=list)
    rings: List[SceneRing] = field(default_factory=list)
    links: List[Tuple[Point3, Point3, int]] = field(default_factory=list)


def _lerp(first: float, second: float, amount: float) -> float:
    return first + (second - first) * amount


def build_nebula(count: int = 560, seed: int = 11) -> SceneData:
    """Return a spiral nebula: a hot core, three arms and orbit rings."""
    rnd = random.Random(seed)
    data = SceneData()
    arms = 3
    for index in range(count):
        radius = rnd.random() ** 0.62
        arm = index % arms
        angle = (radius * 5.2 + arm * (2 * math.pi / arms)
                 + rnd.gauss(0.0, 0.30))
        spread = 0.035 + 0.10 * (1.0 - radius)
        x = math.cos(angle) * radius + rnd.gauss(0.0, spread)
        z = math.sin(angle) * radius + rnd.gauss(0.0, spread)
        y = rnd.gauss(0.0, 0.045 + 0.20 * (1.0 - radius) ** 2)
        distance = min(1.0, math.hypot(x, z))
        if distance < 0.5:
            color = 0 if distance < 0.16 else 1
        elif distance < 0.75:
            color = 2
        else:
            color = 4 if rnd.random() < 0.55 else 3
        size = 1.6 + 2.4 * (1.0 - distance) + rnd.random() * 1.4
        data.points.append(ScenePoint((x, y, z), color, size))

    # A small dense core makes the centre read as a bright star. It stays
    # small, because additive glow turns a large core into a white blob.
    for _ in range(20):
        x = rnd.gauss(0.0, 0.045)
        y = rnd.gauss(0.0, 0.03)
        z = rnd.gauss(0.0, 0.045)
        data.points.append(ScenePoint((x, y, z), 0, 1.8 + rnd.random() * 1.8))

    # Distant stars so the background is not empty.
    for _ in range(140):
        x = rnd.uniform(-2.4, 2.4)
        y = rnd.uniform(-1.6, 1.6)
        z = rnd.uniform(-2.4, 2.4)
        data.points.append(ScenePoint((x, y, z), 1, 1.0 + rnd.random() * 0.8))

    for index in range(3):
        radius = 1.05 + 0.22 * index
        tilt = 0.45 - 0.18 * index
        points = []
        for step in range(72):
            angle = 2 * math.pi * step / 72
            x = math.cos(angle) * radius
            z = math.sin(angle) * radius * math.cos(tilt)
            y = math.sin(angle) * radius * math.sin(tilt)
            points.append((x, y, z))
        data.rings.append(SceneRing(points, 2 if index else 4, 1.0))
    return data


def build_rig(count: int = 210, seed: int = 5) -> SceneData:
    """Return a mining rig: orbit rings with packets, links and nodes.

    The rings read as hash channels, the packets as shares, and the nodes as
    the pool and the computer. It is the same data the screen describes.
    """
    rnd = random.Random(seed)
    data = SceneData()
    ring_count = 4
    for index in range(ring_count):
        radius = 0.55 + 0.30 * index
        tilt = 0.18 * index - 0.25
        points = []
        steps = 90
        for step in range(steps):
            angle = 2 * math.pi * step / steps
            x = math.cos(angle) * radius
            z = math.sin(angle) * radius * math.cos(tilt)
            y = math.sin(angle) * radius * math.sin(tilt)
            points.append((x, y, z))
            data.points.append(
                ScenePoint((x, y, z), 2 if step % 3 else 3, 1.5))
        data.rings.append(SceneRing(points, 3, 1.2))

    # Nodes on a sphere: the peers of the network.
    for _ in range(count):
        theta = rnd.uniform(0, math.pi)
        phi = rnd.uniform(0, 2 * math.pi)
        radius = 1.55 + rnd.uniform(-0.05, 0.05)
        x = math.sin(theta) * math.cos(phi) * radius
        y = math.cos(theta) * radius * 0.65
        z = math.sin(theta) * math.sin(phi) * radius
        data.points.append(
            ScenePoint((x, y, z), 4 if rnd.random() < 0.7 else 1,
                       2.0 + rnd.random() * 2.0))

    # Links from the core to a few nodes, so the network reads as connected.
    for index in range(14):
        theta = rnd.uniform(0, math.pi)
        phi = rnd.uniform(0, 2 * math.pi)
        radius = 1.55
        target = (math.sin(theta) * math.cos(phi) * radius,
                  math.cos(theta) * radius * 0.65,
                  math.sin(theta) * math.sin(phi) * radius)
        data.links.append(((0.0, 0.0, 0.0), target, 3))

    data.points.append(ScenePoint((0.0, 0.0, 0.0), 0, 7.0))
    return data


class NebulaScene(QWidget):
    """A small 3D scene: a nebula logo, or a mining rig visualisation.

    Drag with the mouse to turn the scene. Use the wheel to zoom. The widget
    stops its animation while it is hidden, so an open page costs nothing.
    """

    def __init__(self, mode: str = "nebula",
                 parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._mode = mode
        self._data: SceneData = self._build(mode)
        self._spin = 0.0
        self._pitch = -0.28
        self._yaw = 0.0
        self._zoom = 1.0
        self._energy = 0.15
        self._intro = 0.0
        self._distance = 2.9
        self._sprites: Dict[Tuple[int, int], QPixmap] = {}
        self._background: Optional[QPixmap] = None
        self._background_size = (0, 0)
        self._last_pointer: Optional[QPointF] = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(36, 32)
        self.setCursor(Qt.OpenHandCursor)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._advance)
        self._clock = QElapsedTimer()
        self._clock.start()

    # ------------------------------------------------------------------ API

    def set_mode(self, mode: str) -> None:
        """Switch between the nebula logo and the mining rig."""
        if mode == self._mode:
            return
        self._mode = mode
        self._data = self._build(mode)
        self.update()

    def set_energy(self, value: float) -> None:
        """Set the energy from 0 to 1. It comes from the live hash rate."""
        self._energy = max(0.0, min(1.0, float(value)))

    def energy(self) -> float:
        return self._energy

    @staticmethod
    def _build(mode: str) -> SceneData:
        return build_rig() if mode == "rig" else build_nebula()

    # ------------------------------------------------------------- lifecycle

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._clock.restart()
        self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._timer.stop()
        super().hideEvent(event)

    def _advance(self) -> None:
        """Move the scene forward and repaint."""
        elapsed = self._clock.restart() / 1000.0
        step = min(0.12, max(0.0, elapsed))
        self._spin += step * (0.18 + 0.75 * self._energy)
        if self._intro < 1.0:
            self._intro = min(1.0, self._intro + step / 0.7)
        self.update()

    # ------------------------------------------------------------ interaction

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.LeftButton:
            self._last_pointer = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._last_pointer is None:
            return
        delta = event.position() - self._last_pointer
        self._last_pointer = event.position()
        self._yaw += delta.x() * 0.012
        self._pitch = max(-1.1, min(1.1, self._pitch + delta.y() * 0.010))
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._last_pointer = None
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt override
        steps = event.angleDelta().y() / 120.0
        self._zoom = max(0.65, min(1.9, self._zoom * (1.0 + 0.08 * steps)))
        self.update()

    # ----------------------------------------------------------------- paint

    def _sprite(self, color_index: int, level: int) -> QPixmap:
        """Return a cached glow sprite for one colour and brightness."""
        key = (color_index, level)
        cached = self._sprites.get(key)
        if cached is not None:
            return cached
        size = 64
        image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        base = PALETTE[color_index % len(PALETTE)]
        brightness = 0.34 + 0.13 * level
        centre = QColor(base)
        centre.setRed(min(255, int(base.red() * brightness)))
        centre.setGreen(min(255, int(base.green() * brightness)))
        centre.setBlue(min(255, int(base.blue() * brightness)))
        centre.setAlpha(255)
        edge = QColor(centre)
        edge.setAlpha(0)
        gradient = QRadialGradient(size / 2, size / 2, size / 2)
        gradient.setColorAt(0.0, centre)
        gradient.setColorAt(0.22, QColor(centre.red(), centre.green(),
                                         centre.blue(), 190))
        gradient.setColorAt(0.55, QColor(centre.red(), centre.green(),
                                         centre.blue(), 60))
        gradient.setColorAt(1.0, edge)
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(0, 0, size, size)
        painter.end()
        pixmap = QPixmap.fromImage(image)
        self._sprites[key] = pixmap
        return pixmap

    def _shape(self) -> QPainterPath:
        """Return the rounded outline of the scene viewport."""
        width = max(1, self.width())
        height = max(1, self.height())
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, width - 1.0, height - 1.0),
                            14.0, 14.0)
        return path

    def _paint_background(self, painter: QPainter) -> None:
        """Paint the rounded dark viewport with a soft violet glow."""
        width = max(1, self.width())
        height = max(1, self.height())
        if (self._background is None
                or self._background_size != (width, height)):
            image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            inner = QPainter(image)
            inner.setRenderHint(QPainter.Antialiasing)
            inner.setClipPath(self._shape())
            gradient = QRadialGradient(width * 0.5, height * 0.5,
                                       max(width, height) * 0.52)
            gradient.setColorAt(0.0, QColor(56, 25, 106))
            gradient.setColorAt(0.55, QColor(24, 11, 48))
            gradient.setColorAt(1.0, QColor(9, 6, 17))
            inner.setPen(Qt.NoPen)
            inner.setBrush(gradient)
            inner.drawRect(0, 0, width, height)
            # A faint corner light keeps the card from looking flat.
            sheen = QRadialGradient(width * 0.15, height * 0.08,
                                    max(width, height) * 0.55)
            sheen.setColorAt(0.0, QColor(124, 58, 237, 70))
            sheen.setColorAt(1.0, QColor(124, 58, 237, 0))
            inner.setBrush(sheen)
            inner.drawRect(0, 0, width, height)
            inner.end()
            self._background = QPixmap.fromImage(image)
            self._background_size = (width, height)
        painter.drawPixmap(0, 0, self._background)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(167, 139, 250, 55), 1.0))
        painter.drawPath(self._shape())

    def _project(self, position: Point3, width: int,
                 height: int) -> Tuple[float, float, float]:
        """Return the screen point and the depth factor of one 3D point."""
        x, y, z = position
        spin = math.sin(self._spin) * 0.35 + self._yaw
        cos_spin, sin_spin = math.cos(spin), math.sin(spin)
        x1 = x * cos_spin + z * sin_spin
        z1 = -x * sin_spin + z * cos_spin
        cos_pitch, sin_pitch = math.cos(self._pitch), math.sin(self._pitch)
        y1 = y * cos_pitch - z1 * sin_pitch
        z2 = y * sin_pitch + z1 * cos_pitch
        depth = max(0.35, z2 + self._distance)
        factor = 1.55 / depth
        scale = min(width, height) * 0.5 * self._zoom
        return (width / 2 + x1 * factor * scale,
                height / 2 - y1 * factor * scale,
                factor)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self._paint_background(painter)

        width, height = self.width(), self.height()
        painter.setClipPath(self._shape())
        fade = 0.15 + 0.85 * self._intro
        glow = 0.55 + 0.45 * self._energy
        painter.setOpacity(fade)

        # Orbits first, so the dots sit above them.
        painter.setBrush(Qt.NoBrush)
        for ring in self._data.rings:
            path = QPainterPath()
            first = True
            for position in ring.points:
                px, py, _factor = self._project(position, width, height)
                if first:
                    path.moveTo(px, py)
                    first = False
                else:
                    path.lineTo(px, py)
            path.closeSubpath()
            color = QColor(PALETTE[ring.color])
            color.setAlpha(int(70 * glow))
            painter.setPen(QPen(color, ring.width))
            painter.drawPath(path)

        for start, end, color_index in self._data.links:
            x1, y1, _ = self._project(start, width, height)
            x2, y2, _ = self._project(end, width, height)
            color = QColor(PALETTE[color_index])
            color.setAlpha(int(42 * glow))
            painter.setPen(QPen(color, 1.0))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        painter.setCompositionMode(QPainter.CompositionMode_Plus)
        painter.setPen(Qt.NoPen)
        pulse = 0.82 + 0.18 * math.sin(self._spin * 3.0)
        for point in self._data.points:
            px, py, factor = self._project(point.position, width, height)
            if not (-40 <= px <= width + 40 and -40 <= py <= height + 40):
                continue
            radius = max(1.4, point.size * factor * self._zoom * 2.6)
            level = int(max(0, min(4, round(4 * factor * glow * pulse - 1))))
            sprite = self._sprite(point.color, level)
            size = radius * 2.0
            painter.drawPixmap(QRectF(px - size / 2, py - size / 2, size, size),
                               sprite, QRectF(0, 0, sprite.width(),
                                              sprite.height()))
        painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        painter.end()
