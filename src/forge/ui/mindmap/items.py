"""Cards, lines and the small markers on the mind map canvas.

Cards lay out their text once and paint it from then on; only the card being edited
gets a live text item. That keeps a map with hundreds of cards smooth.
"""

from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6 import sip
from PyQt6.QtCore import QPointF, QRectF, QSizeF, Qt, QTimer
from PyQt6.QtGui import (
    QAbstractTextDocumentLayout,
    QBrush,
    QColor,
    QFocusEvent,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPalette,
    QPen,
    QPixmap,
    QPolygonF,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextOption,
)
from PyQt6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsPathItem,
    QGraphicsSceneHoverEvent,
    QGraphicsSceneMouseEvent,
    QGraphicsTextItem,
    QStyle,
    QStyleOptionGraphicsItem,
    QWidget,
)

from forge.core import card_icons
from forge.core import mindmap as mm
from forge.core.card_icons import CardIcon
from forge.core.mindmap import Anchor
from forge.themes.theme import Theme
from forge.themes.tokens import MARK_COLORS
from forge.ui.icons import status_pixmap
from forge.ui.mindmap import card_icon, geometry

if TYPE_CHECKING:
    from forge.ui.mindmap.scene import MapScene

PADDING = 12.0
RADIUS = 8.0
AUTO_MIN, AUTO_MAX = 140.0, 320.0  # card width when it follows the text
ROW_GAP = 4.0
BOX = 14.0  # checkbox
BOX_GAP = 8.0
FOOTER = 20.0
PICTURE_GAP = 8.0
HANDLE = 10.0  # width handle, bottom right
GRAB_PX = 7.0  # the border zone that starts a line, in screen pixels
TASK_PREFIX = "- [ ] "
FLOW_PATTERN = [3.0, 2.5]  # dash and gap, in line widths
FLOW_LENGTH = sum(FLOW_PATTERN)


def title_font(scale: float = 1.0) -> QFont:
    font = QFont(QGuiApplication.font())
    font.setPixelSize(max(6, round(15 * scale)))
    font.setWeight(QFont.Weight.Bold)
    return font


def body_font(scale: float = 1.0) -> QFont:
    font = QFont(QGuiApplication.font())
    font.setPixelSize(max(6, round(13 * scale)))
    return font


_INLINE = re.compile(
    r"`(?P<code>[^`]+)`"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|~~(?P<strike>.+?)~~"
    r"|==(?P<mark>.+?)=="
    r"|\*(?P<italic>[^*\s](?:[^*]*?[^*\s])?)\*"
)


def plain_text(text: str) -> str:
    """``text`` without its inline marks: what a card shows."""
    return _INLINE.sub(lambda m: plain_text(next(g for g in m.groups() if g is not None)), text)


def inline_html(text: str, theme: Theme) -> str:
    """Card text with **bold**, *italic*, `code`, ~~struck~~ and ==marked==."""
    out: list[str] = []
    last = 0
    for match in _INLINE.finditer(text):
        out.append(html.escape(text[last : match.start()]))
        kind = match.lastgroup or ""
        inner = match.group(kind)
        if kind == "code":
            code_bg = QColor(theme.text_muted)
            out.append(
                f'<span style="font-family: Menlo, Consolas, monospace; '
                f'background-color: rgba({code_bg.red()},{code_bg.green()},{code_bg.blue()},0.18)">'
                f"{html.escape(inner)}</span>"
            )
        elif kind == "mark":
            mark = QColor(MARK_COLORS["yellow"][0 if theme.is_dark else 1])
            out.append(
                f'<span style="background-color: rgba({mark.red()},{mark.green()},{mark.blue()},'
                f'0.38)">{inline_html(inner, theme)}</span>'
            )
        else:
            tag = {"bold": "b", "italic": "i", "strike": "s"}[kind]
            out.append(f"<{tag}>{inline_html(inner, theme)}</{tag}>")
        last = match.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def small_font() -> QFont:
    font = QFont(QGuiApplication.font())
    font.setPixelSize(11)
    return font


def _blend(color: QColor, background: QColor, amount: float) -> QColor:
    return QColor(
        round(background.red() + (color.red() - background.red()) * amount),
        round(background.green() + (color.green() - background.green()) * amount),
        round(background.blue() + (color.blue() - background.blue()) * amount),
    )


def mark_color(theme: Theme, color: str) -> QColor | None:
    if color not in MARK_COLORS:
        return None
    return QColor(MARK_COLORS[color][0 if theme.is_dark else 1])


def card_colors(theme: Theme, color: str) -> tuple[QColor, QColor]:
    """Fill and border of a card in ``color``."""
    mark = mark_color(theme, color)
    if mark is None:
        return QColor(theme.elevated_bg), QColor(theme.border_strong)
    fill = _blend(mark, QColor(theme.editor_bg), 0.18 if theme.is_dark else 0.12)
    border = QColor(mark)
    if theme.is_dark:
        border.setAlphaF(0.75)
    else:
        border = border.darker(115)
    return fill, border


