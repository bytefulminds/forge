"""The cards and lines of a mind map, and every change made to them.

Each finished change (a drag, a color, a tick, an edit) ends in ``commit()``,
which emits the new file text once: one undo step in the document.
"""

from __future__ import annotations

import re
from pathlib import Path

from PyQt6.QtCore import QLineF, QPointF, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QImageReader, QPainter, QPixmap, QTransform
from PyQt6.QtWidgets import QGraphicsScene, QWidget

from forge.core import mindmap as mm
from forge.core.mindmap import Anchor
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.mindmap import geometry
from forge.ui.mindmap.board import BoardItem
from forge.ui.mindmap.items import FLOW_LENGTH, CardItem, LineItem, LinkPreview, Marker

THUMB_WIDTH = 220
THUMB_HEIGHT = 150
CHILD_GAP = 80.0  # between a card and a new connected card
STACK_GAP = 16.0  # between cards stacked under each other
TREE_STEP = 280.0  # between the levels of a pasted outline
GRID = 24
CANVAS = 100_000.0  # room to roam in every direction
_BULLET = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_TASK = re.compile(r"^(?:[-*+]\s+)?\[( |x|X)\]\s*(.*)$")


class MapScene(QGraphicsScene):
    """The map. ``changed`` carries the new file text after each change."""

    changed = pyqtSignal(str)
    open_requested = pyqtSignal(str)  # a card's link
    editing_changed = pyqtSignal(bool)
    editing_moved = pyqtSignal()  # the card being typed in changed size

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.zoom = 1.0
        # New cards that do not come from another card get the color last used.
        self.last_color = "default"
        # Lines that flow: their dashes move while the map is shown.
        self.flow_phase = 0.0
        self._flow = QTimer(self)
        self._flow.setInterval(40)
        self._flow.timeout.connect(self._flow_step)
        self.map = mm.MindMap()
        self.path: Path | None = None
        # Where images pasted into the map wait until it is saved (core.map_images).
        self.store: Path | None = None
        self.cards: dict[str, CardItem] = {}
        self.boards: dict[str, BoardItem] = {}
        self.linking: CardItem | None = None
        self._link_anchor: Anchor | None = None
        self._preview: LinkPreview | None = None
        self._target: CardItem | None = None
        self._saved = mm.dump(self.map)
        self._pictures: dict[tuple[str, float], QPixmap | None] = {}
        self._grid: QPixmap | None = None
        self.rail = Marker(theme)
        self.addItem(self.rail)
        self.setSceneRect(-CANVAS, -CANVAS, 2 * CANVAS, 2 * CANVAS)
        self.setItemIndexMethod(QGraphicsScene.ItemIndexMethod.BspTreeIndex)

    # Loading
    def load(self, mind_map: mm.MindMap, path: Path | None) -> None:
        selected = {i.card.id for i in self.selected_cards()}
        editing = self.editing_card()
        if editing is not None:
            editing.abandon_edit()
            self.editing_changed.emit(False)
        naming = self.naming_board()
        if naming is not None:
            naming.finish_naming(commit=False)
        self.linking = None
        self._preview = None
        self._target = None
        self.removeItem(self.rail)
        self.cards.clear()  # before clear(): it reports the selection as changed
        self.boards.clear()
        self.clear()
        self.rail = Marker(self.theme)
        self.addItem(self.rail)
        self.map = mind_map
        self.path = path
        for board in mind_map.boards:
            self._add_board_item(board)
        for card in mind_map.cards:
            self._add_card_item(card)
        for line in mind_map.lines:
            self._add_line_item(line)
        for card_id in selected:
            if card_id in self.cards:
                self.cards[card_id].setSelected(True)
        self._saved = mm.dump(mind_map)
        self.update_flow()

    def update_flow(self) -> None:
        """Run the animation only while some line flows and the map is shown."""
        shown = any(view.isVisible() for view in self.views())
        if shown and any(line.flow for line in self.map.lines):
            if not self._flow.isActive():
                self._flow.start()
        else:
            self._flow.stop()

    def _flow_step(self) -> None:
        self.flow_phase = (self.flow_phase + 0.35) % FLOW_LENGTH
        for line in self.line_items():
            if line.line.flow:
                line.update()

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._grid = None
        self.rail.set_theme(theme)
        for item in self.cards.values():
            item.refresh()
        self.update()

    def set_zoom(self, zoom: float) -> None:
        self.zoom = zoom
        for item in self.cards.values():
            item.prepareGeometryChange()  # the grab zone is in screen pixels

    def _add_card_item(self, card: mm.Card) -> CardItem:
        item = CardItem(card, self)
        self.addItem(item)
        self.cards[card.id] = item
        return item

    def _add_board_item(self, board: mm.Board) -> BoardItem:
        item = BoardItem(board, self)
        self.addItem(item)
        self.boards[board.id] = item
        return item

    def add_board(self, at: QPointF, rows: bool = False) -> BoardItem:
        """Two columns (or two rows) to start with, the first ready for its name."""
        board = mm.Board(self.map.new_board_id(), at.x(), at.y())
        if rows:
            board.rows = [mm.Lane("", 180.0), mm.Lane("", 180.0)]
        else:
            board.columns = [mm.Lane("", 260.0), mm.Lane("", 260.0)]
        self.map.boards.append(board)
        item = self._add_board_item(board)
        self.clearSelection()
        item.setSelected(True)
        self.commit()
        item.name("row" if rows else "column", 0)
        return item

    def selected_boards(self) -> list[BoardItem]:
        return [item for item in self.boards.values() if item.isSelected()]

    def colorable_boards(self) -> list[BoardItem]:
        """Selected boards with a picked name, whose lane a color would tint."""
        return [b for b in self.selected_boards() if b.current_lane() is not None]

    def naming_board(self) -> BoardItem | None:
        return next((b for b in self.boards.values() if b.editor is not None), None)

    def _add_line_item(self, line: mm.Line) -> LineItem | None:
        source, target = self.cards.get(line.source), self.cards.get(line.target)
        if source is None or target is None:
            return None
        item = LineItem(line, source, target)
        self.addItem(item)
        return item

    def line_items(self) -> list[LineItem]:
        return [i for i in self.items() if isinstance(i, LineItem)]

    def drawBackground(self, painter: QPainter | None, rect: QRectF) -> None:
        if painter is None:
            return
        painter.fillRect(rect, QColor(self.theme.editor_bg))
        if self.zoom < 0.35:
            return  # zoomed far out: the dots would only be noise
        if self._grid is None:
            tile = QPixmap(GRID, GRID)
            tile.fill(QColor(self.theme.editor_bg))
            dots = QPainter(tile)
            dots.setPen(QColor(self.theme.border))
            dots.drawPoint(0, 0)
            dots.drawPoint(1, 0)
            dots.drawPoint(0, 1)
            dots.drawPoint(1, 1)
            dots.end()
            self._grid = tile
        brush = QBrush(self._grid)
        brush.setTransform(QTransform())  # tiles line up with the scene origin
        painter.fillRect(rect, brush)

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
        if path is None:
            return None
        try:
            stamp = path.stat().st_mtime
        except OSError:
            return None
        key = (str(path), stamp)
        if key not in self._pictures:
            self._pictures[key] = _thumbnail(path)
        return self._pictures[key]

    # One change, one undo step
    def commit(self) -> None:
        self.update_flow()
        text = mm.dump(self.map)
        if text != self._saved:
            self._saved = text
            self.changed.emit(text)

    # The rail marker
    def show_rail(self, at: QPointF) -> None:
        self.rail.setPos(at)
        self.rail.show()

    def hide_rail(self) -> None:
        self.rail.hide()

    # Cards
    def selected_cards(self) -> list[CardItem]:
        """The selected cards, in the map's order."""
        return [item for item in self.cards.values() if item.isSelected()]

    def selected_lines(self) -> list[LineItem]:
        return [i for i in self.selectedItems() if isinstance(i, LineItem)]

    def add_card(
        self, at: QPointF, text: str = "", link: str = "", color: str = "default"
    ) -> CardItem:
        card = mm.Card(self.map.new_id(), at.x(), at.y(), text, color, link)
        self.map.cards.append(card)
        item = self._add_card_item(card)
        self.clearSelection()
        item.setSelected(True)
        return item

    def connect_cards(
        self,
        source: CardItem,
        target: CardItem,
        source_anchor: Anchor | None = None,
        target_anchor: Anchor | None = None,
    ) -> LineItem | None:
        pair = {source.card.id, target.card.id}
        if source is target or any({ln.source, ln.target} == pair for ln in self.map.lines):
            return None
        if source_anchor is None or target_anchor is None:
            auto = geometry.automatic(source.scene_body(), target.scene_body())
            source_anchor = source_anchor or auto[0]
            target_anchor = target_anchor or auto[1]
        line = mm.Line(source.card.id, target.card.id, source_anchor, target_anchor)
        self.map.lines.append(line)
        return self._add_line_item(line)

    def _free_spot(self, x: float, y: float, step: float) -> float:
        """``y``, moved down until a new card at (x, y) covers no other card."""
        for _ in range(200):
            spot = QRectF(x - 80, y - 20, 160, 40)
            if not any(i.scene_body().intersects(spot) for i in self.cards.values()):
                break
            y += step
        return y

    def parent_of(self, item: CardItem) -> tuple[CardItem, LineItem] | None:
        for line in item.lines:
            if line.target is item:
                return line.source, line
        return None

    def add_child(self, parent: CardItem) -> CardItem:
        """A new card connected to ``parent``, beside it and below its other
        children, growing away from the card ``parent`` hangs from."""
        body = parent.scene_body()
        above = self.parent_of(parent)
        direction = -1.0 if above and above[0].pos().x() > body.center().x() else 1.0
        children = [
            line.target
            for line in parent.lines
            if line.source is parent and (line.target.pos().x() - body.center().x()) * direction > 0
        ]
        x = body.center().x() + direction * (body.width() / 2 + CHILD_GAP + 80)
        if children:
            lowest = max(children, key=lambda c: c.scene_body().bottom())
            x = lowest.pos().x()
            y = lowest.scene_body().bottom() + STACK_GAP + 20
        else:
            y = body.center().y()
        y = self._free_spot(x, y, 40 + STACK_GAP)
        child = self.add_card(QPointF(x, y), color=parent.card.color)
        child.is_new = True
        out = Anchor("r" if direction > 0 else "l", 0.5)
        into = Anchor("l" if direction > 0 else "r", 0.5)
        self.connect_cards(parent, child, out, into)
        return child

    def add_sibling(self, item: CardItem) -> CardItem:
        """A new card below ``item``, hanging from the same card if it has one."""
        body = item.scene_body()
        x = body.center().x()
        y = self._free_spot(x, body.bottom() + STACK_GAP + 20, 40 + STACK_GAP)
        sibling = self.add_card(QPointF(x, y), color=item.card.color)
        sibling.is_new = True
        above = self.parent_of(item)
        if above is not None:
            parent, line = above
            self.connect_cards(parent, sibling, line.line.source_anchor, line.line.target_anchor)
        return sibling

    def edit_card(self, item: CardItem, typed: str = "") -> None:
        if not item.alive():
            return
        self.clearSelection()
        item.setSelected(True)
        item.start_edit(typed)
        self.editing_changed.emit(True)

    def editing_card(self) -> CardItem | None:
        return next((i for i in self.cards.values() if i.editor is not None), None)

    def card_edited(self, item: CardItem, text: str, aligns: str | None = None) -> None:
        self.editing_changed.emit(False)
        if not item.alive():
            return
        if not text and not item.card.link and item.is_new:
            self._remove_card(item)  # a new card left empty: never mind
            self.commit()
            return
        item.is_new = False
        self.last_color = item.card.color
        item.card.text = text
        if aligns is not None:
            item.card.aligns = aligns
        item.refresh()
        self.commit()

    def toggle_task(self, item: CardItem, index: int) -> None:
        item.card.text = mm.toggle_task(item.card.text, index)
        item.refresh()
        self.commit()

    def set_color(self, color: str) -> None:
        """Color the selected cards and lines (lines: their own color)."""
        for item in self.selected_cards():
            item.card.color = color
            item.update()
            self.last_color = color
        for line in self.selected_lines():
            line.line.color = "" if color == "default" else color
        for board in self.selected_boards():
            board.set_color(color)
        for line in self.line_items():
            line.update()
        self.commit()

    def set_align(self, align: str) -> None:
        """While typing: the selected lines. Otherwise: the description of
        the selected cards (the title keeps its own alignment)."""
        editing = self.editing_card()
        if editing is not None and editing.editor is not None:
            editing.editor.align_selection(align)
            return
        for item in self.selected_cards():
            lines = item.card.text.count("\n") + 1
            for line in range(1, lines):
                item.card.set_align(line, align)
            item.relayout()
        self.commit()

    def set_icon(self, icon: str) -> None:
        """Give the selected cards an icon ("" takes it away)."""
        for item in self.selected_cards():
            item.card.icon = icon
            item.relayout()
        self.commit()

    def change_size(self, steps: int) -> None:
        """Text a step bigger or smaller; the same steps back give the start size."""
        low, high = mm.SIZE_STEPS
        for item in self.selected_cards():
            item.card.size = min(high, max(low, item.card.size + steps))
            if item.editor is not None:
                item.editor.reformat()
            item.relayout()
        self.commit()

    def set_dashed(self, dashed: bool) -> None:
        for line in self.selected_lines():
            line.line.dashed = dashed
            line.update()
        self.commit()

    def set_arrow(self, arrow: bool) -> None:
        for line in self.selected_lines():
            line.line.arrow = arrow
            line.update()
        self.commit()

    def set_arrow_start(self, arrow: bool) -> None:
        for line in self.selected_lines():
            line.line.arrow_start = arrow
            line.update()
        self.commit()

    def set_flow(self, flow: bool) -> None:
        for line in self.selected_lines():
            line.line.flow = flow
            line.update()
        self.commit()

    def reset_anchors(self) -> None:
        """The middles of the sides that face each other, chosen once and kept."""
        for line in self.selected_lines():
            line.line.source_anchor = None
            line.line.target_anchor = None
            line.update_path()  # anchors() places them, and keeps them
        self.commit()

    def reverse_lines(self) -> None:
        """Swap the ends of the selected lines: arrows and flow turn around."""
        for item in self.selected_lines():
            line = item.line
            line.source, line.target = line.target, line.source
            line.source_anchor, line.target_anchor = line.target_anchor, line.source_anchor
            item.source, item.target = item.target, item.source
            item.update_path()
        self.commit()

    def set_link(self, item: CardItem, link: str) -> None:
        item.card.link = link
        item.refresh()
        self.commit()

    def add_task_row(self, item: CardItem) -> None:
        """Ctrl+L on a card: a new checklist row, ready for its text."""
        self.edit_card(item)
        if item.editor is not None:
            item.editor.add_task_row()

    def delete_selected(self) -> None:
        for item in list(self.selectedItems()):
            if isinstance(item, CardItem) and item.scene() is self:
                self._remove_card(item)
            elif isinstance(item, LineItem) and item.scene() is self:
                self._remove_line(item)
            elif isinstance(item, BoardItem) and item.scene() is self:
                item.finish_naming(commit=False)
                if item.board in self.map.boards:
                    self.map.boards.remove(item.board)
                self.boards.pop(item.board.id, None)
                self.removeItem(item)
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

    def neighbour(self, item: CardItem, dx: float, dy: float) -> CardItem | None:
        """The nearest card in the direction (dx, dy), for the arrow keys."""
        center = item.scene_body().center()
        best: tuple[float, CardItem] | None = None
        for other in self.cards.values():
            if other is item:
                continue
            v = other.scene_body().center() - center
            along = v.x() * dx + v.y() * dy
            if along <= 0:
                continue
            across = abs(v.x() * dy - v.y() * dx)
            score = along + 2.0 * across
            if best is None or score < best[0]:
                best = (score, other)
        return best[1] if best else None

    # Lines
    def card_at(self, at: QPointF, other_than: CardItem | None = None) -> CardItem | None:
        for item in self.items(at):
            if (
                isinstance(item, CardItem)
                and item is not other_than
                and item.scene_body().adjusted(-6, -6, 6, 6).contains(at)
            ):
                return item
        return None

    def start_link(self, source: CardItem, anchor: Anchor) -> None:
        self.linking = source
        self._link_anchor = anchor
        self._preview = LinkPreview(self.theme)
        self.addItem(self._preview)
        self.drag_link(geometry.point(source.scene_body(), anchor), False)

    def drag_link(self, at: QPointF, free: bool) -> None:
        source, anchor = self.linking, self._link_anchor
        if source is None or anchor is None or self._preview is None:
            return
        target = self.card_at(at, other_than=source)
        if target is not self._target:
            for card in (self._target, target):
                if card is not None:
                    card.target = card is target
                    card.update()
            self._target = target
        start = geometry.point(source.scene_body(), anchor)
        if target is not None:
            landing = target.anchor_at(at, free)
            end = geometry.point(target.scene_body(), landing)
            self.show_rail(end)
            self._preview.setPath(geometry.curve(start, anchor.side, end, landing.side))
        else:
            self.hide_rail()
            self._preview.setPath(geometry.curve(start, anchor.side, at, None))

    def finish_link(self, at: QPointF, free: bool) -> CardItem | None:
        """Connect to the card under ``at``, or add a card there (returned)."""
        source, anchor = self.linking, self._link_anchor
        self.linking = None
        self._link_anchor = None
        if self._preview is not None:
            self.removeItem(self._preview)
            self._preview = None
        if self._target is not None:
            self._target.target = False
            self._target.update()
        self._target = None
        self.hide_rail()
        if source is None or anchor is None:
            return None
        target = self.card_at(at, other_than=source)
        if target is not None:
            self.connect_cards(source, target, anchor, target.anchor_at(at, free))
            self.commit()
            return None
        start = geometry.point(source.scene_body(), anchor)
        if QLineF(start, at).length() < 30:
            return None  # hardly moved: nothing to do
        new = self.add_card(at, color=source.card.color)
        new.is_new = True
        landing = geometry.facing(new.scene_body(), start)
        self.connect_cards(source, new, anchor, landing)
        self.edit_card(new)
        return new

    def move_line_end(self, line: LineItem, end: str, card: CardItem, anchor: Anchor) -> None:
        """An end of ``line`` dragged to ``anchor`` on ``card``."""
        current = line.source if end == "source" else line.target
        other = line.target if end == "source" else line.source
        if card is not current:
            pair = {card.card.id, other.card.id}
            if card is other or any({ln.source, ln.target} == pair for ln in self.map.lines):
                line.update_path()  # that line exists already: back where it was
                return
            current.lines.remove(line)
            card.lines.append(line)
            if end == "source":
                line.source = card
                line.line.source = card.card.id
            else:
                line.target = card
                line.line.target = card.card.id
        if end == "source":
            line.line.source_anchor = anchor
            if line.line.target_anchor is None:
                line.line.target_anchor = line.anchors()[1]
        else:
            line.line.target_anchor = anchor
            if line.line.source_anchor is None:
                line.line.source_anchor = line.anchors()[0]
        line.update_path()
        self.commit()

    # Copy and paste
    def fragment(self, items: list[CardItem]) -> str:
        """The given cards and the lines between them, as map text."""
        ids = {i.card.id for i in items}
        part = mm.MindMap(
            [i.card for i in items],
            [ln for ln in self.map.lines if ln.source in ids and ln.target in ids],
        )
        return mm.dump(part)

    def paste_fragment(self, text: str, at: QPointF | None, select: bool = True) -> list[CardItem]:
        """Cards from map text; their top-left at ``at``, or where they were."""
        try:
            part = mm.parse(text)
        except mm.MapError:
            return []
        if not part.cards:
            return []
        left = min(c.x for c in part.cards)
        top = min(c.y for c in part.cards)
        dx = at.x() - left if at is not None else 0.0
        dy = at.y() - top if at is not None else 0.0
        new_ids: dict[str, str] = {}
        added: list[CardItem] = []
        for card in part.cards:
            copy = mm.Card(
                self.map.new_id(), card.x + dx, card.y + dy, card.text, card.color, card.link
            )
            copy.width, copy.aligns, copy.size = card.width, card.aligns, card.size
            self.map.cards.append(copy)
            added.append(self._add_card_item(copy))
            new_ids[card.id] = copy.id
        for line in part.lines:
            copy_line = mm.Line(
                new_ids[line.source],
                new_ids[line.target],
                line.source_anchor,
                line.target_anchor,
                line.color,
                line.dashed,
                line.arrow,
                line.arrow_start,
                line.flow,
            )
            self.map.lines.append(copy_line)
            self._add_line_item(copy_line)
        if select:
            self.clearSelection()
            for item in added:
                item.setSelected(True)
        return added

    def duplicate_selected(self) -> list[CardItem]:
        """Ctrl+D: copies of the selected cards, a little down and to the right."""
        cards = self.selected_cards()
        if not cards:
            return []
        left = min(c.card.x for c in cards)
        top = min(c.card.y for c in cards)
        added = self.paste_fragment(self.fragment(cards), QPointF(left + 24, top + 24))
        self.commit()
        return added

    def duplicate_in_place(self) -> None:
        """Alt-drag: copies stay where the cards are, the originals move."""
        cards = self.selected_cards()
        if cards:
            self.paste_fragment(self.fragment(cards), None, select=False)

    def add_outline(self, text: str, at: QPointF) -> list[CardItem]:
        """Pasted text as cards: one per line, indented lines connected to the
        line above them, checklist lines as rows of the card above."""
        added: list[CardItem] = []
        stack: list[tuple[int, CardItem]] = []
        y = at.y()
        for raw in text.splitlines()[:300]:
            if not raw.strip():
                continue
            indent = len(raw.expandtabs(4)) - len(raw.expandtabs(4).lstrip())
            line = raw.strip()
            task = _TASK.match(line)
            if task is not None:
                mark = " " if task.group(1) == " " else "x"
                row = f"- [{mark}] {task.group(2).strip()}"
                if added:
                    owner = stack[-1][1] if stack else added[-1]
                    owner.card.text += "\n" + row
                    owner.refresh()
                    continue
                line = tr("Checklist") + "\n" + row
            else:
                line = _BULLET.sub("", line).strip()
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1] if stack else None
            depth = len(stack)
            link = ""
            if mm.is_web_link(line):
                link, line = line, ""
            card = mm.Card(self.map.new_id(), at.x() + depth * TREE_STEP, y, line, "default", link)
            self.map.cards.append(card)
            item = self._add_card_item(card)
            item.setPos(card.x, y + item.body().height() / 2)
            if parent is not None:
                self.connect_cards(parent, item, Anchor("r", 0.5), Anchor("l", 0.5))
            stack.append((indent, item))
            added.append(item)
            y += item.body().height() + STACK_GAP
        # Rows added to a card make it taller: stack the cards again.
        y = at.y()
        for item in added:
            item.setPos(item.pos().x(), y + item.body().height() / 2)
            y += item.body().height() + STACK_GAP
        self.clearSelection()
        for item in added:
            item.setSelected(True)
        self.commit()
        return added

    def add_stack(self, entries: list[tuple[str, str]], at: QPointF) -> list[CardItem]:
        """Cards under each other from (text, link) pairs, such as dropped files."""
        added: list[CardItem] = []
        y = at.y()
        for text, link in entries:
            card = mm.Card(self.map.new_id(), at.x(), y, text, "default", link)
            self.map.cards.append(card)
            item = self._add_card_item(card)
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
