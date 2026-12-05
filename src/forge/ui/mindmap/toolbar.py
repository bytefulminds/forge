"""The small floating bar above the selection: colors, checklist, line style.

It appears a moment after the selection settles and never during a drag, so it
does not get in the way of moving things around.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QToolButton,
)

from forge.core import mindmap as mm
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.icons import themed_icon
from forge.ui.mindmap.items import card_colors

if TYPE_CHECKING:
    from forge.ui.mindmap.view import MapView

SWATCH = 16


def color_names() -> dict[str, str]:
    return {
        "default": tr("No color"),
        "blue": tr("Blue"),
        "green": tr("Green"),
        "yellow": tr("Yellow"),
        "red": tr("Red"),
        "purple": tr("Purple"),
        "orange": tr("Orange"),
        "gray": tr("Gray"),
    }


def swatch_icon(theme: Theme, color: str, ratio: float = 2.0) -> QIcon:
    size = round(SWATCH * ratio)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill, border = card_colors(theme, color)
    if color != "default":
        fill = QColor(border)
        fill.setAlphaF(1.0)
    painter.setPen(QPen(border, 1.5 * ratio))
    painter.setBrush(fill)
    inset = 1.5 * ratio
    painter.drawEllipse(QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
    if color == "default":  # no color: a slash through the circle
        painter.setPen(QPen(QColor(theme.text_muted), 1.3 * ratio))
        painter.drawLine(
            round(size * 0.28), round(size * 0.72), round(size * 0.72), round(size * 0.28)
        )
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return QIcon(pixmap)


class MapToolbar(QFrame):
    def __init__(self, view: MapView) -> None:
        super().__init__(view)
        self.view = view
        self.setObjectName("mapToolbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)
        self.swatches: dict[str, QToolButton] = {}
        names = color_names()
        for number, color in enumerate(mm.COLORS, start=1):
            button = self._button(f"{names[color]}  ({number})")
            button.clicked.connect(lambda _c=False, c=color: self.view.map_scene().set_color(c))
            self.swatches[color] = button
            layout.addWidget(button)
        self._separator = QFrame(self)
        self._separator.setObjectName("mapToolbarSeparator")
        self._separator.setFixedSize(1, 18)
        layout.addSpacing(4)
        layout.addWidget(self._separator)
        layout.addSpacing(4)
        self.checklist = self._button(tr("Add a checklist row") + "  (Ctrl+L)")
        self.checklist.clicked.connect(self._add_task_row)
        layout.addWidget(self.checklist)
        self.dashed = self._button(tr("Dashed line"), checkable=True)
        self.dashed.toggled.connect(lambda on: self.view.map_scene().set_dashed(on))
        layout.addWidget(self.dashed)
        self.arrow = self._button(tr("Arrow at the end"), checkable=True)
        self.arrow.toggled.connect(lambda on: self.view.map_scene().set_arrow(on))
        layout.addWidget(self.arrow)
        self.reset = self._button(tr("Reset where the line meets the cards"))
        self.reset.clicked.connect(lambda: self.view.map_scene().reset_anchors())
        layout.addWidget(self.reset)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)
        self._fade = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade.setDuration(80)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._appear)
        self.hide()

    def _button(self, tip: str, checkable: bool = False) -> QToolButton:
        button = QToolButton(self)
        button.setToolTip(tip)
        button.setCheckable(checkable)
        button.setIconSize(QSize(SWATCH, SWATCH))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def apply_theme(self, theme: Theme) -> None:
        for color, button in self.swatches.items():
            button.setIcon(swatch_icon(theme, color))
        icons = (
            (self.checklist, "list-checks"),
            (self.dashed, "square-dashed"),
            (self.arrow, "arrow-right"),
            (self.reset, "undo-2"),
        )
        for button, name in icons:
            button.setIcon(themed_icon(name, theme.text_muted, theme.text, theme.text_disabled))

    def _add_task_row(self) -> None:
        scene = self.view.map_scene()
        cards = scene.selected_cards()
        if len(cards) == 1:
            self.dismiss()
            scene.add_task_row(cards[0])

    # Showing and placing
    def schedule(self) -> None:
        """The selection changed: show the bar once it settles."""
        self._timer.start()

    def dismiss(self) -> None:
        self._timer.stop()
        self._fade.stop()
        self._effect.setOpacity(0.0)
        self.hide()

    def _appear(self) -> None:
        if self.view.dragging() or not self._fill():
            self.dismiss()
            return
        self.follow()
        if not self.isVisible():
            self.show()
            self.raise_()
            self._fade.stop()
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()

    def _fill(self) -> bool:
        """Show the buttons that fit the selection; False when there is none."""
        scene = self.view.map_scene()
        if scene.editing_card() is not None:
            return False
        cards, lines = scene.selected_cards(), scene.selected_lines()
        if not cards and not lines:
            return False
        self.checklist.setVisible(len(cards) == 1 and not lines)
        for button in (self.dashed, self.arrow, self.reset):
            button.setVisible(bool(lines) and not cards)
        self._separator.setVisible(self.checklist.isVisible() or (bool(lines) and not cards))
        for button, value in ((self.dashed, "dashed"), (self.arrow, "arrow")):
            button.blockSignals(True)
            button.setChecked(bool(lines) and all(getattr(ln.line, value) for ln in lines))
            button.blockSignals(False)
        self.adjustSize()
        return True

    def follow(self) -> None:
        """Stay just above the selection (or below, when it is at the top)."""
        scene = self.view.map_scene()
        rect = QRectF()
        for item in scene.selected_cards():
            rect = rect.united(item.scene_body())
        for line in scene.selected_lines():
            rect = rect.united(line.path().boundingRect())
        if rect.isNull():
            return
        area: QRect = self.view.mapFromScene(rect).boundingRect()
        width, height = self.width(), self.height()
        viewport = self.view.viewport()
        bounds = viewport.rect() if viewport is not None else self.view.rect()
        x = area.center().x() - width // 2
        y = area.top() - height - 12
        if y < 6:
            y = area.bottom() + 12
        x = max(6, min(bounds.width() - width - 6, x))
        y = max(6, min(bounds.height() - height - 6, y))
        self.move(QPoint(x, y) + (viewport.pos() if viewport is not None else QPoint()))

    def refresh(self) -> None:
        """Keep up with the selection while visible (after a change)."""
        if self.isVisible():
            if self._fill():
                self.follow()
            else:
                self.dismiss()
