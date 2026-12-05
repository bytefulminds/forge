from __future__ import annotations

import os
import time
from pathlib import Path

from forge.core import map_images
from forge.core import mindmap as mm


def _map_with(*links: str) -> str:
    return mm.dump(mm.MindMap([mm.Card(f"c{i}", link=link) for i, link in enumerate(links)]))


def _waiting_image() -> Path:
    folder = map_images.new_folder()
    image = folder / "map-20261205-101010.png"
    image.write_bytes(b"png")
    return image


def test_saving_moves_waiting_images_next_to_the_map(tmp_path: Path) -> None:
    image = _waiting_image()
    text = _map_with(image.as_posix(), "https://example.com")
    assert map_images.stored_files(text) == [image]
    saved = map_images.adopt(text, tmp_path / "ideas.forgemap")
    assert saved is not None
    assert mm.parse(saved).cards[0].link == "images/ideas-20261205-101010.png"
    assert (tmp_path / "images" / "ideas-20261205-101010.png").read_bytes() == b"png"
    assert not image.parent.exists()  # the emptied folder went too
    assert map_images.adopt(saved, tmp_path / "ideas.forgemap") is None


def test_an_image_another_map_uses_is_copied(tmp_path: Path) -> None:
    image = _waiting_image()
    text = _map_with(image.as_posix())
    map_images.adopt(text, tmp_path / "a.forgemap", frozenset({image}))
    assert image.exists() and (tmp_path / "images" / "a-20261205-101010.png").exists()
    map_images.discard(text, keep=frozenset({image}))
    assert image.exists()
    map_images.discard(text)
    assert not image.exists() and not image.parent.exists()


def test_old_unused_folders_are_pruned() -> None:
    used, unused, recent = _waiting_image(), _waiting_image(), _waiting_image()
    old = time.time() - map_images.STALE_SECONDS - 60
    for image in (used, unused):
        os.utime(image.parent, (old, old))
    map_images.prune([_map_with(used.as_posix())])
    assert used.exists() and recent.exists()
    assert not unused.parent.exists()