def line_color(theme: Theme, line: mm.Line, source: mm.Card, target: mm.Card) -> QColor:
    """A line's own color, else that of a colored card it connects."""
    for name in (line.color, source.color, target.color):
        mark = mark_color(theme, name)
        if mark is not None:
            return mark
    return QColor(theme.border_strong)


_ALIGN = {
    "left": Qt.AlignmentFlag.AlignLeft,
    "center": Qt.AlignmentFlag.AlignHCenter,
    "right": Qt.AlignmentFlag.AlignRight,
}


class _Rich:
    """A card's line of text, laid out once and painted from then on."""

    def __init__(self, text: str, font: QFont, width: float, align: str, theme: Theme) -> None:
        self.document = QTextDocument()
        self.document.setDocumentMargin(0)
        self.document.setDefaultFont(font)
        option = QTextOption(_ALIGN.get(align, Qt.AlignmentFlag.AlignHCenter))
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document.setDefaultTextOption(option)
        self.document.setHtml(inline_html(text, theme))
        self.document.setTextWidth(max(1.0, width))

    def size(self) -> QSizeF:
        return self.document.size()

    def ideal_width(self) -> float:
        return self.document.idealWidth()

    def draw(self, painter: QPainter, at: QPointF, color: QColor) -> None:
        layout = self.document.documentLayout()
        if layout is None:
            return
        context = QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QPalette.ColorRole.Text, color)
        painter.save()
        painter.translate(at)
        layout.draw(painter, context)
        painter.restore()


def _advance(text: str, font: QFont) -> float:
    return QFontMetricsF(font).horizontalAdvance(plain_text(text)) + 2


@dataclass
class _Text:
    at: QPointF
    text: _Rich
    font: QFont
    muted: float = 1.0  # opacity
    struck: bool = False  # a ticked checklist item


@dataclass
class _Box:
    rect: QRectF
    done: bool
    index: int  # line in the card text


# Ctrl/Cmd plus these keys format the selection while typing in a card.
_FORMAT_KEYS = {Qt.Key.Key_B: "**", Qt.Key.Key_I: "*", Qt.Key.Key_E: "`", Qt.Key.Key_H: "=="}


