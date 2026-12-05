"""A tab page: the editor, optionally next to (or replaced by) a rendered view."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from forge.core.jsonpos import find_offset, line_and_column
from forge.themes.theme import Theme
from forge.ui.document_tab import DocumentTab
from forge.ui.document_toolbar import (
    PREVIEW,
    SPLIT,
    TEXT,
    VIEW_MODES,
    DocumentToolbar,
    ToolItem,
)
from forge.ui.markdown_render import toggle_task
from forge.ui.previews import MAX_PREVIEW_CHARS, PREVIEW_LANGUAGES, Preview, create_preview
from forge.widgets.json_tree import JsonTree

__all__ = ["PREVIEW", "SPLIT", "TEXT", "VIEW_MODES", "DocumentPage"]

REFRESH_DELAY_MS = 350
ToolProvider = Callable[[DocumentTab], list[ToolItem]]


CONTENT_TOP_GAP = 5
# Languages that open in the Preview view (the mind map is drawn, not read).
OPEN_AS_PREVIEW = ("forgemap",)
# After this long without scrolling, either side may lead again.
SCROLL_LEAD_MS = 250


class DocumentPage(QWidget):
    # A file the preview wants opened in Forge (a Path).
    open_requested = pyqtSignal(object)
    # An image pasted in the preview, at source line and column (-1: the end).
    image_paste_requested = pyqtSignal(int, int)

    def __init__(
        self,
        editor: DocumentTab,
        theme: Theme,
        tools: ToolProvider | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("documentPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.editor = editor
        self._theme = theme
        self.mode = TEXT
        self.preview: Preview | None = None
        self._preview_language = ""
        self._tools = tools
        self.toolbar = DocumentToolbar(theme, self)

        self.splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(editor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.toolbar)
        # A little air between the toolbar and the text (in the editor color).
        layout.addSpacing(CONTENT_TOP_GAP)
        layout.addWidget(self.splitter, 1)
        self.refresh_toolbar()

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(REFRESH_DELAY_MS)
        self._timer.timeout.connect(self.refresh)
        editor.textChanged.connect(self._schedule)
        vertical = editor.verticalScrollBar()
        if vertical is not None:
            vertical.valueChanged.connect(self._sync_scroll)
        # Scrolling is linked both ways. Whichever side the user scrolls leads;
        # the other follows without echoing back until things are quiet again.
        self._scroll_leader: str | None = None
        self._leader_timer = QTimer(self)
        self._leader_timer.setSingleShot(True)
        self._leader_timer.setInterval(SCROLL_LEAD_MS)
        self._leader_timer.timeout.connect(self._release_scroll)
        self._opened_as = ""
        self._applying = False
        # Typing in the Markdown preview: one undo step per burst.
        self._typing = False
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.setInterval(700)
        self._typing_timer.timeout.connect(self._end_typing)
        self._open_as_preview()

    def _open_as_preview(self) -> None:
        """Mind maps show the map, not the JSON, when they open."""
        language = self.editor.language.id
        if language in OPEN_AS_PREVIEW and self._opened_as != language and self.mode == TEXT:
            self._opened_as = language
            self.set_mode(PREVIEW)

    @property
    def supports_preview(self) -> bool:
        return self.editor.language.id in PREVIEW_LANGUAGES

    def set_mode(self, mode: str) -> None:
        if mode not in VIEW_MODES:
            mode = TEXT
        if mode != TEXT and not self.supports_preview:
            mode = TEXT
        self.mode = mode
        self.toolbar.set_mode(mode)
        if mode == TEXT:
            if self.preview is not None:
                self.preview.hide()
            self.editor.show()
            return
        self._ensure_preview()
        assert self.preview is not None
        self.preview.show()
        self.editor.setVisible(mode == SPLIT)
        if mode == SPLIT:
            half = max(1, self.width() // 2)
            self.splitter.setSizes([half, half])
        self.refresh()

    def refresh_toolbar(self) -> None:
        """Show the tools and view buttons that fit the document's language."""
        self.toolbar.set_tools(self._tools(self.editor) if self._tools else [])
        self.toolbar.set_modes_visible(self.supports_preview)
        self.toolbar.set_mode(self.mode if self.supports_preview else TEXT)

    def language_changed(self) -> None:
        """Drop a preview that no longer fits the document's language."""
        self.refresh_toolbar()
        if self.preview is not None and self.editor.language.id != self._preview_language:
            self.preview.shutdown()
            self.preview.deleteLater()
            self.preview = None
        if self.mode != TEXT:
            self.set_mode(self.mode)
        self._open_as_preview()

    def _ensure_preview(self) -> None:
        if self.preview is not None:
            return
        self.preview = create_preview(self.editor.language.id, self._theme)
        self._preview_language = self.editor.language.id
        if self.preview is not None:
            self.splitter.addWidget(self.preview)
            self.preview.scrolled.connect(self._preview_scrolled)
            self.preview.lines_edited.connect(self.apply_lines)
            self.preview.refresh_requested.connect(self.refresh)
            self.preview.image_paste_requested.connect(self.image_paste_requested)
            self.preview.task_toggled.connect(self.toggle_task)
            self.preview.text_edited.connect(self.apply_text)
            self.preview.undo_requested.connect(self._undo)
            self.preview.open_requested.connect(self.open_requested)
            tree = getattr(self.preview, "tree", None)
            if isinstance(tree, JsonTree):
                tree.path_clicked.connect(self.reveal_json_path)

    # Editing Markdown in the preview -----------------------------------------

    def _lines(self) -> list[str]:
        return str(self.editor.text()).split(self._eol())

    def _eol(self) -> str:
        text = str(self.editor.text())
        return "\r\n" if "\r\n" in text else "\n"

    def _replace_lines(self, start: int, end: int, new: list[str]) -> None:
        """Lines start..end (end exclusive) become ``new``: one undo step.
        With start == end the lines are inserted there (also at the end)."""
        editor = self.editor
        eol = self._eol()
        count = int(editor.lines())
        data_text = eol.join(new)
        if start < end:
            first = int(editor.SendScintilla(editor.SCI_POSITIONFROMLINE, start))
            stop = int(editor.SendScintilla(editor.SCI_GETLINEENDPOSITION, min(end, count) - 1))
        elif start < count:
            first = stop = int(editor.SendScintilla(editor.SCI_POSITIONFROMLINE, start))
            data_text += eol
        else:
            first = stop = int(editor.length())
            data_text = eol + data_text
        data = data_text.encode("utf-8")
        editor.beginUndoAction()
        try:
            editor.SendScintilla(editor.SCI_SETTARGETRANGE, first, stop)
            editor.SendScintilla(editor.SCI_REPLACETARGET, len(data), data)
        finally:
            editor.endUndoAction()

    def apply_lines(self, start: int, end: int, text: str, typing: bool) -> None:
        """Markdown typed in the preview. Typing is merged into one undo step
        until a pause or anything else happens."""
        if self.editor.isReadOnly():
            self.refresh()  # put the preview back as it was
            return
        if not typing:
            self._end_typing()
        elif not self._typing:
            self.editor.beginUndoAction()
            self._typing = True
        self._replace_lines(start, end, text.split("\n"))
        if typing:
            self._typing_timer.start()
        written = getattr(self.preview, "written", None)
        if callable(written):
            written(str(self.editor.text()))

    def _end_typing(self) -> None:
        self._typing_timer.stop()
        if self._typing:
            self._typing = False
            self.editor.endUndoAction()

    def insert_at(self, line: int, column: int, text: str) -> tuple[int, int]:
        """``text`` (one line) into the source at line and column, or as a new
        paragraph at the end (line -1). Where the caret goes after it."""
        lines = str(self.editor.text()).replace("\r\n", "\n").split("\n")
        if 0 <= line < len(lines):
            current = lines[line]
            column = min(column, len(current))
            self.apply_lines(line, line + 1, current[:column] + text + current[column:], False)
            return line, column + len(text)
        count = len(lines)
        if lines and lines[-1].strip() == "":
            count -= 1  # reuse the empty last line
            self.apply_lines(
                count, count + 1, ("\n" if count and lines[count - 1].strip() else "") + text, False
            )
        else:
            self.apply_lines(count, count, "\n" + text, False)
            count += 1
        end = len(str(self.editor.text()).replace("\r\n", "\n").split("\n")) - 1
        return end, len(text)

    def edit_after_render(self, line: int, column: int) -> None:
        """Render the preview again, typing on at line and column."""
        activate = getattr(self.preview, "activate_after_render", None)
        if callable(activate):
            activate(line, column)
        self.refresh()

    def apply_text(self, text: str) -> None:
        """The preview changed the document (the mind map): one undo step."""
        editor = self.editor
        if editor.isReadOnly():
            self.refresh()  # put the preview back as it was
            return
        text = text.replace("\n", self._eol())
        data = text.encode("utf-8")
        # Scintilla reports the text as changed twice (removed, then inserted):
        # the preview must not redraw from the empty document in between.
        self._applying = True
        editor.beginUndoAction()
        try:
            editor.SendScintilla(editor.SCI_SETTARGETRANGE, 0, editor.length())
            editor.SendScintilla(editor.SCI_REPLACETARGET, len(data), data)
        finally:
            editor.endUndoAction()
            self._applying = False
        written = getattr(self.preview, "written", None)
        if callable(written):
            written(str(editor.text()))

    def _undo(self, redo: bool) -> None:
        self._end_typing()
        if redo:
            self.editor.redo()
        else:
            self.editor.undo()
        self.refresh()

    def toggle_task(self, line: int) -> None:
        lines = self._lines()
        if 0 <= line < len(lines) and not self.editor.isReadOnly():
            changed = toggle_task(lines[line])
            if changed != lines[line]:
                self._replace_lines(line, line + 1, [changed])

    def reveal_json_path(self, path: tuple[str | int, ...]) -> None:
        """Select the key (or array item) at ``path`` in the editor."""
        text = str(self.editor.text())
        offset = find_offset(text, path)
        if offset is None:
            return
        line, column = line_and_column(text, offset)
        length = _token_length(text, offset)
        editor = self.editor
        start = int(editor.SendScintilla(editor.SCI_POSITIONFROMLINE, line))
        anchor = int(editor.SendScintilla(editor.SCI_POSITIONRELATIVE, start, column))
        caret = int(editor.SendScintilla(editor.SCI_POSITIONRELATIVE, anchor, length))
        editor.SendScintilla(editor.SCI_ENSUREVISIBLEENFORCEPOLICY, line)
        editor.SendScintilla(editor.SCI_SETSEL, anchor, caret)
        editor.SendScintilla(editor.SCI_VERTICALCENTRECARET)
        editor.flash_lines([line])

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.toolbar.apply_theme(theme)
        if self.preview is not None:
            self.preview.apply_theme(theme)
            if self.mode != TEXT:
                self.refresh()

    def _schedule(self) -> None:
        if self.mode == TEXT or self._applying:
            return
        if self.preview is not None and self.preview.live:
            self.refresh()
        else:
            self._timer.start()

    def refresh(self) -> None:
        if self.preview is None or self.mode == TEXT:
            return
        if self.editor.length() > MAX_PREVIEW_CHARS:
            from forge.i18n.translator import tr

            self.preview.show_message(tr("This document is too large to preview."))
            return
        if self.editor.language.id == "csv":
            self.preview.delimiter = self.editor.csv_delimiter
            self.preview.csv_header = self.editor.csv_header
        self.preview.show_document(str(self.editor.text()), self.editor.doc.path)

    def _lead(self, side: str) -> bool:
        """True when ``side`` may drive the other one now."""
        if self._scroll_leader not in (None, side):
            return False
        self._scroll_leader = side
        self._leader_timer.start()
        return True

    def _release_scroll(self) -> None:
        self._scroll_leader = None

    def _sync_scroll(self, value: int) -> None:
        if self.mode != SPLIT or self.preview is None or not self._lead("editor"):
            return
        bar = self.editor.verticalScrollBar()
        maximum = bar.maximum() if bar is not None else 0
        self.preview.scroll_to_ratio(value / maximum if maximum else 0.0)

    def _preview_scrolled(self, ratio: float) -> None:
        if self.mode != SPLIT or not self._lead("preview"):
            return
        bar = self.editor.verticalScrollBar()
        if bar is not None:
            bar.setValue(round(bar.maximum() * ratio))


def _token_length(text: str, offset: int) -> int:
    """Length of the string literal (with quotes) at ``offset``, else of the
    value up to the next delimiter."""
    if offset < len(text) and text[offset] == '"':
        i = offset + 1
        while i < len(text):
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == '"':
                return i + 1 - offset
            i += 1
        return len(text) - offset
    if offset < len(text) and text[offset] in "[{":
        return 1
    end = offset
    while end < len(text) and text[end] not in ",]}\r\n":
        end += 1
    return max(1, len(text[offset:end].rstrip()))
