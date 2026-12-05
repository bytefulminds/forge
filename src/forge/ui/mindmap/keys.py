"""The keys panel in the corner of the map: what the keys do right now.

It follows what you are doing (nothing selected, a card, a line, typing in a
card), so the keys you need next are always in view. Click its title to fold
it away; it stays folded for the rest of the session.
"""

from __future__ import annotations

import sys
from html import escape
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.icons import themed_icon

if TYPE_CHECKING:
    from forge.ui.mindmap.view import MapView

IS_MAC = sys.platform == "darwin"
MARGIN = 12


def key_name(text: str) -> str:
    """Ctrl and Alt as they are called on this platform."""
    if IS_MAC:
        return text.replace("Ctrl+", "Cmd+").replace("Alt+", "Option+")
    return text


def rows_for(editing: bool, cards: int, lines: int, boards: int = 0) -> list[tuple[str, str]]:
    """(keys, what they do) for the current state of the map."""
    if boards and not editing and not cards and not lines:
        return [
            (tr("Drag the names"), tr("Move the board")),
            (tr("Double-click a name"), tr("Rename")),
            ("Tab", tr("Next name (adds one at the end)")),
            (tr("Drag a divider"), tr("Resize")),
            ("0-7", tr("Color of the name you clicked")),
            ("+", tr("Add a column or a row")),
            ("Delete", tr("Remove the board (cards stay)")),
        ]
    if editing:
        return [
            ("Enter", tr("New line (in a checklist: next row)")),
            ("Shift+Enter", tr("Next card")),
            ("Tab", tr("Connected card")),
            ("Ctrl+L", tr("Checklist row")),
            ("Ctrl+B, I, E, H", tr("Bold, italic, code, highlight")),
            ("Esc", tr("Done")),
        ]
    if lines and not cards:
        return [
            ("0-7", tr("Color")),
            (tr("Drag an end"), tr("Move that end")),
            ("Delete", tr("Remove")),
            ("Esc", tr("Deselect")),
        ]
    if cards:
        return [
            (tr("Type, Enter, F2"), tr("Edit")),
            ("Shift+Enter", tr("Card below")),
            ("Tab", tr("Connected card")),
            ("0-7", tr("Color")),
            (tr("Arrows"), tr("Next card")),
            (tr("Alt+Arrows"), tr("Move")),
            ("Ctrl+L", tr("Checklist row")),
            ("Ctrl+D", tr("Duplicate")),
            (tr("Drag the edge"), tr("Connect")),
            ("Delete", tr("Remove")),
        ]
    return [
        (tr("Type or double-click"), tr("New card")),
        ("Ctrl+V", tr("Paste a list, files or a screenshot")),
        (tr("Drag the canvas"), tr("Select")),
        (tr("Space+drag"), tr("Move around")),
        (tr("Ctrl+scroll, pinch"), tr("Zoom")),
        ("Ctrl+0", tr("Fit to window")),
        (tr("Right-click"), tr("Add a board with columns")),
    ]


def naming_rows() -> list[tuple[str, str]]:
    return [
        ("Enter, Esc", tr("Done")),
        ("Tab", tr("Next name (adds one at the end)")),
        ("Shift+Tab", tr("Previous name")),
    ]


class KeyPanel(QFrame):
    folded = False  # for the whole session, all maps

    def __init__(self, view: MapView) -> None:
        super().__init__(view)
        self.view = view
        self.setObjectName("mapKeys")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(6)
        self.toggle = QToolButton(self)
        self.toggle.setObjectName("mapKeysToggle")
        self.toggle.setIconSize(QSize(14, 14))
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self.fold)
        self.title = QLabel(tr("Keys"), self)
        self.title.setObjectName("mapKeysTitle")
        header.addWidget(self.toggle)
        header.addWidget(self.title)
        header.addStretch(1)
        layout.addLayout(header)
        self.table = QLabel(self)
        self.table.setObjectName("mapKeysTable")
        self.table.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.table)
        self._theme: Theme | None = None

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.toggle.setIcon(
            themed_icon("circle-help", theme.text_muted, theme.text, theme.text_disabled)
        )
        self.refresh()

    def fold(self) -> None:
        KeyPanel.folded = not KeyPanel.folded
        self.refresh()

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is not None:
            event.accept()  # clicks on the panel never reach the map
        if KeyPanel.folded:
            self.fold()

    def refresh(self) -> None:
        theme = self._theme
        if theme is None:
            return
        scene = self.view.map_scene()
        naming = scene.naming_board() is not None
        state = (
            scene.editing_card() is not None or naming,
            len(scene.selected_cards()),
            len(scene.selected_lines()),
            len(scene.selected_boards()),
        )
        self.table.setVisible(not KeyPanel.folded)
        self.title.setVisible(not KeyPanel.folded)
        self.toggle.setToolTip(tr("Show the keys") if KeyPanel.folded else tr("Hide the keys"))
        rows = "".join(
            f'<tr><td style="color:{theme.text}; padding-right:12px; white-space:nowrap">'
            f"{escape(key_name(keys))}</td>"
            f'<td style="color:{theme.text_muted}">{escape(what)}</td></tr>'
            for keys, what in (naming_rows() if naming else rows_for(*state))
        )
        self.table.setText(f'<table cellspacing="0" cellpadding="1">{rows}</table>')
        self.adjustSize()
        self.place()

    def place(self) -> None:
        """Bottom left of the map; out of the way on a small map."""
        viewport = self.view.viewport()
        if viewport is None:
            return
        area = viewport.geometry()
        self.setVisible(area.height() >= 260 and area.width() >= 360)
        self.adjustSize()
        self.move(area.left() + MARGIN, area.bottom() - self.height() - MARGIN + 1)
        self.raise_()
