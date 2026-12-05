"""Brackets while typing: pairs, stepping over, Backspace, Enter and indent."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from pytestqt.qtbot import QtBot

from forge.core.settings import EditorSettings
from forge.editor.forge_editor import ForgeEditor
from forge.editor.lexers import language_by_id
from forge.themes.theme import get_theme


def make(qtbot: QtBot, language: str = "json", text: str = "") -> ForgeEditor:
    settings = EditorSettings(tab_width=2, use_spaces=True)
    editor = ForgeEditor(settings, get_theme("dark"))
    qtbot.addWidget(editor)
    editor.set_language(language_by_id(language))
    editor.setIndentationsUseTabs(False)
    editor.setTabWidth(2)
    editor.setText(text)
    editor.setCursorPosition(0, len(text))
    editor.show()
    return editor


def test_brace_pairs_and_enter_between(qtbot: QtBot) -> None:
    editor = make(qtbot)
    qtbot.keyClicks(editor, '{"a": [')
    assert editor.text() == '{"a": []}'
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert editor.text() == '{"a": [\n  \n]}'
    assert editor.getCursorPosition() == (1, 2)
    qtbot.keyClicks(editor, "1")
    assert editor.text() == '{"a": [\n  1\n]}'


def test_enter_after_opener_and_closer_lines_up(qtbot: QtBot) -> None:
    editor = make(qtbot, "csharp", "class A {")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert editor.text() == "class A {\n  "
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    qtbot.keyClicks(editor, "}")
    assert editor.text().splitlines()[-1] == "}"


def test_step_over_wrap_and_backspace(qtbot: QtBot) -> None:
    editor = make(qtbot, "javascript", "f")
    qtbot.keyClicks(editor, "(")
    assert editor.text() == "f()"
    qtbot.keyClick(editor, Qt.Key.Key_Backspace)
    assert editor.text() == "f"
    qtbot.keyClicks(editor, "(x)")
    assert editor.text() == "f(x)"
    editor.setSelection(0, 2, 0, 3)
    qtbot.keyClicks(editor, "[")
    assert editor.text() == "f([x])"
    editor.setCursorPosition(0, 0)
    qtbot.keyClicks(editor, "(")
    assert editor.text() == "(f([x])"  # in front of a word: no pair


def test_plain_text_and_the_setting_leave_it_alone(qtbot: QtBot) -> None:
    editor = make(qtbot, "text")
    qtbot.keyClicks(editor, "(")
    assert editor.text() == "("
    off = make(qtbot, "json")
    off._settings.auto_close_brackets = False
    qtbot.keyClicks(off, "{")
    assert off.text() == "{"
    qtbot.keyClick(off, Qt.Key.Key_Return)
    assert off.text() == "{\n  "  # Enter still indents


def test_python_block_indent(qtbot: QtBot) -> None:
    editor = make(qtbot, "python", "def f():")
    qtbot.keyClick(editor, Qt.Key.Key_Return)
    assert editor.text() == "def f():\n  "
