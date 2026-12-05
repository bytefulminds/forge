"""Rich Markdown preview with Qt WebEngine and Mermaid diagrams.

Only imported when PyQt6-WebEngine is installed (``uv sync --extra web``).
The page is loaded once; edits replace its content through JavaScript, so
the scroll position stays put and Mermaid only redraws changed diagrams.
"""

from __future__ import annotations

import contextlib
import json
import weakref
from collections.abc import Callable
from importlib import resources
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QFile, QIODevice, QObject, QPointF, QUrl, pyqtSlot
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QWidget

from forge.i18n.translator import tr
from forge.themes.theme import Theme
from forge.ui.markdown_render import COPY_SCHEME, mermaid_config, render_body, rich_css
from forge.ui.previews import Preview, copy_code_block

_SCRIPT = """
const cache = new Map();
let counter = 0;
let pending = null;
let busy = false;

async function drawDiagrams() {
  const nodes = Array.from(document.querySelectorAll('pre.mermaid'));
  for (const node of nodes) {
    const source = node.textContent;
    let svg = cache.get(source);
    if (svg === undefined) {
      try {
        const result = await mermaid.render('forge-mermaid-' + (counter++), source);
        svg = result.svg;
      } catch (error) {
        svg = null;
        const text = document.createElement('pre');
        text.className = 'mermaid-error';
        text.textContent = String(error.message || error);
        cache.set(source, text.outerHTML);
      }
      if (svg) cache.set(source, svg);
    }
    const out = document.createElement('div');
    out.className = 'mermaid-diagram';
    if (node.dataset.line) out.dataset.line = node.dataset.line;
    out.innerHTML = cache.get(source);
    node.replaceWith(out);
  }
  if (cache.size > 200) cache.clear();
}

async function forgeRender(html, lines, activate) {
  // While a block is being typed in, Forge renders again once it is left.
  if (!activate && window.forgeEditing && forgeEditing()) return;
  pending = { html, lines, activate };
  if (busy) return;
  busy = true;
  while (pending !== null) {
    const next = pending;
    pending = null;
    const content = document.getElementById('content');
    content.innerHTML = next.html;
    if (window.forgeLines) forgeLines(next.lines);
    if (next.activate && window.forgeActivate) forgeActivate(next.activate[0], next.activate[1]);
    document.querySelectorAll('pre.mermaid').forEach(n => n.classList.add('pending'));
    if (window.mermaid) { await drawDiagrams(); }
  }
  busy = false;
}

function forgeRatio() {
  const max = document.documentElement.scrollHeight - window.innerHeight;
  return max > 0 ? window.scrollY / max : 0;
}

function forgeScroll(ratio) {
  const max = document.documentElement.scrollHeight - window.innerHeight;
  window.scrollTo(0, Math.max(0, max) * ratio);
}

let copies = 0;
// Ticking a task box changes [ ] into [x] in the document.
document.addEventListener('change', event => {
  const box = event.target.closest('input.task-list-item-checkbox');
  const item = box && box.closest('li[data-line]');
  if (!item) return;
  document.title = ['forge-task', item.dataset.line.split('-')[0], copies++].join(':');
});
document.addEventListener('click', event => {
  const link = event.target.closest('a');
  if (!link) return;
  const href = link.getAttribute('href') || '';
  if (href.startsWith('forge-copy:')) {
    // Forge copies the block (it knows the text); the title tells it which.
    event.preventDefault();
    document.title = href + ':' + (copies++);
    const label = link.textContent;
    link.textContent = COPIED;
    link.classList.add('done');
    setTimeout(() => { link.textContent = label; link.classList.remove('done'); }, 1400);
    return;
  }
  if (href.startsWith('#')) {
    event.preventDefault();
    const target = document.getElementById(decodeURIComponent(href.slice(1)));
    if (target) target.scrollIntoView();
  }
});
"""


CODE_FONT = "JetBrains Mono"
UI_FONT = "Inter"
_FONT_FILES = (
    (UI_FONT, "Inter-Regular.ttf", 400, "normal"),
    (UI_FONT, "Inter-SemiBold.ttf", 600, "normal"),
    (CODE_FONT, "JetBrainsMono-Regular.ttf", 400, "normal"),
    (CODE_FONT, "JetBrainsMono-Bold.ttf", 700, "normal"),
    (CODE_FONT, "JetBrainsMono-Italic.ttf", 400, "italic"),
)


def _resource_url(package: str, name: str) -> QUrl:
    return QUrl.fromLocalFile(str(Path(str(resources.files(package).joinpath(name)))))


