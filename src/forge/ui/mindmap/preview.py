"""The map view of a .forgemap document."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QCursor, QDesktopServices, QResizeEvent
from PyQt6.QtWidgets import QToolTip, QWidget

from forge.core import mindmap as mm
from forge.editor.lexers import PLAIN_TEXT, language_for_path
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.mindmap.scene import MapScene
from forge.ui.mindmap.view import MapView
from forge.ui.previews import Preview

# Files that open in Forge; anything else opens in its own app.
_TEXT_SUFFIXES = ("", ".txt", ".log", ".text", mm.EXTENSION)


def opens_in_forge(path: Path) -> bool:
    if path.is_dir():
        return False
    return language_for_path(path) is not PLAIN_TEXT or path.suffix.lower() in _TEXT_SUFFIXES


class MindMapPreview(Preview):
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
        try:
            mind_map = mm.parse(text.replace("\r\n", "\n"))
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
        self.canvas.toolbar.apply_theme(theme)
        self.canvas.keys.apply_theme(theme)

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
