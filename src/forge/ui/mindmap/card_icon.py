"""Drawing card icons: an SVG from core.card_icons, rendered once per color and size."""

from __future__ import annotations

from functools import lru_cache

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

from forge.core import card_icons
from forge.core.card_icons import CardIcon

# A brand color needs at least this contrast with the card to be used; a logo
# that would vanish (GitHub's near black on a dark card) takes the text color.
MIN_CONTRAST = 2.0


def _luminance(color: QColor) -> float:
    def channel(value: float) -> float:
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return (
        0.2126 * channel(color.redF())
        + 0.7152 * channel(color.greenF())
        + 0.0722 * channel(color.blueF())
    )


def contrast(a: QColor, b: QColor) -> float:
    light, dark = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def icon_color(icon: CardIcon, text: QColor, fill: QColor) -> QColor:
    """Brands in their own color when it reads on the card; the rest like the text."""
    if icon.kind == card_icons.BRAND and icon.hex:
        brand = QColor(f"#{icon.hex}")
        if contrast(brand, fill) >= MIN_CONTRAST:
            return brand
    return QColor(text)


@lru_cache(maxsize=512)
def _render(icon_id: str, color: str, pixels: int) -> QPixmap:
    icon = card_icons.get(icon_id)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    if icon is None:
        return pixmap
    renderer = QSvgRenderer(QByteArray(card_icons.svg(icon, color).encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, pixels, pixels))
    painter.end()
    return pixmap


def pixmap(icon: CardIcon, color: QColor, size: float, ratio: float = 2.0) -> QPixmap:
    """The icon ``size`` units wide, sharp at ``ratio`` (and zoomed in a little)."""
    scale = max(2.0, ratio)
    result = QPixmap(_render(icon.id, color.name(), max(8, round(size * scale))))
    result.setDevicePixelRatio(scale)  # on a copy: the cached one stays as it is
    return result


def draw(painter: QPainter, icon: CardIcon, rect: QRectF, color: QColor) -> None:
    """Draw ``icon`` into ``rect``; rendered for the painter's current zoom."""
    zoom = max(1.0, painter.worldTransform().m11())
    ratio = 2.0
    device = painter.device()
    if device is not None:
        ratio = max(ratio, device.devicePixelRatioF())
    pixels = max(8, round(rect.width() * ratio * min(zoom, 4.0)))
    image = _render(icon.id, color.name(), pixels)
    painter.drawPixmap(rect, image, QRectF(0, 0, pixels, pixels))
