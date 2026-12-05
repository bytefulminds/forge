"""Boards: named columns, rows, or both, drawn behind the cards.

A board only gives the canvas a meaning, like lanes on a whiteboard. Cards are
never part of it: they move, snap and connect exactly as without a board.
Only its headers, dividers and edges respond to the mouse; a click anywhere
else in a column goes to the map, so you select and add cards as usual.

* Drag the header row to move the board.
* Double-click a header to name the column (or row); Tab goes to the next one,
  and on the last column it adds a column.
* Drag a divider to make a column wider or a row taller; drag the bottom edge
  of a board without rows to make it taller.
* The + at the top right adds a column, the + at the bottom adds a row. A
  board has columns by default; the right-click menu switches it to rows
  only, or to both.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QTextCursor,
    QTextOption,
)
from PyQt6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsTextItem,
    QStyle,
    QStyleOptionGraphicsItem,
    QWidget,
)

from forge.core import mindmap as mm
from forge.i18n.translator import tr
from forge.ui.mindmap.items import mark_color

if TYPE_CHECKING:
    from forge.ui.mindmap.scene import MapScene

HEADER = 38.0  # the column headers
ROW_HEADER = 130.0  # the row names, left of the columns (only with rows)
GRAB = 6.0  # around dividers and edges, in screen pixels
PLUS = 20.0  # the add buttons
RADIUS = 10.0


def header_font() -> QFont:
    font = QFont(QGuiApplication.font())
    font.setPixelSize(14)
    font.setWeight(QFont.Weight.DemiBold)
    return font


class LaneEditor(QGraphicsTextItem):
    """Naming a column or row in place: Enter or Esc keeps it, Tab goes on."""

    def __init__(self, board: BoardItem, kind: str, index: int, rect: QRectF) -> None:
        super().__init__(board)
        self.board = board
        self.kind = kind  # "column" or "row"
        self.index = index
        document = self.document()
        assert document is not None
        document.setDocumentMargin(0)
        option = QTextOption(
            Qt.AlignmentFlag.AlignHCenter if kind == "column" else Qt.AlignmentFlag.AlignLeft
        )
        option.setWrapMode(QTextOption.WrapMode.NoWrap)
        document.setDefaultTextOption(option)
        self.setFont(header_font())
        self.setDefaultTextColor(QColor(board.map_scene.theme.text_muted))
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        lanes = board.board.columns if kind == "column" else board.board.rows
        self.setPlainText(lanes[index].title)
        self.setTextWidth(rect.width() - 16)
        height = QFontMetricsF(header_font()).height()
        self.setPos(rect.left() + 8, rect.top() + (min(rect.height(), HEADER) - height) / 2)
        self.setZValue(3)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        cursor = self.textCursor()
        cursor.select(QTextCursor.SelectionType.Document)
        self.setTextCursor(cursor)
        document.contentsChanged.connect(self._changed)

    def _changed(self) -> None:
        """Names are one line; a tab (macOS can type it) goes to the next name."""
        text = self.toPlainText()
        if "\t" in text or "\n" in text:
            self.setPlainText(text.replace("\t", "").replace("\n", " ").strip())
            if "\t" in text:
                QTimer.singleShot(0, self._next)

    def _next(self) -> None:
        if self.board.editor is self:
            self.board.name_next()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            self.board.finish_naming()
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.board.name_next(backwards=key == Qt.Key.Key_Backtab)
        else:
            super().keyPressEvent(event)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if option is not None:
            option.state &= ~(QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_Selected)
        super().paint(painter, option, widget)

    def focusOutEvent(self, event: QFocusEvent | None) -> None:
        super().focusOutEvent(event)
        reason = event.reason() if event is not None else None
        if reason not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.board.finish_naming()


class BoardItem(QGraphicsObject):
    def __init__(self, board: mm.Board, scene: MapScene) -> None:
        super().__init__()
        self.board = board
        self.map_scene = scene
        self.editor: LaneEditor | None = None
        self.hovered = False
        self.current: tuple[str, int] | None = None  # the name picked last (for colors)
        self._drag: tuple[str, int, float, float] | None = None  # what, index, start, size
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setZValue(-10)  # behind lines and cards
        self.setPos(board.x, board.y)

    # Geometry (local: the top left of the board is 0, 0)
    def left(self) -> float:
        """Where the columns start: after the row names, when there are rows."""
        return ROW_HEADER if self.board.rows else 0.0

    def top(self) -> float:
        """Where the rows start: under the column names, when there are columns."""
        return HEADER if self.board.columns else 0.0

    def body_height(self) -> float:
        rows = self.board.rows
        return sum(r.size for r in rows) if rows else self.board.height

    def body_width(self) -> float:
        columns = self.board.columns
        return sum(c.size for c in columns) if columns else self.board.width

    def layout(self) -> str:
        """ "columns" (the default), "rows" or "grid"."""
        if self.board.columns and self.board.rows:
            return "grid"
        return "columns" if self.board.columns else "rows"

    def frame(self) -> QRectF:
        return QRectF(0, 0, self.left() + self.body_width(), self.top() + self.body_height())

    def column_rect(self, index: int) -> QRectF:
        x = self.left() + sum(c.size for c in self.board.columns[:index])
        return QRectF(x, 0, self.board.columns[index].size, HEADER)

    def row_rect(self, index: int) -> QRectF:
        y = self.top() + sum(r.size for r in self.board.rows[:index])
        return QRectF(0, y, ROW_HEADER, self.board.rows[index].size)

    def grab(self) -> float:
        return GRAB / max(0.05, self.map_scene.zoom)

    def add_column_rect(self) -> QRectF:
        frame = self.frame()
        return QRectF(frame.right() + 6, (HEADER - PLUS) / 2, PLUS, PLUS)  # also rows only

    def add_row_rect(self) -> QRectF:
        frame = self.frame()
        return QRectF((self.left() or ROW_HEADER) / 2 - PLUS / 2, frame.bottom() + 6, PLUS, PLUS)

    def boundingRect(self) -> QRectF:
        reach = self.grab() + 4
        return self.frame().adjusted(-reach, -reach, PLUS + 12 + reach, PLUS + 12 + reach)

    def shape(self) -> QPainterPath:
        """Only the headers, dividers, edges and buttons: the rest of the board
        belongs to the map (selecting, adding cards)."""
        frame, grab = self.frame(), self.grab()
        path = QPainterPath()
        path.addRect(QRectF(0, 0, frame.width(), self.top()))
        if self.board.rows:
            path.addRect(QRectF(0, self.top(), ROW_HEADER, self.body_height()))
        if not self.board.columns:  # rows only: the right edge sets the width
            path.addRect(QRectF(frame.right() - grab, 0, 2 * grab, frame.height()))
        for x in self._column_edges():
            path.addRect(QRectF(x - grab, 0, 2 * grab, frame.height()))
        for y in self._row_edges():
            path.addRect(QRectF(0, y - grab, frame.width(), 2 * grab))
        path.addRect(QRectF(0, frame.bottom() - grab, frame.width(), 2 * grab))
        path.addRect(self.add_column_rect())
        path.addRect(self.add_row_rect())
        return path

    def _column_edges(self) -> list[float]:
        """The right edge of each column."""
        edges, x = [], self.left()
        for column in self.board.columns:
            x += column.size
            edges.append(x)
        return edges

    def _row_edges(self) -> list[float]:
        edges, y = [], self.top()
        for row in self.board.rows:
            y += row.size
            edges.append(y)
        return edges

    def part_at(self, at: QPointF) -> tuple[str, int]:
        """What is under ``at``: ("add-column"|"add-row"|"column-edge"|"row-edge"|
        "bottom"|"column"|"row"|"", index)."""
        grab = self.grab()
        if self.add_column_rect().contains(at):
            return "add-column", -1
        if self.add_row_rect().contains(at):
            return "add-row", -1
        for index, x in enumerate(self._column_edges()):
            if abs(at.x() - x) <= grab and 0 <= at.y() <= self.frame().bottom():
                return "column-edge", index
        for index, y in enumerate(self._row_edges()):
            if abs(at.y() - y) <= grab:
                return "row-edge", index
        if not self.board.rows and abs(at.y() - self.frame().bottom()) <= grab:
            return "bottom", -1
        if not self.board.columns and abs(at.x() - self.frame().right()) <= grab:
            return "right", -1
        if self.board.columns and 0 <= at.y() <= HEADER:
            for index in range(len(self.board.columns)):
                if self.column_rect(index).contains(at):
                    return "column", index
            return "header", -1
        if self.board.rows and at.x() <= ROW_HEADER and at.y() >= self.top():
            for index in range(len(self.board.rows)):
                if self.row_rect(index).contains(at):
                    return "row", index
        return "", -1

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
        frame = self.frame()
        line = QColor(theme.border_strong)
        band = QColor(theme.border)
        band.setAlphaF(0.35)
        selected = self.isSelected()
        # The name bands (column names on top, row names on the left) are the
        # only filled parts; the columns themselves stay neutral.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(band)
        rounded = QPainterPath()
        rounded.addRoundedRect(frame, RADIUS, RADIUS)
        bands = QPainterPath()
        bands.addRect(QRectF(0, 0, frame.width(), self.top()))
        if self.board.rows:
            bands.addRect(QRectF(0, self.top(), ROW_HEADER, self.body_height()))
        painter.drawPath(rounded.intersected(bands))
        for rect, shade in self._tinted():  # a lane's color tints its name cell
            tint = QColor(shade)
            tint.setAlphaF(0.24)
            painter.setBrush(tint)
            area = QPainterPath()
            area.addRect(rect)
            painter.drawPath(rounded.intersected(area))
        # Outline and dividers.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme.accent) if selected else line, 1.5 if selected else 1))
        painter.drawRoundedRect(frame, RADIUS, RADIUS)
        painter.setPen(QPen(line, 1))
        if self.board.columns:
            painter.drawLine(QPointF(0, HEADER), QPointF(frame.width(), HEADER))
        for x in self._column_edges()[:-1]:
            painter.drawLine(QPointF(x, 0), QPointF(x, frame.bottom()))
        if self.board.rows:
            painter.drawLine(QPointF(ROW_HEADER, 0), QPointF(ROW_HEADER, frame.bottom()))
            for y in self._row_edges()[:-1]:
                painter.drawLine(QPointF(0, y), QPointF(frame.width(), y))
        for index, column in enumerate(self.board.columns):  # the color, as a bar
            mark = mark_color(theme, column.color)
            if mark is not None:
                rect = self.column_rect(index)
                painter.setPen(QPen(mark, 2.5))
                y = HEADER - 1.25
                painter.drawLine(QPointF(rect.left() + 1, y), QPointF(rect.right() - 1, y))
        for index, row in enumerate(self.board.rows):
            mark = mark_color(theme, row.color)
            if mark is not None:
                rect = self.row_rect(index)
                painter.setPen(QPen(mark, 2.5))
                x = ROW_HEADER - 1.25
                painter.drawLine(QPointF(x, rect.top() + 1), QPointF(x, rect.bottom() - 1))
        if selected and self.current is not None:  # the name the colors go to
            picked = self.cell(*self.current)
            if picked is not None:
                painter.setPen(QPen(QColor(theme.accent), 1.5))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(picked.adjusted(3, 3, -3, -3), 4, 4)
        # Names.
        font = header_font()
        painter.setFont(font)
        for index, column in enumerate(self.board.columns):
            if self._editing("column", index):
                continue
            self._paint_name(painter, column.title, self.column_rect(index), True)
        for index, row in enumerate(self.board.rows):
            if self._editing("row", index):
                continue
            rect = self.row_rect(index)
            name_rect = QRectF(rect.left(), rect.top(), ROW_HEADER, HEADER)
            self._paint_name(painter, row.title, name_rect, False)
        if self.hovered or selected:
            self._paint_plus(painter, self.add_column_rect())
            self._paint_plus(painter, self.add_row_rect())

    def cell(self, kind: str, index: int) -> QRectF | None:
        """The name cell of a column (in the header) or row (on the left)."""
        lanes = self.board.columns if kind == "column" else self.board.rows
        if not 0 <= index < len(lanes):
            return None
        return self.column_rect(index) if kind == "column" else self.row_rect(index)

    def _tinted(self) -> list[tuple[QRectF, QColor]]:
        theme = self.map_scene.theme
        cells = []
        for kind, lanes in (("column", self.board.columns), ("row", self.board.rows)):
            for index, lane in enumerate(lanes):
                mark = mark_color(theme, lane.color)
                cell = self.cell(kind, index)
                if mark is not None and cell is not None:
                    cells.append((cell, mark))
        return cells

    def current_lane(self) -> mm.Lane | None:
        if self.current is None:
            return None
        kind, index = self.current
        lanes = self.board.columns if kind == "column" else self.board.rows
        return lanes[index] if 0 <= index < len(lanes) else None

    def set_color(self, color: str) -> bool:
        """Color the current name's lane; False when no name was picked."""
        lane = self.current_lane()
        if lane is None:
            return False
        lane.color = "" if color == "default" else color
        self.update()
        return True

    def _editing(self, kind: str, index: int) -> bool:
        editor = self.editor
        return editor is not None and editor.kind == kind and editor.index == index

    def _paint_name(self, painter: QPainter, title: str, rect: QRectF, centered: bool) -> None:
        theme = self.map_scene.theme
        text = title or tr("Name")
        # Names in a quiet tint, a step brighter than the placeholder.
        color = QColor(theme.text_muted if title else theme.text_disabled)
        painter.setPen(color)
        metrics = QFontMetricsF(painter.font())
        inner = rect.adjusted(10, 0, -10, 0)
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, inner.width())
        align = Qt.AlignmentFlag.AlignHCenter if centered else Qt.AlignmentFlag.AlignLeft
        painter.drawText(inner, int(align | Qt.AlignmentFlag.AlignVCenter), shown)

    def _paint_plus(self, painter: QPainter, rect: QRectF) -> None:
        theme = self.map_scene.theme
        painter.setPen(QPen(QColor(theme.border_strong), 1))
        painter.setBrush(QColor(theme.elevated_bg))
        painter.drawEllipse(rect)
        pen = QPen(QColor(theme.text_muted), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        c = rect.center()
        painter.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
        painter.drawLine(QPointF(c.x(), c.y() - 5), QPointF(c.x(), c.y() + 5))

    # Naming
    def name(self, kind: str, index: int) -> None:
        self.finish_naming()
        lanes = self.board.columns if kind == "column" else self.board.rows
        if not 0 <= index < len(lanes):
            return
        rect = self.column_rect(index) if kind == "column" else self.row_rect(index)
        if kind == "row":
            rect = QRectF(rect.left(), rect.top(), ROW_HEADER, HEADER)
        self.current = (kind, index)
        self.editor = LaneEditor(self, kind, index, rect)
        self.update()
        self.map_scene.editing_changed.emit(True)

    def finish_naming(self, commit: bool = True) -> tuple[str, int] | None:
        editor = self.editor
        if editor is None:
            return None
        self.editor = None
        lanes = self.board.columns if editor.kind == "column" else self.board.rows
        if 0 <= editor.index < len(lanes):
            lanes[editor.index].title = editor.toPlainText().strip()
        place = (editor.kind, editor.index)
        editor.setParentItem(None)
        if editor.scene() is not None:
            editor.scene().removeItem(editor)  # type: ignore[union-attr]
        editor.deleteLater()
        self.update()
        self.map_scene.editing_changed.emit(False)
        if commit:
            self.map_scene.commit()
        return place

    def name_next(self, backwards: bool = False) -> None:
        place = self.finish_naming(commit=False)
        if place is None:
            return
        kind, index = place
        lanes = self.board.columns if kind == "column" else self.board.rows
        index += -1 if backwards else 1
        if index >= len(lanes) and (kind == "column" or not self.board.columns):
            self.add_lane(kind)
        if 0 <= index < len(lanes):
            self.name(kind, index)
        self.map_scene.commit()

    # Changes
    def add_lane(self, kind: str) -> None:
        """A lane at the end, without naming it (Tab names it next)."""
        self.prepareGeometryChange()
        if kind == "column":
            width = self.board.columns[-1].size if self.board.columns else self.board.width
            self.board.columns.append(mm.Lane("", width))
        else:
            height = self.board.rows[-1].size if self.board.rows else self.board.height
            self.board.rows.append(mm.Lane("", height))

    def set_layout(self, layout: str) -> None:
        """Columns, rows or both. Switching between columns and rows keeps the
        names (the columns become the rows, and back)."""
        self.finish_naming(commit=False)
        board = self.board
        if layout == self.layout():
            return
        self.current = None
        self.prepareGeometryChange()
        if layout == "rows":
            if not board.rows:
                titles = [c.title for c in board.columns] or ["", ""]
                board.rows = [mm.Lane(title, 180.0) for title in titles]
            board.width = self.body_width()
            board.columns = []
        elif layout == "columns":
            if not board.columns:
                titles = [r.title for r in board.rows] or ["", ""]
                board.columns = [mm.Lane(title, 260.0) for title in titles]
            board.height = self.body_height()
            board.rows = []
        else:  # both
            if not board.columns:
                half = max(mm.LANE_MIN, board.width / 2)
                board.columns = [mm.Lane("", half), mm.Lane("", half)]
            if not board.rows:
                half = max(mm.LANE_MIN, board.height / 2)
                board.rows = [mm.Lane("", half), mm.Lane("", half)]
        self.update()
        self.map_scene.commit()

    def add_column(self, name: bool = True) -> None:
        self.prepareGeometryChange()
        if not self.board.columns:  # rows only: the open body becomes the first column
            self.board.columns.append(mm.Lane("", self.board.width))
        else:
            self.board.columns.append(mm.Lane("", self.board.columns[-1].size))
        if name:
            self.name("column", len(self.board.columns) - 1)
        self.map_scene.commit()

    def add_row(self) -> None:
        self.prepareGeometryChange()
        if not self.board.rows:  # the open body becomes the first row
            self.board.rows.append(mm.Lane("", self.board.height))
        else:
            self.board.rows.append(mm.Lane("", self.board.rows[-1].size))
        self.name("row", len(self.board.rows) - 1)
        self.map_scene.commit()

    def remove_lane(self, kind: str, index: int) -> None:
        self.finish_naming(commit=False)
        lanes = self.board.columns if kind == "column" else self.board.rows
        other = self.board.rows if kind == "column" else self.board.columns
        if len(lanes) <= 1 and not other:
            return  # a board keeps at least one column or row
        if 0 <= index < len(lanes):
            self.prepareGeometryChange()
            self.current = None
            removed = lanes.pop(index)
            if kind == "row" and not lanes:
                self.board.height = removed.size
            if kind == "column" and not lanes:
                self.board.width = removed.size
            self.update()
            self.map_scene.commit()

    # Events
    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            pos = self.pos()
            self.board.x, self.board.y = pos.x(), pos.y()
        return super().itemChange(change, value)

    def hoverEnterEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        self.hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        self.hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        if event is None:
            return
        part, _index = self.part_at(event.pos())
        cursors = {
            "column-edge": Qt.CursorShape.SplitHCursor,
            "row-edge": Qt.CursorShape.SplitVCursor,
            "bottom": Qt.CursorShape.SplitVCursor,
            "right": Qt.CursorShape.SplitHCursor,
            "add-column": Qt.CursorShape.PointingHandCursor,
            "add-row": Qt.CursorShape.PointingHandCursor,
        }
        self.setCursor(cursors.get(part, Qt.CursorShape.SizeAllCursor))

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        part, index = self.part_at(event.pos())
        if event.button() == Qt.MouseButton.LeftButton:
            if part in ("column", "row"):
                self.current = (part, index)  # colors and keys go to this name
                self.update()
            if part == "add-column":
                self.add_column()
                event.accept()
                return
            if part == "add-row":
                self.add_row()
                event.accept()
                return
            if part in ("column-edge", "row-edge", "bottom", "right"):
                if part == "column-edge":
                    size = self.board.columns[index].size
                elif part == "row-edge":
                    size = self.board.rows[index].size
                elif part == "right":
                    size = self.board.width
                else:
                    size = self.board.height
                along = event.pos().x() if part in ("column-edge", "right") else event.pos().y()
                self._drag = (part, index, along, size)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if self._drag is None:
            super().mouseMoveEvent(event)
            return
        part, index, start, size = self._drag
        along = event.pos().x() if part in ("column-edge", "right") else event.pos().y()
        new = min(mm.LANE_MAX, max(mm.LANE_MIN, round((size + along - start) / 4) * 4))
        self.prepareGeometryChange()
        if part == "column-edge":
            self.board.columns[index].size = new
        elif part == "row-edge":
            self.board.rows[index].size = new
        elif part == "right":
            self.board.width = new
        else:
            self.board.height = new
        self.update()

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if self._drag is not None:
            self._drag = None
            self.map_scene.commit()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        part, index = self.part_at(event.pos())
        if part in ("column", "row"):
            self.name(part, index)
