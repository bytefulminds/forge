from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import QMainWindow
from pytestqt.qtbot import QtBot

from forge.core.settings import Settings
from forge.ui import window_buttons as wb
from forge.ui.main_window import MainWindow
from forge.ui.title_bar import TitleBar


def test_platform_layouts() -> None:
    assert wb.detect("darwin") == wb.MAC
    assert wb.detect("win32") == wb.DEFAULT
    assert wb.DEFAULT.right == ("minimize", "maximize", "close")


def test_gnome_layouts() -> None:
    assert wb.parse_gnome("'appmenu:close'\n") == wb.ButtonLayout((), ("close",))
    assert wb.parse_gnome("'close,minimize,maximize:'") == wb.ButtonLayout(
        ("close", "minimize", "maximize"), ()
    )
    assert wb.parse_gnome("icon:") is None
    layout = wb.detect("linux", {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, Path("/x"),
                       gsettings=lambda: "'close,maximize,minimize:appmenu'")  # fmt: skip
    assert layout.left == ("close", "maximize", "minimize")
    fallback = wb.detect("linux", {}, Path("/nonexistent"), gsettings=lambda: None)
    assert fallback == wb.DEFAULT


def test_gtk_settings_file_and_kde(tmp_path: Path) -> None:
    gtk = tmp_path / ".config" / "gtk-3.0"
    gtk.mkdir(parents=True)
    (gtk / "settings.ini").write_text("[Settings]\ngtk-decoration-layout=close:\n")
    assert wb.detect("linux", {}, tmp_path, gsettings=lambda: None).left == ("close",)
    (tmp_path / ".config" / "kwinrc").write_text(
        "[org.kde.kdecoration2]\nButtonsOnLeft=XIA\nButtonsOnRight=\n"
    )
    kde = wb.detect("linux", {"XDG_CURRENT_DESKTOP": "KDE"}, tmp_path)
    assert kde == wb.ButtonLayout(("close", "minimize", "maximize"), ())
    stock = wb.detect("linux", {"XDG_CURRENT_DESKTOP": "KDE"}, tmp_path / "none")
    assert stock.right == ("minimize", "maximize", "close")


def _icon() -> QIcon:
    pixmap = QPixmap(18, 18)
    pixmap.fill()
    return QIcon(pixmap)


def test_title_bar_follows_the_layout(qtbot: QtBot) -> None:
    window = QMainWindow()
    qtbot.addWidget(window)
    mac = TitleBar(window, _icon(), layout_spec=wb.MAC)
    assert list(mac.left_group.buttons) == ["close", "minimize", "maximize"]
    assert not mac.right_group.buttons and mac.icon.isHidden()
    assert mac.max_button is not None and mac.max_button.toolTip() == "Enter Full Screen"

    windows = TitleBar(window, _icon(), layout_spec=wb.DEFAULT)
    assert list(windows.right_group.buttons) == ["minimize", "maximize", "close"]
    assert not windows.icon.isHidden()

    gnome = TitleBar(window, _icon(), layout_spec=wb.ButtonLayout((), ("close",)))
    assert gnome.min_button is None and gnome.close_button is not None


def test_edges_expand_to_the_screen_edges() -> None:
    from PyQt6.QtCore import QRect, Qt

    from forge.ui.title_bar import expanded_to_edges

    screen = QRect(0, 25, 1440, 850)  # below the menu bar, above the Dock
    window = QRect(200, 200, 600, 400)
    assert expanded_to_edges(window, screen, Qt.Edge.RightEdge) == QRect(200, 200, 1240, 400)
    assert expanded_to_edges(window, screen, Qt.Edge.TopEdge) == QRect(200, 25, 600, 575)
    corner = expanded_to_edges(window, screen, Qt.Edge.BottomEdge | Qt.Edge.LeftEdge)
    assert corner == QRect(0, 200, 800, 675)


def test_mac_zoom_fills_the_screen_and_restores(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtCore import QRect

    from forge.ui import title_bar

    monkeypatch.setattr(title_bar, "IS_MAC", True)
    monkeypatch.setattr(title_bar, "mac_double_click_action", lambda: "Maximize")
    window = MainWindow(Settings())
    qtbot.addWidget(window)
    window.show()
    window.setGeometry(QRect(100, 100, 700, 500))
    available = window.screen().availableGeometry()  # type: ignore[union-attr]
    bar = window.header.title_bar
    bar.double_clicked()
    assert window.geometry() == available
    bar.double_clicked()
    assert window.geometry() == QRect(100, 100, 700, 500)
    monkeypatch.setattr(title_bar, "mac_double_click_action", lambda: "None")
    bar.double_clicked()
    assert window.geometry() == QRect(100, 100, 700, 500)


def test_two_quick_presses_on_an_edge_expand_it(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtWidgets import QWidget

    from forge.ui import title_bar

    monkeypatch.setattr(title_bar, "IS_MAC", True)
    window = QWidget()
    qtbot.addWidget(window)
    window.show()
    window.setGeometry(QRect(100, 100, 400, 300))
    resizer = title_bar.EdgeResizer(window)
    available = window.screen().availableGeometry()  # type: ignore[union-attr]

    def press(stamp: int, edge_x: int) -> None:
        local = QPointF(edge_x, 150)
        glob = QPointF(window.mapToGlobal(QPoint(edge_x, 150)))
        event = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            local,
            glob,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        resizer._clock = lambda: stamp
        assert resizer.eventFilter(window, event)
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            local,
            glob,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        resizer.eventFilter(window, release)

    right = window.width() - 2
    press(1000, right)
    press(5000, right)  # too slow: no double-click
    assert window.geometry().right() == 499
    press(5100, right)
    assert window.geometry().right() == available.right()
    assert window.geometry().left() == 100


def test_mac_edge_double_click_is_caught_before_macos_resizes(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtCore import QRect, Qt
    from PyQt6.QtWidgets import QWidget

    from forge.ui import title_bar

    window = QWidget()
    qtbot.addWidget(window)
    resizer = title_bar.EdgeResizer(window)
    clicks = title_bar._MacEdgeClicks()
    assert clicks.nativeEventFilter(b"mac_generic_NSEvent", 1234) == (False, 0)  # no windows
    clicks.add(resizer)
    counts = {"type": 1, "clicks": 1}
    clicks._type, clicks._clicks = 11, 22
    clicks._send = lambda _event, selector: counts["type" if selector == 11 else "clicks"]
    monkeypatch.setattr(resizer, "edges_near", lambda _pos: Qt.Edge.RightEdge)
    expanded: list[Qt.Edge] = []
    monkeypatch.setattr(resizer, "expand", expanded.append)

    assert clicks.nativeEventFilter(b"mac_generic_NSEvent", 1234) == (False, 0)  # first click
    counts["clicks"] = 2
    assert clicks.nativeEventFilter(b"mac_generic_NSEvent", 1234) == (True, 0)
    qtbot.waitUntil(lambda: expanded == [Qt.Edge.RightEdge])
    counts["type"] = 2  # a mouse up is left alone
    assert clicks.nativeEventFilter(b"mac_generic_NSEvent", 1234) == (False, 0)
    assert clicks.nativeEventFilter(b"windows_generic_MSG", 1234) == (False, 0)

    window.setGeometry(QRect(100, 100, 400, 300))
    window.show()
    monkeypatch.undo()
    assert resizer.edges_near(window.mapToGlobal(window.rect().topRight())) == (
        Qt.Edge.TopEdge | Qt.Edge.RightEdge
    )
    assert resizer.edges_near(window.mapToGlobal(window.rect().center())) == Qt.Edge(0)


def test_closed_windows_leave_no_mac_edge_filter_behind(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One shared filter for all windows, holding them weakly: a window that is
    deleted drops out, nothing is called for it afterwards (a crash in CI)."""
    from PyQt6.QtWidgets import QApplication, QWidget

    from forge.ui import title_bar

    monkeypatch.setattr(title_bar, "IS_MAC", True)
    import weakref

    windows = [QWidget() for _ in range(3)]
    resizers = [weakref.ref(title_bar.EdgeResizer(window)) for window in windows]
    shared = title_bar._MacEdgeClicks._shared
    assert shared is not None and len(shared._resizers) >= 3
    for window in windows:
        window.deleteLater()
    del windows, window
    qtbot.wait(20)
    QApplication.processEvents()
    import gc

    gc.collect()
    for ref in resizers:
        resizer = ref()
        assert resizer is None or title_bar.sip.isdeleted(resizer)
    assert shared._at_edge(title_bar.QCursor.pos()) == (None, title_bar.Qt.Edge(0))
