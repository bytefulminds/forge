"""The mind map canvas for .forgemap files.

Drop ideas anywhere and connect them; nothing is laid out for you, so it suits
loose thinking better than a flowchart:

* Double-click empty canvas to add an idea; double-click an idea to edit it
  (Enter keeps the text, Shift+Enter starts a new line, Esc cancels).
* Drag ideas around. Drag one of the dots that appear around an idea onto
  another idea to connect them, or onto empty canvas for a new connected idea.
  Tab adds a connected idea too.
* Ideas can link to a file, an image (shown as a picture) or a web address:
  drop files on the canvas, paste a screenshot, or use the right-click menu.
  Click the link line of an idea to open it.
* Keys 1 to 6 color the selected ideas; Delete removes them.
* Two-finger scroll (or the wheel) moves around, Ctrl+scroll or a pinch zooms,
  and so does dragging with the middle button or with Space held down.

The canvas writes the map into the document's text after every change, so
saving, undo, dirty markers and the Text view all work as for any file.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import (
    QEvent,
    QMimeData,
    QPoint,
    QPointF,
    QRectF,
    Qt,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QContextMenuEvent,
    QCursor,
    QDesktopServices,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QImage,
    QImageReader,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QNativeGestureEvent,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QTextCursor,
    QTextOption,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsTextItem,
    QGraphicsView,
    QInputDialog,
    QMenu,
    QStyle,
    QStyleOptionGraphicsItem,
    QToolTip,
    QWidget,
)

from forge.core import mindmap as mm
from forge.editor.lexers import PLAIN_TEXT, language_for_path
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.themes.tokens import MARK_COLORS
from forge.ui import image_paste
from forge.ui.icons import status_pixmap
from forge.ui.previews import Preview

MIME = "application/x-forgemap"
TEXT_MAX_WIDTH = 220.0
CARD_MIN_WIDTH = 110.0
PADDING = 10.0
RADIUS = 8.0
LINK_HEIGHT = 20.0
THUMB_WIDTH = 220
THUMB_HEIGHT = 150
CONNECTOR_RADIUS = 4.5
CONNECTOR_GAP = 9.0
CHILD_GAP = 70.0  # between an idea and a new connected idea
STACK_GAP = 18.0  # between ideas stacked under each other
GRID = 24
MIN_ZOOM, MAX_ZOOM = 0.15, 3.0
CANVAS = 100_000.0  # room to roam in every direction

# The five colors besides "default", which follows the theme.
PALETTE = MARK_COLORS
# Files that open in Forge; anything else opens in its own app.
_TEXT_SUFFIXES = ("", ".txt", ".log", ".text", mm.EXTENSION)


def color_names() -> dict[str, str]:
    return {
        "default": tr("No color"),
        "blue": tr("Blue"),
        "green": tr("Green"),
        "yellow": tr("Yellow"),
        "red": tr("Red"),
        "purple": tr("Purple"),
    }


def _blend(color: QColor, background: QColor, amount: float) -> QColor:
    return QColor(
        round(background.red() + (color.red() - background.red()) * amount),
        round(background.green() + (color.green() - background.green()) * amount),
        round(background.blue() + (color.blue() - background.blue()) * amount),
    )


def card_colors(theme: Theme, color: str) -> tuple[QColor, QColor]:
    """Fill and border of an idea in ``color``."""
    if color not in PALETTE:
        return QColor(theme.elevated_bg), QColor(theme.border_strong)
    border = QColor(PALETTE[color][0 if theme.is_dark else 1])
    return _blend(border, QColor(theme.editor_bg), 0.2), border


def ui_font() -> QFont:
    font = QFont(QGuiApplication.font())
    font.setPointSizeF(max(11.0, font.pointSizeF()))
    return font


def opens_in_forge(path: Path) -> bool:
    if path.is_dir():
        return False
    return language_for_path(path) is not PLAIN_TEXT or path.suffix.lower() in _TEXT_SUFFIXES


# Items --------------------------------------------------------------------------------


class CardText(QGraphicsTextItem):
    """The text of an idea; editable in place while the idea is being edited."""

    def __init__(self, card: CardItem) -> None:
        super().__init__(card)
        self.card = card
        self.editing = False
        self.original = ""
        document = self.document()
        if document is not None:
            document.setDocumentMargin(0)
        self.setFont(ui_font())
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setAcceptHoverEvents(False)

    def start(self) -> None:
        self.editing = True
        self.original = self.toPlainText()
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        cursor = self.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        self.setTextCursor(cursor)

    def stop(self) -> None:
        self.editing = False
        cursor = self.textCursor()
        cursor.clearSelection()
        self.setTextCursor(cursor)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.clearFocus()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        key = event.key()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not shift:
            self.card.finish_edit(True)
        elif key == Qt.Key.Key_Escape:
            self.card.finish_edit(False)
        elif key == Qt.Key.Key_Tab:
            card = self.card
            card.finish_edit(True)
            scene = card.scene()
            if isinstance(scene, MapScene) and not sip.isdeleted(card) and card.scene() is scene:
                scene.edit_card(scene.add_child(card))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.textCursor().insertText("\n")  # plain line break, not a new paragraph
        else:
            super().keyPressEvent(event)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if option is not None:  # no dashed focus frame: the idea shows it is edited
            option.state &= ~(QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_Selected)
        super().paint(painter, option, widget)

    def focusOutEvent(self, event: QFocusEvent | None) -> None:
        super().focusOutEvent(event)
        reason = event.reason() if event is not None else None
        if self.editing and reason != Qt.FocusReason.PopupFocusReason:
            self.card.finish_edit(True)


class CardItem(QGraphicsObject):
    """One idea: drag to move, drag a dot to connect, double-click to edit."""

    def __init__(self, card: mm.Card, scene: MapScene) -> None:
        super().__init__()
        self.card = card
        self.map_scene = scene
        self.lines: list[LineItem] = []
        self.hovered = False
        self.target = False  # highlighted as the end of a connection being dragged
        self.is_new = False  # removed again when its first edit leaves it empty
        self.picture: QPixmap | None = None
        self._body = QRectF()
        self._link_rect: QRectF | None = None
        self.text = CardText(self)
        text_document = self.text.document()
        if text_document is not None:
            text_document.contentsChanged.connect(self._text_changed)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setZValue(1)
        self.setPos(card.x, card.y)
        self.text.setPlainText(card.text)
        self.refresh()

    # Layout
    def refresh(self) -> None:
        """Lay out again after the text, link or theme changed."""
        self.picture = self.map_scene.picture_for(self.card.link)
        self._layout()

    def _text_changed(self) -> None:
        if self.text.editing:
            self._layout()

    def _layout(self) -> None:
        self.prepareGeometryChange()
        text = self.text
        text.setTextWidth(-1)
        natural = text.boundingRect().width()
        column = min(TEXT_MAX_WIDTH, max(CARD_MIN_WIDTH - 2 * PADDING, natural))
        if self.picture is not None:
            column = max(column, self.picture.width() / self.picture.devicePixelRatio())
        text.setTextWidth(column)
        document = text.document()
        if document is not None:
            option = QTextOption(document.defaultTextOption())
            option.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
            document.setDefaultTextOption(option)
        text_height = text.boundingRect().height()
        if not self.card.text and not text.editing and self.picture is not None:
            text_height = 0.0  # a picture on its own needs no empty line
        height = PADDING
        picture_height = 0.0
        if self.picture is not None:
            picture_height = self.picture.height() / self.picture.devicePixelRatio()
            height += picture_height + (6 if text_height else 0)
        height += text_height
        if self.card.link:
            height += LINK_HEIGHT
        height += PADDING
        width = column + 2 * PADDING
        self._body = QRectF(-width / 2, -height / 2, width, height)
        top = self._body.top() + PADDING
        if self.picture is not None:
            top += picture_height + (6 if text_height else 0)
        text.setPos(-column / 2, top)
        text.setVisible(bool(text_height))
        if self.card.link:
            self._link_rect = QRectF(
                self._body.left() + 4, self._body.bottom() - PADDING - LINK_HEIGHT + 2,
                width - 8, LINK_HEIGHT,
            )  # fmt: skip
        else:
            self._link_rect = None
        for line in self.lines:
            line.update_path()
        self.update()

    def body(self) -> QRectF:
        return QRectF(self._body)

    def scene_body(self) -> QRectF:
        return self.mapRectToScene(self._body)

    def boundingRect(self) -> QRectF:
        reach = CONNECTOR_GAP + CONNECTOR_RADIUS + 3
        return self._body.adjusted(-reach, -reach, reach, reach)

    def connectors(self) -> list[QPointF]:
        r, gap = self._body, CONNECTOR_GAP
        return [
            QPointF(0, r.top() - gap),
            QPointF(r.right() + gap, 0),
            QPointF(0, r.bottom() + gap),
            QPointF(r.left() - gap, 0),
        ]

    def connector_at(self, local: QPointF) -> bool:
        if not (self.hovered or self.isSelected()) or self.text.editing:
            return False
        reach = CONNECTOR_RADIUS + 5
        return any((local - point).manhattanLength() <= reach * 1.4 for point in self.connectors())

    def on_link(self, local: QPointF) -> bool:
        return self._link_rect is not None and self._link_rect.contains(local)

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRoundedRect(self._body, RADIUS, RADIUS)
        if self.hovered or self.isSelected():
            for point in self.connectors():
                path.addEllipse(point, CONNECTOR_RADIUS + 5, CONNECTOR_RADIUS + 5)
        return path

    # Painting
    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None:
            return
        theme = self.map_scene.theme
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        fill, border = card_colors(theme, self.card.color)
        accent = QColor(theme.accent)
        if self.target:
            pen = QPen(accent, 3)
        elif self.isSelected():
            pen = QPen(accent, 2)
        else:
            pen = QPen(border, 1.4 if self.card.color != "default" else 1.0)
        painter.setPen(pen)
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(self._body, RADIUS, RADIUS)
        if self.picture is not None:
            size = self.picture.deviceIndependentSize()
            at = QPointF(-size.width() / 2, self._body.top() + PADDING)
            painter.drawPixmap(at, self.picture)
        self.text.setDefaultTextColor(QColor(theme.text))
        if self._link_rect is not None:
            self._paint_link(painter, theme)
        if (self.hovered or self.isSelected()) and not self.text.editing:
            painter.setPen(QPen(QColor(theme.editor_bg), 1.5))
            painter.setBrush(accent)
            for point in self.connectors():
                painter.drawEllipse(point, CONNECTOR_RADIUS, CONNECTOR_RADIUS)

    def _paint_link(self, painter: QPainter, theme: Theme) -> None:
        assert self._link_rect is not None
        link = self.card.link
        missing = self.map_scene.link_missing(link)
        if missing:
            icon, color = "circle-x", theme.error
        elif mm.is_web_link(link):
            icon, color = "link", theme.accent
        elif mm.is_image(link):
            icon, color = "image", theme.accent
        else:
            icon, color = "file-text", theme.accent
        rect = self._link_rect
        font = QFont(ui_font())
        font.setPointSizeF(font.pointSizeF() - 1.5)
        metrics = QFontMetricsF(font)
        label = mm.link_label(link)
        room = rect.width() - 20
        label = metrics.elidedText(label, Qt.TextElideMode.ElideMiddle, room)
        width = 16 + 4 + metrics.horizontalAdvance(label)
        left = rect.center().x() - width / 2
        pixmap = status_pixmap(icon, color, 14)
        painter.drawPixmap(QPointF(left, rect.center().y() - 7), pixmap)
        painter.setFont(font)
        painter.setPen(QColor(theme.error if missing else theme.text_muted))
        painter.drawText(
            QRectF(left + 18, rect.top(), width, rect.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            label,
        )

    # Editing
    def start_edit(self) -> None:
        self.prepareGeometryChange()
        self.text.start()
        self._layout()

    def finish_edit(self, keep: bool) -> None:
        if not self.text.editing:
            return
        original = self.text.original
        self.text.stop()
        new = self.text.toPlainText().strip() if keep else original
        if not keep:
            self.text.setPlainText(original)
        self.map_scene.card_edited(self, new)

    # Events
    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            pos = self.pos()
            self.card.x, self.card.y = pos.x(), pos.y()
            for line in self.lines:
                line.update_path()
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.prepareGeometryChange()
            self.setZValue(2 if self.isSelected() else 1)  # selected ideas on top
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        self.prepareGeometryChange()
        self.hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        if event is not None:
            if self.text.editing and self._body.contains(event.pos()):
                cursor = Qt.CursorShape.IBeamCursor
            elif self.connector_at(event.pos()):
                cursor = Qt.CursorShape.CrossCursor
            elif self.on_link(event.pos()):
                cursor = Qt.CursorShape.PointingHandCursor
            else:
                cursor = Qt.CursorShape.SizeAllCursor
            self.setCursor(cursor)
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        self.prepareGeometryChange()
        self.hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        scene = self.map_scene
        if event.button() == Qt.MouseButton.LeftButton and not self.text.editing:
            if self.connector_at(event.pos()):
                scene.start_link(self, event.scenePos())
                event.accept()
                return
            control = event.modifiers() & Qt.KeyboardModifier.ControlModifier
            if self.on_link(event.pos()) or (control and self.card.link):
                scene.open_requested.emit(self.card.link)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if self.map_scene.linking is not None:
            self.map_scene.drag_link(event.scenePos())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if self.map_scene.linking is not None:
            self.map_scene.finish_link(event.scenePos())
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is not None and self.on_link(event.pos()):
            return
        if not self.text.editing:
            self.map_scene.edit_card(self)


class LineItem(QGraphicsPathItem):
    """A connection between two ideas: no direction, just "these belong together"."""

    def __init__(self, line: mm.Line, source: CardItem, target: CardItem) -> None:
        super().__init__()
        self.line = line
        self.source = source
        self.target = target
        source.lines.append(self)
        target.lines.append(self)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(0)
        self.update_path()

    def update_path(self) -> None:
        self.setPath(connection(self.source.scene_body(), self.target.scene_body()))

    def shape(self) -> QPainterPath:
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        return stroker.createStroke(self.path())

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None:
            return
        theme = self.source.map_scene.theme
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isSelected():
            color, width = QColor(theme.accent), 3.0
        else:
            colored = next(
                (c.card.color for c in (self.source, self.target) if c.card.color in PALETTE),
                "",
            )
            color = card_colors(theme, colored)[1] if colored else QColor(theme.border_strong)
            width = 2.0
        pen = QPen(color, width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())


def connection(source: QRectF, target: QRectF) -> QPainterPath:
    """A soft S-curve between two ideas. It leaves and enters from the sides,
    unless the ideas sit above each other; then from the top or bottom."""
    a, b = source.center(), target.center()
    dx, dy = b.x() - a.x(), b.y() - a.y()
    horizontal = abs(dx) >= max(source.width(), target.width()) / 2 or abs(dy) < 1
    if horizontal:
        sign = 1.0 if dx >= 0 else -1.0
        start = QPointF(a.x() + sign * source.width() / 2, a.y())
        end = QPointF(b.x() - sign * target.width() / 2, b.y())
        middle = (end.x() - start.x()) / 2
        c1, c2 = QPointF(start.x() + middle, start.y()), QPointF(end.x() - middle, end.y())
    else:
        sign = 1.0 if dy >= 0 else -1.0
        start = QPointF(a.x(), a.y() + sign * source.height() / 2)
        end = QPointF(b.x(), b.y() - sign * target.height() / 2)
        middle = (end.y() - start.y()) / 2
        c1, c2 = QPointF(start.x(), start.y() + middle), QPointF(end.x(), end.y() - middle)
    path = QPainterPath(start)
    path.cubicTo(c1, c2, end)
    return path


class LinkPreview(QGraphicsPathItem):
    """The dashed line while a connection is being dragged."""

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        pen = QPen(QColor(theme.accent), 2, Qt.PenStyle.DashLine)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)
        self.setZValue(3)


# The scene -----------------------------------------------------------------------------


class MapScene(QGraphicsScene):
    """The ideas and their connections. ``changed`` carries the new file text."""

    changed = pyqtSignal(str)
    open_requested = pyqtSignal(str)  # a card's link
    edit_requested = pyqtSignal(object)  # a CardItem to edit in place

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.map = mm.MindMap()
        self.path: Path | None = None
        self.cards: dict[str, CardItem] = {}
        self.linking: CardItem | None = None
        self._preview: LinkPreview | None = None
        self._target: CardItem | None = None
        self._saved = mm.dump(self.map)
        self._pictures: dict[tuple[str, float], QPixmap | None] = {}
        self.setSceneRect(-CANVAS, -CANVAS, 2 * CANVAS, 2 * CANVAS)
        self.setBackgroundBrush(QColor(theme.editor_bg))

    # Loading
    def load(self, mind_map: mm.MindMap, path: Path | None) -> None:
        selected = {i.card.id for i in self.selectedItems() if isinstance(i, CardItem)}
        self.linking = None
        self._preview = None
        self._target = None
        self.clear()
        self.cards.clear()
        self.map = mind_map
        self.path = path
        for card in mind_map.cards:
            self._add_card_item(card)
        for line in mind_map.lines:
            self._add_line_item(line)
        for card_id in selected:
            if card_id in self.cards:
                self.cards[card_id].setSelected(True)
        self._saved = mm.dump(mind_map)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.setBackgroundBrush(QColor(theme.editor_bg))
        self.update()

    def _add_card_item(self, card: mm.Card) -> CardItem:
        item = CardItem(card, self)
        self.addItem(item)
        self.cards[card.id] = item
        return item

    def _add_line_item(self, line: mm.Line) -> LineItem | None:
        source, target = self.cards.get(line.source), self.cards.get(line.target)
        if source is None or target is None:
            return None
        item = LineItem(line, source, target)
        self.addItem(item)
        return item

    def drawBackground(self, painter: QPainter | None, rect: QRectF) -> None:
        super().drawBackground(painter, rect)
        if painter is None:
            return
        painter.setPen(QPen(QColor(self.theme.border), 1.6))
        left = int(rect.left()) // GRID * GRID
        top = int(rect.top()) // GRID * GRID
        if rect.width() / GRID * rect.height() / GRID > 40_000:
            return  # zoomed far out: the dots would only be noise
        points = [
            QPointF(x, y)
            for x in range(left, int(rect.right()) + GRID, GRID)
            for y in range(top, int(rect.bottom()) + GRID, GRID)
        ]
        painter.drawPoints(QPolygonF(points))

    # Links and pictures
    def link_path(self, link: str) -> Path | None:
        return mm.resolve_link(link, self.path)

    def link_missing(self, link: str) -> bool:
        path = self.link_path(link)
        return path is not None and not path.exists()

    def picture_for(self, link: str) -> QPixmap | None:
        if not link or not mm.is_image(link):
            return None
        path = self.link_path(link)
        try:
            stamp = path.stat().st_mtime if path is not None else -1.0
        except OSError:
            return None
        if path is None:
            return None
        key = (str(path), stamp)
        if key not in self._pictures:
            self._pictures[key] = _thumbnail(path)
        return self._pictures[key]

    # Undo steps: every finished change becomes the new file text
    def commit(self) -> None:
        text = mm.dump(self.map)
        if text != self._saved:
            self._saved = text
            self.changed.emit(text)

    # Editing
    def add_card(
        self, at: QPointF, text: str = "", link: str = "", commit: bool = True
    ) -> CardItem:
        card = mm.Card(self.map.new_id(), at.x(), at.y(), text, "default", link)
        self.map.cards.append(card)
        item = self._add_card_item(card)
        self.clearSelection()
        item.setSelected(True)
        if commit:
            self.commit()
        return item

    def connect_cards(self, source: CardItem, target: CardItem) -> None:
        pair = {source.card.id, target.card.id}
        if source is target or any({ln.source, ln.target} == pair for ln in self.map.lines):
            return
        line = mm.Line(source.card.id, target.card.id)
        self.map.lines.append(line)
        self._add_line_item(line)

    def add_child(self, parent: CardItem) -> CardItem:
        """A new idea connected to ``parent``, beside it and below its other children."""
        center = parent.scene_body().center()
        neighbours = [
            other
            for line in parent.lines
            for other in (line.source, line.target)
            if other is not parent
        ]
        # Grow away from the idea this one hangs from; a root grows to the right.
        parents = [line.source for line in parent.lines if line.target is parent]
        direction = -1.0 if parents and parents[0].pos().x() > center.x() else 1.0
        side = [n for n in neighbours if (n.pos().x() - center.x()) * direction > 0]
        x = center.x() + direction * (parent.body().width() / 2 + CHILD_GAP + CARD_MIN_WIDTH / 2)
        if side:
            lowest = max(side, key=lambda n: n.scene_body().bottom())
            y = lowest.scene_body().bottom() + STACK_GAP + 20
            x = lowest.pos().x()
        else:
            y = center.y()
        while any(  # not on top of an idea that is already there
            item.scene_body().intersects(QRectF(x - CARD_MIN_WIDTH / 2, y - 20, CARD_MIN_WIDTH, 40))
            for item in self.cards.values()
        ):
            y += 40 + STACK_GAP
        child = self.add_card(QPointF(x, y), commit=False)
        child.is_new = True
        self.connect_cards(parent, child)
        return child

    def edit_card(self, item: CardItem) -> None:
        self.clearSelection()
        item.setSelected(True)
        self.edit_requested.emit(item)
        item.start_edit()

    def card_edited(self, item: CardItem, text: str) -> None:
        if sip.isdeleted(item) or item.scene() is not self:
            return
        if not text and not item.card.link and item.is_new:
            self._remove_card(item)  # a new idea left empty: never mind
            self.commit()
            return
        item.is_new = False
        item.card.text = text
        item.text.setPlainText(text)
        item.refresh()
        self.commit()

    def set_color(self, color: str) -> None:
        for item in self.selected_cards():
            item.card.color = color
            item.update()
            for line in item.lines:
                line.update()
        self.commit()

    def set_link(self, item: CardItem, link: str) -> None:
        item.card.link = link
        item.refresh()
        self.commit()

    def selected_cards(self) -> list[CardItem]:
        """The selected ideas, in the map's order."""
        return [item for item in self.cards.values() if item.isSelected()]

    def delete_selected(self) -> None:
        for item in list(self.selectedItems()):
            if isinstance(item, CardItem) and item.scene() is self:
                self._remove_card(item)
            elif isinstance(item, LineItem) and item.scene() is self:
                self._remove_line(item)
        self.commit()

    def _remove_card(self, item: CardItem) -> None:
        for line in list(item.lines):
            self._remove_line(line)
        if item.card in self.map.cards:
            self.map.cards.remove(item.card)
        self.cards.pop(item.card.id, None)
        self.removeItem(item)

    def _remove_line(self, item: LineItem) -> None:
        if item.line in self.map.lines:
            self.map.lines.remove(item.line)
        for end in (item.source, item.target):
            if item in end.lines:
                end.lines.remove(item)
        if item.scene() is self:
            self.removeItem(item)

    def nudge(self, dx: float, dy: float) -> None:
        for item in self.selected_cards():
            item.setPos(item.pos() + QPointF(dx, dy))
        self.commit()

    # Connecting by dragging a dot
    def card_at(self, at: QPointF, other_than: CardItem | None = None) -> CardItem | None:
        for item in self.items(at):
            if (
                isinstance(item, CardItem)
                and item is not other_than
                and item.scene_body().adjusted(-8, -8, 8, 8).contains(at)
            ):
                return item
        return None

    def start_link(self, source: CardItem, at: QPointF) -> None:
        self.linking = source
        self._preview = LinkPreview(self.theme)
        self.addItem(self._preview)
        self.drag_link(at)

    def drag_link(self, at: QPointF) -> None:
        source = self.linking
        if source is None or self._preview is None:
            return
        target = self.card_at(at, other_than=source)
        if target is not self._target:
            for card in (self._target, target):
                if card is not None:
                    card.target = card is target
                    card.update()
            self._target = target
        end = target.scene_body() if target is not None else QRectF(at, at)
        self._preview.setPath(connection(source.scene_body(), end))

    def finish_link(self, at: QPointF) -> CardItem | None:
        """Connect to the idea under ``at``, or add one there (returned)."""
        source = self.linking
        self.linking = None
        if self._preview is not None:
            self.removeItem(self._preview)
            self._preview = None
        if self._target is not None:
            self._target.target = False
            self._target.update()
        self._target = None
        if source is None:
            return None
        target = self.card_at(at, other_than=source)
        if target is not None:
            self.connect_cards(source, target)
            self.commit()
            return None
        if source.scene_body().adjusted(-30, -30, 30, 30).contains(at):
            return None  # dropped right next to the idea: nothing to do
        new = self.add_card(at, commit=False)
        new.is_new = True
        self.connect_cards(source, new)
        self.edit_card(new)
        return new

    # Copy and paste
    def fragment(self, items: list[CardItem]) -> str:
        """The selected ideas and the lines between them, as JSON."""
        ids = {i.card.id for i in items}
        part = mm.MindMap(
            [i.card for i in items],
            [ln for ln in self.map.lines if ln.source in ids and ln.target in ids],
        )
        return mm.dump(part)

    def paste_fragment(self, text: str, at: QPointF) -> list[CardItem]:
        try:
            part = mm.parse(text)
        except mm.MapError:
            return []
        if not part.cards:
            return []
        left = min(c.x for c in part.cards)
        top = min(c.y for c in part.cards)
        new_ids: dict[str, str] = {}
        added: list[CardItem] = []
        self.clearSelection()
        for card in part.cards:
            item = self.add_card(
                QPointF(at.x() + card.x - left, at.y() + card.y - top),
                card.text,
                card.link,
                commit=False,
            )
            item.card.color = card.color
            new_ids[card.id] = item.card.id
            added.append(item)
        for line in part.lines:
            source, target = self.cards[new_ids[line.source]], self.cards[new_ids[line.target]]
            self.connect_cards(source, target)
        for item in added:
            item.setSelected(True)
        self.commit()
        return added

    def add_stack(self, entries: list[tuple[str, str]], at: QPointF) -> list[CardItem]:
        """Ideas under each other from (text, link) pairs: a pasted list, dropped files."""
        added: list[CardItem] = []
        y = at.y()
        for text, link in entries:
            item = self.add_card(QPointF(at.x(), y), text, link, commit=False)
            item.setPos(at.x(), y + item.body().height() / 2)
            y += item.body().height() + STACK_GAP
            added.append(item)
        self.clearSelection()
        for item in added:
            item.setSelected(True)
        self.commit()
        return added


