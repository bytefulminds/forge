"""Images in mind maps that are not saved yet.

A screenshot pasted into an unsaved map has no folder to go to, so it waits in
Forge's own data folder (``map-images/<random>/``) and the card links to it
there. Saving the map moves those images into ``images/`` next to the map and
points the cards at them. Closing the map without saving removes them; any
left behind (a crash, a session that was not kept) are cleaned up at a later
start once no open document uses them.
"""

from __future__ import annotations

import contextlib
import shutil
import time
import uuid
from pathlib import Path

from forge.core import mindmap as mm
from forge.core.paths import data_dir

# Folders this old that no open document uses are removed at start.
STALE_SECONDS = 7 * 24 * 3600
# Waiting images are named like this until the map has a name of its own.
WAITING_STEM = "map"


def store_root() -> Path:
    path = data_dir() / "map-images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def new_folder() -> Path:
    folder = store_root() / uuid.uuid4().hex[:12]
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _inside_store(path: Path) -> bool:
    try:
        path.resolve().relative_to(store_root().resolve())
    except (OSError, ValueError):
        return False
    return True


def _parse(text: str) -> mm.MindMap | None:
    try:
        return mm.parse(text.replace("\r\n", "\n"))
    except mm.MapError:
        return None


def stored_files(text: str) -> list[Path]:
    """The images of this map text that wait in the store."""
    mind_map = _parse(text)
    if mind_map is None:
        return []
    found = []
    for card in mind_map.cards:
        if card.link and not mm.is_web_link(card.link):
            path = Path(card.link)
            if path.is_absolute() and _inside_store(path):
                found.append(path)
    return found


def _free_name(folder: Path, name: str) -> Path:
    target = folder / name
    stem, suffix = target.stem, target.suffix
    number = 2
    while target.exists():
        target = folder / f"{stem}-{number}{suffix}"
        number += 1
    return target


def adopt(text: str, map_path: Path, shared: frozenset[Path] = frozenset()) -> str | None:
    """Move the map's waiting images next to ``map_path`` (in images/) and
    return the text with the cards pointing there; None when nothing moved.
    Images other open maps use too (``shared``) are copied instead."""
    mind_map = _parse(text)
    if mind_map is None:
        return None
    moved = False
    folders: set[Path] = set()
    images = map_path.parent / "images"
    for card in mind_map.cards:
        if not card.link or mm.is_web_link(card.link):
            continue
        source = Path(card.link)
        if not source.is_absolute() or not _inside_store(source) or not source.is_file():
            continue
        images.mkdir(parents=True, exist_ok=True)
        name = source.name
        if name.startswith(WAITING_STEM + "-"):  # named after the map now
            name = map_path.stem + name[len(WAITING_STEM) :]
        target = _free_name(images, name)
        if source in shared:
            shutil.copy2(str(source), str(target))
        else:
            shutil.move(str(source), str(target))
        card.link = mm.link_for(target, map_path)
        folders.add(source.parent)
        moved = True
    for folder in folders:
        _remove_if_empty(folder)
    return mm.dump(mind_map) if moved else None


def discard(text: str, keep: frozenset[Path] = frozenset()) -> None:
    """The map is closed without saving: its waiting images go, except those
    another open map uses too (``keep``)."""
    for path in stored_files(text):
        if path in keep:
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            continue
        _remove_if_empty(path.parent)


def prune(texts: list[str], now: float | None = None) -> None:
    """Remove store folders no open document uses and that are a while old."""
    root = store_root()
    used = {path.parent.resolve() for text in texts for path in stored_files(text)}
    now = time.time() if now is None else now
    for folder in root.iterdir():
        if not folder.is_dir() or folder.resolve() in used:
            continue
        try:
            if now - folder.stat().st_mtime < STALE_SECONDS:
                continue
            shutil.rmtree(folder)
        except OSError:
            continue


def _remove_if_empty(folder: Path) -> None:
    if folder != store_root() and _inside_store(folder):
        with contextlib.suppress(OSError):  # not empty, or gone already
            folder.rmdir()
