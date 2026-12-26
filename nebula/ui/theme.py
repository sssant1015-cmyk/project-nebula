"""Dark violet theme for Project Nebula.

The look is near black with violet light, rounded glass cards and a left
sidebar. Text is light and most of it is 13 to 14 px, so it stays easy to
read. Buttons and cards glow a little on hover.
"""

from __future__ import annotations

import os
import re
from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import (QApplication, QGraphicsDropShadowEffect,
                               QPushButton, QWidget)

COLORS = {
    "bg": "#08050f",
    "sidebar": "#0c0817",
    "panel": "#141021",
    "panel_high": "#191233",
    "line": "#2a2040",
    "violet": "#7c3aed",
    "violet_bright": "#a855f7",
    "violet_soft": "#a78bfa",
    "text": "#ece8f8",
    "muted": "#9c90b4",
    "green": "#4ade80",
}

FONT_STACK = '"Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif'

STYLESHEET = """
QWidget {
    background-color: #08050f;
    color: #ece8f8;
    font-family: @FONT@;
    font-size: 13px;
}

QMainWindow, QDialog {
    background-color: #08050f;
}

QLabel, QCheckBox, QRadioButton {
    background: transparent;
}

QToolTip {
    background-color: #191233;
    color: #ece8f8;
    border: 1px solid #4c3a72;
    border-radius: 6px;
    padding: 5px 8px;
}

/* --------------------------------------------------------------- sidebar */

QFrame#sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0f0a1c, stop:1 #090614);
    border-right: 1px solid #241b38;
}

QLabel#brandMark {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #7c3aed, stop:1 #a855f7);
    color: #ffffff;
    border-radius: 11px;
    font-size: 19px;
    font-weight: 700;
}

QLabel#brandName {
    color: #f5f1ff;
    font-size: 17px;
    font-weight: 600;
    letter-spacing: 0.5px;
}

QLabel#navGroupLabel {
    color: #6f6389;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.4px;
    padding: 0 6px;
}

QPushButton#navButton {
    color: #9c90b4;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
    padding: 11px 14px;
    text-align: left;
    font-size: 13.5px;
}

QPushButton#navButton:hover {
    color: #f3eeff;
    background: rgba(139, 92, 246, 0.12);
}

QPushButton#navButton:checked {
    color: #ffffff;
    font-weight: 600;
    border: 1px solid rgba(167, 139, 250, 0.45);
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(124, 58, 237, 0.85), stop:1 rgba(139, 92, 246, 0.30));
}

QLabel#navVersion {
    color: #6f6389;
    font-size: 12px;
    padding: 4px 8px;
}

/* ------------------------------------------------------------ page header */

QLabel#pageTitle {
    color: #f7f4ff;
    font-size: 22px;
    font-weight: 700;
}

QLabel#pageSubtitle {
    color: #9c90b4;
    font-size: 13px;
}

QLabel#heroValue {
    color: #f7f4ff;
    font-size: 34px;
    font-weight: 800;
    letter-spacing: 0.5px;
}

QLabel#statePillIdle {
    color: #9c90b4;
    background: rgba(156, 144, 180, 0.10);
    border: 1px solid rgba(156, 144, 180, 0.28);
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
}

QLabel#miningBadge {
    color: #53d98f;
    background: rgba(74, 222, 128, 0.10);
    border: 1px solid rgba(74, 222, 128, 0.30);
    border-radius: 9px;
    padding: 2px 9px;
    font-size: 11.5px;
    font-weight: 600;
}

QPushButton[class="copy"] {
    padding: 4px 10px;
    font-size: 12px;
    border-radius: 8px;
}

QLabel#cardChip {
    color: #c4b5fd;
    background: rgba(124, 58, 237, 0.14);
    border: 1px solid rgba(167, 139, 250, 0.30);
    border-radius: 9px;
    padding: 5px 10px;
    font-size: 11.5px;
}

QFrame#heroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #241241, stop:0.45 #2c1650, stop:1 #150d28);
    border: 1px solid rgba(167, 139, 250, 0.35);
    border-radius: 18px;
}

QLabel#heroTitle {
    color: #ffffff;
    font-size: 30px;
    font-weight: 700;
}

QLabel#heroSubtitle {
    color: #c9bee4;
    font-size: 13.5px;
}

QLabel#statusPill {
    color: #53d98f;
    background: rgba(74, 222, 128, 0.10);
    border: 1px solid rgba(74, 222, 128, 0.30);
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
}

/* ------------------------------------------------------------------ cards */

QFrame#card, QFrame#statCard, QGroupBox {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #171128, stop:1 #120d20);
    border: 1px solid #2a2040;
    border-radius: 14px;
}

QFrame#statCard:hover {
    border-color: rgba(167, 139, 250, 0.55);
}

QGroupBox {
    margin-top: 26px;
    padding: 22px 16px 16px 16px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 16px;
    padding: 0 8px;
    color: #c4b5fd;
    font-size: 12.5px;
    font-weight: 700;
    letter-spacing: 0.8px;
}

QLabel#panelTitle {
    color: #f7f4ff;
    font-size: 19px;
    font-weight: 700;
}

QLabel[class="stat-label"] {
    color: #9c90b4;
    font-size: 12px;
    letter-spacing: 0.8px;
}

QLabel[class="stat-value"] {
    color: #f5f1ff;
    font-size: 26px;
    font-weight: 700;
}

QLabel[class="stat-count"] {
    color: #f5f1ff;
    font-size: 21px;
    font-weight: 700;
}

QLabel[class="hint"] {
    color: #8f83a9;
    font-size: 12.5px;
    font-style: italic;
    padding: 2px;
}

QLabel[class="plan-status"] {
    color: #d9d0ee;
    background-color: #171128;
    border: 1px solid #3a2c58;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12.5px;
}

QLabel[class="section-label"] {
    color: #c4b5fd;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 1px;
}

QLabel[class="field-label"] {
    color: #d8cfec;
    font-size: 13px;
}

/* --------------------------------------------------------------- buttons */

QPushButton {
    color: #e8e2f6;
    background: #1c1530;
    border: 1px solid #332748;
    border-radius: 10px;
    padding: 8px 16px;
    min-height: 16px;
    font-size: 13px;
}

QPushButton:hover {
    color: #ffffff;
    background: #251c3c;
    border-color: #4b3a6b;
}

QPushButton:pressed {
    background: #170f26;
    border-color: #7c3aed;
}

QPushButton:focus {
    outline: none;
    border-color: #7c3aed;
}

QPushButton:disabled {
    color: #6b5f84;
    background: #130f1e;
    border-color: #241b38;
}

QPushButton[accent="true"] {
    color: #ffffff;
    font-weight: 600;
    border: 1px solid rgba(167, 139, 250, 0.65);
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7c3aed, stop:1 #a855f7);
}

QPushButton[accent="true"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #8b5cf6, stop:1 #c084fc);
}

QPushButton[accent="true"]:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6d28d9, stop:1 #9333ea);
}

QPushButton[accent="true"]:disabled {
    color: #9c8fbd;
    background: #2a1f45;
    border-color: #3a2c58;
}

/* ------------------------------------------------------------ text input */

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #110d1c;
    color: #f0ebfa;
    border: 1px solid #302547;
    border-radius: 9px;
    padding: 6px 10px;
    min-height: 18px;
    font-size: 13px;
    selection-background-color: #7c3aed;
    selection-color: #ffffff;
}

QLineEdit:focus, QComboBox:focus, QComboBox:on,
QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #a78bfa;
    background-color: #171128;
}

QTextEdit, QPlainTextEdit {
    background-color: #0f0b1a;
    color: #e6e0f5;
    border: 1px solid #2a2040;
    border-radius: 10px;
    padding: 4px 6px;
    selection-background-color: #7c3aed;
    selection-color: #ffffff;
}

QTextEdit[class="code"] {
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 12px;
    color: #cbb8ff;
}

QScrollArea {
    background: transparent;
    border: none;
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
    background-color: #171128;
    color: #ece8f8;
    border: 1px solid #4c3a72;
    border-radius: 8px;
    selection-background-color: #4c1d95;
    selection-color: #ffffff;
    outline: none;
}

QSpinBox::up-button, QDoubleSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::down-button {
    background: #251c3c;
    border: none;
    width: 16px;
}

QSpinBox::up-button, QDoubleSpinBox::up-button {
    border-top-right-radius: 8px;
}

QSpinBox::down-button, QDoubleSpinBox::down-button {
    border-bottom-right-radius: 8px;
}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("@ASSETS@/chevron_up.svg");
    width: 9px;
    height: 6px;
}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("@ASSETS@/chevron_down.svg");
    width: 9px;
    height: 6px;
}

/* ---------------------------------------------------------------- tables */

QTableView {
    background-color: #0f0b1a;
    alternate-background-color: #141024;
    gridline-color: #241b38;
    border: 1px solid #2a2040;
    border-radius: 12px;
    color: #e6e0f5;
    selection-background-color: #4c1d95;
    selection-color: #ffffff;
    outline: none;
}

QTableView::item {
    padding: 4px 6px;
    border: none;
}

QTableView::item:hover {
    background-color: #1b1430;
}

QTableView::item:selected {
    background-color: #4c1d95;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #171126;
    color: #b9a8e0;
    border: none;
    border-right: 1px solid #241b38;
    border-bottom: 1px solid #2a2040;
    padding: 8px;
    font-weight: 600;
    font-size: 12.5px;
}

QTableCornerButton::section {
    background-color: #171126;
    border: none;
}

/* -------------------------------------------------------------- progress */

QProgressBar {
    background-color: #17112a;
    border: 1px solid #2a2040;
    border-radius: 8px;
    height: 14px;
    text-align: center;
    color: #e6e0f5;
}

QProgressBar::chunk {
    border-radius: 7px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7c3aed, stop:1 #a855f7);
}

/* ------------------------------------------------------------- scrollbar */

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #35284f;
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #7c3aed;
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
    background: #35284f;
    border-radius: 4px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: #7c3aed;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ------------------------------------------------------------ status bar */

QStatusBar {
    background-color: #0a0714;
    color: #8f83a9;
    border-top: 1px solid #241b38;
    padding: 2px 10px;
}

QStatusBar::item {
    border: none;
}

QMessageBox QLabel, QDialog QLabel {
    color: #ece8f8;
}
"""

