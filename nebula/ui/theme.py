"""HUD theme for Project Nebula.

The look is blue, white and black. Buttons lift a little on hover and sink
when pressed. Cards and panels cast a soft shadow so they sit above the
black background.
"""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QApplication, QGraphicsDropShadowEffect,
                               QPushButton, QWidget)

COLORS = {
    "bg": "#04070d",
    "panel": "#0a1220",
    "panel_high": "#0e1a2c",
    "line": "#1b3050",
    "blue": "#2f7bff",
    "blue_soft": "#6fb2ff",
    "white": "#eaf3ff",
    "muted": "#8ba3c4",
}

STYLESHEET = """
QWidget {
    background-color: #04070d;
    color: #eaf3ff;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}

QLabel, QCheckBox, QRadioButton {
    background: transparent;
}

QToolTip {
    background-color: #0e1a2c;
    color: #eaf3ff;
    border: 1px solid #2f7bff;
    padding: 4px 6px;
}

/* ---------------------------------------------------------------- header */

QFrame#headerCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #081226, stop:0.5 #0b1c36, stop:1 #071022);
    border: 1px solid #1e3f68;
    border-radius: 12px;
}

QLabel#appTitle {
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 6px;
    color: #f2f8ff;
}

QLabel#appSubtitle {
    font-size: 11px;
    letter-spacing: 3px;
    color: #5f9bff;
}

QLabel#panelTitle {
    font-size: 16px;
    font-weight: 600;
    color: #dcecff;
}

/* ------------------------------------------------------------------ tabs */

QTabWidget::pane {
    border: 1px solid #1b3050;
    border-radius: 10px;
    background-color: #060b14;
    top: -1px;
}

QTabBar::tab {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0d1a2c, stop:1 #081120);
    color: #8ba3c4;
    border: 1px solid #16263d;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 9px 22px;
    margin-right: 3px;
}

QTabBar::tab:hover {
    color: #dcecff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #16314f, stop:1 #0c1c31);
}

QTabBar::tab:selected {
    color: #ffffff;
    border-color: #2f7bff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1c4a86, stop:1 #0d2340);
}

/* --------------------------------------------------------------- buttons */

QPushButton {
    color: #dbe9ff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #1d3a63, stop:0.45 #14294a, stop:1 #0c1a30);
    border: 1px solid #2a5f9f;
    border-radius: 8px;
    padding: 8px 16px;
    min-height: 14px;
}

QPushButton:hover {
    color: #ffffff;
    border-color: #6fb2ff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #2b5b96, stop:0.45 #1c3f6c, stop:1 #102541);
}

QPushButton:pressed {
    padding-top: 10px;
    padding-bottom: 6px;
    border-color: #2f7bff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0a1728, stop:1 #071120);
}

QPushButton:focus {
    outline: none;
    border-color: #6fb2ff;
}

QPushButton:disabled {
    color: #5d7089;
    border-color: #1a2a40;
    background: #0a1220;
}

QPushButton[accent="true"] {
    color: #041018;
    font-weight: 700;
    border-color: #7fc0ff;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #9ed0ff, stop:0.5 #4f9bff, stop:1 #2f6fd6);
}

QPushButton[accent="true"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #c4e2ff, stop:0.5 #6fb2ff, stop:1 #3f85f0);
}

QPushButton[accent="true"]:pressed {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #2f6fd6, stop:1 #4f9bff);
    padding-top: 10px;
    padding-bottom: 6px;
}

QPushButton[accent="true"]:disabled {
    color: #5d7089;
    background: #0a1220;
    border-color: #1a2a40;
}

/* ----------------------------------------------------------------- cards */

QFrame#card, QGroupBox {
    background-color: #0a1220;
    border: 1px solid #1b3050;
    border-radius: 10px;
}

QFrame#statCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0c1a2e, stop:1 #081222);
    border: 1px solid #1d3a5e;
    border-radius: 12px;
}

QFrame#statCard:hover {
    border-color: #2f7bff;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #12263f, stop:1 #0a1728);
}

QGroupBox {
    margin-top: 18px;
    padding: 16px 12px 12px 12px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    color: #6fb2ff;
    font-weight: 600;
    letter-spacing: 1px;
}

QLabel[class="stat-label"] {
    color: #8ba3c4;
    font-size: 11px;
    letter-spacing: 1px;
}

QLabel[class="stat-value"] {
    color: #f2f8ff;
    font-size: 22px;
    font-weight: 700;
}

/* ------------------------------------------------------------ text input */

QLineEdit, QComboBox {
    background-color: #070d18;
    color: #eaf3ff;
    border: 1px solid #1e3450;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 18px;
    selection-background-color: #2f7bff;
}

QLineEdit:focus, QComboBox:focus, QComboBox:on {
    border-color: #6fb2ff;
    background-color: #0a1526;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
    background: transparent;
}

QComboBox::down-arrow {
    image: url("@ASSETS@/chevron_down.svg");
    width: 12px;
    height: 8px;
    margin-right: 8px;
}

QComboBox QAbstractItemView {
    background-color: #0a1526;
    color: #eaf3ff;
    border: 1px solid #2f7bff;
    selection-background-color: #1b4f8a;
    outline: none;
}

/* ---------------------------------------------------------------- tables */

QTableView {
    background-color: #060c16;
    alternate-background-color: #0a1424;
    gridline-color: #101d30;
    border: 1px solid #1b3050;
    border-radius: 10px;
    selection-background-color: #1b4f8a;
    selection-color: #ffffff;
    outline: none;
}

QTableView::item {
    padding: 4px 6px;
    border: none;
}

QTableView::item:hover {
    background-color: #10233b;
}

QTableView::item:selected {
    background-color: #1b4f8a;
    color: #ffffff;
}

QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #142946, stop:1 #0b1a2e);
    color: #9fc2f0;
    border: none;
    border-right: 1px solid #16283f;
    border-bottom: 1px solid #24405f;
    padding: 7px 8px;
    font-weight: 600;
}

QTableCornerButton::section {
    background-color: #0b1a2e;
    border: none;
}

/* --------------------------------------------------------------- progress */

QProgressBar {
    background-color: #081120;
    border: 1px solid #1b3050;
    border-radius: 7px;
    height: 14px;
    text-align: center;
    color: #dcecff;
}

QProgressBar::chunk {
    border-radius: 6px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2f7bff, stop:1 #7fc0ff);
}

/* -------------------------------------------------------------- scrollbar */

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #1e3a5c;
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #2f7bff;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background: #1e3a5c;
    border-radius: 4px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: #2f7bff;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ------------------------------------------------------------- status bar */

QStatusBar {
    background-color: #060b14;
    color: #8ba3c4;
    border-top: 1px solid #14233a;
}

QStatusBar::item {
    border: none;
}
"""


ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _stylesheet() -> str:
    """Return the stylesheet with the absolute asset folder filled in."""
    return STYLESHEET.replace("@ASSETS@", ASSET_DIR.replace("\\", "/"))


def apply_theme(app: QApplication) -> None:
    """Apply the HUD palette, font and stylesheet to one application."""
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(_stylesheet())


def add_shadow(widget: QWidget, blur: int = 26, offset_y: int = 6,
               alpha: int = 190) -> QGraphicsDropShadowEffect:
    """Give a widget a soft shadow so it lifts off the background."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)
    return effect


class HudButton(QPushButton):
    """Button whose blue glow grows on hover and fades on leave."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self._shadow = add_shadow(self, blur=14, offset_y=3, alpha=200)
        self._glow = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._glow.setDuration(140)
        self._glow.setEasingCurve(QEasingCurve.OutCubic)

    def _animate(self, blur: int, color: QColor) -> None:
        self._glow.stop()
        self._glow.setStartValue(self._shadow.blurRadius())
        self._glow.setEndValue(blur)
        self._shadow.setColor(color)
        self._glow.start()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(30, QColor(47, 123, 255, 170))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(14, QColor(0, 0, 0, 200))
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(8, QColor(47, 123, 255, 90))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(30 if self.underMouse() else 14,
                      QColor(47, 123, 255, 170) if self.underMouse()
                      else QColor(0, 0, 0, 200))
        super().mouseReleaseEvent(event)
