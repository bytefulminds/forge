"""Preferences dialog (Settings > Preferences, Notepad++ style).

Changes are previewed live. OK keeps them, Cancel restores the settings the
dialog started with.
"""

from __future__ import annotations

import copy
from collections.abc import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QKeySequence
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFontComboBox,
    QFormLayout,
    QKeySequenceEdit,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from forge.core.settings import Settings
from forge.i18n.catalog import LANGUAGES
from forge.i18n.translator import current_language, tr
from forge.themes.theme import SYSTEM_THEME_ID, THEME_CHOICES
from forge.ui import global_hotkey
from forge.ui.framed_dialog import FramedDialog
from forge.ui.mindmap.toolbar import color_names

DEFAULT_SNIP_KEY = "Ctrl+Alt+Shift+S"


def theme_label(theme_id: str) -> str:
    labels = {
        "dark": tr("Forge Dark"),
        "blue": tr("Forge Blue"),
        "light": tr("Forge Light"),
        SYSTEM_THEME_ID: tr("Follow System"),
    }
    return labels.get(theme_id, theme_id)


def _spin(low: int, high: int, value: int, parent: QWidget) -> QSpinBox:
    spin = QSpinBox(parent)
    spin.setRange(low, high)
    spin.setValue(value)
    spin.setAccelerated(True)
    return spin


