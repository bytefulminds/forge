"""Basic Markdown preview: copy buttons and scrolling linked both ways."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QUrl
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


def test_typing_in_the_preview_edits_lines_with_one_undo_step(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, page = _page(qtbot, tmp_path)
    page.apply_lines(2, 4, "First paragraph\nsecond line!", True)
    page.apply_lines(2, 4, "First paragraph\nsecond line!!", True)
    page.apply_lines(0, 1, "# New title", False)  # anything else ends the typing step
    assert tab.text().startswith("# New title\n\nFirst paragraph\nsecond line!!\n")
    page._undo(False)
    assert tab.text().startswith("# Title\n\nFirst paragraph\nsecond line!!\n")
    page._undo(False)
    assert tab.text() == DOC


def test_lines_can_be_inserted_anywhere(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, page = _page(qtbot, tmp_path)
    count = len(DOC.split("\n"))
    page.apply_lines(count, count, "\nAfter", False)  # past the end
    assert tab.text() == DOC + "\n\nAfter"
    page.apply_lines(1, 1, "Inserted", False)  # before line 1
    assert tab.text().startswith("# Title\nInserted\n\nFirst")


def test_ticking_a_task_in_the_preview(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.markdown_render import toggle_task

    _window, tab, page = _page(qtbot, tmp_path)
    page.preview.task_toggled.emit(5)
    assert "- [x] milk" in tab.text()
    page.preview.task_toggled.emit(6)
    assert "- [ ] bread" in tab.text()
    assert toggle_task("  1. [ ] numbered") == "  1. [x] numbered"
    assert toggle_task("Text with [ ] in it") == "Text with [ ] in it"


def test_inline_code_color_from_the_status_bar(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.themes.tokens import MARK_COLORS
    from forge.ui import markdown_render

    path = tmp_path / "notes.md"
    path.write_text("Some `code` here\n", encoding="utf-8")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    tab = window.open_path(path)
    assert tab is not None
    assert not window.status.code_color.isHidden()
    try:
        window._code_color_actions["red"].trigger()
        assert window.settings.appearance.inline_code_color == "red"
        assert Settings.load().appearance.inline_code_color == "red"
        assert window._code_color_actions["red"].isChecked()
        window.set_view_mode(tab, "preview")
        preview = window.page_of(tab).preview
        assert isinstance(preview, MarkdownPreview)
        document = preview.browser.document()
        assert document is not None
        color = MARK_COLORS["red"][0 if window.theme.is_dark else 1]
        assert color in document.defaultStyleSheet()
        window.set_inline_code_color("")
        assert window._code_color_actions[""].isChecked()
    finally:
        markdown_render.inline_code_color = ""
    other = window.new_document()
    window.status.show_tab(other)
    assert window.status.code_color.isHidden()