def _thumbnail(path: Path) -> QPixmap | None:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    ratio = 2.0  # sharp on Retina and when zoomed in a little
    if size.isValid() and size.width() > 0 and size.height() > 0:
        scale = min(1.0, THUMB_WIDTH * ratio / size.width(), THUMB_HEIGHT * ratio / size.height())
        reader.setScaledSize(size * scale)
    image = reader.read()
    if image.isNull():
        return None
    pixmap = QPixmap.fromImage(image)
    width, height = pixmap.width(), pixmap.height()
    pixmap.setDevicePixelRatio(max(ratio, width / THUMB_WIDTH, height / THUMB_HEIGHT, 1.0))
    return pixmap


def list_entries(text: str) -> list[str]:
    """Pasted text as ideas: one per line, without list bullets and checkboxes."""
    entries = []
    for raw in text.splitlines():
        line = raw.strip()
        for prefix in ("- [ ] ", "- [x] ", "* [ ] ", "* [x] ", "- ", "* ", "+ "):
            if line.startswith(prefix):
                line = line[len(prefix) :].strip()
                break
        if line:
            entries.append(line)
    return entries


# The view ------------------------------------------------------------------------------


_HANDLED_SHORTCUTS = (
    QKeySequence.StandardKey.Undo,
    QKeySequence.StandardKey.Redo,
    QKeySequence.StandardKey.Copy,
    QKeySequence.StandardKey.Cut,
    QKeySequence.StandardKey.Paste,
    QKeySequence.StandardKey.SelectAll,
    QKeySequence.StandardKey.Delete,
)


