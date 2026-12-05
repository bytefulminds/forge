"""Mind maps (.forgemap): cards on a free canvas, connected by lines.

* ``geometry``: where lines meet cards, and how they curve.
* ``items``: cards, lines and markers.
* ``scene``: the map and every change to it (one change, one undo step).
* ``toolbar``: the floating bar above the selection.
* ``view``: panning, zooming, keys, menus, drops and paste.
* ``preview``: the map as a view of the document.
"""

from __future__ import annotations

from forge.ui.mindmap.geometry import curve
from forge.ui.mindmap.items import CardItem, LineItem
from forge.ui.mindmap.preview import MindMapPreview, empty_map_text
from forge.ui.mindmap.scene import MapScene
from forge.ui.mindmap.view import MapView, list_entries

__all__ = [
    "CardItem",
    "LineItem",
    "MapScene",
    "MapView",
    "MindMapPreview",
    "curve",
    "empty_map_text",
    "list_entries",
]
