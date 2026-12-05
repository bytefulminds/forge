"""Markdown to HTML with markdown-it-py (CommonMark plus GitHub-style extras).

Raw HTML in the document is shown as text, never executed. ``mermaid`` code
blocks become diagram placeholders for the rich (WebEngine) preview and stay
code blocks, with a short hint, in the basic preview.
"""

from __future__ import annotations

import html
import re
from collections.abc import Sequence
from functools import cache
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdown_it.rules_core import StateCore
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.tasklists import tasklists_plugin

from forge.themes.theme import Theme
from forge.themes.tokens import MARK_COLORS

MERMAID = "mermaid"
# Links behind the copy buttons on code blocks: forge-copy:<index>, counted
# over the code blocks in document order (see code_blocks).
COPY_SCHEME = "forge-copy"


def _highlight(code: str, language: str, _attrs: str) -> str:
    from forge.ui.code_highlight import highlight

    return highlight(code, language)


@cache
def _parser(rich: bool) -> MarkdownIt:
    md = (
        MarkdownIt(
            "commonmark",
            {
                "html": False,
                "linkify": False,
                "typographer": False,
                # Code blocks colored like the editor colors them (browser preview).
                "highlight": _highlight if rich else None,
            },
        )
        .enable(["table", "strikethrough"])
        .use(front_matter_plugin)
        .use(footnote_plugin)
        .use(tasklists_plugin, enabled=rich)  # clickable in the browser preview
        .use(anchors_plugin, max_level=6)
    )

    def fence(
        renderer: RendererHTML,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        token = tokens[idx]
        language = token.info.strip().split(maxsplit=1)[0].lower() if token.info.strip() else ""
        if language == MERMAID:
            code = html.escape(token.content)
            if rich:
                return f'<pre class="mermaid"{_line_attr(token)}>{code}</pre>\n'
            return f'<pre class="mermaid-source"><code>{code}</code></pre>\n'
        return _with_copy(RendererHTML.fence(renderer, tokens, idx, options, env), env, rich, token)

    def code_block(
        renderer: RendererHTML,
        tokens: Sequence[Token],
        idx: int,
        options: OptionsDict,
        env: EnvType,
    ) -> str:
        return _with_copy(
            RendererHTML.code_block(renderer, tokens, idx, options, env), env, rich, tokens[idx]
        )

    md.add_render_rule("fence", fence)
    md.add_render_rule("code_block", code_block)
    # Front matter (YAML between --- lines) is metadata, not content.
    md.add_render_rule("front_matter", lambda *_args: "")
    if rich:
        md.core.ruler.push("forge_lines", _mark_lines)
    return md


# Blocks the preview can edit: top-level blocks, and every list item.
_EDITABLE = {
    "paragraph_open",
    "heading_open",
    "blockquote_open",
    "bullet_list_open",
    "ordered_list_open",
    "table_open",
    "hr",
}


def _mark_lines(state: StateCore) -> None:
    """``data-line="start-end"`` (source lines, end exclusive) on blocks, so
    the preview knows which lines a clicked block came from (editing in place)."""
    for token in state.tokens:
        if token.map is None:
            continue
        top_level = token.level == 0 and token.type in _EDITABLE
        if top_level or token.type == "list_item_open":
            token.attrSet("data-line", f"{token.map[0]}-{token.map[1]}")


def _line_attr(token: Token) -> str:
    if token.map is None or token.level != 0:
        return ""
    return f' data-line="{token.map[0]}-{token.map[1]}"'


def _with_copy(block: str, env: EnvType, rich: bool, token: Token | None = None) -> str:
    """A code block with a copy button (a forge-copy link the preview handles)."""
    index = int(env.get("forge_code", 0))
    env["forge_code"] = index + 1
    label = html.escape(str(env.get("forge_copy_label", "Copy")))
    link = f'<a class="copy" href="{COPY_SCHEME}:{index}">{label}</a>'
    if rich:
        lines = _line_attr(token) if token is not None else ""
        return f'<div class="code-block"{lines}>{link}{block}</div>\n'
    return f'<p class="copy">{link}</p>{block}'


def render_body(text: str, rich: bool, copy_label: str = "Copy") -> str:
    """The document as an HTML fragment."""
    return str(_parser(rich).render(text, {"forge_copy_label": copy_label}))


def code_blocks(text: str) -> list[str]:
    """The text of every code block except Mermaid diagrams, in document
    order: what the copy buttons copy."""
    blocks = []
    for token in _parser(False).parse(text):
        if token.type == "code_block":
            blocks.append(token.content)
        elif token.type == "fence":
            info = token.info.strip().split(maxsplit=1)
            if not info or info[0].lower() != MERMAID:
                blocks.append(token.content)
    return blocks


# Basic preview (QTextBrowser) ---------------------------------------------------

_CHECKBOX = re.compile(r'<input class="task-list-item-checkbox"([^>]*)> ?')


def _checkbox(match: re.Match[str]) -> str:
    return "☑ " if "checked" in match.group(1) else "☐ "


def basic_html(text: str, mermaid_hint: str, copy_label: str = "Copy") -> str:
    """HTML for Qt's rich text engine, which knows HTML 4 and a little CSS."""
    body = render_body(text, rich=False, copy_label=copy_label)
    body = _CHECKBOX.sub(_checkbox, body)
    body = body.replace("<table>", '<table border="1" cellspacing="0" cellpadding="6">')
    if 'class="mermaid-source"' in body:
        hint = f'<p class="hint">{html.escape(mermaid_hint)}</p>'
        body = body.replace('<pre class="mermaid-source">', f'{hint}<pre class="mermaid-source">')
    return body


# The color of `inline code` in the Markdown previews: "" is the theme's string
# color, otherwise a name from MARK_COLORS. Code blocks keep their highlighting.
inline_code_color = ""


def inline_code(theme: Theme, color: str | None = None) -> str:
    """The CSS color for inline code, for the chosen color or the current setting."""
    name = inline_code_color if color is None else color
    if name in MARK_COLORS:
        return MARK_COLORS[name][0 if theme.is_dark else 1]
    return theme.syntax.string


def basic_css(theme: Theme, code_font: str) -> str:
    c = theme
    return f"""
    body {{ color: {c.text}; }}
    a {{ color: {c.accent}; text-decoration: none; }}
    h1, h2, h3, h4, h5, h6 {{ color: {c.text}; margin-top: 18px; margin-bottom: 8px; }}
    h1 {{ font-size: 26px; }} h2 {{ font-size: 21px; }} h3 {{ font-size: 17px; }}
    p, li {{ line-height: 140%; }}
    code {{ font-family: "{code_font}"; color: {inline_code(c)};
            background-color: {c.elevated_bg}; }}
    pre {{ font-family: "{code_font}"; background-color: {c.elevated_bg};
           margin-top: 8px; margin-bottom: 8px; padding: 10px; }}
    pre code {{ color: {c.text}; }}
    blockquote {{ color: {c.text_muted}; margin-left: 12px; }}
    table {{ border-color: {c.border}; border-collapse: collapse; margin: 8px 0; }}
    th {{ background-color: {c.elevated_bg}; }}
    hr {{ background-color: {c.border}; }}
    p.hint {{ color: {c.text_muted}; font-size: 12px; margin-bottom: 0; }}
    p.copy {{ text-align: right; font-size: 12px; margin-top: 8px; margin-bottom: 0; }}
    ul.contains-task-list {{ list-style-type: none; }}
    """


# Rich preview (Qt WebEngine) ----------------------------------------------------


def rich_css(theme: Theme, code_font: str, ui_font: str) -> str:
    c = theme
    return f"""
    :root {{ color-scheme: {"dark" if theme.is_dark else "light"}; }}
    html, body {{ background: {c.editor_bg}; color: {c.text}; margin: 0; }}
    body {{ font-family: "{ui_font}", system-ui, sans-serif; font-size: 15px;
            line-height: 1.6; }}
    #content {{ max-width: 900px; padding: 20px 28px 60px; margin: 0 auto; }}
    a {{ color: {c.accent}; text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    h1, h2, h3, h4, h5, h6 {{ line-height: 1.25; margin: 1.4em 0 0.6em; font-weight: 600; }}
    h1 {{ font-size: 2em; padding-bottom: 0.3em; border-bottom: 1px solid {c.border}; }}
    h2 {{ font-size: 1.5em; padding-bottom: 0.3em; border-bottom: 1px solid {c.border}; }}
    h3 {{ font-size: 1.25em; }}
    #content > :first-child {{ margin-top: 0; }}
    code, pre {{ font-family: "{code_font}", ui-monospace, monospace; font-size: 0.88em; }}
    :not(pre) > code {{ background: {c.elevated_bg}; color: {inline_code(c)};
                        padding: 0.15em 0.35em; border-radius: 5px; }}
    pre {{ background: {c.elevated_bg}; padding: 12px 14px; border-radius: 8px;
           overflow-x: auto; border: 1px solid {c.border}; }}
    .code-block {{ position: relative; }}
    pre .sx-comment {{ color: {c.syntax.comment}; font-style: italic; }}
    pre .sx-keyword {{ color: {c.syntax.keyword}; font-weight: 600; }}
    pre .sx-string {{ color: {c.syntax.string}; }}
    pre .sx-number {{ color: {c.syntax.number}; }}
    pre .sx-operator {{ color: {c.syntax.operator}; }}
    pre .sx-tag {{ color: {c.syntax.tag}; }}
    pre .sx-attribute {{ color: {c.syntax.attribute}; }}
    pre .sx-preprocessor {{ color: {c.syntax.preprocessor}; }}
    pre .sx-error {{ color: {c.syntax.error}; }}
    .code-block a.copy {{ position: absolute; top: 8px; right: 8px; font-size: 12px;
        padding: 2px 9px; border-radius: 5px; color: {c.text_muted};
        background: {c.editor_bg}; border: 1px solid {c.border}; opacity: 0;
        transition: opacity 0.15s; font-family: inherit; }}
    .code-block:hover a.copy, .code-block a.copy.done {{ opacity: 1; }}
    .code-block a.copy:hover {{ color: {c.text}; text-decoration: none;
        border-color: {c.border_strong}; }}
    blockquote {{ margin: 0 0 1em; padding: 0 1em; color: {c.text_muted};
                  border-left: 3px solid {c.border_strong}; }}
    table {{ border-collapse: collapse; margin: 1em 0; display: block; overflow-x: auto; }}
    th, td {{ border: 1px solid {c.border}; padding: 6px 12px; }}
    th {{ background: {c.elevated_bg}; font-weight: 600; }}
    tr:nth-child(2n) td {{ background: {c.caret_line}; }}
    hr {{ border: none; border-top: 1px solid {c.border}; margin: 1.5em 0; }}
    img {{ max-width: 100%; }}
    ul.contains-task-list {{ list-style: none; padding-left: 1.2em; }}
    .task-list-item-checkbox {{ margin-right: 0.5em; }}
    pre.mermaid {{ background: transparent; border: none; text-align: center; }}
    pre.mermaid.pending {{ color: transparent; }}
    .mermaid-error {{ color: {c.text_muted}; border-color: {c.syntax.string}; }}
    .footnotes {{ color: {c.text_muted}; font-size: 0.9em; }}
    ::selection {{ background: {c.selection}; }}
    .forge-raw {{ white-space: pre-wrap; outline: none; caret-color: {c.accent};
                  word-break: break-word; }}
    .forge-raw .md-mark {{ opacity: 0.42; }}
    .forge-raw-mono {{ background: {c.elevated_bg}; padding: 12px 14px; border-radius: 8px;
                       border: 1px solid {c.border}; }}
    .forge-raw-quote {{ padding: 0 1em; border-left: 3px solid {c.border_strong}; }}
    li.forge-raw-item {{ list-style: none; }}
    #content > [data-line], #content li[data-line] {{ cursor: text; }}
    ::-webkit-scrollbar {{ width: 12px; height: 12px; background: {c.editor_bg}; }}
    ::-webkit-scrollbar-thumb {{ background: {c.scroll_handle}; border-radius: 6px;
                                 border: 3px solid {c.editor_bg}; min-height: 32px; }}
    ::-webkit-scrollbar-thumb:hover {{ background: {c.scroll_handle_hover}; }}
    ::-webkit-scrollbar-corner {{ background: {c.editor_bg}; }}
    """


def mermaid_config(theme: Theme) -> dict[str, Any]:
    c = theme
    return {
        "startOnLoad": False,
        "securityLevel": "strict",
        "theme": "base",
        "themeVariables": {
            "darkMode": theme.is_dark,
            "background": c.editor_bg,
            "primaryColor": c.elevated_bg,
            "primaryTextColor": c.text,
            "primaryBorderColor": c.accent,
            "lineColor": c.text_muted,
            "secondaryColor": c.caret_line,
            "tertiaryColor": c.chrome_bg,
            "textColor": c.text,
            "edgeLabelBackground": c.editor_bg,
            "clusterBkg": c.caret_line,
            "clusterBorder": c.border_strong,
            "noteBkgColor": c.elevated_bg,
            "noteTextColor": c.text,
            "fontFamily": "inherit",
        },
    }


def toggle_task(line: str) -> str:
    """``- [ ] task`` <-> ``- [x] task`` (also ``*``, ``+`` and numbered items)."""
    for empty, done in (("[ ]", "[x]"), ("[x]", "[ ]"), ("[X]", "[ ]")):
        marker = line.find(empty)
        if marker >= 0 and not line[:marker].strip(" \t-*+0123456789.)"):
            return line[:marker] + done + line[marker + 3 :]
    return line