class MapView(QGraphicsView):
    """Panning, zooming, keys, menus, drops and paste for the map."""

    undo_requested = pyqtSignal(bool)  # True: redo

    def __init__(self, scene: MapScene, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self.setObjectName("mindMapCanvas")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAcceptDrops(True)
        self._pan_from: QPoint | None = None
        # Until the user zooms, pans or clicks, the whole map stays in view.
        self.interacted = False
        self._space = False
        # Asks the user to save first (an image needs a folder): the map's path.
        self.save_first: Callable[[], Path | None] | None = None
        viewport = self.viewport()
        if viewport is not None:
            viewport.grabGesture(Qt.GestureType.PinchGesture)

    def map_scene(self) -> MapScene:
        scene = self.scene()
        assert isinstance(scene, MapScene)
        return scene

    def editing(self) -> bool:
        focus = self.map_scene().focusItem()
        return isinstance(focus, CardText) and focus.editing

    # Zoom and pan
    def zoom_by(self, factor: float) -> None:
        self.interacted = True
        current = self.transform().m11()
        factor = max(MIN_ZOOM / current, min(MAX_ZOOM / current, factor))
        self.scale(factor, factor)

    def zoom(self) -> float:
        return self.transform().m11()

    def fit(self) -> None:
        scene = self.map_scene()
        if not scene.cards:
            self.resetTransform()
            self.centerOn(0, 0)
            return
        rect = QRectF()
        for item in scene.cards.values():
            rect = rect.united(item.scene_body())
        rect.adjust(-60, -60, 60, 60)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.zoom() > 1.0:
            self.resetTransform()
        elif self.zoom() < MIN_ZOOM:
            self.resetTransform()
            self.scale(MIN_ZOOM, MIN_ZOOM)
        self.centerOn(rect.center())

    def wheelEvent(self, event: QWheelEvent | None) -> None:
        if event is None:
            return
        self.interacted = True
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y() or event.pixelDelta().y()
            self.zoom_by(1.0015**delta)
            event.accept()
            return
        super().wheelEvent(event)

    def viewportEvent(self, event: QEvent | None) -> bool:
        if (
            isinstance(event, QNativeGestureEvent)
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            self.zoom_by(1.0 + event.value())
            return True
        return super().viewportEvent(event)

    def _pan_button(self, event: QMouseEvent) -> bool:
        middle = event.button() == Qt.MouseButton.MiddleButton
        return middle or (self._space and event.button() == Qt.MouseButton.LeftButton)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        self.interacted = True
        if self._pan_button(event):
            self._pan_from = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)  # type: ignore[union-attr]
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if self._pan_from is not None:
            now = event.position().toPoint()
            delta = now - self._pan_from
            self._pan_from = now
            horizontal, vertical = self.horizontalScrollBar(), self.verticalScrollBar()
            if horizontal is not None and vertical is not None:
                horizontal.setValue(horizontal.value() - delta.x())
                vertical.setValue(vertical.value() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if self._pan_from is not None:
            self._pan_from = None
            self.viewport().unsetCursor()  # type: ignore[union-attr]
            event.accept()
            return
        super().mouseReleaseEvent(event)
        self.map_scene().commit()  # a move becomes one undo step

    def mouseDoubleClickEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if self.itemAt(event.position().toPoint()) is None:
            self.add_idea(self.mapToScene(event.position().toPoint()))
            return
        super().mouseDoubleClickEvent(event)

    def add_idea(self, at: QPointF) -> CardItem:
        scene = self.map_scene()
        item = scene.add_card(at, commit=False)
        item.is_new = True
        scene.edit_card(item)
        return item

    # Keys
    def event(self, event: QEvent | None) -> bool:
        if (
            event is not None
            and event.type() == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and (self.editing() or any(event.matches(k) for k in _HANDLED_SHORTCUTS))
        ):
            event.accept()  # these keys work on the map, not through the menus
            return True
        return super().event(event)

    def focusNextPrevChild(self, next: bool) -> bool:
        return False  # Tab adds a connected idea instead of moving the focus

    def keyReleaseEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
        super().keyReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        if self.editing():
            super().keyPressEvent(event)
            return
        scene = self.map_scene()
        cards = scene.selected_cards()
        single = cards[0] if len(cards) == 1 else None
        key = event.key()
        if event.matches(QKeySequence.StandardKey.Undo):
            self.undo_requested.emit(False)
        elif event.matches(QKeySequence.StandardKey.Redo):
            self.undo_requested.emit(True)
        elif event.matches(QKeySequence.StandardKey.Copy):
            self.copy()
        elif event.matches(QKeySequence.StandardKey.Cut):
            self.copy()
            scene.delete_selected()
        elif event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
        elif event.matches(QKeySequence.StandardKey.SelectAll):
            for item in scene.cards.values():
                item.setSelected(True)
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            scene.delete_selected()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2) and single:
            scene.edit_card(single)
        elif key == Qt.Key.Key_Tab and single:
            scene.edit_card(scene.add_child(single))
        elif key == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = True
        elif (
            Qt.Key.Key_1 <= key <= Qt.Key.Key_6
            and cards
            and not event.modifiers()
            & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)
        ):
            scene.set_color(mm.COLORS[key - Qt.Key.Key_1])
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down) and cards:
            step = 1.0 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 10.0
            dx = {Qt.Key.Key_Left: -step, Qt.Key.Key_Right: step}.get(Qt.Key(key), 0.0)
            dy = {Qt.Key.Key_Up: -step, Qt.Key.Key_Down: step}.get(Qt.Key(key), 0.0)
            scene.nudge(dx, dy)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(1.2)
        elif key == Qt.Key.Key_Minus:
            self.zoom_by(1 / 1.2)
        elif key == Qt.Key.Key_0:
            self.fit()
        elif key == Qt.Key.Key_Escape:
            scene.clearSelection()
        else:
            super().keyPressEvent(event)

    # Clipboard
    def _paste_point(self) -> QPointF:
        viewport = self.viewport()
        assert viewport is not None
        local = viewport.mapFromGlobal(QCursor.pos())
        if not viewport.rect().contains(local):
            local = viewport.rect().center()
        return self.mapToScene(local)

    def copy(self) -> None:
        scene = self.map_scene()
        cards = scene.selected_cards()
        clipboard = QGuiApplication.clipboard()
        if not cards or clipboard is None:
            return
        data = QMimeData()
        data.setData(MIME, scene.fragment(cards).encode("utf-8"))
        data.setText("\n".join(c.card.text for c in cards if c.card.text))
        clipboard.setMimeData(data)

    def paste(self) -> None:
        """Ideas copied from a map, a screenshot, files, a list or a web address."""
        clipboard = QGuiApplication.clipboard()
        data = clipboard.mimeData() if clipboard is not None else None
        if data is None:
            return
        scene = self.map_scene()
        at = self._paste_point()
        if data.hasFormat(MIME):
            scene.paste_fragment(bytes(data.data(MIME).data()).decode("utf-8"), at)
            return
        if data.hasUrls() and any(u.isLocalFile() for u in data.urls()):
            self.add_files([Path(u.toLocalFile()) for u in data.urls() if u.isLocalFile()], at)
            return
        image = image_paste.clipboard_image()
        if image is not None:
            self.add_image(image, at)
            return
        if data.hasText():
            entries = list_entries(data.text())
            scene.add_stack([("", e) if mm.is_web_link(e) else (e, "") for e in entries[:200]], at)

    def add_image(self, image: QImage, at: QPointF) -> CardItem | None:
        scene = self.map_scene()
        if scene.path is None and self.save_first is not None:
            scene.path = self.save_first()
        if scene.path is None:
            self._notice(tr("Save the mind map first, so Forge knows where to put the image."))
            return None
        saved = image_paste.save_image(scene.path, image)
        if saved is None:
            self._notice(tr("Could not save the image in {folder}.", folder=str(scene.path.parent)))
            return None
        added = scene.add_stack([("", mm.link_for(saved, scene.path))], at)
        return added[0] if added else None

    def add_files(self, paths: list[Path], at: QPointF) -> list[CardItem]:
        scene = self.map_scene()
        entries = [
            ("" if mm.is_image(p.name) else p.stem, mm.link_for(p, scene.path)) for p in paths
        ]
        return scene.add_stack(entries, at)

    def _notice(self, text: str) -> None:
        QToolTip.showText(QCursor.pos(), text, self)

    # Drops
    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is not None and self._dropped_paths(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent | None) -> None:
        if event is not None and self._dropped_paths(event.mimeData()):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent | None) -> None:
        if event is None:
            return
        paths = self._dropped_paths(event.mimeData())
        if not paths:
            super().dropEvent(event)
            return
        self.add_files(paths, self.mapToScene(event.position().toPoint()))
        event.acceptProposedAction()

    @staticmethod
    def _dropped_paths(data: QMimeData | None) -> list[Path]:
        if data is None or not data.hasUrls():
            return []
        return [Path(u.toLocalFile()) for u in data.urls() if u.isLocalFile()]

    # Menus
    def contextMenuEvent(self, event: QContextMenuEvent | None) -> None:
        if event is None or self.editing():
            return
        scene = self.map_scene()
        at = self.mapToScene(event.pos())
        item = self.itemAt(event.pos())
        while item is not None and not isinstance(item, CardItem | LineItem):
            item = item.parentItem()
        menu = QMenu(self)
        if isinstance(item, CardItem):
            if not item.isSelected():
                scene.clearSelection()
                item.setSelected(True)
            self._card_menu(menu, item)
        elif isinstance(item, LineItem):
            scene.clearSelection()
            item.setSelected(True)
            menu.addAction(tr("Remove Connection"), scene.delete_selected)
        else:
            menu.addAction(tr("New Idea"), lambda: self.add_idea(at))
            menu.addAction(tr("Paste"), self.paste)
            menu.addSeparator()
            menu.addAction(tr("Fit to Window"), self.fit)
        menu.exec(event.globalPos())

    def _card_menu(self, menu: QMenu, item: CardItem) -> None:
        scene = self.map_scene()
        multiple = len(scene.selected_cards()) > 1
        if not multiple:
            menu.addAction(tr("Edit Text"), lambda: scene.edit_card(item))
            menu.addAction(tr("Add Connected Idea"), lambda: scene.edit_card(scene.add_child(item)))
        colors = menu.addMenu(tr("Color"))
        assert colors is not None
        for number, (color, name) in enumerate(color_names().items(), start=1):
            action = QAction(f"{name}\t{number}", colors)
            action.setCheckable(True)
            action.setChecked(not multiple and item.card.color == color)
            action.triggered.connect(lambda _c=False, c=color: scene.set_color(c))
            colors.addAction(action)
        if not multiple:
            menu.addSeparator()
            menu.addAction(tr("Link to File..."), lambda: self.choose_file(item))
            menu.addAction(tr("Link to Web Address..."), lambda: self.choose_web_link(item))
            if item.card.link:
                menu.addAction(tr("Open Link"), lambda: scene.open_requested.emit(item.card.link))
                menu.addAction(tr("Remove Link"), lambda: scene.set_link(item, ""))
        menu.addSeparator()
        menu.addAction(tr("Copy"), self.copy)
        menu.addAction(tr("Delete"), scene.delete_selected)

    def choose_file(self, item: CardItem) -> None:
        from forge.ui import file_dialogs

        scene = self.map_scene()
        folder = scene.path.parent if scene.path is not None else Path.home()
        files = file_dialogs.get_open_files(self, tr("Link to File"), str(folder))
        if files and not sip.isdeleted(item):
            scene.set_link(item, mm.link_for(Path(files[0]), scene.path))

    def choose_web_link(self, item: CardItem) -> None:
        current = item.card.link if mm.is_web_link(item.card.link) else "https://"
        text, ok = QInputDialog.getText(
            self, tr("Link to Web Address"), tr("Web address:"), text=current
        )
        text = text.strip()
        if ok and text and not sip.isdeleted(item):
            if "://" not in text and not text.startswith("mailto:"):
                text = "https://" + text
            self.map_scene().set_link(item, text)

    # Hint on an empty map
    def paintEvent(self, event: QPaintEvent | None) -> None:
        super().paintEvent(event)
        if self.map_scene().cards:
            return
        viewport = self.viewport()
        if viewport is None:
            return
        painter = QPainter(viewport)
        painter.setPen(QColor(self.map_scene().theme.text_muted))
        painter.setFont(ui_font())
        painter.drawText(
            viewport.rect(),
            int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
            tr("Double-click anywhere to add an idea.\nDrop files or paste a screenshot here."),
        )
        painter.end()