def _font_faces() -> str:
    """The bundled fonts, so the preview looks the same without them installed."""
    return "".join(
        f"@font-face {{ font-family: '{family}'; font-weight: {weight}; font-style: {style};"
        f" src: url('{_resource_url('forge.resources.fonts', file).toString()}'); }}\n"
        for family, file, weight, style in _FONT_FILES
    )


def _default_base() -> QUrl:
    """Unsaved documents still need a local base URL to load the bundled files."""
    folder = Path(str(resources.files("forge.resources.web")))
    return QUrl.fromLocalFile(str(folder) + "/")


class _Page(QWebEnginePage):
    """Opens clicked links in the system browser instead of inside the preview."""

    def acceptNavigationRequest(
        self, url: QUrl, kind: QWebEnginePage.NavigationType, is_main_frame: bool
    ) -> bool:
        if kind == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            web = url.scheme() in ("http", "https", "mailto")
            if web or (url.isLocalFile() and Path(url.toLocalFile()).is_file()):
                QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, kind, is_main_frame)


def _weak_callback(owner: object, method: str) -> Callable[[object], None]:
    """A script callback that does nothing once ``owner`` is gone."""
    ref = weakref.ref(owner)

    def deliver(value: object) -> None:
        target = ref()
        if target is not None and not sip.isdeleted(target):  # type: ignore[arg-type]
            getattr(target, method)(value)

    return deliver


def _channel_script() -> str:
    """qwebchannel.js, which ships inside Qt WebEngine."""
    file = QFile(":/qtwebchannel/qwebchannel.js")
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        return ""
    try:
        return bytes(file.readAll().data()).decode("utf-8")
    finally:
        file.close()


def _edit_script() -> str:
    return resources.files("forge.resources.web").joinpath("edit.js").read_text(encoding="utf-8")


class _Bridge(QObject):
    """What the page's editing script calls (see resources/web/edit.js)."""

    def __init__(self, preview: WebMarkdownPreview) -> None:
        super().__init__()
        self._preview = weakref.ref(preview)

    def _target(self) -> WebMarkdownPreview | None:
        preview = self._preview()
        if preview is None or not preview._alive():
            return None
        return preview

    @pyqtSlot(int, int, str, int, int)
    def edit(self, start: int, end: int, text: str, line: int, column: int) -> None:
        preview = self._target()
        if preview is not None:
            preview._active = (line, column)
            preview.lines_edited.emit(start, end, text, True)

    @pyqtSlot(int, int, str, int, int)
    def structural(self, start: int, end: int, text: str, line: int, column: int) -> None:
        preview = self._target()
        if preview is not None:
            preview._active = None
            preview._activation = (line, column)
            preview.lines_edited.emit(start, end, text, False)
            preview.refresh_requested.emit()

    @pyqtSlot(int, int)
    def leave(self, line: int, column: int) -> None:
        preview = self._target()
        if preview is not None:
            preview._active = None
            preview._activation = (line, column) if line >= 0 else None
            preview.refresh_requested.emit()

    @pyqtSlot(int, int)
    def pasteImage(self, line: int, column: int) -> None:
        preview = self._target()
        if preview is not None:
            preview._active = None
            preview.image_paste_requested.emit(line, column)

    @pyqtSlot(bool, int, int)
    def undo(self, redo: bool, line: int, column: int) -> None:
        preview = self._target()
        if preview is not None:
            preview._active = None
            preview._activation = (line, column) if line >= 0 else None
            preview.undo_requested.emit(redo)