class CardEditor(QGraphicsTextItem):
    """The text of a card while it is edited: the raw text, title in bold.

    Enter is a new line (in a checklist: a new row; on an empty row it ends
    the list); Shift+Enter keeps the text and starts the next card."""

    def __init__(self, card: CardItem) -> None:
        super().__init__(card)
        self.card = card
        self._formatting = False
        document = self.document()
        assert document is not None
        document.setDocumentMargin(0)
        self.setFont(body_font(card.card.scale()))
        self.setDefaultTextColor(QColor(card.map_scene.theme.text))
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        self.setPlainText(card.card.text)
        block = document.firstBlock()  # each line keeps its own alignment
        while block.isValid():
            layout = QTextBlockFormat(block.blockFormat())
            layout.setAlignment(_ALIGN[card.card.align_of(block.blockNumber())])
            QTextCursor(block).setBlockFormat(layout)
            block = block.next()
        document.clearUndoRedoStacks()
        document.contentsChanged.connect(self._changed)
        self._bold_title()

    def contents(self) -> tuple[str, str]:
        """The text as it will be kept, and its lines' alignment letters."""
        document = self.document()
        lines: list[tuple[str, str]] = []
        block = document.firstBlock() if document is not None else None
        while block is not None and block.isValid():
            align = block.blockFormat().alignment()
            letter = "l" if align & Qt.AlignmentFlag.AlignLeft else "c"
            if align & Qt.AlignmentFlag.AlignRight:
                letter = "r"
            task = block.text().lstrip().startswith("- [")
            lines.append((block.text().rstrip(), "c" if task else letter))
            block = block.next()
        while lines and not lines[0][0].strip():
            lines.pop(0)
        while lines and not lines[-1][0].strip():
            lines.pop()
        text = "\n".join(line for line, _letter in lines)
        return text, "".join(letter for _line, letter in lines).rstrip("c")

    def align_selection(self, align: str) -> None:
        """Align the lines of the selection (or the caret's line)."""
        cursor = self.textCursor()
        layout = QTextBlockFormat()
        layout.setAlignment(_ALIGN[align])
        cursor.mergeBlockFormat(layout)
        self.card.relayout()  # also tells the toolbar

    def caret_align(self) -> str:
        align = self.textCursor().blockFormat().alignment()
        if align & Qt.AlignmentFlag.AlignRight:
            return "right"
        if align & Qt.AlignmentFlag.AlignLeft:
            return "left"
        return "center"

    def _changed(self) -> None:
        if self._formatting:
            return
        if "\t" in self.toPlainText():
            self._tab_typed()
            return
        self._bold_title()
        self._expand_task_shortcut()
        self.card.relayout()

    def _tab_typed(self) -> None:
        """A tab got into the text (on macOS Tab can arrive as typed text):
        take it out again and do what Tab does, a connected card."""
        document = self.document()
        if document is None:
            return
        self._formatting = True
        try:  # delete the tabs in place, so the lines keep their formats
            found = document.find("\t")
            while not found.isNull():
                found.removeSelectedText()
                found = document.find("\t")
        finally:
            self._formatting = False
        self._bold_title()
        QTimer.singleShot(0, self._connected_card)

    def _connected_card(self) -> None:
        card = self.card
        if card.editor is not self:
            return
        scene = card.map_scene
        card.finish_edit()
        if card.alive():
            scene.edit_card(scene.add_child(card))

    def reformat(self) -> None:
        """The card's text size changed."""
        self.setFont(body_font(self.card.card.scale()))
        self._bold_title()

    def wrap(self, before: str, after: str | None = None) -> None:
        """Put marks around the selection (or take them away again)."""
        after = before if after is None else after
        cursor = self.textCursor()
        text = cursor.selectedText()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        whole = self.toPlainText()
        if whole[start - len(before) : start] == before and whole[end : end + len(after)] == after:
            cursor.setPosition(start - len(before))
            cursor.setPosition(end + len(after), QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(text)
            cursor.setPosition(start - len(before))
            cursor.setPosition(end - len(before), QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.insertText(before + text + after)
            cursor.setPosition(start + len(before))
            cursor.setPosition(end + len(before), QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)

    def _bold_title(self) -> None:
        document = self.document()
        if document is None:
            return
        self._formatting = True
        try:
            cursor = QTextCursor(document)
            cursor.joinPreviousEditBlock()  # formatting is not an undo step of its own
            block = document.firstBlock()
            while block.isValid():
                cursor.setPosition(block.position())
                task = block.blockNumber() > 0 and block.text().lstrip().startswith("- [")
                if task:  # checklist rows always line up on the left
                    layout = QTextBlockFormat(block.blockFormat())
                    layout.setAlignment(Qt.AlignmentFlag.AlignLeft)
                    cursor.setBlockFormat(layout)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                chars = QTextCharFormat()
                scale = self.card.card.scale()
                chars.setFont(title_font(scale) if block.blockNumber() == 0 else body_font(scale))
                cursor.setCharFormat(chars)
                block = block.next()
            cursor.endEditBlock()
        finally:
            self._formatting = False

    def _expand_task_shortcut(self) -> None:
        """Typing "[] " at the start of a line makes it a checklist row."""
        cursor = self.textCursor()
        block = cursor.block()
        if block.blockNumber() > 0 and block.text() == "[] ":
            self._formatting = True
            try:
                cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
                cursor = self.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                cursor.insertText(TASK_PREFIX)
                self.setTextCursor(cursor)
            finally:
                self._formatting = False

    def current_line(self) -> str:
        return self.textCursor().block().text()

    def add_task_row(self) -> None:
        cursor = self.textCursor()
        if cursor.block().blockNumber() > 0 and not cursor.block().text().strip():
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            cursor.movePosition(
                QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
            )
            cursor.insertText(TASK_PREFIX)
        else:
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            cursor.insertText("\n" + TASK_PREFIX)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        key = event.key()
        mods = event.modifiers()
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        command = bool(mods & Qt.KeyboardModifier.ControlModifier)
        card = self.card
        scene = card.map_scene
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and shift:
            # The next card (Shift+Enter on an empty card just stops).
            empty = not self.toPlainText().strip()
            card.finish_edit()
            if not empty and card.alive():
                scene.edit_card(scene.add_sibling(card))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            line = self.current_line().strip()
            on_task = self.textCursor().block().blockNumber() > 0 and line.startswith("- [")
            cursor = self.textCursor()
            if on_task and line in ("- [ ]", "- [x]", "- [X]"):
                # Enter on an empty checklist row ends the list: a plain line.
                cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
                cursor.movePosition(
                    QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor
                )
                cursor.removeSelectedText()
                self.setTextCursor(cursor)
            elif on_task:
                cursor.insertText("\n" + TASK_PREFIX)
            else:
                cursor.insertText("\n")
        elif key == Qt.Key.Key_Escape:
            card.finish_edit()
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self._connected_card()
        elif command and key == Qt.Key.Key_L:
            self.add_task_row()
        elif command and key in _FORMAT_KEYS:
            self.wrap(_FORMAT_KEYS[Qt.Key(key)])
        elif event.matches(QKeySequence.StandardKey.Paste):
            clipboard = QGuiApplication.clipboard()
            text = clipboard.text() if clipboard is not None else ""
            if text:
                self.textCursor().insertText(text)  # plain text only
        else:
            super().keyPressEvent(event)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if option is not None:  # no dashed focus frame
            option.state &= ~(QStyle.StateFlag.State_HasFocus | QStyle.StateFlag.State_Selected)
        super().paint(painter, option, widget)

    def focusOutEvent(self, event: QFocusEvent | None) -> None:
        super().focusOutEvent(event)
        reason = event.reason() if event is not None else None
        if reason not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.card.finish_edit()


class CardItem(QGraphicsObject):
    """One card: drag to move, press its border to draw a line, click a box
    to tick it, double-click to edit."""

    def __init__(self, card: mm.Card, scene: MapScene) -> None:
        super().__init__()
        self.card = card
        self.map_scene = scene
        self.lines: list[LineItem] = []
        self.editor: CardEditor | None = None
        self.target = False  # highlighted as the end of a line being drawn
        self.is_new = False  # removed again when it is left empty
        self.picture: QPixmap | None = None
        self._body = QRectF()
        self._texts: list[_Text] = []
        self._title: _Text | None = None
        self._divider: float | None = None  # the line between title and description
        self._boxes: list[_Box] = []
        self._pill: tuple[QRectF, str] | None = None
        self._footer: QRectF | None = None
        self._picture_at = QPointF()
        self._editor_at = QPointF()
        self._column = 0.0
        self._resizing = False
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self.setAcceptHoverEvents(True)
        self.setZValue(1)
        self.setPos(card.x, card.y)
        self.refresh()

    def alive(self) -> bool:
        return not sip.isdeleted(self) and self.scene() is self.map_scene

    # Layout
    def refresh(self) -> None:
        """Lay out again after the text, link, width or theme changed."""
        self.picture = self.map_scene.picture_for(self.card.link)
        self.relayout()

    def relayout(self) -> None:
        self.prepareGeometryChange()
        card = self.card
        title, rows = mm.split_text(card.text)
        done, total = mm.progress(card.text)
        scale = card.scale()
        tfont, bfont, sfont = title_font(scale), body_font(scale), small_font()
        theme = self.map_scene.theme
        pill = f"{done}/{total}" if total else ""
        pill_width = _advance(pill, sfont) + 12 if pill else 0.0
        icon = card_icons.get(card.icon)
        icon_size = QFontMetricsF(tfont).height() * 1.05
        icon_gap = 6 * scale
        icon_room = icon_size + icon_gap if (icon and title) else (icon_size if icon else 0.0)
        if card.width:
            column = card.width - 2 * PADDING
        else:
            natural = _advance(title, tfont) + icon_room + (2 * (pill_width + 6) if pill else 0)
            for row in rows:
                extra = BOX + BOX_GAP if row.task else 0.0
                natural = max(natural, _advance(row.text, bfont) + extra)
            if self.editor is not None:
                natural = max(natural, 200 - 2 * PADDING)
            column = min(AUTO_MAX - 2 * PADDING, max(AUTO_MIN - 2 * PADDING, natural))
        if self.picture is not None:
            size = self.picture.deviceIndependentSize()
            column = max(column, min(size.width(), AUTO_MAX - 2 * PADDING))
        self._column = column
        top = PADDING
        texts: list[_Text] = []
        boxes: list[_Box] = []
        self._title = None
        self._icon: tuple[CardIcon, QRectF] | None = None
        self._divider = None
        described = any(row.task or row.text.strip() for row in rows)

        def picture(top: float, before: bool, after: bool) -> float:
            """Place the picture at ``top``, with room around it; the new top."""
            if self.picture is None:
                return top
            size = self.picture.deviceIndependentSize()
            top += PICTURE_GAP if before else 0.0
            self._picture_at = QPointF(PADDING + (column - size.width()) / 2, top)
            return top + size.height() + (PICTURE_GAP if after else 0.0)

        # The title (with its icon) comes first, so a picture can have one; the
        # picture follows, then the description. While typing: text, picture.
        self._editor_at = QPointF(PADDING, top)
        if self.editor is not None:
            self.editor.setTextWidth(column)
            top += max(18.0, self.editor.boundingRect().height())
            top = picture(top, before=True, after=False)
        else:
            if not (title or icon):
                top = picture(top, before=False, after=described)
            if title or icon:
                reserve = pill_width + 6 if pill else 0.0  # the pill, kept symmetric
                room = column - 2 * reserve
                height = 0.0
                if icon is not None:
                    # The icon goes before the title; the two are aligned as one.
                    group = icon_size
                    static = None
                    if title:
                        static = _Rich(title, tfont, room - icon_room, card.align_of(0), theme)
                        text_width = min(room - icon_room, math.ceil(static.ideal_width()) + 1)
                        static.document.setTextWidth(max(1.0, text_width))
                        group = icon_room + text_width
                        height = static.size().height()
                    align = card.align_of(0)
                    left = PADDING + reserve
                    if align == "center":
                        left += max(0.0, (room - group) / 2)
                    elif align == "right":
                        left += max(0.0, room - group)
                    line_height = QFontMetricsF(tfont).height()
                    rect = QRectF(left, top + (line_height - icon_size) / 2, icon_size, icon_size)
                    self._icon = (icon, rect)
                    height = max(height, icon_size)
                    if static is not None:
                        self._title = _Text(QPointF(left + icon_room, top), static, tfont)
                        texts.append(self._title)
                else:
                    static = _Rich(title, tfont, room, card.align_of(0), theme)
                    self._title = _Text(QPointF(PADDING + reserve, top), static, tfont)
                    texts.append(self._title)
                    height = static.size().height()
                top += height
                if self.picture is not None:
                    top = picture(top, before=True, after=described)
                elif described:
                    self._divider = top + 7  # title above, description below
                    top += 14
            for index, row in enumerate(rows):
                top += ROW_GAP if (texts or boxes) and index else 0
                if row.task:
                    static = _Rich(row.text, bfont, column - 22, "left", theme)
                    boxes.append(_Box(QRectF(PADDING, top + 2, BOX, BOX), row.done, row.index))
                    texts.append(
                        _Text(
                            QPointF(PADDING + BOX + BOX_GAP, top),
                            static,
                            bfont,
                            0.5 if row.done else 1.0,
                            struck=row.done,
                        )
                    )
                    top += max(BOX + 6, static.size().height())
                elif row.text.strip():
                    static = _Rich(row.text, bfont, column, card.align_of(row.index), theme)
                    texts.append(_Text(QPointF(PADDING, top), static, bfont, 0.72))
                    top += static.size().height()
                else:
                    top += 6
        self._footer = None
        if card.link:
            self._footer = QRectF(PADDING - 4, top + 4, column + 8, FOOTER)
            top += FOOTER + 4
        height = top + PADDING
        width = column + 2 * PADDING
        offset = QPointF(-width / 2, -height / 2)
        self._body = QRectF(offset, QSizeF(width, height))
        for item in texts:
            item.at += offset
        for box in boxes:
            box.rect.translate(offset)
        if self._footer is not None:
            self._footer.translate(offset)
        self._picture_at += offset
        self._editor_at += offset
        if self._divider is not None:
            self._divider += offset.y()
        if self._icon is not None:
            self._icon = (self._icon[0], self._icon[1].translated(offset))
        self._texts = texts
        self._boxes = boxes
        self._pill = None
        if pill and self._title is not None:
            left = self._body.right() - PADDING - pill_width
            rect = QRectF(left, self._body.top() + PADDING, pill_width, 18)
            self._pill = (rect, pill)
        if self.editor is not None:
            self.editor.setPos(self._editor_at)
            self.map_scene.editing_moved.emit()
        for line in self.lines:
            line.update_path()
        self.update()

    def body(self) -> QRectF:
        return QRectF(self._body)

    def scene_body(self) -> QRectF:
        return self._body.translated(self.pos())

    def grab_zone(self) -> float:
        """The border zone that starts a line, in scene units: the same number
        of screen pixels at any zoom."""
        return GRAB_PX / max(0.05, self.map_scene.zoom)

    def boundingRect(self) -> QRectF:
        reach = self.grab_zone() + 4
        return self._body.adjusted(-reach, -reach, reach, reach)

    def shape(self) -> QPainterPath:
        reach = self.grab_zone()
        path = QPainterPath()
        path.addRoundedRect(
            self._body.adjusted(-reach, -reach, reach, reach), RADIUS + reach, RADIUS + reach
        )
        return path

    def on_border(self, local: QPointF) -> bool:
        if self.editor is not None:
            return False
        return geometry.border_distance(self._body, local) <= self.grab_zone()

    def anchor_at(self, scene_pos: QPointF, free: bool = False) -> Anchor:
        snap = 0.0 if free else 8.0 / max(0.05, self.map_scene.zoom)
        return geometry.nearest(self.scene_body(), scene_pos, snap)

    def handle_rect(self) -> QRectF:
        r = self._body
        return QRectF(r.right() - HANDLE - 2, r.bottom() - HANDLE - 2, HANDLE + 4, HANDLE + 4)

    def on_handle(self, local: QPointF) -> bool:
        return self.isSelected() and self.editor is None and self.handle_rect().contains(local)

    def box_at(self, local: QPointF) -> int | None:
        for box in self._boxes:
            if box.rect.adjusted(-4, -4, 4, 4).contains(local):
                return box.index
        return None

    def on_footer(self, local: QPointF) -> bool:
        return self._footer is not None and self._footer.contains(local)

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
        detail = (
            option.levelOfDetailFromTransform(painter.worldTransform())
            if option is not None
            else 1.0
        )
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, border = card_colors(theme, self.card.color)
        accent = QColor(theme.accent)
        if self.isSelected() or self.editor is not None or self.target:
            ring = QColor(accent)
            if self.target and not self.isSelected():
                ring.setAlphaF(0.55)
            painter.setPen(QPen(ring, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self._body.adjusted(-3, -3, 3, 3), RADIUS + 3, RADIUS + 3)
        painter.setPen(QPen(border, 1.2))
        painter.setBrush(QBrush(fill))
        painter.drawRoundedRect(self._body, RADIUS, RADIUS)
        if detail < 0.25:
            return
        text_color = QColor(theme.text)
        if self._icon is not None and self.editor is None:
            icon, rect = self._icon
            card_icon.draw(painter, icon, rect, card_icon.icon_color(icon, text_color, fill))
        if detail < 0.5:
            if self._title is not None:
                self._title.text.draw(painter, self._title.at, text_color)
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.picture is not None:
            painter.drawPixmap(self._picture_at, self.picture)
        if self.editor is None and self._divider is not None:
            divider = QColor(border)
            divider.setAlphaF(0.45)
            painter.setPen(QPen(divider, 1))
            y = self._divider
            painter.drawLine(
                QPointF(self._body.left() + PADDING, y), QPointF(self._body.right() - PADDING, y)
            )
        if self.editor is None:
            for item in self._texts:
                color = QColor(text_color)
                color.setAlphaF(item.muted)
                item.text.draw(painter, item.at, color)
                if item.struck:
                    metrics = QFontMetricsF(item.font)
                    y = item.at.y() + metrics.ascent() - metrics.xHeight() / 2
                    width = item.text.ideal_width()
                    painter.setPen(color)
                    painter.drawLine(QPointF(item.at.x(), y), QPointF(item.at.x() + width, y))
            for box in self._boxes:
                self._paint_box(painter, box, theme, border)
            if self._pill is not None:
                rect, text = self._pill
                muted = QColor(theme.text_muted)
                pill_fill = QColor(muted)
                pill_fill.setAlphaF(0.16)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(pill_fill)
                painter.drawRoundedRect(rect, 9, 9)
                painter.setPen(muted)
                painter.setFont(small_font())
                painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        if self._footer is not None:
            self._paint_footer(painter, theme)
        if self.isSelected() and self.editor is None:
            painter.setPen(QPen(QColor(theme.text_muted), 1.4))
            r = self.handle_rect().adjusted(2, 2, -3, -3)
            painter.drawLine(QPointF(r.right(), r.top() + 3), QPointF(r.left() + 3, r.bottom()))
            painter.drawLine(QPointF(r.right(), r.top() + 7), QPointF(r.left() + 7, r.bottom()))

    def _paint_box(self, painter: QPainter, box: _Box, theme: Theme, border: QColor) -> None:
        if box.done:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.accent))
            painter.drawRoundedRect(box.rect, 3.5, 3.5)
            pen = QPen(QColor(theme.editor_bg), 1.8)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            r = box.rect
            painter.drawPolyline(
                QPolygonF(
                    [
                        QPointF(r.left() + 3.5, r.center().y() + 0.5),
                        QPointF(r.left() + 6, r.bottom() - 4),
                        QPointF(r.right() - 3.5, r.top() + 4),
                    ]
                )
            )
        else:
            outline = QColor(theme.text_muted)
            painter.setPen(QPen(outline, 1.3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.rect, 3.5, 3.5)

    def _paint_footer(self, painter: QPainter, theme: Theme) -> None:
        assert self._footer is not None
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
        rect = self._footer
        font = small_font()
        metrics = QFontMetricsF(font)
        label = metrics.elidedText(
            mm.link_label(link), Qt.TextElideMode.ElideMiddle, rect.width() - 24
        )
        left = rect.left() + 4
        painter.drawPixmap(QPointF(left, rect.center().y() - 7), status_pixmap(icon, color, 14))
        painter.setFont(font)
        painter.setPen(QColor(theme.error if missing else theme.text_muted))
        painter.drawText(
            QRectF(left + 18, rect.top(), rect.width() - 22, rect.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            label,
        )

    # Editing
    def start_edit(self, typed: str = "") -> None:
        if self.editor is not None:
            return
        self.editor = CardEditor(self)
        self.relayout()
        self.editor.setFocus(Qt.FocusReason.OtherFocusReason)
        cursor = self.editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)
        if typed:
            cursor.insertText(typed)
        self.update()

    def finish_edit(self) -> None:
        editor = self.editor
        if editor is None:
            return
        text, aligns = editor.contents()
        self.editor = None
        editor.setParentItem(None)
        if editor.scene() is not None:
            editor.scene().removeItem(editor)  # type: ignore[union-attr]
        editor.deleteLater()
        self.map_scene.card_edited(self, text, aligns)

    def abandon_edit(self) -> None:
        """Drop the editor without keeping its text (the map is reloaded)."""
        editor = self.editor
        if editor is None:
            return
        self.editor = None
        editor.setParentItem(None)
        if editor.scene() is not None:
            editor.scene().removeItem(editor)  # type: ignore[union-attr]
        editor.deleteLater()

    # Events
    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            pos = self.pos()
            self.card.x, self.card.y = pos.x(), pos.y()
            for line in self.lines:
                line.update_path()
        elif change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self.setZValue(2 if self.isSelected() else 1)
        return super().itemChange(change, value)

    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        if event is None:
            return
        local = event.pos()
        scene = self.map_scene
        if self.on_border(local) and not self.on_handle(local):
            free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            anchor = self.anchor_at(event.scenePos(), free)
            scene.show_rail(geometry.point(self.scene_body(), anchor))
            self.setCursor(Qt.CursorShape.CrossCursor)
            return
        scene.hide_rail()
        if self.editor is not None and self._body.contains(local):
            cursor = Qt.CursorShape.IBeamCursor
        elif self.on_handle(local):
            cursor = Qt.CursorShape.SizeHorCursor
        elif self.box_at(local) is not None or self.on_footer(local):
            cursor = Qt.CursorShape.PointingHandCursor
        else:
            cursor = Qt.CursorShape.SizeAllCursor
        self.setCursor(cursor)

    def hoverLeaveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        self.map_scene.hide_rail()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        scene = self.map_scene
        local = event.pos()
        mods = event.modifiers()
        if event.button() == Qt.MouseButton.LeftButton and self.editor is None:
            if self.on_handle(local):
                self._resizing = True
                event.accept()
                return
            if self.on_border(local):
                free = bool(mods & Qt.KeyboardModifier.AltModifier)
                scene.start_link(self, self.anchor_at(event.scenePos(), free))
                event.accept()
                return
            index = self.box_at(local)
            if index is not None:
                scene.toggle_task(self, index)
                event.accept()
                return
            control = mods & Qt.KeyboardModifier.ControlModifier
            if self.on_footer(local) or (control and self.card.link):
                scene.open_requested.emit(self.card.link)
                event.accept()
                return
            if mods & Qt.KeyboardModifier.AltModifier:
                if not self.isSelected():
                    scene.clearSelection()
                    self.setSelected(True)
                scene.duplicate_in_place()  # the copies stay, the originals move
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        scene = self.map_scene
        if scene.linking is not None:
            free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            scene.drag_link(event.scenePos(), free)
            return
        if self._resizing:
            width = (event.pos().x() - self._body.left()) + 0.0
            width = round(max(mm.MIN_WIDTH, min(mm.MAX_WIDTH, width)) / 8) * 8
            if width != self.card.width:
                left = self.scene_body().left()
                self.card.width = float(width)
                self.relayout()
                self.setPos(left + self._body.width() / 2, self.pos().y())
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        scene = self.map_scene
        if scene.linking is not None:
            free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            scene.finish_link(event.scenePos(), free)
            return
        if self._resizing:
            self._resizing = False
            scene.commit()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        local = event.pos()
        if self.on_handle(local):
            left = self.scene_body().left()
            self.card.width = 0.0
            self.relayout()
            self.setPos(left + self._body.width() / 2, self.pos().y())
            self.map_scene.commit()
            return
        if self.on_footer(local) or self.box_at(local) is not None or self.on_border(local):
            return
        if self.editor is None:
            self.map_scene.edit_card(self)


class LineItem(QGraphicsPathItem):
    """A line between two cards. Its ends stay where they were put; select it
    to drag an end along its card or onto another card."""

    def __init__(self, line: mm.Line, source: CardItem, target: CardItem) -> None:
        super().__init__()
        self.line = line
        self.source = source
        self.target = target
        source.lines.append(self)
        target.lines.append(self)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setZValue(0)
        self._shape = QPainterPath()
        self._moving: str | None = None  # "source" or "target" while an end is dragged
        self._drop: tuple[CardItem, Anchor] | None = None
        self.update_path()

    def anchors(self) -> tuple[Anchor, Anchor]:
        """Where the line meets its cards. A line nobody placed (older maps,
        a reset) gets its places once and keeps them, so it never jumps from
        side to side while cards move."""
        line = self.line
        if line.source_anchor is None or line.target_anchor is None:
            auto = geometry.automatic(self.source.scene_body(), self.target.scene_body())
            line.source_anchor = line.source_anchor or auto[0]
            line.target_anchor = line.target_anchor or auto[1]
        return line.source_anchor, line.target_anchor

    def ends(self) -> tuple[QPointF, QPointF]:
        path = self.path()
        return path.pointAtPercent(0.0), path.pointAtPercent(1.0)

    def update_path(self, free_end: QPointF | None = None) -> None:
        start_anchor, end_anchor = self.anchors()
        start_rect, end_rect = self.source.scene_body(), self.target.scene_body()
        if self._moving == "source" and self._drop is not None:
            start_rect, start_anchor = self._drop[0].scene_body(), self._drop[1]
        if self._moving == "target" and self._drop is not None:
            end_rect, end_anchor = self._drop[0].scene_body(), self._drop[1]
        start = geometry.point(start_rect, start_anchor)
        end = geometry.point(end_rect, end_anchor)
        if free_end is not None and self._moving == "target":
            path = geometry.curve(start, start_anchor.side, free_end, None)
        elif free_end is not None and self._moving == "source":
            path = geometry.curve(end, end_anchor.side, free_end, None).toReversed()
        else:
            path = geometry.curve(start, start_anchor.side, end, end_anchor.side)
        self.prepareGeometryChange()
        self.setPath(path)
        stroker = QPainterPathStroker()
        stroker.setWidth(12)
        shape = stroker.createStroke(path)
        for at in (path.pointAtPercent(0.0), path.pointAtPercent(1.0)):
            shape.addEllipse(at, 8, 8)
        self._shape = shape

    def boundingRect(self) -> QRectF:
        return self._shape.boundingRect().adjusted(-4, -4, 4, 4)

    def shape(self) -> QPainterPath:
        return self._shape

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
        color = line_color(theme, self.line, self.source.card, self.target.card)
        selected = self.isSelected()
        pen = QPen(color, 3.0 if selected else 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        if self.line.flow:
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            pen.setDashPattern(FLOW_PATTERN)
            # Dashes run from the start to the end: the offset counts down.
            pen.setDashOffset(-self.source.map_scene.flow_phase)
        elif self.line.dashed:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = self.path()
        painter.drawPath(path)
        painter.setPen(QPen(color, 1.0))
        painter.setBrush(color)
        if self.line.arrow:
            painter.drawPolygon(geometry.arrowhead(path, 11.0))
        if self.line.arrow_start:
            painter.drawPolygon(geometry.arrowhead(path.toReversed(), 11.0))
        if selected:
            painter.setPen(QPen(QColor(theme.editor_bg), 1.5))
            painter.setBrush(QColor(theme.accent))
            for at in (path.pointAtPercent(0.0), path.pointAtPercent(1.0)):
                painter.drawEllipse(at, 5.0, 5.0)

    def _end_at(self, at: QPointF) -> str | None:
        start, end = self.ends()
        reach = 9.0 / max(0.05, self.source.map_scene.zoom)
        if (at - end).manhattanLength() <= reach * 1.4:
            return "target"
        if (at - start).manhattanLength() <= reach * 1.4:
            return "source"
        return None

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            # Selected, the line sits above the cards: its end dots are on a
            # card's edge and must be reachable there.
            self.setZValue(3 if self.isSelected() else 0)
        return super().itemChange(change, value)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if event.button() == Qt.MouseButton.LeftButton and self.isSelected():
            end = self._end_at(event.scenePos())
            if end is not None:
                self._moving = end
                self._drop = None
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if self._moving is None:
            super().mouseMoveEvent(event)
            return
        scene = self.source.map_scene
        at = event.scenePos()
        other = self.target if self._moving == "source" else self.source
        card = scene.card_at(at, other_than=other)
        free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        if card is not None:
            anchor = card.anchor_at(at, free)
            self._drop = (card, anchor)
            scene.show_rail(geometry.point(card.scene_body(), anchor))
            self.update_path()
        else:
            self._drop = None
            scene.hide_rail()
            self.update_path(free_end=at)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent | None) -> None:
        if event is None:
            return
        if self._moving is None:
            super().mouseReleaseEvent(event)
            return
        moving, drop = self._moving, self._drop
        self._moving = None
        self._drop = None
        scene = self.source.map_scene
        scene.hide_rail()
        if drop is not None:
            scene.move_line_end(self, moving, drop[0], drop[1])
        else:
            self.update_path()  # dropped on empty canvas: back where it was

    def hoverMoveEvent(self, event: QGraphicsSceneHoverEvent | None) -> None:
        if event is not None:
            over_end = self.isSelected() and self._end_at(event.scenePos()) is not None
            self.setCursor(
                Qt.CursorShape.CrossCursor if over_end else Qt.CursorShape.PointingHandCursor
            )
        super().hoverMoveEvent(event)


class Marker(QGraphicsEllipseItem):
    """The dot that shows where a line would start or land; the same size on
    screen at any zoom."""

    def __init__(self, theme: Theme) -> None:
        super().__init__(-4.5, -4.5, 9, 9)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setZValue(5)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.set_theme(theme)
        self.hide()

    def set_theme(self, theme: Theme) -> None:
        self.setBrush(QColor(theme.accent))
        self.setPen(QPen(QColor(theme.editor_bg), 1.5))


class LinkPreview(QGraphicsPathItem):
    """The dashed line while a new line is being drawn."""

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        pen = QPen(QColor(theme.accent), 2, Qt.PenStyle.DashLine)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        self.setPen(pen)
        self.setZValue(3)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