# The document view ---------------------------------------------------------------------


class MindMapPreview(Preview):
    """The map view of a .forgemap document."""

    live = True  # refresh at once when the text changes (undo, the Text view)

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        self.map_scene = MapScene(theme)
        self.canvas = MapView(self.map_scene)
        super().__init__(self.canvas, parent)
        self.map_scene.setParent(self)
        self._written: str | None = None
        self._path: Path | None = None
        self.map_scene.changed.connect(self._changed)
        self.map_scene.open_requested.connect(self._open_link)
        self.canvas.undo_requested.connect(self.undo_requested)

    def written(self, text: str) -> None:
        """The document now holds ``text`` (as written for the map)."""
        self._written = text

    def _changed(self, text: str) -> None:
        self._written = text
        self.text_edited.emit(text)

    def show_document(self, text: str, path: Path | None) -> None:
        if text == self._written and path == self._path and self.currentWidget() is self.view:
            return
        normalized = text.replace("\r\n", "\n")
        try:
            mind_map = mm.parse(normalized)
        except mm.MapError as exc:
            self.show_message(
                tr(
                    "This mind map could not be read ({error}).\n"
                    "Switch to the Text view to fix it.",
                    error=str(exc),
                )
            )
            self._written = None
            return
        if self.canvas.editing():
            focus = self.map_scene.focusItem()
            if isinstance(focus, CardText):
                focus.stop()
        self.map_scene.load(mind_map, path)
        self._written = text
        self._path = path
        self.show_view()
        self._keep_in_view()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self._keep_in_view()

    def _keep_in_view(self) -> None:
        """The whole map is in view until the user zooms, pans or clicks."""
        if not self.canvas.interacted:
            self.canvas.fit()

    def apply_theme(self, theme: Theme) -> None:
        self.map_scene.set_theme(theme)
        for item in self.map_scene.cards.values():
            item.refresh()

    def _open_link(self, link: str) -> None:
        if mm.is_web_link(link):
            QDesktopServices.openUrl(QUrl(link))
            return
        path = self.map_scene.link_path(link)
        if path is None:
            return
        if not path.exists():
            QToolTip.showText(QCursor.pos(), tr("Not found: {path}", path=str(path)), self.canvas)
            return
        if opens_in_forge(path):
            self.open_requested.emit(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def empty_map_text() -> str:
    return mm.dump(mm.MindMap())
