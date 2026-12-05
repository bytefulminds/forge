from __future__ import annotations

from forge.core import card_icons
from forge.core import mindmap as mm


def test_both_sets_are_bundled() -> None:
    icons = card_icons.catalog()
    database = icons["lucide:database"]
    assert database.kind == card_icons.LUCIDE and "db" in database.terms
    postgres = icons["brand:postgresql"]
    assert postgres.kind == card_icons.BRAND and postgres.name == "PostgreSQL"
    assert postgres.hex == "4169E1"
    assert sum(icon.kind == card_icons.BRAND for icon in icons.values()) > 3000
    assert sum(icon.kind == card_icons.LUCIDE for icon in icons.values()) > 1500
    assert card_icons.get("") is None and card_icons.get("brand:no-such-thing") is None


def test_search_puts_the_obvious_one_first() -> None:
    def first(query: str) -> str:
        return card_icons.search(query)[0].id

    assert first("postgres") == "brand:postgresql"
    assert first("PostgreSQL") == "brand:postgresql"
    assert first("pg") == "brand:postgresql"
    assert first("database") == "lucide:database"
    assert first("db") == "lucide:database"
    assert first("data") == "lucide:database"
    assert first("facebook") == "brand:facebook"
    assert first("k8s") == "brand:kubernetes"
    assert first("google cloud") == "brand:googlecloud"
    assert card_icons.search("zzzz-nothing") == []
    assert len(card_icons.search("", limit=10)) == 10


def test_svg_documents() -> None:
    lucide = card_icons.svg(card_icons.catalog()["lucide:database"], "#112233")
    assert 'stroke="#112233"' in lucide and "<ellipse" in lucide
    brand = card_icons.svg(card_icons.catalog()["brand:postgresql"], "#4169E1")
    assert '<path fill="#4169E1" d="M' in brand


def test_the_icon_is_stored_with_the_card() -> None:
    text = mm.dump(mm.MindMap([mm.Card("a", text="Orders", icon="brand:postgresql")], []))
    assert '"icon": "brand:postgresql"' in text and '"forgemap": 2' in text
    assert mm.parse(text).cards[0].icon == "brand:postgresql"
    plain = mm.dump(mm.MindMap([mm.Card("a", text="Orders")], []))
    assert "icon" not in plain
