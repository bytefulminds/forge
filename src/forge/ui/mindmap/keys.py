"""The keys panel in the corner of the map: what the keys do right now.

It follows what you are doing (nothing selected, a card, a line, typing in a
card), so the keys you need next are always in view. The minimize button (or
the title) folds it into its question mark with a short animation; click the
question mark to bring it back. Forge remembers it, also after a restart.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from html import escape
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEasingCurve, QSize, Qt, QVariantAnimation
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.icons import themed_icon

if TYPE_CHECKING:
    from forge.ui.mindmap.view import MapView

IS_MAC = sys.platform == "darwin"
MARGIN = 12
FOLD_MS = 240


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
            (tr("Drag an end dot"), tr("Move that end (along the card, or to another)")),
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
            ("Ctrl+I", tr("Icon")),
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
    folded = False  # for all maps; the main window keeps it in the settings
    # Called with the new state after the user folds or opens the panel.
    on_fold: Callable[[bool], None] | None = None

    def __init__(self, view: MapView) -> None:
        super().__init__(view)
        self.view = view
        self.setObjectName("mapKeys")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        # The contents sit in a body anchored at the top left. While folding, the
        # panel shrinks around it towards the bottom left corner, so the body is
        # clipped and its question mark slides down into the folded button.
        self.body = QWidget(self)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(8, 7, 8, 8)
        layout.setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(6)
        self.toggle = QToolButton(self.body)
        self.toggle.setObjectName("mapKeysToggle")
        self.toggle.setIconSize(QSize(14, 14))
        # Same height for both buttons, so the header (and the question mark in it)
        # stays put whether the details are shown or not.
        self.toggle.setFixedSize(18, 18)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle.clicked.connect(self.fold)
        self.title = QLabel(tr("Keys"), self.body)
        self.title.setObjectName("mapKeysTitle")
        self.title.setCursor(Qt.CursorShape.PointingHandCursor)
        self.title.setToolTip(tr("Hide the keys"))
        self.minimize = QToolButton(self.body)
        self.minimize.setObjectName("mapKeysMinimize")
        self.minimize.setIconSize(QSize(12, 12))
        self.minimize.setFixedSize(18, 18)
        self.minimize.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.minimize.setCursor(Qt.CursorShape.PointingHandCursor)
        self.minimize.setToolTip(tr("Hide the keys"))
        self.minimize.clicked.connect(self.fold)
        header.addWidget(self.toggle)
        header.addWidget(self.title)
        header.addStretch(1)
        header.addWidget(self.minimize)
        layout.addLayout(header)
        self.table = QLabel(self.body)
        self.table.setObjectName("mapKeysTable")
        self.table.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.table)
        self._fades: list[QGraphicsOpacityEffect] = []
        for widget in (self.title, self.minimize, self.table):
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(1.0)
            effect.setEnabled(False)  # only while animating; it costs a buffer
            widget.setGraphicsEffect(effect)
            self._fades.append(effect)
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(FOLD_MS)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._animation.valueChanged.connect(self._step)
        self._animation.finished.connect(self._settle)
        self._open_size = QSize()
        self._theme: Theme | None = None

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.toggle.setIcon(
            themed_icon("circle-help", theme.text_muted, theme.text, theme.text_disabled)
        )
        self.minimize.setIcon(
            themed_icon("minimize-2", theme.text_muted, theme.text, theme.text_disabled)
        )
        self.refresh()

    def fold(self) -> None:
        """Fold into the question mark, or open again, animated."""
        KeyPanel.folded = not KeyPanel.folded
        if KeyPanel.on_fold is not None:
            KeyPanel.on_fold(KeyPanel.folded)
        opening = not KeyPanel.folded
        self.toggle.setToolTip(tr("Show the keys") if KeyPanel.folded else tr("Hide the keys"))
        if opening:
            self._show_details(True)
            self._fill()
        self._open_size = self._measure_open()
        if not self.isVisible() or self._open_size.isEmpty():
            self._settle()
            return
        self._animation.stop()
        self._animation.setDirection(
            QVariantAnimation.Direction.Backward if opening else QVariantAnimation.Direction.Forward
        )
        for effect in self._fades:
            effect.setEnabled(True)
        self._animation.start()

    def animating(self) -> bool:
        return self._animation.state() == QVariantAnimation.State.Running

    def _folded_size(self) -> QSize:
        margins = self.body.layout().contentsMargins()  # type: ignore[union-attr]
        hint = self.toggle.size()
        return QSize(
            margins.left() + hint.width() + margins.left(),
            margins.top() + hint.height() + margins.bottom(),
        )

    def _measure_open(self) -> QSize:
        self._show_details(True)
        self.body.adjustSize()
        size = self.body.sizeHint()
        return size

    def _step(self, value: object) -> None:
        """0 is open, 1 is folded: shrink to the bottom left and fade the details."""
        t = float(value)  # type: ignore[arg-type]
        start, end = self._open_size, self._folded_size()
        width = round(start.width() + (end.width() - start.width()) * t)
        height = round(start.height() + (end.height() - start.height()) * t)
        # The details are gone a little before the panel reaches the button.
        opacity = max(0.0, 1.0 - t * 1.4)
        for effect in self._fades:
            effect.setOpacity(opacity)
        self.body.resize(start)
        self._resize_anchored(QSize(width, height))

    def _settle(self) -> None:
        for effect in self._fades:
            effect.setOpacity(1.0)
            effect.setEnabled(False)
        self.refresh()

    def _show_details(self, shown: bool) -> None:
        self.title.setVisible(shown)
        self.minimize.setVisible(shown)
        self.table.setVisible(shown)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is not None:
            event.accept()  # clicks on the panel never reach the map
            on_title = self.title.isVisible() and self.title.geometry().contains(
                self.body.mapFrom(self, event.position().toPoint())
            )
            if on_title and not self.animating():
                self.fold()
                return
        if KeyPanel.folded and not self.animating():
            self.fold()

    def _fill(self) -> None:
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
        rows = "".join(
            f'<tr><td style="color:{theme.text}; padding-right:12px; white-space:nowrap">'
            f"{escape(key_name(keys))}</td>"
            f'<td style="color:{theme.text_muted}">{escape(what)}</td></tr>'
            for keys, what in (naming_rows() if naming else rows_for(*state))
        )
        self.table.setText(f'<table cellspacing="0" cellpadding="1">{rows}</table>')

    def refresh(self) -> None:
        if self._theme is None:
            return
        self._fill()
        if self.animating():
            return  # the animation sets the size; it refreshes when it ends
        self.toggle.setToolTip(tr("Show the keys") if KeyPanel.folded else tr("Hide the keys"))
        self._show_details(not KeyPanel.folded)
        self.body.adjustSize()
        size = self._folded_size() if KeyPanel.folded else self.body.sizeHint()
        self.body.resize(size if KeyPanel.folded else self.body.sizeHint())
        self._resize_anchored(size)

    def _resize_anchored(self, size: QSize) -> None:
        """Resize, keeping the bottom left corner where it belongs."""
        self.setFixedSize(size)
        self.place()

    def place(self) -> None:
        """Bottom left of the map; out of the way on a small map."""
        viewport = self.view.viewport()
        if viewport is None:
            return
        area = viewport.geometry()
        self.setVisible(area.height() >= 260 and area.width() >= 360)
        self.move(area.left() + MARGIN, area.bottom() - self.height() - MARGIN + 1)
        self.raise_()
