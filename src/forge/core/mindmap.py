"""Mind maps (.forgemap): cards on a free canvas, with lines between them.

The file is plain, readable JSON, one card or line per line, so it diffs well in
git and can be fixed by hand in the text view::

    {
      "forgemap": 2,
      "cards": [
        {"id": "c1", "x": 0, "y": 0, "text": "Holiday", "color": "blue"},
        {"id": "c2", "x": 260, "y": -60, "text": "Packing\n- [x] tickets\n- [ ] charger", "w": 220}
      ],
      "lines": [{"from": "c1", "to": "c2", "fa": ["r", 0.5], "ta": ["l", 0.5], "color": "green"}]
    }

A card's text is its title (the first line), then notes and checklist rows
(lines starting with "- [ ] " or "- [x] "). Keeping the checklist in the text
means older Forge versions, which drop fields they do not know, keep it too.

A line's ends are anchored where the user put them: a side (t, r, b, l) and a
place along it from 0 to 1. Without an anchor Forge picks one, once.

Links are kept relative to the map when they point next to or below it, so a
folder with a map and its files can be moved or shared as a whole.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

FORMAT_VERSION = 2
EXTENSION = ".forgemap"
# Keys 0 to 7 pick these, in this order; the first six are those of version 1.
COLORS = ("default", "blue", "green", "yellow", "red", "purple", "orange", "gray")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")
SIDES = ("t", "r", "b", "l")
# Each line of a card has its own alignment, stored as one letter per line
# ("aligns": "cll"): c center (the default), l left, r right.
ALIGN_LETTERS = {"c": "center", "l": "left", "r": "right"}
LETTER_OF = {name: letter for letter, name in ALIGN_LETTERS.items()}
# Card text size: steps of 10 percent up or down from the normal size.
SIZE_STEPS = (-4, 8)
SIZE_STEP = 1.1
MIN_WIDTH, MAX_WIDTH = 120, 640
_TASK = re.compile(r"^([-*+]) \[( |x|X)\] ?(.*)$")


@dataclass(frozen=True)
class Anchor:
    side: str  # t, r, b or l
    t: float  # 0 at the left or top end of that side, 1 at the other

    def to_json(self) -> list[object]:
        return [self.side, round(self.t, 3)]


@dataclass
class Card:
    id: str
    x: float = 0.0
    y: float = 0.0
    text: str = ""
    color: str = "default"
    link: str = ""
    width: float = 0.0  # 0: as wide as the text needs
    aligns: str = ""  # one letter per line, see ALIGN_LETTERS; missing lines: center
    size: int = 0  # steps from the normal text size
    icon: str = ""  # "lucide:database" or "brand:postgresql", see core.card_icons

    def align_of(self, line: int) -> str:
        """The alignment of line ``line`` of the text: center, left or right."""
        letter = self.aligns[line] if 0 <= line < len(self.aligns) else "c"
        return ALIGN_LETTERS.get(letter, "center")

    def set_align(self, line: int, align: str) -> None:
        letters = list(self.aligns.ljust(line + 1, "c"))
        letters[line] = LETTER_OF.get(align, "c")
        self.aligns = "".join(letters).rstrip("c")

    def scale(self) -> float:
        return float(SIZE_STEP**self.size)


@dataclass
class Line:
    source: str
    target: str
    source_anchor: Anchor | None = None
    target_anchor: Anchor | None = None
    color: str = ""  # empty: the color of a colored card it connects
    dashed: bool = False
    arrow: bool = False  # an arrowhead at the target end
    arrow_start: bool = False  # an arrowhead at the source end
    flow: bool = False  # dashes that run from the source to the target


@dataclass
class Lane:
    """A column (width) or a row (height) of a board, with the user's name."""

    title: str = ""
    size: float = 260.0
    color: str = ""  # its name gets a tint of this card color; the lane stays neutral


@dataclass
class Board:
    """Named columns (and optionally rows) drawn behind the cards. Cards are
    never part of a board; it only gives the space a meaning."""

    id: str
    x: float = 0.0  # top left
    y: float = 0.0
    columns: list[Lane] = field(default_factory=list)  # none: rows only
    rows: list[Lane] = field(default_factory=list)  # none: columns only
    height: float = 360.0  # of the body, when there are no rows
    width: float = 600.0  # of the body, when there are no columns


@dataclass
class MindMap:
    cards: list[Card] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    boards: list[Board] = field(default_factory=list)

    def new_board_id(self) -> str:
        used = {b.id for b in self.boards}
        number = len(self.boards) + 1
        while f"b{number}" in used:
            number += 1
        return f"b{number}"

    def card(self, card_id: str) -> Card | None:
        return next((c for c in self.cards if c.id == card_id), None)

    def new_id(self) -> str:
        used = {c.id for c in self.cards}
        number = len(self.cards) + 1
        while f"c{number}" in used:
            number += 1
        return f"c{number}"


