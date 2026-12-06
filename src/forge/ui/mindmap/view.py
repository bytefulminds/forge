"""The map's view: panning, zooming, keys, menus, drops and paste."""

from __future__ import annotations

from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QAction,
    QColor,
    QContextMenuEvent,
    QCursor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QGuiApplication,
    QHideEvent,
    QImage,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QNativeGestureEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
    QWheelEvent,
)
from PyQt6.QtWidgets import QGraphicsView, QInputDialog, QMenu, QToolTip, QWidget

from forge.core import map_images
from forge.core import mindmap as mm
from forge.i18n.translator import tr
from forge.ui import image_paste
from forge.ui.mindmap.board import BoardItem, LaneEditor
from forge.ui.mindmap.icon_picker import IconPicker
from forge.ui.mindmap.items import CardEditor, CardItem, LineItem, body_font
from forge.ui.mindmap.keys import KeyPanel
from forge.ui.mindmap.scene import MapScene
from forge.ui.mindmap.toolbar import MapToolbar, color_names

MIME = "application/x-forgemap"
MIN_ZOOM, MAX_ZOOM = 0.15, 3.0

_HANDLED_SHORTCUTS = (
    QKeySequence.StandardKey.Undo,
    QKeySequence.StandardKey.Redo,
    QKeySequence.StandardKey.Copy,
    QKeySequence.StandardKey.Cut,
    QKeySequence.StandardKey.Paste,
    QKeySequence.StandardKey.SelectAll,
    QKeySequence.StandardKey.Delete,
)
_ARROWS = {
    Qt.Key.Key_Left: (-1.0, 0.0),
    Qt.Key.Key_Right: (1.0, 0.0),
    Qt.Key.Key_Up: (0.0, -1.0),
    Qt.Key.Key_Down: (0.0, 1.0),
}


def list_entries(text: str) -> list[str]:
    """Pasted text as card titles: one per line, without bullets and boxes."""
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


