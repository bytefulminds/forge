"""Brackets while typing, for languages with braces (JSON, C#, JavaScript, ...):

* typing ``{``, ``[`` or ``(`` adds the closing one, or wraps the selection;
* typing the closing bracket right before the one Forge added steps over it;
* Backspace between an empty pair removes both;
* Enter after an opening bracket indents the new line one step, and between
  a pair it also puts the closing bracket on its own line, lined up;
* a closing bracket typed on an empty line moves back to its opener's indent.
"""

from __future__ import annotations

from PyQt6.Qsci import QsciScintilla
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent

_Q = QsciScintilla
PAIRS = {"{": "}", "[": "]", "(": ")"}
CLOSERS = {close: open_ for open_, close in PAIRS.items()}
# Where a new pair is welcome: before nothing, space, a closer or a separator.
_FREE_AFTER = set(" \t\r\n,;:") | set(CLOSERS)

BRACE_LANGUAGES = frozenset(
    {
        "json",
        "forgemap",
        "javascript",
        "css",
        "cpp",
        "java",
        "csharp",
        "python",
        "perl",
        "lua",
        "php",
    }
)
# Languages where a line ending in one of these starts an indented block.
_BLOCK_OPENERS = {"python": ":"}


def _char_at(editor: QsciScintilla, position: int) -> str:
    if position < 0 or position >= int(editor.SendScintilla(_Q.SCI_GETLENGTH)):
        return ""
    return chr(int(editor.SendScintilla(_Q.SCI_GETCHARAT, position)) & 0xFF)


def _caret(editor: QsciScintilla) -> int:
    return int(editor.SendScintilla(_Q.SCI_GETCURRENTPOS))


def _indent_unit(editor: QsciScintilla) -> str:
    return "\t" if editor.indentationsUseTabs() else " " * int(editor.tabWidth())


def _line_indent(editor: QsciScintilla, line: int) -> str:
    text = str(editor.text(line)).rstrip("\r\n")
    return text[: len(text) - len(text.lstrip(" \t"))]


def _eol(editor: QsciScintilla) -> str:
    mode = editor.eolMode()
    if mode == QsciScintilla.EolMode.EolWindows:
        return "\r\n"
    if mode == QsciScintilla.EolMode.EolMac:
        return "\r"
    return "\n"


def handle_key(editor: QsciScintilla, event: QKeyEvent, language: str, close: bool) -> bool:
    """Do the bracket work for ``event``; True when it was handled here."""
    if language not in BRACE_LANGUAGES or editor.isReadOnly() or editor.isListActive():
        return False
    if int(editor.SendScintilla(_Q.SCI_GETSELECTIONS)) > 1:
        return False  # several cursors: keep Scintilla's own behaviour
    key = event.key()
    modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
    if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not modifiers:
        return _enter(editor, language)
    if key == Qt.Key.Key_Backspace and not modifiers and close:
        return _backspace(editor)
    text = event.text()
    if len(text) != 1:
        return False
    if close and text in PAIRS:
        return _open(editor, text)
    if text in CLOSERS:
        return _close(editor, text, close)
    return False


def _open(editor: QsciScintilla, opener: str) -> bool:
    closer = PAIRS[opener]
    if editor.hasSelectedText():
        selected = editor.selectedText()
        editor.replaceSelectedText(opener + selected + closer)
        return True
    caret = _caret(editor)
    if _char_at(editor, caret) not in _FREE_AFTER and _char_at(editor, caret) != "":
        return False  # typing in front of a word: no pair
    editor.beginUndoAction()
    editor.SendScintilla(_Q.SCI_ADDTEXT, 2, (opener + closer).encode())
    editor.SendScintilla(_Q.SCI_GOTOPOS, caret + 1)
    editor.endUndoAction()
    return True


def _close(editor: QsciScintilla, closer: str, close: bool) -> bool:
    caret = _caret(editor)
    if close and not editor.hasSelectedText() and _char_at(editor, caret) == closer:
        editor.SendScintilla(_Q.SCI_GOTOPOS, caret + 1)  # step over the one we added
        return True
    line, index = editor.getCursorPosition()
    before = str(editor.text(line))[:index]
    if before.strip():
        return False
    # Alone on its line: line it up with the opening bracket.
    editor.beginUndoAction()
    editor.SendScintilla(_Q.SCI_ADDTEXT, 1, closer.encode())
    match = int(editor.SendScintilla(_Q.SCI_BRACEMATCH, _caret(editor) - 1, 0))
    if match >= 0:
        opener_line = int(editor.SendScintilla(_Q.SCI_LINEFROMPOSITION, match))
        editor.setIndentation(line, editor.indentation(opener_line))
        editor.setCursorPosition(line, len(str(editor.text(line)).rstrip("\r\n")))
    editor.endUndoAction()
    return True


def _backspace(editor: QsciScintilla) -> bool:
    if editor.hasSelectedText():
        return False
    caret = _caret(editor)
    before, after = _char_at(editor, caret - 1), _char_at(editor, caret + 0)
    if before in PAIRS and PAIRS[before] == after:
        editor.SendScintilla(_Q.SCI_DELETERANGE, caret - 1, 2)
        return True
    return False


def _enter(editor: QsciScintilla, language: str) -> bool:
    if editor.hasSelectedText():
        return False
    line, index = editor.getCursorPosition()
    text = str(editor.text(line)).rstrip("\r\n")
    before, after = text[:index].rstrip(), text[index:]
    block = _BLOCK_OPENERS.get(language, "")
    opens = bool(before) and (before[-1] in PAIRS or (block and before.endswith(block)))
    if not opens:
        return False
    indent = _line_indent(editor, line)
    unit = _indent_unit(editor)
    eol = _eol(editor)
    stripped_after = after.lstrip(" \t")
    between = before[-1] in PAIRS and stripped_after[:1] == PAIRS[before[-1]]
    editor.beginUndoAction()
    # Drop spaces right after the caret, so the next line starts clean.
    caret = _caret(editor)
    gap = len(after[: len(after) - len(stripped_after)].encode())
    if gap:
        editor.SendScintilla(_Q.SCI_DELETERANGE, caret, gap)
    insert = eol + indent + unit
    if between:
        insert += eol + indent
    editor.SendScintilla(_Q.SCI_ADDTEXT, len(insert.encode()), insert.encode())
    target = line + 1
    editor.setCursorPosition(target, len(indent + unit))
    editor.endUndoAction()
    return True