class MapError(ValueError):
    """The text is not a mind map Forge can read."""


def parse(text: str) -> MindMap:
    """Read a map. Empty text is an empty map; unknown fields are ignored and
    bad values fall back to their defaults."""
    if not text.strip():
        return MindMap()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MapError(f"line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise MapError("the file does not hold a JSON object")
    cards: list[Card] = []
    seen: set[str] = set()
    for raw in data.get("cards", []):
        if not isinstance(raw, dict) or not str(raw.get("id", "")):
            continue
        card_id = str(raw["id"])
        if card_id in seen:
            continue
        seen.add(card_id)
        width = _number(raw.get("w"))
        cards.append(
            Card(
                id=card_id,
                x=_number(raw.get("x")),
                y=_number(raw.get("y")),
                text=str(raw.get("text", "")),
                color=_color(raw.get("color"), "default"),
                link=str(raw.get("link", "")),
                width=min(MAX_WIDTH, max(MIN_WIDTH, width)) if width > 0 else 0.0,
                aligns=_aligns(raw),
                size=_size(raw.get("size")),
                icon=str(raw.get("icon", "")),
            )
        )
    lines: list[Line] = []
    pairs: set[frozenset[str]] = set()
    for raw in data.get("lines", []):
        if not isinstance(raw, dict):
            continue
        source, target = str(raw.get("from", "")), str(raw.get("to", ""))
        pair = frozenset((source, target))
        if source == target or source not in seen or target not in seen or pair in pairs:
            continue
        pairs.add(pair)
        lines.append(
            Line(
                source,
                target,
                _anchor(raw.get("fa")),
                _anchor(raw.get("ta")),
                _color(raw.get("color"), ""),
                raw.get("dash") is True,
                raw.get("arrow") is True,
                raw.get("arrow_start") is True,
                raw.get("flow") is True,
            )
        )
    return MindMap(cards, lines, _boards(data.get("boards", [])))


LANE_MIN = 60.0
LANE_MAX = 4000.0


def _lanes(raw: object, key: str, default: float) -> list[Lane]:
    if not isinstance(raw, list):
        return []
    lanes = []
    for entry in raw:
        if isinstance(entry, dict):
            size = _number(entry.get(key)) or default
            size = min(LANE_MAX, max(LANE_MIN, size))
            lanes.append(Lane(str(entry.get("title", "")), size, _color(entry.get("color"), "")))
    return lanes


def _boards(raw: object) -> list[Board]:
    boards: list[Board] = []
    seen: set[str] = set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict) or not str(entry.get("id", "")):
            continue
        board_id = str(entry["id"])
        columns = _lanes(entry.get("columns"), "w", 260.0)
        rows = _lanes(entry.get("rows"), "h", 180.0)
        if board_id in seen or not (columns or rows):
            continue
        seen.add(board_id)
        height = _number(entry.get("h")) or 360.0
        width = _number(entry.get("w")) or 600.0
        boards.append(
            Board(
                board_id,
                _number(entry.get("x")),
                _number(entry.get("y")),
                columns,
                rows,
                min(LANE_MAX, max(LANE_MIN, height)),
                min(LANE_MAX, max(LANE_MIN, width)),
            )
        )
    return boards


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    return float(value)


def _aligns(raw: dict[str, object]) -> str:
    value = raw.get("aligns")
    if isinstance(value, str):
        return "".join(c if c in ALIGN_LETTERS else "c" for c in value).rstrip("c")
    old = raw.get("align")  # an early test version: one alignment for the description
    if old in ("left", "right"):
        lines = str(raw.get("text", "")).count("\n") + 1
        return ("c" + LETTER_OF[str(old)] * (lines - 1)).rstrip("c")
    return ""


def _size(value: object) -> int:
    if value == "small":  # an early test version
        return -2
    if value == "large":
        return 3
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return min(SIZE_STEPS[1], max(SIZE_STEPS[0], value))


def _color(value: object, fallback: str) -> str:
    name = str(value) if value is not None else ""
    return name if name in COLORS and name != "default" else fallback


def _anchor(value: object) -> Anchor | None:
    """An anchor from [side, t]; anything else means automatic."""
    if not isinstance(value, list) or len(value) != 2 or value[0] not in SIDES:
        return None
    if isinstance(value[1], bool) or not isinstance(value[1], int | float):
        return None
    return Anchor(str(value[0]), min(1.0, max(0.0, float(value[1]))))


