"""Basic Markdown preview: copy buttons and scrolling linked both ways."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QGuiApplication
from pytestqt.qtbot import QtBot

from forge.core.settings import Settings
from forge.ui.main_window import MainWindow
from forge.ui.previews import MarkdownPreview

LONG = "# Notes\n\n```python\nprint('hi')\n```\n\n" + "\n\n".join(
    f"Paragraph {n}" for n in range(200)
)


def test_copy_button_copies_the_code(qtbot: QtBot) -> None:
    from forge.themes.theme import get_theme

    preview = MarkdownPreview(get_theme("dark"))
    qtbot.addWidget(preview)
    preview.show_document(LONG, None)
    preview.browser.anchorClicked.emit(QUrl("forge-copy:0"))
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None and clipboard.text() == "print('hi')\n"


def test_scrolling_is_linked_both_ways(qtbot: QtBot, tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text(LONG, encoding="utf-8")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    window.resize(1000, 600)
    window.show()
    tab = window.open_path(path)
    assert tab is not None
    window.set_view_mode(tab, "split")
    page = window.page_of(tab)
    preview = page.preview
    assert isinstance(preview, MarkdownPreview)
    qtbot.waitUntil(lambda: (preview.browser.verticalScrollBar().maximum() or 0) > 0)
    editor_bar = tab.verticalScrollBar()
    preview_bar = preview.browser.verticalScrollBar()
    assert editor_bar is not None and preview_bar is not None

    # The preview leads: the editor follows.
    preview_bar.setValue(preview_bar.maximum() // 2)
    assert editor_bar.value() > 0
    page._release_scroll()

    # The editor leads: the preview follows.
    editor_bar.setValue(0)
    assert preview_bar.value() == 0


DOC = "# Title\n\nFirst paragraph\nsecond line\n\n- [ ] milk\n- [x] bread\n\nLast\n"


def _page(qtbot: QtBot, tmp_path: Path):  # type: ignore[no-untyped-def]
    path = tmp_path / "shop.md"
    path.write_text(DOC, encoding="utf-8")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    window.resize(1000, 600)
    window.show()
    tab = window.open_path(path)
    assert tab is not None
    window.set_view_mode(tab, "split")
    return window, tab, window.page_of(tab)


def test_blocks_carry_their_source_lines() -> None:
    from forge.ui.markdown_render import render_body

    body = render_body(DOC, rich=True)
    assert '<p data-line="2-4">' in body
    assert '<li class="task-list-item enabled" data-line="5-6">' in body


def test_edit_a_block_in_the_preview(qtbot: QtBot, tmp_path: Path) -> None:
    from PyQt6.QtCore import QRect

    from forge.ui.block_editor import BlockEditor

    _window, tab, page = _page(qtbot, tmp_path)
    page.edit_block(2, 5, QRect(20, 40, 400, 40))  # the range ends with a blank line
    editor = page.preview.findChild(BlockEditor)
    assert editor is not None
    assert editor.edit.toPlainText() == "First paragraph\nsecond line"
    editor.edit.setPlainText("A new first paragraph")
    qtbot.keyClick(editor.edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert tab.text() == DOC.replace("First paragraph\nsecond line", "A new first paragraph")
    tab.undo()  # one undo step
    assert tab.text() == DOC

    page.edit_block(0, 1, QRect(20, 10, 400, 30))
    editor = next(e for e in page.preview.findChildren(BlockEditor) if e.isVisible())
    editor.edit.setPlainText("# Changed")
    qtbot.keyClick(editor.edit, Qt.Key.Key_Escape)
    assert tab.text() == DOC  # Esc cancels


def test_ticking_a_task_in_the_preview(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.block_editor import toggle_task

    _window, tab, page = _page(qtbot, tmp_path)
    page.preview.task_toggled.emit(5)
    assert "- [x] milk" in tab.text()
    page.preview.task_toggled.emit(6)
    assert "- [ ] bread" in tab.text()
    assert toggle_task("  1. [ ] numbered") == "  1. [x] numbered"
    assert toggle_task("Text with [ ] in it") == "Text with [ ] in it"