class WebMarkdownPreview(Preview):
    """The Markdown, formatted; click a block to type in it (resources/web/edit.js)."""

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        self.web = QWebEngineView()
        self.web.setObjectName("markdownWebPreview")
        page = _Page(self.web)
        self.web.setPage(page)
        settings = page.settings()
        if settings is not None:
            attribute = QWebEngineSettings.WebAttribute
            settings.setAttribute(attribute.LocalContentCanAccessRemoteUrls, False)
            settings.setAttribute(attribute.LocalContentCanAccessFileUrls, True)
            settings.setAttribute(attribute.JavascriptCanOpenWindows, False)
            settings.setAttribute(attribute.JavascriptCanAccessClipboard, False)
        super().__init__(self.web, parent)
        self._theme = theme
        self._ready = False
        self._base = _default_base()
        self._pending: str | None = None
        self._ratio: float | None = None
        self._text = ""
        self._closing = False
        # Editing in place: where the caret is while typing, where to put it
        # after the next render, and the text the document holds after the
        # page's last edit (anything else changed it from outside).
        self._active: tuple[int, int] | None = None
        self._activation: tuple[int, int] | None = None
        self._expected: str | None = None
        self._bridge = _Bridge(self)
        self._channel = QWebChannel(page)
        self._channel.registerObject("forge", self._bridge)
        page.setWebChannel(self._channel)
        self.web.loadFinished.connect(self._on_loaded)
        page.titleChanged.connect(self._title_changed)
        page.scrollPositionChanged.connect(self._page_scrolled)
        self._load_shell()

    def _title_changed(self, title: str) -> None:
        # forge-copy:<index>:<click number>, set by the copy buttons.
        if not self._alive():
            return
        parts = title.split(":")
        numbers = [int(p) for p in parts[1:] if p.lstrip("-").isdigit()]
        if len(numbers) != len(parts) - 1:
            return
        if parts[0] == COPY_SCHEME and len(numbers) == 2:
            copy_code_block(self._text, numbers[0])
        elif parts[0] == "forge-task" and len(numbers) == 2:
            self.task_toggled.emit(numbers[0])

    def _page_scrolled(self, _position: QPointF) -> None:
        # The page knows its full height; ask it for the position as a ratio.
        if self._alive():
            page = self.web.page()
            if page is not None:
                page.runJavaScript("forgeRatio()", _weak_callback(self, "_emit_ratio"))

    def _alive(self) -> bool:
        """False once Forge closes this preview: a page that is being destroyed
        still answers pending scripts, and touching this object then crashes."""
        return not self._closing and not sip.isdeleted(self) and not sip.isdeleted(self.web)

    def _emit_ratio(self, ratio: object) -> None:
        if self._alive() and isinstance(ratio, int | float):
            self.scrolled.emit(max(0.0, min(1.0, float(ratio))))

    def shutdown(self) -> None:
        """Stop listening to the page before it goes away."""
        self._closing = True
        page = self.web.page() if not sip.isdeleted(self.web) else None
        if page is not None:
            for signal in (page.titleChanged, page.scrollPositionChanged):
                with contextlib.suppress(TypeError):
                    signal.disconnect()

    def _load_shell(self) -> None:
        self._ready = False
        theme = self._theme
        css = _font_faces() + rich_css(theme, CODE_FONT, UI_FONT)
        config = json.dumps(mermaid_config(theme))
        shell = f"""<!doctype html>
<html><head><meta charset="utf-8">
<style>{css}</style>
<script src="{_resource_url("forge.resources.web", "mermaid.min.js").toString()}"></script>
<script>
if (window.mermaid) {{ mermaid.initialize({config}); }}
const COPIED = {json.dumps(tr("Copied"))};
{_SCRIPT}
</script>
<script>{_channel_script()}</script>
<script>{_edit_script()}</script>
</head><body><div id="content"></div></body></html>"""
        self.web.setHtml(shell, self._base)

    def _on_loaded(self, ok: bool) -> None:
        self._ready = ok
        if ok and self._pending is not None:
            self._push(self._pending)

    def _push(self, body: str) -> None:
        self._pending = body
        if not self._ready:
            return
        page = self.web.page()
        if page is not None:
            page.runJavaScript(f"forgeRender({body})")
            if self._ratio is not None:
                page.runJavaScript(f"forgeScroll({self._ratio})")

    def activate_after_render(self, line: int, column: int) -> None:
        self._active = None
        self._activation = (line, column)

    def written(self, text: str) -> None:
        """The document now holds ``text`` after an edit made on the page."""
        self._expected = text.replace("\r\n", "\n")

    def _render_call(self, text: str) -> str:
        """The arguments of forgeRender: the HTML, the lines, and where to edit."""
        normalized = text.replace("\r\n", "\n")
        activate = self._activation
        self._activation = None
        if activate is None and self._active is not None and normalized != self._expected:
            # Changed outside the page while typing (undo from the menu, the
            # text view): render again and keep the caret where it was.
            activate = self._active
        if activate is not None:
            self._active = None
        html = render_body(text, rich=True, copy_label=tr("Copy"))
        lines = normalized.split("\n")
        return ", ".join(json.dumps(part) for part in (html, lines, activate))

    def show_document(self, text: str, path: Path | None) -> None:
        base = QUrl.fromLocalFile(str(path.parent) + "/") if path is not None else _default_base()
        if (
            self._active is not None
            and self._activation is None
            and base == self._base
            and text.replace("\r\n", "\n") == self._expected
        ):
            return  # typing in a block: the page renders again when it is left
        self._text = text
        call = self._render_call(text)
        if base != self._base:
            # Relative images resolve against the document's folder.
            self._base = base
            self._pending = call
            self._load_shell()
            self.show_view()
            return
        self._push(call)
        self.show_view()

    def apply_theme(self, theme: Theme) -> None:
        self._theme = theme
        self._load_shell()

    def scroll_to_ratio(self, ratio: float) -> None:
        self._ratio = ratio
        page = self.web.page()
        if self._ready and page is not None:
            page.runJavaScript(f"forgeScroll({ratio})")
