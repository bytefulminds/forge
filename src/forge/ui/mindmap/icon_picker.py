"""The icon picker for mind map cards: search Lucide icons and brand logos.

A popup with a search field over a grid. Without a search it shows the icons
used most in diagrams (and the ones picked recently); typing searches names,
tags and aliases, ``Enter`` takes the first result. Brand logos show in their
own color, like on the card.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QAbstractListModel, QEvent, QModelIndex, QObject, QPoint, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QKeyEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from forge.core import card_icons
from forge.core.card_icons import CardIcon
from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.mindmap import card_icon

CELL = 40
SHOWN = 300  # results at most; a more precise search finds the rest
RECENT = 12

# The start page: what architecture and product maps need most.
COMMON = (
    "lucide:database", "lucide:server", "lucide:cloud", "lucide:globe", "lucide:monitor",
    "lucide:smartphone", "lucide:user", "lucide:users", "lucide:mail", "lucide:message-square",
    "lucide:lock", "lucide:key-round", "lucide:shield", "lucide:file", "lucide:folder",
    "lucide:hard-drive", "lucide:cpu", "lucide:network", "lucide:router", "lucide:webhook",
    "lucide:workflow", "lucide:git-branch", "lucide:code", "lucide:terminal", "lucide:box",
    "lucide:package", "lucide:layers", "lucide:settings", "lucide:bell", "lucide:calendar",
    "lucide:clock", "lucide:credit-card", "lucide:shopping-cart", "lucide:chart-column",
    "lucide:search", "lucide:bug", "lucide:lightbulb", "lucide:flag", "lucide:star",
    "lucide:heart", "lucide:house", "lucide:map-pin", "lucide:camera", "lucide:image",
    "brand:postgresql", "brand:mysql", "brand:sqlite", "brand:mongodb", "brand:redis",
    "brand:apachekafka", "brand:rabbitmq", "brand:elasticsearch", "brand:docker",
    "brand:kubernetes", "brand:nginx", "brand:linux", "brand:ubuntu", "brand:debian",
    "brand:proxmox", "brand:apple", "brand:android", "brand:github", "brand:gitlab",
    "brand:python", "brand:javascript", "brand:typescript", "brand:nodedotjs", "brand:react",
    "brand:googlecloud", "brand:cloudflare", "brand:grafana", "brand:prometheus",
    "brand:google", "brand:facebook", "brand:instagram", "brand:whatsapp", "brand:x",
    "brand:youtube", "brand:stripe",
)  # fmt: skip

_recent: list[str] = []  # most recent first, for the whole session


def remember(icon_id: str) -> None:
    if icon_id in _recent:
        _recent.remove(icon_id)
    _recent.insert(0, icon_id)
    del _recent[RECENT:]


def start_page() -> list[CardIcon]:
    ids = list(dict.fromkeys([*_recent, *COMMON]))
    return [icon for icon in map(card_icons.get, ids) if icon is not None]


class IconModel(QAbstractListModel):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.icons: list[CardIcon] = []
        self.text = QColor()  # set by the picker
        self.background = QColor()

    def show(self, icons: list[CardIcon]) -> None:
        self.beginResetModel()
        self.icons = icons
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.icons)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if not index.isValid() or not 0 <= index.row() < len(self.icons):
            return None
        icon = self.icons[index.row()]
        if role == Qt.ItemDataRole.DecorationRole:
            color = card_icon.icon_color(icon, self.text, self.background)
            return QIcon(card_icon.pixmap(icon, color, 22))
        if role == Qt.ItemDataRole.ToolTipRole:
            kind = tr("Logo") if icon.kind == card_icons.BRAND else tr("Icon")
            return f"{icon.name}  ({kind})"
        if role == Qt.ItemDataRole.UserRole:
            return icon.id
        return None


class IconPicker(QFrame):
    """Pick an icon for the selected cards; ``chosen`` gets the id ("" for none)."""

    def __init__(
        self, parent: QWidget, theme: Theme, current: str, chosen: Callable[[str], None]
    ) -> None:
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("mapIconPicker")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._chosen = chosen
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText(tr("Search icons and logos, like database or postgres"))
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search, 1)
        self.none = QPushButton(tr("No icon"), self)
        self.none.setEnabled(bool(current))
        self.none.clicked.connect(lambda: self._pick(""))
        top.addWidget(self.none)
        layout.addLayout(top)
        self.model = IconModel(self)
        self.model.text = QColor(theme.text)
        self.model.background = QColor(theme.elevated_bg)
        self.grid = QListView(self)
        self.grid.setObjectName("mapIconGrid")
        self.grid.setViewMode(QListView.ViewMode.IconMode)
        self.grid.setMovement(QListView.Movement.Static)
        self.grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.grid.setUniformItemSizes(True)
        self.grid.setGridSize(QSize(CELL, CELL))
        self.grid.setIconSize(QSize(22, 22))
        self.grid.setSpacing(0)
        self.grid.setMouseTracking(True)
        self.grid.setModel(self.model)
        self.grid.setFixedSize(CELL * 10 + 18, CELL * 7 + 4)
        self.grid.clicked.connect(
            lambda index: self._pick(str(index.data(Qt.ItemDataRole.UserRole)))
        )
        self.grid.activated.connect(
            lambda index: self._pick(str(index.data(Qt.ItemDataRole.UserRole)))
        )
        self.grid.entered.connect(self._hovered)
        layout.addWidget(self.grid)
        self.status = QLabel(self)
        self.status.setObjectName("mapIconStatus")
        layout.addWidget(self.status)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(90)
        self._timer.timeout.connect(self._update)
        self.search.textChanged.connect(lambda _t: self._timer.start())
        self.search.installEventFilter(self)
        self._current = current
        self._update()

    def _update(self) -> None:
        query = self.search.text().strip()
        icons = card_icons.search(query, SHOWN + 1) if query else start_page()
        more = len(icons) > SHOWN
        self.model.show(icons[:SHOWN])
        if not icons:
            self.status.setText(tr("Nothing found. Try another word, like the product's name."))
        elif not query:
            self.status.setText(tr("Type to search all icons and logos"))
        elif more:
            self.status.setText(
                tr("The first {count} results; type more to narrow it down").format(count=SHOWN)
            )
        else:
            self.status.setText(tr("{count} found").format(count=len(icons)))
        if icons:
            first = self.model.index(0, 0)
            for row, icon in enumerate(self.model.icons):
                if icon.id == self._current:
                    first = self.model.index(row, 0)
                    break
            self.grid.setCurrentIndex(first)

    def _hovered(self, index: QModelIndex) -> None:
        if index.isValid():
            self.status.setText(str(index.data(Qt.ItemDataRole.ToolTipRole)))

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if (
            watched is self.search
            and isinstance(event, QKeyEvent)
            and event.type() == QKeyEvent.Type.KeyPress
        ):
            key = event.key()
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._timer.stop()
                self._update()
                index = self.grid.currentIndex()
                if index.isValid():
                    self._pick(str(index.data(Qt.ItemDataRole.UserRole)))
                return True
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                self.grid.setFocus()
                self.grid.keyPressEvent(event)
                return True
        return super().eventFilter(watched, event)

    def _pick(self, icon_id: str) -> None:
        if icon_id:
            remember(icon_id)
        self.close()
        self._chosen(icon_id)

    def open_at(self, at: QPoint) -> None:
        """Show with its top left at ``at`` (global), kept on the screen."""
        self.adjustSize()
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            at.setX(max(area.left(), min(at.x(), area.right() - self.width())))
            if at.y() + self.height() > area.bottom():
                at.setY(max(area.top(), at.y() - self.height() - 40))
        self.move(at)
        self.show()
        self.search.setFocus()