ASSET_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _stylesheet() -> str:
    """Return the stylesheet with the asset folder and font filled in."""
    return (STYLESHEET.replace("@ASSETS@", ASSET_DIR.replace("\\", "/"))
            .replace("@FONT@", FONT_STACK))


def build_palette() -> QPalette:
    """Return a dark palette for widgets that ignore the stylesheet.

    Qt also reports this palette to Windows, which then draws a dark title
    bar for the window.
    """
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#08050f"))
    palette.setColor(QPalette.WindowText, QColor("#ece8f8"))
    palette.setColor(QPalette.Base, QColor("#0f0b1a"))
    palette.setColor(QPalette.AlternateBase, QColor("#141024"))
    palette.setColor(QPalette.Text, QColor("#e6e0f5"))
    palette.setColor(QPalette.Button, QColor("#1c1530"))
    palette.setColor(QPalette.ButtonText, QColor("#e8e2f6"))
    palette.setColor(QPalette.BrightText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor("#191233"))
    palette.setColor(QPalette.ToolTipText, QColor("#ece8f8"))
    palette.setColor(QPalette.Highlight, QColor("#7c3aed"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.PlaceholderText, QColor("#6f6389"))
    palette.setColor(QPalette.Link, QColor("#a78bfa"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(QPalette.Disabled, role, QColor("#6b5f84"))
    return palette


def apply_theme(app: QApplication, text_scale: float = 1.0) -> None:
    """Apply the dark violet palette, font and stylesheet.

    ``text_scale`` makes every font larger, for a small screen.
    """
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setPalette(build_palette())
    app.setStyleSheet(scaled_stylesheet(text_scale))


def scaled_stylesheet(text_scale: float = 1.0) -> str:
    """Return the stylesheet with every font size multiplied by a factor."""
    styles = _stylesheet()
    try:
        scale = float(text_scale)
    except (TypeError, ValueError):
        scale = 1.0
    if scale <= 0 or abs(scale - 1.0) < 1e-6:
        return styles

    def grow(match: "re.Match") -> str:
        size = float(match.group(1)) * scale
        return f"font-size: {size:.1f}px"

    return re.sub(r"font-size:\s*([\d.]+)px", grow, styles)


def add_shadow(widget: QWidget, blur: int = 26, offset_y: int = 6,
               alpha: int = 150) -> QGraphicsDropShadowEffect:
    """Give a widget a soft dark shadow so it sits above the background."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)
    return effect


class HudButton(QPushButton):
    """Button whose violet glow grows on hover and fades on leave."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self._shadow = add_shadow(self, blur=18, offset_y=4, alpha=130)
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
        self._animate(34, QColor(124, 58, 237, 170))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(18, QColor(0, 0, 0, 130))
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(10, QColor(124, 58, 237, 110))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(34 if self.underMouse() else 18,
                      QColor(124, 58, 237, 170) if self.underMouse()
                      else QColor(0, 0, 0, 130))
        super().mouseReleaseEvent(event)