def dump(mind_map: MindMap) -> str:
    """The file text: one card or line per line, stable, ends with a newline."""
    cards = []
    new_fields = False
    for card in mind_map.cards:
        item: dict[str, object] = {"id": card.id, "x": round(card.x), "y": round(card.y)}
        item["text"] = card.text
        if card.color != "default":
            item["color"] = card.color
        if card.link:
            item["link"] = card.link
        if card.width:
            item["w"] = round(card.width)
            new_fields = True
        if card.aligns.rstrip("c"):
            item["aligns"] = card.aligns.rstrip("c")
            new_fields = True
        if card.size:
            item["size"] = card.size
        if card.icon:
            item["icon"] = card.icon
            new_fields = True
        if card.color in COLORS[6:]:
            new_fields = True
        cards.append(json.dumps(item, ensure_ascii=False))
    lines = []
    for line in mind_map.lines:
        entry: dict[str, object] = {"from": line.source, "to": line.target}
        if line.source_anchor is not None:
            entry["fa"] = line.source_anchor.to_json()
        if line.target_anchor is not None:
            entry["ta"] = line.target_anchor.to_json()
        if line.color:
            entry["color"] = line.color
        if line.dashed:
            entry["dash"] = True
        if line.arrow:
            entry["arrow"] = True
        if line.arrow_start:
            entry["arrow_start"] = True
        if line.flow:
            entry["flow"] = True
        new_fields = new_fields or len(entry) > 2
        lines.append(json.dumps(entry, ensure_ascii=False))
    boards = []
    for board in mind_map.boards:
        entry = {"id": board.id, "x": round(board.x), "y": round(board.y)}
        if board.columns:
            entry["columns"] = [_lane(c, "w") for c in board.columns]
        else:
            entry["w"] = round(board.width)
        if board.rows:
            entry["rows"] = [_lane(r, "h") for r in board.rows]
        else:
            entry["h"] = round(board.height)
        boards.append(json.dumps(entry, ensure_ascii=False))
    version = FORMAT_VERSION if new_fields or boards else 1
    board_part = f'  "boards": [{_join(boards)}],\n' if boards else ""
    return (
        "{\n"
        f'  "forgemap": {version},\n'
        f"{board_part}"
        f'  "cards": [{_join(cards)}],\n'
        f'  "lines": [{_join(lines)}]\n'
        "}\n"
    )


# Card text: title, notes and checklist rows


@dataclass(frozen=True)
class Row:
    """One line of a card below its title: a note, or a checklist item."""

    index: int  # line number in the card text
    text: str
    task: bool = False
    done: bool = False


def split_text(text: str) -> tuple[str, list[Row]]:
    """The title and the rows below it."""
    lines = text.split("\n")
    rows = []
    for index, line in enumerate(lines[1:], start=1):
        match = _TASK.match(line.strip())
        if match:
            rows.append(Row(index, match.group(3), True, match.group(2) != " "))
        else:
            rows.append(Row(index, line))
    return lines[0], rows


def toggle_task(text: str, index: int) -> str:
    """``text`` with the checklist item on line ``index`` ticked or unticked."""
    lines = text.split("\n")
    if not 0 < index < len(lines):
        return text
    line = lines[index]
    match = _TASK.match(line.strip())
    if match is None:
        return text
    mark = " " if match.group(2) != " " else "x"
    start = line.index("[")
    lines[index] = line[: start + 1] + mark + line[start + 2 :]
    return "\n".join(lines)


def progress(text: str) -> tuple[int, int]:
    """Ticked and total checklist items."""
    tasks = [row for row in split_text(text)[1] if row.task]
    return sum(row.done for row in tasks), len(tasks)


def _lane(lane: Lane, key: str) -> dict[str, object]:
    entry: dict[str, object] = {"title": lane.title, key: round(lane.size)}
    if lane.color:
        entry["color"] = lane.color
    return entry


def _join(items: list[str]) -> str:
    if not items:
        return ""
    return "\n    " + ",\n    ".join(items) + "\n  "


def is_web_link(link: str) -> bool:
    return urlparse(link).scheme in ("http", "https", "mailto")


def resolve_link(link: str, map_path: Path | None) -> Path | None:
    """The file a card links to, or None for web links and unsaved maps."""
    if not link or is_web_link(link):
        return None
    path = Path(link).expanduser()
    if not path.is_absolute():
        if map_path is None:
            return None
        path = map_path.parent / path
    return path


def link_for(target: Path, map_path: Path | None) -> str:
    """How to store a link to ``target``: relative when it is next to or
    below the map, else absolute. Always with forward slashes."""
    target = target.resolve()
    if map_path is not None:
        folder = map_path.resolve().parent
        try:
            return target.relative_to(folder).as_posix()
        except ValueError:
            pass
    return target.as_posix()


def is_image(link: str) -> bool:
    return not is_web_link(link) and Path(link).suffix.lower() in IMAGE_SUFFIXES


def link_label(link: str) -> str:
    """Short text for a link: the file name, or the web site."""
    if is_web_link(link):
        parsed = urlparse(link)
        return parsed.netloc or parsed.path or link
    return Path(link).name or link