class MapView(QGraphicsView):
    undo_requested = pyqtSignal(bool)  # True: redo

    def __init__(self, scene: MapScene, parent: QWidget | None = None) -> None:
        super().__init__(scene, parent)
        self.setObjectName("mindMapCanvas")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.SmartViewportUpdate)
        self.setOptimizationFlag(QGraphicsView.OptimizationFlag.DontSavePainterState, True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setAcceptDrops(True)
        self._pan_from: QPoint | None = None
        self._band = False  # a selection box is being drawn
        self._pressed = False
        # Until the user zooms, pans or clicks, the whole map stays in view.
        self.interacted = False
        self._space = False
        self.toolbar = MapToolbar(self)
        self.toolbar.apply_theme(scene.theme)
        self.keys = KeyPanel(self)
        self.keys.apply_theme(scene.theme)
        scene.selectionChanged.connect(self._selection_changed)
        scene.editing_changed.connect(self._editing_changed)
        scene.editing_moved.connect(self._editing_moved)
        scene.changed.connect(lambda _text: self.toolbar.refresh())
        viewport = self.viewport()
        if viewport is not None:
            viewport.grabGesture(Qt.GestureType.PinchGesture)

    def map_scene(self) -> MapScene:
        scene = self.scene()
        assert isinstance(scene, MapScene)
        return scene

    def editing(self) -> bool:
        """Typing in a card, or naming a board's column or row."""
        return isinstance(self.map_scene().focusItem(), CardEditor | LaneEditor)

    def dragging(self) -> bool:
        return self._pressed or self._pan_from is not None

    def _selection_changed(self) -> None:
        if sip.isdeleted(self):
            return
        if self._band:
            # A selection box picks cards and lines, never the boards behind them.
            for board in self.map_scene().selected_boards():
                board.setSelected(False)
        self.keys.refresh()
        if self.dragging() or not self.map_scene().selectedItems():
            self.toolbar.dismiss()
        else:
            self.toolbar.schedule()

    def _editing_changed(self, editing: bool) -> None:
        self.keys.refresh()
        self.toolbar.schedule()  # while typing it holds the text tools

    def _editing_moved(self) -> None:
        self.toolbar.refresh()  # follows the card, and shows the caret line's alignment

    # Zoom and pan
    def zoom(self) -> float:
        return self.transform().m11()

    def _zoomed(self) -> None:
        self.map_scene().set_zoom(self.zoom())
        self.toolbar.refresh()

    def zoom_by(self, factor: float) -> None:
        self.interacted = True
        current = self.zoom()
        factor = max(MIN_ZOOM / current, min(MAX_ZOOM / current, factor))
        self.scale(factor, factor)
        self._zoomed()

    def fit(self) -> None:
        scene = self.map_scene()
        if not scene.cards and not scene.boards:
            self.resetTransform()
            self.centerOn(0, 0)
            self._zoomed()
            return
        rect = QRectF()
        for item in scene.cards.values():
            rect = rect.united(item.scene_body())
        for board in scene.boards.values():
            rect = rect.united(board.frame().translated(board.pos()))
        rect.adjust(-60, -60, 60, 60)
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        if self.zoom() > 1.0:
            self.resetTransform()
        elif self.zoom() < MIN_ZOOM:
            self.resetTransform()
            self.scale(MIN_ZOOM, MIN_ZOOM)
        self.centerOn(rect.center())
        self._zoomed()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        super().resizeEvent(event)
        self.keys.place()

    def showEvent(self, event: QShowEvent | None) -> None:
        super().showEvent(event)
        self.keys.refresh()
        self.map_scene().update_flow()

    def hideEvent(self, event: QHideEvent | None) -> None:
        super().hideEvent(event)
        self.map_scene().update_flow()

    def scrollContentsBy(self, dx: int, dy: int) -> None:
        super().scrollContentsBy(dx, dy)
        if self.toolbar.isVisible():
            self.toolbar.follow()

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
        self.toolbar.dismiss()
        if self._pan_button(event):
            self._pan_from = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)  # type: ignore[union-attr]
            event.accept()
            return
        self._pressed = True
        self._band = self.itemAt(event.position().toPoint()) is None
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
        self._pressed = False
        self._band = False
        self.map_scene().commit()  # a move becomes one undo step
        if self.map_scene().selectedItems():
            self.toolbar.schedule()

    def mouseDoubleClickEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if self.itemAt(event.position().toPoint()) is None:
            self.add_card(self.mapToScene(event.position().toPoint()))
            return
        super().mouseDoubleClickEvent(event)

    def add_card(self, at: QPointF, typed: str = "") -> CardItem:
        scene = self.map_scene()
        item = scene.add_card(at, color=scene.last_color)
        item.is_new = True
        scene.edit_card(item, typed)
        return item

    # Keys
    def event(self, event: QEvent | None) -> bool:
        if (
            event is not None
            and event.type() == QEvent.Type.ShortcutOverride
            and isinstance(event, QKeyEvent)
            and not self._is_app_shortcut(event)
            and (
                self.editing()
                or any(event.matches(k) for k in _HANDLED_SHORTCUTS)
                or self._is_map_shortcut(event)
            )
        ):
            event.accept()  # these keys work on the map, not through the menus
            return True
        return super().event(event)

    @staticmethod
    def _is_app_shortcut(event: QKeyEvent) -> bool:
        """Keys that keep working while typing in a card (a new mind map)."""
        command = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        return bool(command) and event.key() == Qt.Key.Key_M

    @staticmethod
    def _is_map_shortcut(event: QKeyEvent) -> bool:
        command = event.modifiers() & Qt.KeyboardModifier.ControlModifier
        return bool(command) and event.key() in (
            Qt.Key.Key_L,
            Qt.Key.Key_D,
            Qt.Key.Key_I,
            Qt.Key.Key_0,
            Qt.Key.Key_Equal,
            Qt.Key.Key_Plus,
            Qt.Key.Key_Minus,
        )

    def focusNextPrevChild(self, next: bool) -> bool:
        return False  # Tab adds a connected card instead of moving the focus

    def keyReleaseEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space = False
        super().keyReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        if self.editing():
            focus = self.map_scene().focusItem()
            if isinstance(focus, CardEditor | LaneEditor) and event.key() in (
                Qt.Key.Key_Tab,
                Qt.Key.Key_Backtab,
            ):
                focus.keyPressEvent(event)  # the scene would move the focus instead
                return
            super().keyPressEvent(event)
            return
        scene = self.map_scene()
        cards = scene.selected_cards()
        lines = scene.selected_lines()
        single = cards[0] if len(cards) == 1 else None
        key = event.key()
        mods = event.modifiers()
        command = bool(mods & Qt.KeyboardModifier.ControlModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        text = event.text()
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
        elif command and key == Qt.Key.Key_D:
            scene.duplicate_selected()
        elif command and key == Qt.Key.Key_L and single:
            scene.add_task_row(single)
        elif command and key == Qt.Key.Key_I and scene.selected_cards():
            self.choose_icon()
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            scene.delete_selected()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and single and shift:
            scene.edit_card(scene.add_sibling(single))
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F2) and single:
            scene.edit_card(single)
        elif command and key == Qt.Key.Key_0:
            self.fit()
        elif command and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(1.2)
        elif command and key == Qt.Key.Key_Minus:
            self.zoom_by(1 / 1.2)
        elif key == Qt.Key.Key_Tab and single:
            scene.edit_card(scene.add_child(single))
        elif key == Qt.Key.Key_Space:
            self._space = True  # held down (also its repeats): drag to move around
        elif (
            Qt.Key.Key_0 <= key <= Qt.Key.Key_7
            and (cards or lines or scene.colorable_boards())
            and not command
            and not alt
        ):
            scene.set_color(mm.COLORS[key - Qt.Key.Key_0])
        elif key in _ARROWS and (cards or single):
            dx, dy = _ARROWS[Qt.Key(key)]
            if alt:
                step = 1.0 if shift else 10.0
                scene.nudge(dx * step, dy * step)
            elif single is not None:
                other = scene.neighbour(single, dx, dy)
                if other is not None:
                    scene.clearSelection()
                    other.setSelected(True)
                    self.ensureVisible(other.scene_body(), 40, 40)
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_by(1.2)
        elif key == Qt.Key.Key_Minus:
            self.zoom_by(1 / 1.2)
        elif key == Qt.Key.Key_Escape:
            scene.clearSelection()
        elif text and text.isprintable() and text.strip() and not text.isdigit() and not command:
            # Typing on a selected card adds to it; with nothing selected, a new card.
            if single is not None:
                scene.edit_card(single, text)
            elif not cards and not lines:
                self.add_card(self._paste_point(), text)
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
        """Cards copied from a map, a screenshot, files, or text (an outline)."""
        clipboard = QGuiApplication.clipboard()
        data = clipboard.mimeData() if clipboard is not None else None
        if data is None:
            return
        scene = self.map_scene()
        at = self._paste_point()
        if data.hasFormat(MIME):
            scene.paste_fragment(bytes(data.data(MIME).data()).decode("utf-8"), at)
            scene.commit()
            return
        if data.hasUrls() and any(u.isLocalFile() for u in data.urls()):
            self.add_files([Path(u.toLocalFile()) for u in data.urls() if u.isLocalFile()], at)
            return
        image = image_paste.clipboard_image()
        if image is not None:
            self.add_image(image, at)
            return
        if data.hasText():
            scene.add_outline(data.text(), at)

    def add_image(self, image: QImage, at: QPointF) -> CardItem | None:
        scene = self.map_scene()
        if scene.path is not None:
            saved = image_paste.save_image(scene.path, image)
            folder = scene.path.parent
        else:
            # Not saved yet: the image waits in Forge's own folder until it is.
            if scene.store is None:
                scene.store = map_images.new_folder()
            folder = scene.store
            document = folder / (map_images.WAITING_STEM + mm.EXTENSION)
            saved = image_paste.save_image(document, image, subfolder="")
        if saved is None:
            self._notice(tr("Could not save the image in {folder}.", folder=str(folder)))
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

    # Menus (the toolbar does most of this; the menu is the fallback)
    def contextMenuEvent(self, event: QContextMenuEvent | None) -> None:
        if event is None or self.editing():
            return
        scene = self.map_scene()
        self.toolbar.dismiss()
        at = self.mapToScene(event.pos())
        item = self.itemAt(event.pos())
        while item is not None and not isinstance(item, CardItem | LineItem | BoardItem):
            item = item.parentItem()
        menu = QMenu(self)
        if isinstance(item, CardItem):
            if not item.isSelected():
                scene.clearSelection()
                item.setSelected(True)
            self._card_menu(menu, item)
        elif isinstance(item, LineItem):
            if not item.isSelected():
                scene.clearSelection()
                item.setSelected(True)
            self._line_menu(menu, item)
        elif isinstance(item, BoardItem):
            if not item.isSelected():
                scene.clearSelection()
                item.setSelected(True)
            self._board_menu(menu, item, item.mapFromScene(at))
        else:
            menu.addAction(tr("New Card"), lambda: self.add_card(at))
            menu.addAction(tr("Add Board"), lambda: scene.add_board(at))
            menu.addAction(tr("Add Board with Rows"), lambda: scene.add_board(at, rows=True))
            menu.addAction(tr("Paste"), self.paste)
            menu.addSeparator()
            menu.addAction(tr("Fit to Window"), self.fit)
        menu.exec(event.globalPos())

    def _colors(self, menu: QMenu, current: str) -> None:
        scene = self.map_scene()
        colors = menu.addMenu(tr("Color"))
        assert colors is not None
        for number, (color, name) in enumerate(color_names().items()):
            action = QAction(f"{name}\t{number}", colors)
            action.setCheckable(True)
            action.setChecked(current == color)
            action.triggered.connect(lambda _c=False, c=color: scene.set_color(c))
            colors.addAction(action)

    def _card_menu(self, menu: QMenu, item: CardItem) -> None:
        scene = self.map_scene()
        multiple = len(scene.selected_cards()) > 1
        if not multiple:
            menu.addAction(tr("Edit Text") + "\tF2", lambda: scene.edit_card(item))
            menu.addAction(
                tr("Add Connected Card") + "\tTab", lambda: scene.edit_card(scene.add_child(item))
            )
            menu.addAction(tr("Add a checklist row") + "\tCtrl+L", lambda: scene.add_task_row(item))
        self._colors(menu, "" if multiple else item.card.color)
        menu.addAction(tr("Icon...") + "\tCtrl+I", lambda: self.choose_icon(QCursor.pos()))
        if not multiple and item.card.icon:
            menu.addAction(tr("Remove Icon"), lambda: scene.set_icon(""))
        if not multiple:
            menu.addSeparator()
            menu.addAction(tr("Link to File..."), lambda: self.choose_file(item))
            menu.addAction(tr("Link to Web Address..."), lambda: self.choose_web_link(item))
            if item.card.link:
                menu.addAction(tr("Open Link"), lambda: scene.open_requested.emit(item.card.link))
                menu.addAction(tr("Remove Link"), lambda: scene.set_link(item, ""))
        menu.addSeparator()
        menu.addAction(tr("Duplicate") + "\tCtrl+D", scene.duplicate_selected)
        menu.addAction(tr("Copy"), self.copy)
        menu.addAction(tr("Delete"), scene.delete_selected)

    def _board_menu(self, menu: QMenu, board: BoardItem, at: QPointF) -> None:
        part, index = board.part_at(at)
        if part in ("column", "row"):
            board.current = (part, index)
            board.update()
            menu.addAction(tr("Rename"), lambda: board.name(part, index))
            lane = board.current_lane()
            self._colors(menu, lane.color or "default" if lane is not None else "")
            menu.addSeparator()
        menu.addAction(tr("Add Column"), board.add_column)
        menu.addAction(tr("Add Row"), board.add_row)
        layouts = menu.addMenu(tr("Layout"))
        assert layouts is not None
        for layout, label in (
            ("columns", tr("Columns")),
            ("rows", tr("Rows")),
            ("grid", tr("Columns and Rows")),
        ):
            action = QAction(label, layouts)
            action.setCheckable(True)
            action.setChecked(board.layout() == layout)
            action.triggered.connect(lambda _c=False, value=layout: board.set_layout(value))
            layouts.addAction(action)
        if part == "column" and (len(board.board.columns) > 1 or board.board.rows):
            menu.addAction(tr("Remove This Column"), lambda: board.remove_lane("column", index))
        if part == "row" and (len(board.board.rows) > 1 or board.board.columns):
            menu.addAction(tr("Remove This Row"), lambda: board.remove_lane("row", index))
        menu.addSeparator()
        menu.addAction(tr("Remove Board"), self.map_scene().delete_selected)

    def _line_menu(self, menu: QMenu, item: LineItem) -> None:
        scene = self.map_scene()
        self._colors(menu, item.line.color or "default")
        dashed = menu.addAction(tr("Dashed line"))
        assert dashed is not None
        dashed.setCheckable(True)
        dashed.setChecked(item.line.dashed)
        dashed.toggled.connect(scene.set_dashed)
        toggles = (
            (tr("Arrow at the start"), item.line.arrow_start, scene.set_arrow_start),
            (tr("Arrow at the end"), item.line.arrow, scene.set_arrow),
            (tr("Flowing line, from start to end"), item.line.flow, scene.set_flow),
        )
        for label, checked, apply in toggles:
            action = menu.addAction(label)
            assert action is not None
            action.setCheckable(True)
            action.setChecked(checked)
            action.toggled.connect(apply)
        menu.addAction(tr("Reverse the direction"), scene.reverse_lines)
        menu.addAction(tr("Reset where the line meets the cards"), scene.reset_anchors)
        menu.addSeparator()
        menu.addAction(tr("Remove Connection"), scene.delete_selected)

    def choose_file(self, item: CardItem) -> None:
        from forge.ui import file_dialogs

        scene = self.map_scene()
        folder = scene.path.parent if scene.path is not None else Path.home()
        files = file_dialogs.get_open_files(self, tr("Link to File"), str(folder))
        if files and item.alive():
            scene.set_link(item, mm.link_for(Path(files[0]), scene.path))

    def choose_icon(self, at: QPoint | None = None) -> IconPicker | None:
        """Open the icon picker for the selected cards, under the toolbar's icon
        button or at ``at`` (global)."""
        scene = self.map_scene()
        cards = scene.selected_cards()
        if not cards:
            return None
        icons = {item.card.icon for item in cards}
        current = icons.pop() if len(icons) == 1 else ""
        picker = IconPicker(self, scene.theme, current, scene.set_icon)
        if at is None:
            button = self.toolbar.icon
            if self.toolbar.isVisible() and button.isVisible():
                at = button.mapToGlobal(QPoint(0, button.height() + 6))
            else:
                body = cards[0].scene_body()
                at = self.mapToGlobal(self.mapFromScene(body.bottomLeft())) + QPoint(0, 8)
        picker.open_at(at)
        return picker

    def choose_web_link(self, item: CardItem) -> None:
        current = item.card.link if mm.is_web_link(item.card.link) else "https://"
        text, ok = QInputDialog.getText(
            self, tr("Link to Web Address"), tr("Web address:"), text=current
        )
        text = text.strip()
        if ok and text and item.alive():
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
        painter.setFont(body_font())
        painter.drawText(
            viewport.rect(),
            int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
            tr(
                "Double-click anywhere, or just start typing, to add a card.\n"
                "Drop files or paste a screenshot or a list here."
            ),
        )
        painter.end()
