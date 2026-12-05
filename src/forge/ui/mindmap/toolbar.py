"""The small floating bar above the selection: colors, card layout, text marks
while typing, and line style.

It appears a moment after the selection settles and never during a drag, so it
does not get in the way of moving things around.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QToolButton,
    QWidget,
)

from forge.core import card_icons
from forge.core import mindmap as mm
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.icons import themed_icon
from forge.ui.mindmap import card_icon
from forge.ui.mindmap.items import CardEditor, card_colors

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


def _canvas(ratio: float) -> tuple[QPixmap, QPainter, float]:
    size = round(SWATCH * ratio)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    return pixmap, painter, float(size)


def _done(pixmap: QPixmap, painter: QPainter, ratio: float) -> QIcon:
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return QIcon(pixmap)


def flow_icon(theme: Theme, ratio: float = 2.0) -> QIcon:
    """Dots that grow along a curve: something moving from left to right."""
    pixmap, painter, size = _canvas(ratio)
    painter.setPen(Qt.PenStyle.NoPen)
    color = QColor(theme.text_muted)
    points = ((0.16, 0.66, 0.06), (0.38, 0.48, 0.08), (0.62, 0.40, 0.10), (0.84, 0.36, 0.12))
    for index, (x, y, radius) in enumerate(points):
        color.setAlphaF(0.35 + 0.2 * index)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(size * x, size * y), size * radius, size * radius)
    return _done(pixmap, painter, ratio)


def reverse_icon(theme: Theme, ratio: float = 2.0) -> QIcon:
    """Two arrows pointing opposite ways: swap the ends of a line."""
    pixmap, painter, size = _canvas(ratio)
    pen = QPen(QColor(theme.text_muted), 1.6 * ratio)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    for y, start, end in ((0.34, 0.18, 0.82), (0.66, 0.82, 0.18)):
        painter.drawLine(QPointF(size * start, size * y), QPointF(size * end, size * y))
        tip = 0.14 if end > start else -0.14
        painter.drawLine(
            QPointF(size * end, size * y), QPointF(size * (end - tip), size * (y - 0.12))
        )
        painter.drawLine(
            QPointF(size * end, size * y), QPointF(size * (end - tip), size * (y + 0.12))
        )
    return _done(pixmap, painter, ratio)


def align_icon(theme: Theme, align: str, ratio: float = 2.0) -> QIcon:
    pixmap, painter, size = _canvas(ratio)
    pen = QPen(QColor(theme.text_muted), 1.6 * ratio)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    for row, length in enumerate((0.72, 0.46, 0.72, 0.46)):
        y = size * (0.22 + 0.19 * row)
        width = size * length
        left = {"left": size * 0.14, "right": size * 0.86 - width}.get(align, (size - width) / 2)
        painter.drawLine(QPointF(left, y), QPointF(left + width, y))
    return _done(pixmap, painter, ratio)


def size_icon(theme: Theme, large: bool, ratio: float = 2.0) -> QIcon:
    pixmap, painter, size = _canvas(ratio)
    font = QFont()
    font.setPixelSize(round(size * (0.78 if large else 0.5)))
    font.setWeight(QFont.Weight.DemiBold)
    painter.setFont(font)
    painter.setPen(QColor(theme.text_muted))
    painter.drawText(
        QRectF(0, 0, size, size * 0.96),
        int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom),
        "A",
    )
    return _done(pixmap, painter, ratio)


def picker_icon(theme: Theme) -> QIcon:
    """The toolbar's icon button: Lucide's shapes, from the card icon set."""
    shapes = card_icons.get("lucide:shapes")
    icon = QIcon()
    if shapes is None:
        return icon
    for mode, color in (
        (QIcon.Mode.Normal, theme.text_muted),
        (QIcon.Mode.Active, theme.text),
        (QIcon.Mode.Disabled, theme.text_disabled),
    ):
        icon.addPixmap(card_icon.pixmap(shapes, QColor(color), SWATCH), mode)
    return icon


class MapToolbar(QFrame):
    """Colors for cards and lines; for cards their layout, and while typing the
    text marks; for lines their style."""

    def __init__(self, view: MapView) -> None:
        super().__init__(view)
        self.view = view
        self.setObjectName("mapToolbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(6, 4, 6, 4)
        self._layout.setSpacing(2)
        scene = self.view.map_scene
        self.swatches: dict[str, QToolButton] = {}
        names = color_names()
        colors = self._group(separator=False)
        for number, color in enumerate(mm.COLORS):
            button = self._button(colors, f"{names[color]}  ({number})")
            button.clicked.connect(lambda _c=False, c=color: scene().set_color(c))
            self.swatches[color] = button
        # Cards: alignment, text size, checklist.
        self.card_tools = self._group()
        self.aligns: dict[str, QToolButton] = {}
        for align, tip in (
            ("left", tr("Align left")),
            ("center", tr("Center")),
            ("right", tr("Align right")),
        ):
            button = self._button(self.card_tools, tip, checkable=True)
            button.clicked.connect(lambda _c=False, a=align: scene().set_align(a))
            self.aligns[align] = button
        self.smaller = self._button(self.card_tools, tr("Smaller text"))
        self.smaller.clicked.connect(lambda: scene().change_size(-1))
        self.larger = self._button(self.card_tools, tr("Larger text"))
        self.larger.clicked.connect(lambda: scene().change_size(1))
        self.checklist = self._button(self.card_tools, tr("Add a checklist row") + "  (Ctrl+L)")
        self.checklist.clicked.connect(self._add_task_row)
        self.icon = self._button(self.card_tools, tr("Icon") + "  (Ctrl+I)")
        self.icon.clicked.connect(lambda: self.view.choose_icon())
        # While typing: marks around the selection.
        self.text_tools = self._group()
        self.marks: dict[str, QToolButton] = {}
        for name, mark, tip in (
            ("bold", "**", tr("Bold") + "  (Ctrl+B)"),
            ("italic", "*", tr("Italic") + "  (Ctrl+I)"),
            ("code", "`", tr("Code") + "  (Ctrl+E)"),
            ("highlighter", "==", tr("Highlight") + "  (Ctrl+H)"),
            ("strikethrough", "~~", tr("Strikethrough")),
        ):
            button = self._button(self.text_tools, tip)
            button.clicked.connect(lambda _c=False, m=mark: self._wrap(m))
            self.marks[name] = button
        # Lines.
        self.line_tools = self._group()
        self.dashed = self._button(self.line_tools, tr("Dashed line"), checkable=True)
        self.dashed.toggled.connect(lambda on: scene().set_dashed(on))
        self.arrow_start = self._button(self.line_tools, tr("Arrow at the start"), checkable=True)
        self.arrow_start.toggled.connect(lambda on: scene().set_arrow_start(on))
        self.flow = self._button(
            self.line_tools, tr("Flowing line, from start to end"), checkable=True
        )
        self.flow.toggled.connect(lambda on: scene().set_flow(on))
        self.arrow = self._button(self.line_tools, tr("Arrow at the end"), checkable=True)
        self.arrow.toggled.connect(lambda on: scene().set_arrow(on))
        self.reverse = self._button(self.line_tools, tr("Reverse the direction"))
        self.reverse.clicked.connect(lambda: scene().reverse_lines())
        self.reset = self._button(self.line_tools, tr("Reset where the line meets the cards"))
        self.reset.clicked.connect(lambda: scene().reset_anchors())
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

    def _group(self, separator: bool = True) -> QWidget:
        group = QWidget(self)
        layout = QHBoxLayout(group)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        if separator:
            line = QFrame(group)
            line.setObjectName("mapToolbarSeparator")
            line.setFixedSize(1, 18)
            layout.addSpacing(4)
            layout.addWidget(line)
            layout.addSpacing(4)
        self._layout.addWidget(group)
        return group

    def _button(self, group: QWidget, tip: str, checkable: bool = False) -> QToolButton:
        button = QToolButton(group)
        button.setToolTip(tip)
        button.setCheckable(checkable)
        button.setIconSize(QSize(SWATCH, SWATCH))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = group.layout()
        if layout is not None:
            layout.addWidget(button)
        return button

    def apply_theme(self, theme: Theme) -> None:
        for color, button in self.swatches.items():
            button.setIcon(swatch_icon(theme, color))
        for align, button in self.aligns.items():
            button.setIcon(align_icon(theme, align))
        self.smaller.setIcon(size_icon(theme, large=False))
        self.larger.setIcon(size_icon(theme, large=True))
        icons = [
            (self.checklist, "list-checks"),
            (self.dashed, "square-dashed"),
            (self.arrow_start, "arrow-left"),
            (self.arrow, "arrow-right"),
            (self.reset, "undo-2"),
        ]
        icons += [(button, name) for name, button in self.marks.items()]
        for button, name in icons:
            button.setIcon(themed_icon(name, theme.text_muted, theme.text, theme.text_disabled))
        self.flow.setIcon(flow_icon(theme))
        self.icon.setIcon(picker_icon(theme))
        self.reverse.setIcon(reverse_icon(theme))

    def _editor(self) -> CardEditor | None:
        card = self.view.map_scene().editing_card()
        return card.editor if card is not None else None

    def _wrap(self, mark: str) -> None:
        editor = self._editor()
        if editor is not None:
            editor.wrap(mark)

    def _add_task_row(self) -> None:
        editor = self._editor()
        if editor is not None:
            editor.add_task_row()
            return
        scene = self.view.map_scene()
        cards = scene.selected_cards()
        if len(cards) == 1:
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
        """Show the tools that fit the selection; False when there is none."""
        scene = self.view.map_scene()
        editing = scene.editing_card()
        cards, lines = scene.selected_cards(), scene.selected_lines()
        boards = scene.colorable_boards()
        if editing is not None:
            cards, lines, boards = [editing], [], []
        if not cards and not lines and not boards:
            return False
        self.card_tools.setVisible(bool(cards) and not lines)
        self.text_tools.setVisible(editing is not None)
        self.line_tools.setVisible(bool(lines) and not cards)
        self.checklist.setVisible(len(cards) == 1)
        self.icon.setVisible(editing is None)
        if editing is not None and editing.editor is not None:
            aligns = {editing.editor.caret_align()}
        else:  # the description lines
            aligns = {
                item.card.align_of(line)
                for item in cards
                for line in range(1, item.card.text.count("\n") + 1)
            }
        for align, button in self.aligns.items():
            button.setChecked(aligns == {align})
        low, high = mm.SIZE_STEPS
        sizes = {item.card.size for item in cards}
        self.smaller.setEnabled(any(size > low for size in sizes))
        self.larger.setEnabled(any(size < high for size in sizes))
        steps = sizes.pop() if len(sizes) == 1 else None
        hint = "" if not steps else f"  ({'+' if steps > 0 else ''}{steps})"
        self.smaller.setToolTip(tr("Smaller text") + hint)
        self.larger.setToolTip(tr("Larger text") + hint)
        toggles = (
            (self.dashed, "dashed"),
            (self.arrow_start, "arrow_start"),
            (self.flow, "flow"),
            (self.arrow, "arrow"),
        )
        for button, value in toggles:
            button.blockSignals(True)
            button.setChecked(bool(lines) and all(getattr(ln.line, value) for ln in lines))
            button.blockSignals(False)
        self.adjustSize()
        return True

    def follow(self) -> None:
        """Stay just above the selection (or below, when it is at the top)."""
        scene = self.view.map_scene()
        rect = QRectF()
        editing = scene.editing_card()
        for item in [editing] if editing is not None else scene.selected_cards():
            rect = rect.united(item.scene_body())
        for line in scene.selected_lines():
            rect = rect.united(line.path().boundingRect())
        for board in scene.colorable_boards():
            if board.current is not None:
                cell = board.cell(*board.current)
                if cell is not None:
                    rect = rect.united(board.mapRectToScene(cell))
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
