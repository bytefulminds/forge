"""Mind maps (.forgemap): idea cards on a free canvas, with lines between them.

The file is plain, readable JSON, so it diffs well in git and can be fixed by
hand in the text view::

    {
      "forgemap": 1,
      "cards": [
        {"id": "c1", "x": 0, "y": 0, "text": "Holiday", "color": "blue"},
        {"id": "c2", "x": 260, "y": -60, "text": "Flights", "link": "notes/flights.md"}
      ],
      "lines": [{"from": "c1", "to": "c2"}]
    }

Links are kept relative to the map when they point next to or below it, so a
folder with a map and its files can be moved or shared as a whole.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

FORMAT_VERSION = 1
EXTENSION = ".forgemap"
COLORS = ("default", "blue", "green", "yellow", "red", "purple")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg")


@dataclass
class Card:
    id: str
    x: float = 0.0
    y: float = 0.0
    text: str = ""
    color: str = "default"
    link: str = ""


@dataclass
class Line:
    source: str
    target: str


@dataclass
class MindMap:
    cards: list[Card] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)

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
    """Read a map. Empty text is an empty map; unknown fields are ignored."""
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
        color = str(raw.get("color", "default"))
        cards.append(
            Card(
                id=card_id,
                x=_number(raw.get("x")),
                y=_number(raw.get("y")),
                text=str(raw.get("text", "")),
                color=color if color in COLORS else "default",
                link=str(raw.get("link", "")),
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
        lines.append(Line(source, target))
    return MindMap(cards, lines)


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    return float(value)


def dump(mind_map: MindMap) -> str:
    """The file text: one card or line per line, stable, ends with a newline."""
    cards = []
    for card in mind_map.cards:
        item: dict[str, object] = {"id": card.id, "x": round(card.x), "y": round(card.y)}
        item["text"] = card.text
        if card.color != "default":
            item["color"] = card.color
        if card.link:
            item["link"] = card.link
        cards.append(json.dumps(item, ensure_ascii=False))
    lines = [
        json.dumps({"from": line.source, "to": line.target}, ensure_ascii=False)
        for line in mind_map.lines
    ]
    return (
        "{\n"
        f'  "forgemap": {FORMAT_VERSION},\n'
        f'  "cards": [{_join(cards)}],\n'
        f'  "lines": [{_join(lines)}]\n'
        "}\n"
    )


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
