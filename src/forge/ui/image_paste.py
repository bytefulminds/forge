"""Paste an image (a screenshot, the Snipping Tool's result) into Markdown:
Forge saves it as PNG in an ``images`` folder next to the document and puts
a Markdown image reference at the cursor."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PyQt6.QtGui import QGuiApplication, QImage

from forge.i18n.translator import tr

log = logging.getLogger(__name__)
IMAGE_FOLDER = "images"


def clipboard_image() -> QImage | None:
    """The clipboard's image, when it holds one and no text (text wins: copying
    from a web page or an editor often carries an image too)."""
    clipboard = QGuiApplication.clipboard()
    data = clipboard.mimeData() if clipboard is not None else None
    if data is None or not data.hasImage() or data.hasText():
        return None
    image = clipboard.image() if clipboard is not None else QImage()
    return None if image.isNull() else image


def image_path(document: Path, now: datetime | None = None, subfolder: str = IMAGE_FOLDER) -> Path:
    """A new file in ``images/`` next to ``document``: notes-20261204-153012.png."""
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    folder = document.parent / subfolder if subfolder else document.parent
    candidate = folder / f"{document.stem}-{stamp}.png"
    number = 2
    while candidate.exists():
        candidate = folder / f"{document.stem}-{stamp}-{number}.png"
        number += 1
    return candidate


def markdown_reference(document: Path, image: Path, alt: str) -> str:
    relative = image.relative_to(document.parent).as_posix().replace(" ", "%20")
    return f"![{alt}]({relative})"


def save_image(
    document: Path, image: QImage, now: datetime | None = None, subfolder: str = IMAGE_FOLDER
) -> Path | None:
    target = image_path(document, now, subfolder)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        log.warning("Could not create %s", target.parent, exc_info=True)
        return None
    if not image.save(str(target), "PNG"):
        return None
    return target


def default_alt() -> str:
    return tr("Screenshot")
