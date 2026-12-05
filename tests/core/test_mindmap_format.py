from __future__ import annotations

from pathlib import Path

import pytest

from forge.core import mindmap as mm


def test_round_trip_is_stable_and_readable() -> None:
    mind_map = mm.MindMap(
        [
            mm.Card("c1", 0, 0, "Holiday", "blue"),
            mm.Card("c2", 260.4, -60, "Flights\nby train?", link="notes/flights.md"),
        ],
        [mm.Line("c1", "c2")],
    )
    text = mm.dump(mind_map)
    assert text.endswith("}\n")
    assert '{"id": "c2", "x": 260, "y": -60, "text": "Flights\\nby train?"' in text
    again = mm.parse(text)
    assert mm.dump(again) == text
    assert again.cards[1].link == "notes/flights.md"
    assert again.lines == [mm.Line("c1", "c2")]


def test_empty_text_is_an_empty_map_and_bad_json_says_where() -> None:
    assert mm.parse("  \n") == mm.MindMap()
    with pytest.raises(mm.MapError, match="line 2"):
        mm.parse('{\n  "cards": [}')
    with pytest.raises(mm.MapError):
        mm.parse("[1, 2]")


def test_reading_forgives_what_hands_may_break() -> None:
    text = """{"cards": [
        {"id": "a", "x": "left", "text": 5, "color": "pink"},
        {"id": "a", "text": "twice"},
        {"text": "no id"},
        {"id": "b"}
    ], "lines": [
        {"from": "a", "to": "b"}, {"from": "b", "to": "a"},
        {"from": "a", "to": "a"}, {"from": "a", "to": "gone"}
    ], "extra": true}"""
    mind_map = mm.parse(text)
    assert [c.id for c in mind_map.cards] == ["a", "b"]
    assert mind_map.cards[0] == mm.Card("a", 0.0, 0.0, "5", "default")
    assert mind_map.lines == [mm.Line("a", "b")]


def test_new_ids_never_clash() -> None:
    mind_map = mm.MindMap([mm.Card("c2"), mm.Card("c3")])
    assert mind_map.new_id() == "c4"


def test_links_are_relative_next_to_the_map(tmp_path: Path) -> None:
    map_path = tmp_path / "ideas.forgemap"
    inside = tmp_path / "images" / "shot.png"
    outside = tmp_path.parent / "elsewhere.md"
    assert mm.link_for(inside, map_path) == "images/shot.png"
    assert mm.link_for(outside, map_path) == outside.resolve().as_posix()
    assert mm.resolve_link("images/shot.png", map_path) == inside
    assert mm.resolve_link("images/shot.png", None) is None
    assert mm.resolve_link("https://example.com", map_path) is None
    assert mm.is_image("images/shot.PNG") and not mm.is_image("https://x.com/a.png")
    assert mm.link_label("https://docs.example.com/page") == "docs.example.com"
    assert mm.link_label("images/shot.png") == "shot.png"


def test_version_2_fields_round_trip_and_old_maps_stay_version_1() -> None:
    old = mm.MindMap([mm.Card("a"), mm.Card("b")], [mm.Line("a", "b")])
    assert '"forgemap": 1' in mm.dump(old)
    new = mm.MindMap(
        [mm.Card("a", color="orange"), mm.Card("b", width=230)],
        [mm.Line("a", "b", mm.Anchor("t", 0.25), mm.Anchor("l", 0.5), "red", True, True)],
    )
    text = mm.dump(new)
    assert '"forgemap": 2' in text
    assert '{"from": "a", "to": "b", "fa": ["t", 0.25], "ta": ["l", 0.5], "color": "red", ' in text
    assert mm.parse(text) == new


