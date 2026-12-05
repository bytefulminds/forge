"""The icons a mind map card can carry.

Two bundled sets, packed by scripts/build_card_icons.py:

- ``lucide:<name>``: generic icons (database, server, cloud ...), drawn as
  strokes in any color.
- ``brand:<slug>``: logos from Simple Icons (PostgreSQL, Facebook ...), one
  filled path with the brand's own color.

A card stores the id (``"brand:postgresql"``) so the file stays readable. An
id Forge does not know (a newer file, a renamed icon) is simply not drawn.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import dataclass, field
from functools import cache
from importlib import resources

LUCIDE = "lucide"
BRAND = "brand"

# Short names people type that the icon sets do not know.
EXTRA_TERMS = {
    "brand:postgresql": ("pg", "postgres"),
    "brand:kubernetes": ("k8s",),
    "brand:javascript": ("js",),
    "brand:typescript": ("ts",),
    "brand:python": ("py",),
    "brand:github": ("gh",),
    "brand:elasticsearch": ("es", "elastic"),
    "brand:facebook": ("fb", "meta"),
    "brand:instagram": ("ig",),
    "brand:whatsapp": ("wa",),
    "brand:x": ("twitter",),
    "brand:googlecloud": ("gcp",),
    "brand:nodedotjs": ("node", "nodejs"),
    "brand:apachekafka": ("kafka",),
}


@dataclass(frozen=True)
class CardIcon:
    id: str  # "lucide:database", "brand:postgresql"
    name: str  # what people see and search for: "database", "PostgreSQL"
    kind: str  # LUCIDE or BRAND
    terms: tuple[str, ...] = field(default=(), repr=False)  # tags and aliases, lowercase
    hex: str = ""  # brand color, "4169E1"; empty for Lucide
    body: str = field(default="", repr=False)  # Lucide: SVG elements; brand: path data


def _load(name: str) -> dict[str, object]:
    raw = resources.files("forge.resources.icons.cards").joinpath(name).read_bytes()
    data = json.loads(gzip.decompress(raw))
    assert isinstance(data, dict)
    return data


@cache
def catalog() -> dict[str, CardIcon]:
    """Every icon by id: Lucide first, then the brands, each in name order."""
    icons: dict[str, CardIcon] = {}
    lucide = _load("lucide.json.gz")["icons"]
    assert isinstance(lucide, dict)
    for name in sorted(lucide):
        entry = lucide[name]
        icons[f"{LUCIDE}:{name}"] = CardIcon(
            f"{LUCIDE}:{name}",
            name,
            LUCIDE,
            tuple(tag.lower() for tag in entry["tags"]),
            body=entry["svg"],
        )
    brands = _load("simple-icons.json.gz")["icons"]
    assert isinstance(brands, dict)
    for slug in sorted(brands, key=lambda s: brands[s]["title"].lower()):
        entry = brands[slug]
        icon_id = f"{BRAND}:{slug}"
        icons[icon_id] = CardIcon(
            icon_id,
            entry["title"],
            BRAND,
            (*(alias.lower() for alias in entry["aka"]), slug, *EXTRA_TERMS.get(icon_id, ())),
            hex=entry["hex"],
            body=entry["path"],
        )
    return icons


def get(icon_id: str) -> CardIcon | None:
    if not icon_id:
        return None
    return catalog().get(icon_id)


def svg(icon: CardIcon, color: str) -> str:
    """The icon as a complete SVG document in ``color`` (``#rrggbb``)."""
    if icon.kind == LUCIDE:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"'
            f' fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"'
            f' stroke-linejoin="round">{icon.body}</svg>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">'
        f'<path fill="{color}" d="{icon.body}"/></svg>'
    )


def _words(text: str) -> str:
    return re.sub(r"[^a-z0-9+#.]+", " ", text.lower()).strip()


def search(query: str, limit: int = 300) -> list[CardIcon]:
    """Icons that match ``query``, best first: the name itself, a name that starts
    with it (for one or two letters: a tag that is the query comes first), a tag
    that is the query, a word of the name that starts with it, a name that
    contains it, then a tag that starts with it."""
    needle = _words(query)
    if not needle:
        return list(catalog().values())[:limit]
    compact = needle.replace(" ", "")
    short = len(compact) <= 2
    ranked: list[tuple[int, int, CardIcon]] = []
    for order, icon in enumerate(catalog().values()):
        name = _words(icon.name)
        joined = name.replace(" ", "")
        tagged = needle in icon.terms
        if needle == name or compact == joined:
            rank = 0
        elif tagged and short:
            rank = 1  # "db": the icons tagged db, before dbeaver
        elif name.startswith(needle) or joined.startswith(compact):
            rank = 1 if short else 2  # "data": database before what is tagged data
        elif tagged:
            rank = 3
        elif any(word.startswith(needle) for word in name.split()):
            rank = 4
        elif needle in name or compact in joined:
            rank = 5
        elif any(term.startswith(needle) for term in icon.terms):
            rank = 6
        else:
            continue
        ranked.append((rank, order, icon))
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [icon for _rank, _order, icon in ranked[:limit]]
