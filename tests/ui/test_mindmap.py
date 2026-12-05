from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage
from pytestqt.qtbot import QtBot

from forge.core import mindmap as mm
from forge.core.mindmap import Anchor
from forge.core.settings import Settings
from forge.ui.main_window import MainWindow
from forge.ui.mindmap import CardItem, LineItem, MindMapPreview, geometry, list_entries

MAP = (
    '{"forgemap": 1, "cards": ['
    '{"id": "c1", "x": 0, "y": 0, "text": "Root"},'
    '{"id": "c2", "x": 300, "y": 0, "text": "Child\\n- [ ] milk\\n- [x] bread",'
    ' "link": "notes.md"}],'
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


def parsed(tab) -> mm.MindMap:  # type: ignore[no-untyped-def]
    return mm.parse(tab.text())


def test_a_map_opens_as_the_map(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, page, preview = open_map(qtbot, tmp_path)
    assert page.mode == "preview"
    assert tab.language.id == "forgemap"
    scene = preview.map_scene
    assert set(scene.cards) == {"c1", "c2"}
    assert len(scene.line_items()) == 1
    assert not tab.is_dirty


def test_every_action_is_one_undo_step(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    steps = [tab.text()]

    def step() -> None:
        assert tab.text() != steps[-1]
        steps.append(tab.text())

    child = scene.cards["c2"]
    scene.toggle_task(child, 1)  # tick "milk"
    step()
    assert parsed(tab).card("c2").text == "Child\n- [x] milk\n- [x] bread"  # type: ignore[union-attr]
    scene.clearSelection()
    child.setSelected(True)
    scene.set_color("orange")
    step()
    child.setPos(child.pos() + QPointF(40, 80))
    scene.commit()  # the end of a drag
    step()
    line = scene.line_items()[0]
    scene.move_line_end(line, "target", child, Anchor("t", 0.25))
    step()
    assert parsed(tab).lines[0].target_anchor == Anchor("t", 0.25)
    for expected in reversed(steps[:-1]):
        preview.canvas.undo_requested.emit(False)
        assert tab.text() == expected
    assert scene.cards["c2"].card.color == "default"  # the canvas follows


def test_lines_keep_the_sides_they_were_drawn_from(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    for line in scene.line_items():
        line.setSelected(True)
    scene.delete_selected()
    root, child = scene.cards["c1"], scene.cards["c2"]
    top = geometry.point(root.scene_body(), Anchor("t", 0.5))
    scene.start_link(root, root.anchor_at(top))
    scene.drag_link(child.scene_body().center(), False)
    assert child.target
    landing = geometry.point(child.scene_body(), Anchor("b", 0.75))
    scene.finish_link(landing, False)
    line = parsed(tab).lines[0]
    assert line.source_anchor == Anchor("t", 0.5)  # not popped to the right side
    assert line.target_anchor == Anchor("b", 0.75)  # snapped to a magnet
    child.setPos(-500, 300)  # moving a card never moves the anchors
    item = scene.line_items()[0]
    assert item.path().pointAtPercent(0) == geometry.point(root.scene_body(), Anchor("t", 0.5))
    # Dropped on empty canvas: a new card, ready for its text.
    scene.start_link(root, Anchor("r", 0.5))
    new = scene.finish_link(QPointF(0, 400), False)
    assert isinstance(new, CardItem) and new.editor is not None


def test_a_line_end_moves_to_another_card_and_back(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    third = scene.add_card(QPointF(0, 300), "Third")
    scene.commit()
    line = scene.line_items()[0]
    scene.move_line_end(line, "target", third, Anchor("l", 0.5))
    assert parsed(tab).lines[0].target == third.card.id
    scene.move_line_end(line, "target", scene.cards["c1"], Anchor("l", 0.5))
    assert parsed(tab).lines[0].target == third.card.id  # not onto its own other end


def test_typing_cards_quickly(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path, "")
    canvas = preview.canvas
    canvas.setFocus()
    qtbot.keyClicks(canvas, "First")  # typing on an empty map starts a card
    qtbot.keyClick(canvas, Qt.Key.Key_Return)  # keeps it and starts the next one
    qtbot.keyClicks(canvas, "Second")
    qtbot.keyClick(canvas, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    qtbot.keyClicks(canvas, "note")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)  # a connected card
    qtbot.keyClicks(canvas, "Child")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    qtbot.keyClick(canvas, Qt.Key.Key_Return)  # Enter on an empty card stops
    cards = parsed(tab).cards
    assert [c.text for c in cards] == ["First", "Second\nnote", "Child"]
    assert parsed(tab).lines == [
        mm.Line(cards[1].id, cards[2].id, Anchor("r", 0.5), Anchor("l", 0.5))
    ]
    assert preview.map_scene.editing_card() is None


def test_checklist_rows_while_typing(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    canvas = preview.canvas
    canvas.setFocus()
    scene = preview.map_scene
    scene.clearSelection()
    scene.cards["c1"].setSelected(True)
    qtbot.keyClick(canvas, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClicks(canvas, "eggs")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)  # in a checklist: the next row
    qtbot.keyClicks(canvas, "jam")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    qtbot.keyClick(canvas, Qt.Key.Key_Return)  # an empty row ends the list
    assert parsed(tab).card("c1").text == "Root\n- [ ] eggs\n- [ ] jam"  # type: ignore[union-attr]
    assert mm.progress(scene.cards["c1"].card.text) == (0, 2)


def test_selected_card_keys(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    canvas = preview.canvas
    canvas.setFocus()
    scene = preview.map_scene
    scene.clearSelection()
    scene.cards["c1"].setSelected(True)
    qtbot.keyClick(canvas, Qt.Key.Key_Right)  # arrows move between cards
    assert scene.selected_cards() == [scene.cards["c2"]]
    qtbot.keyClick(canvas, Qt.Key.Key_7)
    assert parsed(tab).card("c2").color == "orange"  # type: ignore[union-attr]
    qtbot.keyClick(canvas, Qt.Key.Key_Right, Qt.KeyboardModifier.AltModifier)
    assert parsed(tab).card("c2").x == 310  # type: ignore[union-attr]
    qtbot.keyClick(canvas, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert len(parsed(tab).cards) == 3
    qtbot.keyClicks(canvas, "!")  # typing adds to the selected card
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    assert parsed(tab).cards[-1].text.endswith("bread!")


def test_files_and_outlines_become_cards(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    picture = tmp_path / "shot.png"
    image = QImage(400, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("orange"))
    image.save(str(picture))
    added = preview.canvas.add_files([picture, tmp_path / "notes.md"], QPointF(0, 300))
    assert [i.card.link for i in added] == ["shot.png", "notes.md"]
    assert added[0].picture is not None

    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setText(
        "Trip\n  - Tickets\n    - [ ] train\n    - [x] hotel\n  - https://example.com\n"
    )
    preview.canvas.paste()
    mind_map = parsed(tab)
    cards = mind_map.cards[-3:]
    assert [(c.text, c.link) for c in cards] == [
        ("Trip", ""),
        ("Tickets\n- [ ] train\n- [x] hotel", ""),
        ("", "https://example.com"),
    ]
    assert mm.Line(cards[0].id, cards[1].id, Anchor("r", 0.5), Anchor("l", 0.5)) in mind_map.lines
    assert any(ln.source == cards[0].id and ln.target == cards[2].id for ln in mind_map.lines)


def test_pasting_a_screenshot_saves_it_next_to_the_map(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, _preview = open_map(qtbot, tmp_path)
    image = QImage(64, 32, QImage.Format.Format_RGB32)
    image.fill(QColor("teal"))
    clipboard = QGuiApplication.clipboard()
    assert clipboard is not None
    clipboard.setImage(image)
    tab.paste()  # Edit > Paste reaches the map too
    card = parsed(tab).cards[-1]
    assert card.link.startswith("images/ideas-") and card.link.endswith(".png")
    assert (tmp_path / card.link).is_file()


def test_copy_and_paste_cards_with_their_lines(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    for item in scene.cards.values():
        item.setSelected(True)
    preview.canvas.copy()
    preview.canvas.paste()
    mind_map = parsed(tab)
    assert len(mind_map.cards) == 4 and len(mind_map.lines) == 2


def test_line_style_from_the_toolbar(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    scene.clearSelection()
    line = scene.line_items()[0]
    line.setSelected(True)
    toolbar = preview.canvas.toolbar
    toolbar._appear()
    assert toolbar.isVisible() and toolbar.dashed.isVisible()
    assert not toolbar.checklist.isVisible()
    toolbar.swatches["green"].click()
    toolbar.dashed.click()
    toolbar.arrow.click()
    saved = parsed(tab).lines[0]
    assert (saved.color, saved.dashed, saved.arrow) == ("green", True, True)
    toolbar.reset.click()
    assert parsed(tab).lines[0].source_anchor is None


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


def test_geometry() -> None:
    rect = QRectF(0, 0, 100, 40)
    assert geometry.point(rect, Anchor("b", 0.25)) == QPointF(25, 40)
    assert geometry.nearest(rect, QPointF(52, -3), snap=4) == Anchor("t", 0.5)
    assert geometry.nearest(rect, QPointF(60, -3)) == Anchor("t", 0.6)
    assert geometry.facing(rect, QPointF(400, 20)) == Anchor("r", 0.5)
    path = geometry.curve(QPointF(0, 0), "t", QPointF(100, 100), "l")
    assert path.pointAtPercent(0.01).y() < 0  # leaves straight up
    assert list_entries("- a\n  * b\n\n+ c\n- [x] done\n") == ["a", "b", "c", "done"]
    assert isinstance(LineItem, type)


def test_drawing_a_line_with_the_mouse(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    for line in scene.line_items():
        line.setSelected(True)
    scene.delete_selected()
    viewport = canvas.viewport()
    assert viewport is not None
    root, child = scene.cards["c1"], scene.cards["c2"]
    start = canvas.mapFromScene(geometry.point(root.scene_body(), Anchor("b", 0.5)))
    end = canvas.mapFromScene(geometry.point(child.scene_body(), Anchor("t", 0.5)))
    before = root.pos()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(viewport, start + (end - start) / 2)
    qtbot.mouseMove(viewport, end)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    assert root.pos() == before  # the border draws a line, it does not move the card
    line = parsed(tab).lines[0]
    assert (line.source_anchor, line.target_anchor) == (Anchor("b", 0.5), Anchor("t", 0.5))
    # The middle of a card moves it, as one undo step.
    middle = canvas.mapFromScene(child.scene_body().center())
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=middle)
    qtbot.mouseMove(viewport, middle + QPointF(30, 40).toPoint())
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=middle + QPointF(30, 40).toPoint())
    assert parsed(tab).card("c2").y != 0  # type: ignore[union-attr]


def test_alt_drag_copies_and_the_handle_sets_the_width(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    viewport = canvas.viewport()
    assert viewport is not None
    root = scene.cards["c1"]
    middle = canvas.mapFromScene(root.scene_body().center())
    moved = middle + QPointF(0, 120).toPoint()
    alt = Qt.KeyboardModifier.AltModifier
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, alt, middle)
    qtbot.mouseMove(viewport, moved)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, alt, moved)
    cards = parsed(tab).cards
    assert len(cards) == 3 and [c.text for c in cards].count("Root") == 2
    scene.clearSelection()
    root.setSelected(True)
    handle = canvas.mapFromScene(root.mapToScene(root.handle_rect().center()))
    wider = handle + QPointF(100, 0).toPoint()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=handle)
    qtbot.mouseMove(viewport, wider)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=wider)
    width = parsed(tab).card("c1").width  # type: ignore[union-attr]
    assert width > 200 and width % 8 == 0
