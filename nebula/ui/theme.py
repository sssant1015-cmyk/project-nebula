"""HUD theme for Project Nebula.

The look is light blue, white and dark text, in Times New Roman. Buttons lift
a little on hover and sink when pressed. Cards and panels cast a soft shadow
so they sit above the background.
"""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QApplication, QGraphicsDropShadowEffect,
                               QPushButton, QWidget)

COLORS = {
    "bg": "#e7eff9",
    "panel": "#f8fbff",
    "panel_high": "#ffffff",
    "line": "#b7d2ec",
    "blue": "#1769c4",
    "blue_soft": "#3b8de0",
    "text": "#0a1a2a",
    "muted": "#47637f",
}

STYLESHEET = """
QWidget {
    background-color: #e7eff9;
    color: #0a1a2a;
    font-family: "Times New Roman", "Liberation Serif", serif;
    font-size: 14px;
}

QLabel, QCheckBox, QRadioButton {
    background: transparent;
}

QToolTip {
    background-color: #ffffff;
    color: #0a1a2a;
    border: 1px solid #1769c4;
    padding: 4px 6px;
}

/* ---------------------------------------------------------------- header */

QFrame#headerCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #cfe4fb, stop:0.5 #bcd9f7, stop:1 #dcebfd);
    border: 1px solid #96bfe6;
    border-radius: 12px;
}

QLabel#appTitle {
    font-size: 26px;
    font-weight: 700;
    letter-spacing: 3px;
    color: #0b2a4a;
}

QLabel#appSubtitle {
    font-size: 12px;
    letter-spacing: 3px;
    color: #1f6fd0;
}

QLabel#panelTitle {
    font-size: 18px;
    font-weight: 700;
    color: #0b2a4a;
}

/* ------------------------------------------------------------------ tabs */

QTabWidget::pane {
    border: 1px solid #b7d2ec;
    border-radius: 10px;
    background-color: #eef5fd;
    top: -1px;
}

QTabBar::tab {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #dce9f7, stop:1 #cfe0f3);
    color: #3a5b7d;
    border: 1px solid #b7d2ec;
    border-bottom: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    padding: 9px 22px;
    margin-right: 3px;
    font-size: 14px;
}

QTabBar::tab:hover {
    color: #0b2a4a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #eef6ff, stop:1 #dbeafb);
}

QTabBar::tab:selected {
    color: #0b2a4a;
    font-weight: 700;
    border-color: #1769c4;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:1 #eaf3fd);
}

/* --------------------------------------------------------------- buttons */

QPushButton {
    color: #0b2a4a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #e3eefb, stop:0.45 #cfe1f6, stop:1 #bcd4ee);
    border: 1px solid #7fb0dd;
    border-radius: 8px;
    padding: 8px 16px;
    min-height: 14px;
    font-size: 14px;
}

QPushButton:hover {
    color: #06213d;
    border-color: #1769c4;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #ffffff, stop:0.45 #dcecfd, stop:1 #c3ddf7);
}

QPushButton:pressed {
    padding-top: 10px;
    padding-bottom: 6px;
    border-color: #0f5aa8;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #a9cdf0, stop:1 #c7e0f8);
}

QPushButton:focus {
    outline: none;
    border-color: #1769c4;
}

QPushButton:disabled {
    color: #8aa0b6;
    border-color: #cbdcee;
    background: #e6eef8;
}

QPushButton[accent="true"] {
    color: #ffffff;
    font-weight: 700;
    border-color: #0f5aa8;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #2f86e0, stop:0.5 #1f74ce, stop:1 #1769c4);
}

QPushButton[accent="true"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #4f9df0, stop:0.5 #2f86e0, stop:1 #1f6fd0);
}

QPushButton[accent="true"]:pressed {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #0f5aa8, stop:1 #1f6fd0);
    padding-top: 10px;
    padding-bottom: 6px;
}

QPushButton[accent="true"]:disabled {
    color: #f2f7fc;
    background: #a7bfd6;
    border-color: #cbdcee;
}

/* ----------------------------------------------------------------- cards */

QFrame#card, QGroupBox {
    background-color: #f8fbff;
    border: 1px solid #b7d2ec;
    border-radius: 10px;
}

QFrame#statCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #ffffff, stop:1 #e6f0fb);
    border: 1px solid #a9c8e6;
    border-radius: 12px;
}

QFrame#statCard:hover {
    border-color: #1769c4;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #ffffff, stop:1 #d7e8fa);
}

QGroupBox {
    margin-top: 24px;
    padding: 20px 14px 14px 14px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    background-color: #f8fbff;
    color: #0f5aa8;
    font-weight: 700;
    font-size: 15px;
    letter-spacing: 1px;
}

QLabel[class="stat-label"] {
    color: #47637f;
    font-size: 13px;
    letter-spacing: 1px;
}

QLabel[class="stat-value"] {
    color: #0b2a4a;
    font-size: 26px;
    font-weight: 700;
}

QLabel[class="stat-count"] {
    color: #0b2a4a;
    font-size: 21px;
    font-weight: 700;
}

QLabel[class="hint"] {
    color: #47637f;
    font-size: 13px;
    font-style: italic;
    padding: 2px 2px 4px 2px;
}

QLabel[class="plan-status"] {
    color: #0b2a4a;
    background-color: #eaf3fd;
    border: 1px solid #b7d2ec;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
}

QLabel[class="section-label"] {
    color: #0f5aa8;
    font-weight: 700;
    font-size: 13px;
    letter-spacing: 1px;
}

QLabel[class="field-label"] {
    color: #123a5e;
    font-size: 14px;
}

/* ------------------------------------------------------------ text input */

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #ffffff;
    color: #0a1a2a;
    border: 1px solid #a9c8e6;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 18px;
    font-size: 14px;
    selection-background-color: #2f86e0;
    selection-color: #ffffff;
}

QLineEdit:focus, QComboBox:focus, QComboBox:on,
QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #1769c4;
    background-color: #ffffff;
}

QTextEdit, QPlainTextEdit {
    background-color: #fbfdff;
    color: #0a1a2a;
    border: 1px solid #c4dbf0;
    border-radius: 8px;
    padding: 4px 6px;
    selection-background-color: #2f86e0;
    selection-color: #ffffff;
}

QTextEdit[class="code"] {
    font-family: "Consolas", "Courier New", monospace;
    font-size: 12px;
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
    background-color: #ffffff;
    color: #0a1a2a;
    border: 1px solid #1769c4;
    selection-background-color: #d7e8fa;
    selection-color: #0b2a4a;
    outline: none;
}

/* ---------------------------------------------------------------- tables */

QTableView {
    background-color: #ffffff;
    alternate-background-color: #eef5fd;
    gridline-color: #d3e4f5;
    border: 1px solid #b7d2ec;
    border-radius: 10px;
    color: #0a1a2a;
    selection-background-color: #2f86e0;
    selection-color: #ffffff;
    outline: none;
}

QTableView::item {
    padding: 4px 6px;
    border: none;
}

QTableView::item:hover {
    background-color: #e2effc;
}

QTableView::item:selected {
    background-color: #2f86e0;
    color: #ffffff;
}

QHeaderView::section {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #d5e6f9, stop:1 #c1daf3);
    color: #123a5e;
    border: none;
    border-right: 1px solid #aecde9;
    border-bottom: 1px solid #8fb9e0;
    padding: 7px 8px;
    font-weight: 700;
    font-size: 14px;
}

QTableCornerButton::section {
    background-color: #c1daf3;
    border: none;
}

/* --------------------------------------------------------------- progress */

QProgressBar {
    background-color: #e2edf9;
    border: 1px solid #a9c8e6;
    border-radius: 7px;
    height: 14px;
    text-align: center;
    color: #0b2a4a;
}

QProgressBar::chunk {
    border-radius: 6px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #1769c4, stop:1 #57a5f0);
}

/* -------------------------------------------------------------- scrollbar */

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #b9d3ec;
    border-radius: 4px;
    min-height: 30px;
}

QScrollBar::handle:vertical:hover {
    background: #1769c4;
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
    background: #b9d3ec;
    border-radius: 4px;
    min-width: 30px;
}

QScrollBar::handle:horizontal:hover {
    background: #1769c4;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ------------------------------------------------------------- status bar */

QStatusBar {
    background-color: #dce9f7;
    color: #3a5b7d;
    border-top: 1px solid #b7d2ec;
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
    """Apply the light blue palette, font and stylesheet to the application."""
    app.setStyle("Fusion")
    app.setFont(QFont("Times New Roman", 11))
    app.setStyleSheet(_stylesheet())


def add_shadow(widget: QWidget, blur: int = 26, offset_y: int = 6,
               alpha: int = 90) -> QGraphicsDropShadowEffect:
    """Give a widget a soft shadow so it lifts off the background."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, offset_y)
    effect.setColor(QColor(20, 60, 110, alpha))
    widget.setGraphicsEffect(effect)
    return effect


class HudButton(QPushButton):
    """Button whose blue glow grows on hover and fades on leave."""

    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self._shadow = add_shadow(self, blur=14, offset_y=3, alpha=110)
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
        self._animate(30, QColor(23, 105, 196, 150))
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(14, QColor(20, 60, 110, 110))
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(8, QColor(23, 105, 196, 80))
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._animate(30 if self.underMouse() else 14,
                      QColor(23, 105, 196, 150) if self.underMouse()
                      else QColor(20, 60, 110, 110))
        super().mouseReleaseEvent(event)