def _section(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("prefSection")
    return label


class PreferencesDialog(FramedDialog):
    def __init__(
        self,
        settings: Settings,
        apply: Callable[[Settings], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(tr("Preferences"), parent)
        self.setObjectName("preferencesDialog")
        self._original = copy.deepcopy(settings)
        self.settings = copy.deepcopy(settings)
        self._apply = apply
        self._loading = True

        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        # One form for all sections so labels and fields line up.
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(form)

        # Editor ------------------------------------------------------------
        form.addRow(_section(tr("Editor")))
        ed = self.settings.editor
        self.font_family = QFontComboBox(self)
        self.font_family.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        self.font_family.setCurrentFont(QFont(ed.font_family))
        self.font_size = _spin(6, 48, ed.font_size, self)
        self.tab_width = _spin(1, 16, ed.tab_width, self)
        self.indent = QComboBox(self)
        self.indent.addItem(tr("Spaces"), True)
        self.indent.addItem(tr("Tabs"), False)
        self.indent.setCurrentIndex(0 if ed.use_spaces else 1)
        form.addRow(tr("Font"), self.font_family)
        form.addRow(tr("Font size"), self.font_size)
        form.addRow(tr("Tab width"), self.tab_width)
        form.addRow(tr("Indent with"), self.indent)

        self.word_wrap = QCheckBox(tr("Word wrap"), self)
        self.word_wrap.setChecked(ed.word_wrap)
        self.show_whitespace = QCheckBox(tr("Show whitespace and line endings"), self)
        self.show_whitespace.setChecked(ed.show_whitespace)
        self.show_line_numbers = QCheckBox(tr("Show line numbers"), self)
        self.show_line_numbers.setChecked(ed.show_line_numbers)
        self.highlight_line = QCheckBox(tr("Highlight the current line"), self)
        self.highlight_line.setChecked(ed.highlight_current_line)
        self.rainbow_brackets = QCheckBox(tr("Color matching brackets (rainbow)"), self)
        self.rainbow_brackets.setChecked(ed.rainbow_brackets)
        self.rainbow_indentation = QCheckBox(tr("Color indentation levels (rainbow)"), self)
        self.rainbow_indentation.setChecked(ed.rainbow_indentation)
        self.check_syntax = QCheckBox(tr("Underline syntax errors while typing"), self)
        self.check_syntax.setChecked(ed.check_syntax)
        for box in (
            self.word_wrap,
            self.show_whitespace,
            self.show_line_numbers,
            self.highlight_line,
            self.rainbow_brackets,
            self.rainbow_indentation,
            self.check_syntax,
        ):
            form.addRow("", box)

        self.autocomplete = QCheckBox(tr("Suggest words while typing"), self)
        self.autocomplete.setChecked(ed.autocomplete)
        self.autocomplete_threshold = _spin(1, 10, ed.autocomplete_threshold, self)
        self.autocomplete_threshold.setSuffix(tr(" characters"))
        form.addRow(tr("Autocomplete"), self.autocomplete)
        form.addRow(tr("Suggest after"), self.autocomplete_threshold)
        self.trim_on_save = QCheckBox(tr("Remove spaces at line ends when saving"), self)
        self.trim_on_save.setToolTip(
            tr("Not in Markdown, where two spaces at the end of a line make a line break.")
        )
        self.trim_on_save.setChecked(ed.trim_on_save)
        form.addRow("", self.trim_on_save)
        self.auto_close = QCheckBox(tr("Close brackets while typing"), self)
        self.auto_close.setToolTip(
            tr(
                "In languages with braces, like JSON, C# and JavaScript, "
                "an opening bracket gets its closing partner."
            )
        )
        self.auto_close.setChecked(ed.auto_close_brackets)
        form.addRow("", self.auto_close)

        # Appearance ----------------------------------------------------------
        form.addRow(_section(tr("Appearance")))
        self.theme = QComboBox(self)
        for theme_id in THEME_CHOICES:
            self.theme.addItem(theme_label(theme_id), theme_id)
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.settings.appearance.theme)))
        self.language = QComboBox(self)
        self.language.addItem(tr("System Default"), "")
        for code, name in LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(
            max(0, self.language.findData(self.settings.appearance.language))
        )
        self.code_color = QComboBox(self)
        self.code_color.addItem(tr("Theme color"), "")
        for color, name in color_names().items():
            if color != "default":
                self.code_color.addItem(name, color)
        self.code_color.setCurrentIndex(
            max(0, self.code_color.findData(self.settings.appearance.inline_code_color))
        )
        self.code_color.setToolTip(
            tr("The color of `inline code` in the Markdown preview. Code blocks keep their colors.")
        )
        form.addRow(tr("Theme"), self.theme)
        form.addRow(tr("Inline code color"), self.code_color)
        form.addRow(tr("Interface language"), self.language)
        self.restart_note = QLabel(tr("The interface language changes after restarting Forge."))
        self.restart_note.setObjectName("prefNote")
        self.restart_note.setWordWrap(True)
        form.addRow("", self.restart_note)
        self.restart_note.hide()

        # Session -------------------------------------------------------------
        form.addRow(_section(tr("Session")))
        self.remember_session = QCheckBox(tr("Remember open tabs and unsaved text"), self)
        self.remember_session.setChecked(self.settings.general.remember_session)
        form.addRow("", self.remember_session)
        self.native_dialogs = QCheckBox(tr("Use the system file dialogs"), self)
        self.native_dialogs.setToolTip(
            tr(
                "Finder on macOS, GTK or KDE on Linux, Explorer on Windows, "
                "instead of Forge styled dialogs"
            )
        )
        self.native_dialogs.setChecked(self.settings.general.native_file_dialogs)
        form.addRow("", self.native_dialogs)

        # Updates -------------------------------------------------------------
        form.addRow(_section(tr("Updates")))
        self.check_updates = QCheckBox(tr("Check for updates automatically"), self)
        self.check_updates.setToolTip(
            tr(
                "Once a day, at startup, Forge asks gitlab.com for the latest version. "
                "Your files and settings are never sent."
            )
        )
        self.check_updates.setChecked(self.settings.updates.check_automatically)
        form.addRow("", self.check_updates)

        # Snipping Tool --------------------------------------------------------
        form.addRow(_section(tr("Snipping Tool")))
        snip = self.settings.tools.get("forge.utilities", {})
        self.global_snip = QCheckBox(
            tr("Shortcut also works while Forge is in the background"), self
        )
        self.global_snip.setToolTip(
            tr(
                "Start a snip from anywhere, also with Forge minimized, without the "
                "options window (it uses your last choice of area or full screen)."
            )
        )
        self.global_snip.setChecked(bool(snip.get("global_snip", True)))
        self.snip_key = QKeySequenceEdit(self)
        self.snip_key.setMaximumSequenceLength(1)
        self.snip_key.setClearButtonEnabled(True)
        self.snip_key.setKeySequence(
            QKeySequence(str(snip.get("global_snip_key", DEFAULT_SNIP_KEY) or DEFAULT_SNIP_KEY))
        )
        form.addRow("", self.global_snip)
        form.addRow(tr("Shortcut"), self.snip_key)
        if not global_hotkey.supported():
            self.global_snip.setEnabled(False)
            self.snip_key.setEnabled(False)
            note = QLabel(
                tr(
                    "Here programs cannot listen to keys in the background. Add a keyboard "
                    "shortcut in your desktop's settings that runs: {command}",
                    command="forge --snip",
                ),
                self,
            )
            note.setObjectName("resultNote")
            note.setWordWrap(True)
            note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow("", note)

        layout.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addSpacing(6)
        layout.addWidget(buttons)
        self.setMinimumWidth(480)
        self.adjustSize()

        for spin in (self.font_size, self.tab_width, self.autocomplete_threshold):
            spin.valueChanged.connect(self._changed)
        for combo in (self.font_family, self.indent, self.theme, self.code_color, self.language):
            combo.currentIndexChanged.connect(self._changed)
        for box in (
            self.word_wrap,
            self.show_whitespace,
            self.show_line_numbers,
            self.highlight_line,
            self.rainbow_brackets,
            self.rainbow_indentation,
            self.check_syntax,
            self.autocomplete,
            self.trim_on_save,
            self.auto_close,
            self.remember_session,
            self.native_dialogs,
            self.check_updates,
            self.global_snip,
        ):
            box.toggled.connect(self._changed)
        self.snip_key.editingFinished.connect(self._changed)
        self._loading = False

    def _collect(self) -> None:
        ed = self.settings.editor
        ed.font_family = self.font_family.currentFont().family()
        ed.font_size = self.font_size.value()
        ed.tab_width = self.tab_width.value()
        ed.use_spaces = bool(self.indent.currentData())
        ed.word_wrap = self.word_wrap.isChecked()
        ed.show_whitespace = self.show_whitespace.isChecked()
        ed.show_line_numbers = self.show_line_numbers.isChecked()
        ed.highlight_current_line = self.highlight_line.isChecked()
        ed.rainbow_brackets = self.rainbow_brackets.isChecked()
        ed.rainbow_indentation = self.rainbow_indentation.isChecked()
        ed.check_syntax = self.check_syntax.isChecked()
        ed.autocomplete = self.autocomplete.isChecked()
        ed.autocomplete_threshold = self.autocomplete_threshold.value()
        ed.trim_on_save = self.trim_on_save.isChecked()
        ed.auto_close_brackets = self.auto_close.isChecked()
        self.settings.appearance.theme = str(self.theme.currentData())
        self.settings.appearance.language = str(self.language.currentData())
        self.settings.appearance.inline_code_color = str(self.code_color.currentData())
        self.settings.general.remember_session = self.remember_session.isChecked()
        self.settings.general.native_file_dialogs = self.native_dialogs.isChecked()
        self.settings.updates.check_automatically = self.check_updates.isChecked()
        snip = self.settings.tools.setdefault("forge.utilities", {})
        snip["global_snip"] = self.global_snip.isChecked()
        keys = self.snip_key.keySequence()
        snip["global_snip_key"] = keys.toString(QKeySequence.SequenceFormat.PortableText)

    def _changed(self) -> None:
        if self._loading:
            return
        self._collect()
        chosen = self.settings.appearance.language
        effective = chosen or current_language()
        self.restart_note.setVisible(effective != current_language())
        self._apply(copy.deepcopy(self.settings))

    def reject(self) -> None:
        self._apply(copy.deepcopy(self._original))
        super().reject()