def test_bad_anchors_and_widths_fall_back() -> None:
    text = """{"cards": [{"id": "a", "w": 5000}, {"id": "b", "w": "wide"}],
      "lines": [{"from": "a", "to": "b", "fa": ["x", 0.5], "ta": ["l", 7], "color": "pink"}]}"""
    mind_map = mm.parse(text)
    assert [c.width for c in mind_map.cards] == [mm.MAX_WIDTH, 0.0]
    line = mind_map.lines[0]
    assert line.source_anchor is None and line.target_anchor == mm.Anchor("l", 1.0)
    assert line.color == ""


def test_card_text_title_notes_and_checklist() -> None:
    title, rows = mm.split_text("Shop\nfor the weekend\n- [ ] milk\n  - [x] bread")
    assert title == "Shop"
    assert [(r.text, r.task, r.done) for r in rows] == [
        ("for the weekend", False, False),
        ("milk", True, False),
        ("bread", True, True),
    ]
    assert mm.toggle_task("Shop\n- [ ] milk", 1) == "Shop\n- [x] milk"
    assert mm.toggle_task("Shop\n  - [x] bread", 1) == "Shop\n  - [ ] bread"
    assert mm.toggle_task("Shop\nnote", 1) == "Shop\nnote"
    assert mm.progress("Shop\n- [x] a\n- [ ] b\nnote") == (1, 2)


def test_line_alignment_and_size_steps() -> None:
    card = mm.Card("a", text="Title\none\ntwo")
    card.set_align(2, "right")
    assert card.aligns == "ccr" and card.align_of(2) == "right" and card.align_of(9) == "center"
    card.set_align(2, "center")
    assert card.aligns == ""
    card.size = 2
    assert abs(card.scale() - 1.21) < 1e-9
    early = mm.parse(
        '{"cards": [{"id": "a", "text": "T\\nx\\ny", "align": "left", "size": "large"},'
        ' {"id": "b", "size": 99, "aligns": "lzr"}]}'
    )
    assert (early.cards[0].aligns, early.cards[0].size) == ("cll", 3)
    assert (early.cards[1].aligns, early.cards[1].size) == ("lcr", mm.SIZE_STEPS[1])
    text = mm.dump(early)
    assert '"aligns": "cll", "size": 3' in text and mm.parse(text) == early


def test_boards_round_trip_and_forgive() -> None:
    board = mm.Board("b1", -40, 20, [mm.Lane("Test", 300), mm.Lane("", 260)], [], 400)
    grid = mm.Board("b2", 0, 600, [mm.Lane("Now")], [mm.Lane("Must", 150)])
    mind_map = mm.MindMap([mm.Card("c1")], [], [board, grid])
    text = mm.dump(mind_map)
    assert '"boards": [' in text and '"forgemap": 2' in text
    assert mm.parse(text) == mind_map
    assert '"boards"' not in mm.dump(mm.MindMap([mm.Card("c1")]))
    odd = mm.parse(
        '{"boards": [{"id": "b", "columns": [{"title": "A", "w": 5}]},'
        ' {"id": "b", "columns": [{"title": "twice"}]}, {"id": "x", "columns": []}]}'
    )
    assert len(odd.boards) == 1 and odd.boards[0].columns[0].size == mm.LANE_MIN
    assert mm.MindMap(boards=[board]).new_board_id() == "b2"


def test_a_board_with_rows_only() -> None:
    board = mm.Board("b1", 0, 0, [], [mm.Lane("Must", 150), mm.Lane("Could", 150)], width=900)
    text = mm.dump(mm.MindMap(boards=[board]))
    assert '"w": 900' in text and '"columns"' not in text
    assert mm.parse(text).boards == [board]


def test_lane_colors_round_trip() -> None:
    board = mm.Board("b1", 0, 0, [mm.Lane("Done", 200, "green")], [mm.Lane("Must", 150, "red")])
    text = mm.dump(mm.MindMap(boards=[board]))
    assert '{"title": "Done", "w": 200, "color": "green"}' in text
    assert mm.parse(text).boards == [board]
    odd = mm.parse('{"boards": [{"id": "b", "columns": [{"title": "A", "color": "pink"}]}]}')
    assert odd.boards[0].columns[0].color == ""
