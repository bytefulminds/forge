from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QAction, QColor, QGuiApplication, QImage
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
    shift = Qt.KeyboardModifier.ShiftModifier
    qtbot.keyClicks(canvas, "First")  # typing on an empty map starts a card
    qtbot.keyClick(canvas, Qt.Key.Key_Return, shift)  # keeps it and starts the next one
    qtbot.keyClicks(canvas, "Second")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)  # Enter: a new line in the card
    qtbot.keyClicks(canvas, "note")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)  # a connected card
    qtbot.keyClicks(canvas, "Child")
    qtbot.keyClick(canvas, Qt.Key.Key_Return, shift)
    qtbot.keyClick(canvas, Qt.Key.Key_Return, shift)  # on an empty card: stop
    cards = parsed(tab).cards
    assert [c.text for c in cards] == ["First", "Second\nnote", "Child"]
    assert parsed(tab).lines == [
        mm.Line(cards[1].id, cards[2].id, Anchor("r", 0.5), Anchor("l", 0.5))
    ]
    assert preview.map_scene.editing_card() is None


def test_new_cards_carry_the_color_on(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    scene.clearSelection()
    scene.cards["c1"].setSelected(True)
    scene.set_color("green")
    child = scene.add_child(scene.cards["c1"])
    sibling = scene.add_sibling(scene.cards["c1"])
    assert child.card.color == sibling.card.color == "green"
    free = preview.canvas.add_card(QPointF(0, 600), "Loose")
    assert free.card.color == "green"  # the color last used
    free.finish_edit()
    assert parsed(tab).cards[-1].color == "green"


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
    qtbot.keyClicks(canvas, "note")
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    text = parsed(tab).card("c1").text  # type: ignore[union-attr]
    assert text == "Root\n- [ ] eggs\n- [ ] jam\nnote"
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
    qtbot.keyClick(canvas, Qt.Key.Key_6)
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
    shot = added[0]
    assert shot.picture is not None and shot._title is None
    # A picture can have a title: the title goes above it, the description below.
    shot.card.text = "Dashboard\nThe first version"
    shot.relayout()
    assert shot._title is not None and len(shot._texts) == 2
    picture_top = shot._picture_at.y()
    assert shot._title.at.y() < picture_top < shot._texts[1].at.y()
    assert shot._divider is None  # the picture separates them already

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
    saved = parsed(tab).lines[0]  # the facing sides, placed once and kept
    assert (saved.source_anchor, saved.target_anchor) == (Anchor("r", 0.5), Anchor("l", 0.5))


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


def test_line_arrows_and_flow(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    scene.clearSelection()
    scene.line_items()[0].setSelected(True)
    toolbar = preview.canvas.toolbar
    toolbar._appear()
    toolbar.arrow_start.click()
    toolbar.flow.click()
    saved = parsed(tab).lines[0]
    assert (saved.arrow_start, saved.flow) == (True, True)
    assert scene._flow.isActive()  # the dashes run while the map is shown
    phase = scene.flow_phase
    qtbot.waitUntil(lambda: scene.flow_phase != phase, timeout=2_000)
    toolbar.flow.click()
    assert not scene._flow.isActive()


def test_the_keys_panel_follows_what_you_do(qtbot: QtBot, tmp_path: Path) -> None:
    _window, _tab, _page, preview = open_map(qtbot, tmp_path)
    keys, scene = preview.canvas.keys, preview.map_scene
    scene.clearSelection()
    assert "New card" in keys.table.text()
    scene.cards["c1"].setSelected(True)
    assert "Card below" in keys.table.text()
    scene.edit_card(scene.cards["c1"])
    assert "Next card" in keys.table.text()
    scene.cards["c1"].finish_edit()
    keys.fold()
    qtbot.waitUntil(lambda: not keys.animating(), timeout=2_000)
    assert not keys.table.isVisibleTo(keys)
    keys.fold()
    qtbot.waitUntil(lambda: not keys.animating(), timeout=2_000)
    assert keys.table.isVisibleTo(keys)


def test_a_folded_keys_panel_stays_folded_after_a_restart(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.mindmap.keys import KeyPanel

    settings = Settings()
    settings.window.map_keys_folded = True
    window = MainWindow(settings)
    qtbot.addWidget(window)
    try:
        assert KeyPanel.folded
    finally:
        KeyPanel.folded = False


def test_the_keys_panel_folds_into_its_question_mark(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.mindmap.keys import KeyPanel

    window, _tab, _page, preview = open_map(qtbot, tmp_path)
    window.resize(1000, 700)
    window.show()
    keys = preview.canvas.keys
    qtbot.waitUntil(keys.isVisible, timeout=2_000)
    assert keys.minimize.isVisibleTo(keys)  # a visible way to fold it
    open_size = keys.size()
    bottom_left = keys.geometry().bottomLeft()
    toggle_at = keys.toggle.mapTo(keys, keys.toggle.rect().topLeft())
    remembered = window.settings.window.map_keys_folded
    try:
        keys.minimize.click()
        assert keys.animating()
        sizes: list[int] = []
        keys._animation.valueChanged.connect(lambda _v: sizes.append(keys.height()))
        qtbot.waitUntil(lambda: not keys.animating(), timeout=2_000)
        assert KeyPanel.folded
        assert Settings.load().window.map_keys_folded  # also after a restart
        # It shrank step by step into the button, anchored at the bottom left.
        assert len(sizes) > 2 and sizes == sorted(sizes, reverse=True)
        assert keys.width() < open_size.width() / 4
        assert keys.height() < open_size.height() / 4
        assert keys.geometry().bottomLeft() == bottom_left
        # The question mark is still in the same place inside the button.
        assert keys.toggle.mapTo(keys, keys.toggle.rect().topLeft()) == toggle_at
        assert not keys.table.isVisibleTo(keys)
        keys.toggle.click()
        qtbot.waitUntil(lambda: not keys.animating(), timeout=2_000)
        assert keys.size() == open_size
        assert keys.geometry().bottomLeft() == bottom_left
        assert keys.table.isVisibleTo(keys)
        assert not Settings.load().window.map_keys_folded
    finally:
        KeyPanel.folded = remembered


def test_images_in_an_unsaved_map_wait_and_follow_it(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from forge.core import map_images
    from forge.ui import file_dialogs

    window = MainWindow(Settings())
    qtbot.addWidget(window)
    tab = window.new_mind_map()
    preview = window.page_of(tab).preview
    assert isinstance(preview, MindMapPreview)
    image = QImage(32, 16, QImage.Format.Format_RGB32)
    image.fill(QColor("plum"))
    card = preview.canvas.add_image(image, QPointF(0, 0))
    assert card is not None
    waiting = Path(card.card.link)
    assert waiting.is_file() and map_images.stored_files(tab.text()) == [waiting]

    target = tmp_path / "idea dump.forgemap"
    monkeypatch.setattr(file_dialogs, "get_save_file", lambda *_args, **_kw: (str(target), ""))
    assert window.save_as(tab)
    link = parsed(tab).cards[0].link
    assert link.startswith("images/idea dump-") and (tmp_path / link).is_file()
    assert link in target.read_text(encoding="utf-8")
    assert not waiting.exists()

    # A second unsaved map that is closed without saving takes its images along.
    other = window.new_mind_map()
    other_preview = window.page_of(other).preview
    assert isinstance(other_preview, MindMapPreview)
    other_card = other_preview.canvas.add_image(image, QPointF(0, 0))
    assert other_card is not None
    other_waiting = Path(other_card.card.link)
    monkeypatch.setattr(window, "_confirm_discard", lambda _tab: True)
    window.close_tab(other)
    assert not other_waiting.exists()


def test_typing_formats_and_card_layout(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    canvas.setFocus()
    root = scene.cards["c1"]
    scene.edit_card(root)
    editor = root.editor
    assert editor is not None
    cursor = editor.textCursor()
    cursor.select(cursor.SelectionType.WordUnderCursor)
    editor.setTextCursor(cursor)
    qtbot.keyClick(canvas, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
    toolbar = canvas.toolbar
    toolbar._appear()
    assert toolbar.isVisible() and toolbar.text_tools.isVisible()  # the bar stays while typing
    qtbot.keyClick(canvas, Qt.Key.Key_Escape)
    assert parsed(tab).card("c1").text == "**Root**"  # type: ignore[union-attr]


def test_alignment_per_line_and_size_in_steps(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, toolbar = preview.map_scene, preview.canvas.toolbar
    root = scene.cards["c1"]
    root.card.text = "Root\nfirst note\nsecond note"
    scene.edit_card(root)
    editor = root.editor
    assert editor is not None
    cursor = editor.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)  # the caret on the last line
    editor.setTextCursor(cursor)
    toolbar._appear()
    toolbar.aligns["right"].click()  # while typing: only the caret's line
    assert toolbar.aligns["right"].isChecked()
    root.finish_edit()
    saved = parsed(tab).card("c1")
    assert saved is not None and saved.aligns == "ccr"  # the title stays centered
    scene.clearSelection()
    root.setSelected(True)
    toolbar._appear()
    toolbar.aligns["left"].click()  # a selected card: its description
    assert parsed(tab).card("c1").aligns == "cll"  # type: ignore[union-attr]
    for button in (toolbar.larger, toolbar.larger, toolbar.smaller):
        button.click()
    assert parsed(tab).card("c1").size == 1  # type: ignore[union-attr]
    toolbar.smaller.click()  # the same steps back: the size it started with
    assert parsed(tab).card("c1").size == 0  # type: ignore[union-attr]


def test_a_tab_typed_into_a_card_makes_a_connected_card(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    root = scene.cards["c1"]
    scene.edit_card(root)
    assert root.editor is not None
    root.editor.textCursor().insertText("\t")  # how macOS may deliver Tab
    qtbot.waitUntil(lambda: len(scene.cards) == 3)
    assert parsed(tab).card("c1").text == "Root"  # type: ignore[union-attr]
    assert scene.editing_card() is not root


def test_boards_behind_the_cards(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.mindmap.board import HEADER

    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    canvas.setFocus()
    board = scene.add_board(QPointF(-200, -200))
    assert board.editor is not None and board.editor.kind == "column"  # name it right away
    qtbot.keyClicks(canvas, "Test fase 1")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)
    qtbot.keyClicks(canvas, "Acceptance")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)  # past the last column: a new one
    qtbot.keyClicks(canvas, "RC process")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    saved = parsed(tab).boards[0]
    assert [c.title for c in saved.columns] == ["Test fase 1", "Acceptance", "RC process"]
    assert saved.rows == []

    # Rows are optional: the first one takes the open body's height.
    board.add_row()
    qtbot.keyClicks(canvas, "Must")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    assert [(r.title, r.size) for r in parsed(tab).boards[0].rows] == [("Must", 360.0)]

    # Dividers resize; the inside of a column is the map's, not the board's.
    viewport = canvas.viewport()
    assert viewport is not None
    edge = board.mapToScene(QPointF(board._column_edges()[0], HEADER + 100))
    start = canvas.mapFromScene(edge)
    end = start + QPointF(80, 0).toPoint()
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(viewport, end)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    width = parsed(tab).boards[0].columns[0].size
    assert width > 300
    inside = board.mapToScene(QPointF(board.left() + 60, HEADER + 200))
    assert canvas.itemAt(canvas.mapFromScene(inside)) is None  # double-click there adds a card

    # A selection box over the board picks the cards, not the board.
    from PyQt6.QtGui import QPainterPath

    scene.clearSelection()
    area = QPainterPath()
    area.addRect(QRectF(-1000, -1000, 3000, 3000))
    canvas._band = True  # as while dragging a selection box from empty canvas
    scene.setSelectionArea(area)
    canvas._band = False
    assert scene.selected_cards() and not scene.selected_boards()

    # Removing the board leaves the cards; undo brings it back.
    scene.clearSelection()
    board.setSelected(True)
    scene.delete_selected()
    assert parsed(tab).boards == [] and len(parsed(tab).cards) == 2
    canvas.undo_requested.emit(False)
    assert len(parsed(tab).boards) == 1 and len(scene.boards) == 1


def test_ctrl_m_makes_a_new_mind_map(qtbot: QtBot) -> None:
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    action = next(a for a in window.findChildren(QAction) if a.shortcut().toString() == "Ctrl+M")
    action.trigger()
    current = window.current_tab()
    assert current is not None and current.language.id == "forgemap"


def test_boards_with_rows_only_and_switching(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    canvas.setFocus()
    board = scene.add_board(QPointF(-200, -200), rows=True)
    assert board.editor is not None and board.editor.kind == "row"
    qtbot.keyClicks(canvas, "Must")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)
    qtbot.keyClicks(canvas, "Should")
    qtbot.keyClick(canvas, Qt.Key.Key_Tab)  # past the last row: a new one
    qtbot.keyClicks(canvas, "Could")
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    saved = parsed(tab).boards[0]
    assert saved.columns == [] and [r.title for r in saved.rows] == ["Must", "Should", "Could"]
    assert board.layout() == "rows"
    board.set_layout("columns")  # the rows become the columns, names and all
    saved = parsed(tab).boards[0]
    assert [c.title for c in saved.columns] == ["Must", "Should", "Could"] and saved.rows == []
    board.set_layout("grid")
    assert board.layout() == "grid" and len(parsed(tab).boards[0].rows) == 2
    board.set_layout("rows")
    assert board.layout() == "rows" and parsed(tab).boards[0].columns == []
    board.remove_lane("row", 0)
    board.remove_lane("row", 0)  # the last row stays: a board is never empty
    assert len(parsed(tab).boards[0].rows) == 1


def test_a_color_per_row_or_column(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    canvas.setFocus()
    board = scene.add_board(QPointF(-200, -400), rows=True)
    qtbot.keyClick(canvas, Qt.Key.Key_Return)
    scene.clearSelection()
    viewport = canvas.viewport()
    assert viewport is not None
    second = board.cell("row", 1)
    assert second is not None
    at = canvas.mapFromScene(board.mapToScene(second.center()))
    qtbot.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=at)  # pick the second row
    assert board.isSelected() and board.current == ("row", 1)
    qtbot.keyClick(canvas, Qt.Key.Key_4)  # red
    rows = parsed(tab).boards[0].rows
    assert [r.color for r in rows] == ["", "red"]
    qtbot.keyClick(canvas, Qt.Key.Key_0)  # no color again
    assert parsed(tab).boards[0].rows[1].color == ""


def test_lines_never_flip_and_can_be_reversed(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)  # MAP: a line without anchors
    scene = preview.map_scene
    child = scene.cards["c2"]
    child.setPos(0, 400)  # now below: an automatic line would jump to top and bottom
    scene.commit()
    saved = parsed(tab).lines[0]
    assert (saved.source_anchor, saved.target_anchor) == (Anchor("r", 0.5), Anchor("l", 0.5))
    scene.clearSelection()
    scene.line_items()[0].setSelected(True)
    scene.reset_anchors()  # placed again for where the cards are now, then kept
    saved = parsed(tab).lines[0]
    assert (saved.source_anchor, saved.target_anchor) == (Anchor("b", 0.5), Anchor("t", 0.5))
    child.setPos(300, 0)
    scene.commit()
    assert parsed(tab).lines[0].source_anchor == Anchor("b", 0.5)
    scene.line_items()[0].line.arrow = True
    scene.reverse_lines()
    saved = parsed(tab).lines[0]
    assert (saved.source, saved.target, saved.arrow) == ("c2", "c1", True)
    assert (saved.source_anchor, saved.target_anchor) == (Anchor("t", 0.5), Anchor("b", 0.5))


def test_dragging_the_end_dot_of_a_selected_line(qtbot: QtBot, tmp_path: Path) -> None:
    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene, canvas = preview.map_scene, preview.canvas
    viewport = canvas.viewport()
    assert viewport is not None
    line = scene.line_items()[0]
    scene.clearSelection()
    line.setSelected(True)
    child = scene.cards["c2"]
    start = canvas.mapFromScene(line.ends()[1])  # on the edge of the card
    target = canvas.mapFromScene(geometry.point(child.scene_body(), Anchor("t", 0.5)))
    qtbot.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    qtbot.mouseMove(viewport, target)
    qtbot.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=target)
    saved = parsed(tab)
    assert len(saved.lines) == 1 and len(saved.cards) == 2  # no new line or card
    assert saved.lines[0].target_anchor == Anchor("t", 0.5)


def test_holding_space_to_move_around_makes_no_card(qtbot: QtBot, tmp_path: Path) -> None:
    from PyQt6.QtCore import QEvent
    from PyQt6.QtGui import QKeyEvent
    from PyQt6.QtWidgets import QApplication

    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    canvas = preview.canvas
    canvas.setFocus()
    preview.map_scene.clearSelection()
    for repeat in (False, True, True):
        press = QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier, " ", repeat
        )
        QApplication.sendEvent(canvas, press)
    assert canvas._space
    assert len(parsed(tab).cards) == 2 and preview.map_scene.editing_card() is None


def test_cards_get_an_icon_from_the_picker(qtbot: QtBot, tmp_path: Path) -> None:
    from forge.ui.mindmap.icon_picker import IconPicker

    _window, tab, _page, preview = open_map(qtbot, tmp_path)
    scene = preview.map_scene
    root = scene.cards["c1"]
    assert root._title is not None
    title_x = root._title.at.x()
    root.setSelected(True)
    qtbot.waitUntil(lambda: preview.canvas.toolbar.isVisible(), timeout=2_000)
    assert preview.canvas.toolbar.icon.isVisible()
    preview.canvas.toolbar.icon.click()
    picker = preview.canvas.findChild(IconPicker)
    assert picker is not None and picker.model.rowCount() > 50  # the start page
    picker.search.setText("postgres")
    qtbot.keyClick(picker.search, Qt.Key.Key_Return)
    assert parsed(tab).cards[0].icon == "brand:postgresql"
    assert root._icon is not None and root._title is not None
    icon_rect = root._icon[1]
    assert root._title.at.x() > title_x  # the title moved over for the icon
    assert icon_rect.right() < root._title.at.x()  # the icon is before the title
    # Ctrl+I opens the picker again; "No icon" takes the icon away.
    preview.canvas.setFocus()
    qtbot.keyClick(preview.canvas, Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier)
    picker = next(p for p in preview.canvas.findChildren(IconPicker) if p.isVisible())
    assert picker.none.isEnabled()
    picker.none.click()
    assert parsed(tab).cards[0].icon == ""
    assert scene.cards["c1"]._icon is None


def test_brand_colors_give_way_when_they_would_vanish() -> None:
    from forge.core import card_icons
    from forge.ui.mindmap import card_icon

    dark_card, text = QColor(40, 40, 46), QColor(230, 230, 230)
    postgres = card_icons.catalog()["brand:postgresql"]
    github = card_icons.catalog()["brand:github"]
    database = card_icons.catalog()["lucide:database"]
    assert card_icon.icon_color(postgres, text, dark_card).name().upper() == "#4169E1"
    assert card_icon.icon_color(github, text, dark_card) == text  # near black on dark
    assert card_icon.icon_color(database, text, dark_card) == text
