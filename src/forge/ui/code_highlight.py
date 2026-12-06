"""Code blocks in the Markdown preview, colored like the editor colors them.

The same Scintilla lexers that color the editor read the code in a hidden
editor; each run of text gets the class of its role (``sx-keyword``,
``sx-string`` ...), and the preview's style sheet gives those classes the
theme's colors. So no extra library is needed, every language Forge knows is
covered, and a theme change needs no new HTML.
"""

from __future__ import annotations

import html
from collections import OrderedDict
from pathlib import Path

from PyQt6.Qsci import QsciLexer, QsciScintilla
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import QApplication

from forge.editor.lexers import Language, all_languages, language_for_path, role_for_description

# Names used after ``` that are not a language id or file extension.
_ALIASES = {
    "c": "cpp",
    "c++": "cpp",
    "cc": "cpp",
    "h": "cpp",
    "cs": "csharp",
    "c#": "csharp",
    "js": "javascript",
    "jsx": "javascript",
    "ts": "javascript",
    "typescript": "javascript",
    "tsx": "javascript",
    "node": "javascript",
    "py": "python",
    "python3": "python",
    "sh": "bash",
    "shell": "bash",
    "zsh": "bash",
    "console": "bash",
    "yml": "yaml",
    "htm": "html",
    "svg": "xml",
    "ini": "properties",
    "toml": "properties",
    "bat": "batch",
    "cmd": "batch",
    "rb": "ruby",
    "pl": "perl",
    "latex": "tex",
    "patch": "diff",
    "make": "makefile",
}
_CACHE_SIZE = 256
_cache: OrderedDict[tuple[str, str], str] = OrderedDict()
_editor: QsciScintilla | None = None
_lexers: dict[str, QsciLexer] = {}
# The role of every style of every lexer, worked out once.
_roles: dict[tuple[str, int], str] = {}


def language_for_fence(name: str) -> Language | None:
    """The language after ``` (an id, a name, an extension or a common alias)."""
    name = name.strip().lower()
    if not name:
        return None
    name = _ALIASES.get(name, name)
    for language in all_languages():
        if language.lexer is not None and name in (language.id, language.name.lower()):
            return language
    found = language_for_path(Path("code." + name))
    return found if found.lexer is not None else None


def highlight(code: str, fence: str) -> str:
    """``code`` as HTML with role classes, or "" when the language is unknown
    (markdown-it then shows it as plain text)."""
    language = language_for_fence(fence)
    if language is None or language.lexer is None or QApplication.instance() is None:
        return ""
    key = (language.id, code)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    result = _colour(code, language)
    _cache[key] = result
    if len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return result


def _colour(code: str, language: Language) -> str:
    global _editor
    if _editor is None:
        _editor = QsciScintilla()  # never shown
    editor = _editor
    lexer = _lexers.get(language.id)
    if lexer is None:
        assert language.lexer is not None
        lexer = language.lexer(editor)
        # The bundled code font, not the lexer's own ("Courier", missing on macOS):
        # the colors are what this is for, but Qt still looks the font up.
        font = QFont("JetBrains Mono")
        lexer.setDefaultFont(font)
        lexer.setFont(font, -1)
        _lexers[language.id] = lexer
    editor.setLexer(lexer)
    editor.setText(code)
    send = editor.SendScintilla
    send(QsciScintilla.SCI_COLOURISE, 0, -1)
    data = code.encode("utf-8")
    styles = bytes(
        int(send(QsciScintilla.SCI_GETSTYLEAT, position)) & 0xFF for position in range(len(data))
    )
    parts: list[str] = []
    start = 0
    for end in range(1, len(data) + 1):
        if end < len(data) and _role(lexer, language.id, styles[end]) == _role(
            lexer, language.id, styles[start]
        ):
            continue
        text = data[start:end].decode("utf-8", errors="replace")
        role = _role(lexer, language.id, styles[start])
        escaped = html.escape(text, quote=False)
        parts.append(escaped if role == "default" else f'<span class="sx-{role}">{escaped}</span>')
        start = end
    return "".join(parts)


def _role(lexer: QsciLexer, language_id: str, style: int) -> str:
    key = (language_id, style)
    if key not in _roles:
        description = lexer.description(style)
        _roles[key] = role_for_description(description) if description else "default"
    return _roles[key]
