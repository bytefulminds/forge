"""Rich Markdown preview. Needs the web extra and a browser engine, so it is
opt-in: FORGE_TEST_WEBENGINE=1 uv run pytest tests/ui/test_web_preview.py"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from forge.themes.theme import get_theme

pytestmark = pytest.mark.skipif(
    not os.environ.get("FORGE_TEST_WEBENGINE")
    or importlib.util.find_spec("PyQt6.QtWebEngineWidgets") is None,
    reason="set FORGE_TEST_WEBENGINE=1 with the web extra installed",
)


def test_mermaid_diagram_is_drawn(qtbot: QtBot) -> None:
    from forge.ui.web_preview import WebMarkdownPreview

    preview = WebMarkdownPreview(get_theme("dark", True))
    qtbot.addWidget(preview)
    preview.show()
    preview.show_document("# Hi\n\n```mermaid\ngraph LR\n  A-->B\n```\n", None)
    page = preview.web.page()
    assert page is not None
    result: list[object] = []

    def probe() -> None:
        page.runJavaScript("document.querySelectorAll('svg').length", result.append)

    def drawn() -> None:
        probe()
        assert result and result[-1] == 1

    qtbot.waitUntil(drawn, timeout=20_000)


def test_copy_button_and_scroll_signal(qtbot: QtBot) -> None:
    from PyQt6.QtGui import QGuiApplication

    from forge.ui.web_preview import WebMarkdownPreview

    preview = WebMarkdownPreview(get_theme("dark", True))
    qtbot.addWidget(preview)
    preview.resize(600, 300)
    preview.show()
    text = "```sh\necho hi\n```\n\n" + "\n\n".join(f"Line {n}" for n in range(300))
    preview.show_document(text, None)
    page = preview.web.page()
    assert page is not None
    found: list[object] = []
    qtbot.waitUntil(
        lambda: (
            page.runJavaScript("document.querySelectorAll('a.copy').length", found.append)
            or (bool(found) and found[-1] == 1)
        ),
        timeout=20_000,
    )
    page.runJavaScript("document.querySelector('a.copy').click()")
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    qtbot.waitUntil(lambda: clipboard.text() == "echo hi\n", timeout=5_000)

    ratios: list[float] = []
    preview.scrolled.connect(ratios.append)
    page.runJavaScript("window.scrollTo(0, 400)")
    qtbot.waitUntil(lambda: bool(ratios) and ratios[-1] > 0, timeout=5_000)


def _run(qtbot: QtBot, page, script: str) -> object:  # type: ignore[no-untyped-def]
    results: list[object] = []
    page.runJavaScript(script, results.append)
    qtbot.waitUntil(lambda: bool(results), timeout=10_000)
    return results[0]


def test_typing_in_the_preview(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from forge.core.settings import Settings
    from forge.ui.main_window import MainWindow
    from forge.ui.web_preview import WebMarkdownPreview

    monkeypatch.delenv("FORGE_BASIC_MARKDOWN", raising=False)
    doc = "# Title\n\nSome text\n\n- [ ] milk\n- bread\n"
    path = tmp_path / "notes.md"
    path.write_text(doc, encoding="utf-8")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    window.resize(900, 600)
    window.show()
    tab = window.open_path(path)
    assert tab is not None
    window.set_view_mode(tab, "preview")
    preview = window.page_of(tab).preview
    assert isinstance(preview, WebMarkdownPreview)
    page = preview.web.page()
    assert page is not None
    qtbot.waitUntil(
        lambda: _run(qtbot, page, "document.querySelectorAll('[data-line]').length") == 5,
        timeout=20_000,
    )
    qtbot.waitUntil(lambda: _run(qtbot, page, "bridge !== null") is True, timeout=10_000)

    # Click the end of the paragraph: it turns into its Markdown, ready to type.
    _run(
        qtbot,
        page,
        """(() => { const p = document.querySelector('p'); const r = p.getBoundingClientRect();
        const range = document.createRange(); range.selectNodeContents(p);
        const end = range.getClientRects(); const last = end[end.length - 1];
        p.dispatchEvent(new MouseEvent('click', {bubbles: true,
          clientX: last.right - 1, clientY: last.top + last.height / 2})); return 1; })()""",
    )
    assert _run(qtbot, page, "document.querySelector('.forge-raw').textContent") == "Some text"
    _run(qtbot, page, "document.execCommand('insertText', false, ' more'); 1")
    qtbot.waitUntil(lambda: "Some text more\n" in tab.text(), timeout=5_000)
    assert tab.text() == doc.replace("Some text", "Some text more")

    # Enter at the end: a new paragraph below, being typed in.
    _run(
        qtbot,
        page,
        "document.querySelector('.forge-raw').dispatchEvent("
        "new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); 1",
    )
    qtbot.waitUntil(
        lambda: _run(qtbot, page, "document.querySelector('.forge-raw') !== null") is True,
        timeout=5_000,
    )
    _run(qtbot, page, "document.execCommand('insertText', false, 'Next'); 1")
    qtbot.waitUntil(lambda: "Some text more\n\nNext\n" in tab.text(), timeout=5_000)

    # Esc shows it formatted again.
    _run(
        qtbot,
        page,
        "document.querySelector('.forge-raw').dispatchEvent("
        "new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); 1",
    )
    qtbot.waitUntil(
        lambda: _run(qtbot, page, "document.querySelectorAll('p').length") == 2, timeout=5_000
    )
    assert _run(qtbot, page, "document.querySelector('.forge-raw')") is None

    # Enter in a list item continues the list, with a fresh box for a task.
    _run(
        qtbot,
        page,
        """(() => { const li = document.querySelector('li');
        const r = li.getBoundingClientRect();
        li.dispatchEvent(new MouseEvent('click', {bubbles: true,
          clientX: r.right - 2, clientY: r.top + r.height / 2})); return 1; })()""",
    )
    raw = _run(qtbot, page, "document.querySelector('.forge-raw').textContent")
    assert raw == "- [ ] milk"
    _run(
        qtbot,
        page,
        """(() => { const raw = document.querySelector('.forge-raw');
        const s = window.getSelection(); s.selectAllChildren(raw); s.collapseToEnd();
        raw.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
        return 1; })()""",
    )
    qtbot.waitUntil(lambda: "- [ ] milk\n- [ ] \n- bread" in tab.text(), timeout=5_000)

    # Ticking a box changes the document without editing.
    preview.task_toggled.emit(6)
    assert "- [x] milk" in tab.text()

    # A screenshot pasted while typing: saved next to the document, linked at the caret.
    from PyQt6.QtGui import QColor, QGuiApplication, QImage

    image = QImage(24, 12, QImage.Format.Format_RGB32)
    image.fill(QColor("tomato"))
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setImage(image)
    _run(
        qtbot,
        page,
        """(() => { const h = document.querySelector('h1'); const r = h.getBoundingClientRect();
        h.dispatchEvent(new MouseEvent('click', {bubbles: true,
          clientX: r.left + 2, clientY: r.top + r.height / 2})); return 1; })()""",
    )
    _run(
        qtbot,
        page,
        """(() => { const raw = document.querySelector('.forge-raw');
        const s = window.getSelection(); s.selectAllChildren(raw); s.collapseToEnd();
        const data = new DataTransfer();
        data.items.add(new File([new Uint8Array([1])], 'shot.png', {type: 'image/png'}));
        raw.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true}));
        return 1; })()""",
    )
    qtbot.waitUntil(lambda: "# Title![Screenshot](images/notes-" in tab.text(), timeout=5_000)
    assert any((tmp_path / "images").iterdir())
    # ... and the heading is being typed in again, after the link.
    qtbot.waitUntil(
        lambda: _run(qtbot, page, "document.querySelector('.forge-raw') !== null") is True,
        timeout=5_000,
    )
