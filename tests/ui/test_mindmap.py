from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from pytestqt.qtbot import QtBot

from forge.core import mindmap as mm
from forge.core.settings import Settings
from forge.ui.main_window import MainWindow
from forge.ui.mindmap import CardItem, LineItem, MindMapPreview, connection, list_entries

MAP = (
    '{"forgemap": 1, "cards": ['
    '{"id": "c1", "x": 0, "y": 0, "text": "Root"},'
    '{"id": "c2", "x": 300, "y": 0, "text": "Child", "link": "notes.md"}],'
    ' "lines": [{"from": "c1", "to": "c2"}]}\n'
)


def open_map(qtbot: QtBot, tmp_path: Path, text: str = MAP):  # type: ignore[no-untyped-def]
    path = tmp_path / "ideas.forgemap"
    path.write_text(text, encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes\n", encoding="utf-8")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    window.resize(1000, 700)
    window.show()
    tab = window.open_path(path)
    assert tab is not None
    page = window.page_of(tab)
    assert isinstance(page.preview, MindMapPreview)
    return window, tab, page, page.preview


def test_a_map_opens_as_the_map(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, page, preview = open_map(qtbot, tmp_path)
    assert page.mode == "preview"
    assert tab.language.id == "forgemap"
    scene = preview.map_scene
    assert set(scene.cards) == {"c1", "c2"}
    assert len([i for i in scene.items() if isinstance(i, LineItem)]) == 1
    assert not tab.is_dirty


def test_changes_on_the_canvas_are_undo_steps_in_the_document(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    root = scene.cards["c1"]
    child = scene.add_child(root)
    assert child.pos().x() > scene.cards["c2"].pos().x() - 1  # beside the other child
    assert child.pos().y() > scene.cards["c2"].pos().y()  # and below it
    scene.card_edited(child, "Grandchild idea")
    assert tab.is_dirty
    after_add = mm.parse(tab.text())
    assert [c.text for c in after_add.cards][-1] == "Grandchild idea"
    assert mm.Line("c1", child.card.id) in after_add.lines

    scene.clearSelection()
    scene.cards["c2"].setSelected(True)
    scene.set_color("green")
    assert mm.parse(tab.text()).card("c2").color == "green"  # type: ignore[union-attr]

    preview.canvas.undo_requested.emit(False)  # Ctrl+Z on the canvas
    assert mm.parse(tab.text()).card("c2").color == "default"  # type: ignore[union-attr]
    assert scene.cards["c2"].card.color == "default"  # the canvas follows
    preview.canvas.undo_requested.emit(False)
    assert len(scene.cards) == 2
    preview.canvas.undo_requested.emit(True)
    assert len(scene.cards) == 3


def test_a_new_idea_left_empty_disappears(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    before = tab.text()
    item = preview.canvas.add_idea(QPointF(0, 300))
    assert item.text.editing
    qtbot.keyClick(preview.canvas, Qt.Key.Key_Escape)
    assert len(preview.map_scene.cards) == 2
    assert tab.text() == before


def test_typing_an_idea_in_place(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    canvas = preview.canvas
    canvas.setFocus()
    item = canvas.add_idea(QPointF(0, 300))
    qtbot.keyClicks(canvas, "Two")
    qtbot.keyClick(canvas, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    qtbot.keyClicks(canvas, "lines")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    assert not item.text.editing
    assert mm.parse(tab.text()).cards[-1].text == "Two\nlines"


def test_connecting_by_dragging_a_dot(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    scene.delete_selected()  # nothing selected: no change
    for line in list(scene.items()):
        if isinstance(line, LineItem):
            line.setSelected(True)
    scene.delete_selected()
    assert mm.parse(tab.text()).lines == []
    root, child = scene.cards["c1"], scene.cards["c2"]
    scene.start_link(root, root.scene_body().center())
    scene.drag_link(child.scene_body().center())
    assert child.target
    scene.finish_link(child.scene_body().center())
    assert mm.parse(tab.text()).lines == [mm.Line("c1", "c2")]
    # Dropped on empty canvas: a new connected idea, ready for its text.
    scene.start_link(root, root.scene_body().center())
    new = scene.finish_link(QPointF(0, 400))
    assert isinstance(new, CardItem) and new.text.editing


def test_files_and_lists_become_ideas(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    picture = tmp_path / "shot.png"
    image = QImage(400, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("orange"))
    image.save(str(picture))
    added = preview.canvas.add_files([picture, tmp_path / "notes.md"], QPointF(0, 300))
    assert [i.card.link for i in added] == ["shot.png", "notes.md"]
    assert added[0].picture is not None  # images show as a picture
    assert added[0].card.text == "" and added[1].card.text == "notes"

    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setText("- [ ] milk\n* bread\n\nhttps://example.com\n")
    preview.canvas.paste()
    cards = mm.parse(tab.text()).cards
    assert [(c.text, c.link) for c in cards[-3:]] == [
        ("milk", ""),
        ("bread", ""),
        ("", "https://example.com"),
    ]


def test_pasting_a_screenshot_saves_it_next_to_the_map(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, _preview = open_map(qtbot, tmp_path)
    image = QImage(64, 32, QImage.Format.Format_RGB32)
    image.fill(QColor("teal"))
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setImage(image)
    tab.paste()  # Edit > Paste reaches the map too
    card = mm.parse(tab.text()).cards[-1]
    assert card.link.startswith("images/ideas-") and card.link.endswith(".png")
    assert (tmp_path / card.link).is_file()


def test_copy_and_paste_ideas_with_their_lines(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    for item in scene.cards.values():
        item.setSelected(True)
    preview.canvas.copy()
    clipboard = QGuiApplication.clipboard()
    data = clipboard.mimeData() if clipboard is not None else None
    assert data is not None and data.text() == "Root\nChild"
    preview.canvas.paste()
    mind_map = mm.parse(tab.text())
    assert len(mind_map.cards) == 4 and len(mind_map.lines) == 2


def test_links_open_in_forge(qtbot: QtBot, tmp_path: Path) -> None:
    window, _tab, _page, preview = open_map(qtbot, tmp_path)
    preview.map_scene.open_requested.emit("notes.md")
    current = window.current_tab()
    assert current is not None and current.doc.path == (tmp_path / "notes.md").resolve()


def test_a_broken_map_says_so_and_recovers(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path, '{"cards": [')
    assert preview.currentWidget() is preview.message
    tab.setText(MAP)
    assert preview.currentWidget() is preview.view
    assert len(preview.map_scene.cards) == 2


def test_new_mind_map(qtbot: QtBot) -> None:
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    tab = window.new_mind_map()
    assert window.tabs.count() == 1  # replaced the empty untitled document
    assert tab.language.id == "forgemap" and not tab.is_dirty
    assert window.page_of(tab).mode == "preview"
    assert mm.parse(tab.text()) == mm.MindMap()


def test_helpers() -> None:
    from PyQt6.QtCore import QRectF

    assert list_entries("- a\n  * b\n\n+ c\n- [x] done\n") == ["a", "b", "c", "done"]
    side = connection(QRectF(0, 0, 100, 40), QRectF(300, 100, 100, 40))
    assert side.pointAtPercent(0) == QPointF(100, 20)  # leaves from the right side
    above = connection(QRectF(0, 0, 100, 40), QRectF(10, 200, 100, 40))
    assert above.pointAtPercent(0) == QPointF(50, 40)  # straight down
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile("/tmp/x.md")])
    assert data.hasUrls()
