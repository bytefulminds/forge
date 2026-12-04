"""Edit Markdown in the preview: double-click a block and its source lines
open in a small editor right over it. Ctrl+Enter (or clicking elsewhere)
puts the text back into the document as one undo step, Esc cancels."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QEvent, QObject, QRect, Qt
from PyQt6.QtGui import QFont, QKeyEvent
from PyQt6.QtWidgets import QFrame, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from forge.i18n.translator import tr

MIN_WIDTH, MIN_HEIGHT, MAX_HEIGHT = 320, 72, 420


def source_range(lines: list[str], start: int, end: int) -> tuple[int, int]:
    """``start..end`` (end exclusive) without the blank lines a block's range
    can end with, and inside the document."""
    end = min(end, len(lines))
    start = max(0, min(start, end))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return start, end


def toggle_task(line: str) -> str:
    """``- [ ] task`` <-> ``- [x] task`` (also ``*``, ``+`` and numbered items)."""
    for empty, done in (("[ ]", "[x]"), ("[x]", "[ ]"), ("[X]", "[ ]")):
        marker = line.find(empty)
        if marker >= 0 and not line[:marker].strip(" \t-*+0123456789.)"):
            return line[:marker] + done + line[marker + 3 :]
    return line


class BlockEditor(QFrame):
    """A plain text box over the preview, for the lines of one block."""

    def __init__(
        self,
        parent: QWidget,
        text: str,
        rect: QRect,
        apply: Callable[[str], None],
        font: QFont,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("blockEditor")
        self._apply = apply
        self._done = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 4)
        layout.setSpacing(2)
        self.edit = QPlainTextEdit(self)
        self.edit.setObjectName("blockEditorText")
        self.edit.setFont(font)
        self.edit.setPlainText(text)
        self.edit.setTabChangesFocus(False)
        self.edit.installEventFilter(self)
        layout.addWidget(self.edit, 1)
        hint = QLabel(tr("Ctrl+Enter applies, Esc cancels"), self)
        hint.setObjectName("resultNote")
        layout.addWidget(hint)
        lines = max(1, text.count("\n") + 1)
        height = min(MAX_HEIGHT, max(MIN_HEIGHT, lines * 20 + 48, rect.height() + 40))
        width = max(MIN_WIDTH, rect.width() + 12)
        area = parent.rect()
        width = min(width, area.width() - 8)
        left = max(4, min(rect.left() - 6, area.width() - width - 4))
        top = max(4, min(rect.top() - 6, area.height() - height - 4))
        self.setGeometry(left, top, width, height)
        self.show()
        self.raise_()
        self.edit.setFocus()
        cursor = self.edit.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.edit.setTextCursor(cursor)

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if watched is self.edit and event is not None:
            if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
                enter = event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                if enter and event.modifiers() & (
                    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
                ):
                    self.finish(True)
                    return True
                if event.key() == Qt.Key.Key_Escape:
                    self.finish(False)
                    return True
            elif event.type() == QEvent.Type.FocusOut:
                self.finish(True)  # clicking elsewhere keeps the change
        return super().eventFilter(watched, event)

    def finish(self, keep: bool) -> None:
        if self._done:
            return
        self._done = True
        text = self.edit.toPlainText()
        self.hide()
        self.deleteLater()
        if keep:
            self._apply(text)
