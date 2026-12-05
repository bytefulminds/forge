"""Packs the card icons for mind maps from the Lucide and Simple Icons npm packages.

    npm pack lucide-static simple-icons
    uv run python scripts/build_card_icons.py lucide-static-X.tgz simple-icons-Y.tgz

Writes forge/resources/icons/cards/{lucide,simple-icons}.json.gz and the license
files next to them. Lucide (ISC) is generic icons; Simple Icons is brand logos,
CC0 as a project. Logos that carry a license of their own are kept only when it
fits a GPL program and asks no more than attribution or share-alike; they are
listed with their license in SIMPLE-ICONS-NOTICE.txt.
"""

from __future__ import annotations

import gzip
import json
import re
import sys
import tarfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "src" / "forge" / "resources" / "icons" / "cards"

# Licenses a logo may have and still ship with Forge (GPL-3.0).
ALLOWED = {
    "CC0-1.0", "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "MPL-2.0",
    "CC-BY-2.5", "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-2.5", "CC-BY-SA-3.0", "CC-BY-SA-4.0",
    "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later",
}  # fmt: skip


def _members(path: str) -> dict[str, bytes]:
    with tarfile.open(path) as archive:
        return {
            member.name.removeprefix("package/"): archive.extractfile(member).read()  # type: ignore[union-attr]
            for member in archive.getmembers()
            if member.isfile()
        }


def _write(name: str, data: object) -> None:
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode()
    (OUT / name).write_bytes(gzip.compress(raw, mtime=0))  # mtime 0: same bytes every run


def lucide(path: str) -> int:
    files = _members(path)
    version = json.loads(files["package.json"])["version"]
    tags = json.loads(files["tags.json"])
    icons = {}
    for name, svg in files.items():
        match = re.fullmatch(r"icons/([a-z0-9-]+)\.svg", name)
        if not match:
            continue
        body = re.search(r"<svg[^>]*>(.*)</svg>", svg.decode(), re.S)
        assert body, name
        inner = re.sub(r"\s+", " ", body.group(1)).strip()
        icons[match.group(1)] = {"svg": inner, "tags": tags.get(match.group(1), [])}
    _write("lucide.json.gz", {"version": version, "icons": icons})
    (OUT / "LUCIDE-LICENSE.txt").write_bytes(files["LICENSE"])
    return len(icons)


def simple_icons(path: str) -> tuple[int, int]:
    files = _members(path)
    version = json.loads(files["package.json"])["version"]
    data = json.loads(files["data/simple-icons.json"])
    icons, skipped, notices = {}, 0, []
    for entry in data:
        license_ = (entry.get("license") or {}).get("type")
        if license_ is not None and license_ not in ALLOWED:
            skipped += 1
            continue
        slug = entry["slug"]
        svg = files[f"icons/{slug}.svg"].decode()
        path_d = re.search(r'<path d="([^"]+)"', svg)
        assert path_d, slug
        aka = (entry.get("aliases") or {}).get("aka", [])
        icons[slug] = {
            "title": entry["title"],
            "hex": entry["hex"],
            "path": path_d.group(1),
            "aka": aka,
        }
        if license_ is not None:
            notices.append(f"{entry['title']} ({slug}): {license_}, {entry['source']}")
    _write("simple-icons.json.gz", {"version": version, "icons": icons})
    (OUT / "SIMPLE-ICONS-LICENSE.txt").write_bytes(files["LICENSE.md"])
    notice = (
        f"Simple Icons {version} (https://simpleicons.org) is released under CC0.\n"
        "Brand names and logos are trademarks of their owners; Forge shows them only to\n"
        "label things on a mind map, not to suggest any endorsement.\n\n"
        "These logos carry a license of their own:\n\n" + "\n".join(sorted(notices)) + "\n"
    )
    (OUT / "SIMPLE-ICONS-NOTICE.txt").write_text(notice, encoding="utf-8")
    return len(icons), skipped


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    print("Lucide:", lucide(sys.argv[1]))
    print("Simple Icons (kept, skipped):", simple_icons(sys.argv[2]))
