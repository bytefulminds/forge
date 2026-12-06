# Changelog

All notable changes to Forge. The newest version is at the top. Versions follow
[semantic versioning](https://semver.org). The release notes on GitLab are taken from
this file by `scripts/release_notes.py`, so every release needs a section here.

## [0.4.0] - 2026-12-05

### Added

- Mind maps (File > New Mind Map, `Ctrl+M`, `.forgemap` files): a free canvas of cards for
  dumping and connecting ideas, alone or in a meeting.
  - Cards have a title and description (each line centered, or aligned left or right;
    text a few steps smaller or larger), a checklist with clickable boxes, bold, italic, code,
    highlight and strikethrough marks, eight colors (keys `0` to `7`), and a link to a
    file, picture (shown in the card, below the title) or web page.
  - Icons on cards: about 2,500 generic icons (Lucide) and 3,400 brand logos (Simple
    Icons) such as PostgreSQL, Docker or Facebook, in their brand color. Search them by
    name or tag with `Ctrl+I`, the toolbar or the right-click menu; they work offline.
  - Boards: named columns, named rows, or both, each with an optional color, drawn
    behind the cards to give the space a meaning (phases, categories). Several per map;
    they never hold or move cards.
  - Screenshots pasted into a map that was never saved wait in Forge's data folder and
    move next to the map when it is saved; closing without saving removes them.
  - Capture by keyboard: just type for a card, `Shift+Enter` for the next one, `Tab` for
    a connected one, `Ctrl+L` for a checklist row, arrow keys to move between cards. New
    cards keep the color of the card they come from. A panel in the corner always shows
    the keys for what you are doing; its minimize button folds it into a `?`, and Forge
    remembers that, also after a restart.
  - Lines start and end exactly where you draw them on a card's edge and stay there;
    give them their own color, a dashed style, arrows at either end or a flowing line
    whose dashes run from start to end, drag their ends to move them, and reverse their
    direction.
  - A small toolbar above the selection; drop files, paste screenshots, lists and
    indented outlines (as connected cards); duplicate and Alt-drag to copy.
  - The file is readable JSON, so saving, undo and git work as for any document.
- Markdown: type in the preview, as in Obsidian or Apple Notes. Click a block and it shows
  its Markdown in place, marks dimmed; Enter continues paragraphs and lists, the arrow
  keys move between blocks, `Ctrl+B`/`I`/`E`/`K` format. Only the edited lines change in
  the file. Task boxes can be ticked in the preview.
- Markdown: paste an image (a screenshot, the Snipping Tool's result), in the text or the
  preview, and Forge saves it as PNG in an `images` folder next to the document and
  links it.
- Markdown preview: code blocks are colored like in the editor, for every language Forge
  knows.
- The Snipping Tool has an *Insert in ...* button for the open Markdown document or mind
  map.
- Markdown preview: choose the color of `inline code` (the theme's, or one of seven
  colors) from the status bar or Preferences.
- Closing brackets in JSON, C#, JavaScript and other languages with braces: `{`, `[` and
  `(` get their partner, `Enter` between them indents the new line and puts the closing
  bracket on its own line, typing the closing bracket steps over it. Preferences can turn
  it off.
- Preferences: *Remove spaces at line ends when saving* (off by default; skips Markdown).
- A red circle with a cross in the title bar when the file was deleted, moved or renamed
  by another program.

### Fixed

- macOS: double-clicking the title bar zooms the window again (or minimizes it, as set in
  System Settings), and double-clicking a window edge or corner stretches it to the edge
  of the screen. On Windows a double-click on the top or bottom edge stretches the window
  to the full height.
- macOS: no more "missing font family Courier" message in the log; code is colored with
  the bundled JetBrains Mono from the start, which also saves a slow font lookup.

## [0.3.0] - 2026-11-16

### Added

- Regex Tester (Tools menu, `Ctrl+Alt+R`): live matches and colored groups on your own
  text, a list of matches and groups, a replace preview and Copy as Python.
- Code Shot (`Ctrl+Alt+Shift+C`, also in the right-click menu): the selected code as a tidy
  image in the theme's colors, with a window frame, title and backdrop. Copy it or save it
  as PNG.
- Snipping Tool (`Ctrl+Alt+Shift+S`): capture an area or the whole screen, with an
  optional delay, then annotate with rectangles, ellipses, arrows, lines, pen, highlighter
  and text in any color. Select shapes to move, resize or recolor them, crop the picture,
  erase shapes, undo every step, and copy the result. Areas use the system crosshair on
  macOS and the desktop's screenshot portal on Wayland.
- The Snipping Tool shortcut also works while Forge is in the background or minimized
  (Preferences > Snipping Tool sets the key or turns it off). On Wayland, bind
  `forge --snip` to a key in the desktop settings instead; it reaches the running Forge.
- Compare with Clipboard, and Quick Diff (`Ctrl+Alt+Shift+D`) to compare two pasted texts.
- Markdown: a diagram editor to draw Mermaid flowcharts with the mouse (and edit
  existing ones): drag a connector onto a box or onto empty canvas, resize boxes,
  edit labels in place, Tab for the next step, snap to grid, undo and redo, plus Strikethrough, Image, Footnote, Line Up Table and Table of
  Contents (insert or update).
- Markdown preview: a Copy button on every code block.
- JSON: Path Query (`Ctrl+Alt+Shift+J`) selects every match of a path such as
  `$.items[*].name` or `$..id`; Sort Keys; Convert to CSV and Convert to YAML.
- YAML: Convert to JSON.

### Changed

- Markdown split view: the editor and preview scroll together both ways.
- Clicking in the JSON tree lights up the line in the code for a moment, next to the
  selection.
- The line under the tabs runs the full width on every platform, the document toolbar has its own shade
  between the tabs and the text, and the text starts a little lower.

### Fixed

- Several selections at once (multi cursor) could crash Forge when the status bar counted
  the selected characters.

## [0.2.0] - 2026-11-02

Forge now keeps itself up to date. Version 0.1.0 has no updater yet, so download this
version once by hand; from here on Forge offers each new version itself.

### Added

- Forge Dark is now a near black theme with grey surfaces. The night blue theme it
  replaces is still there as Forge Blue.
- A new cron window: the expression in words, a card per field, the next runs in local
  time or UTC, a 12 or 24-hour clock, and a cheat sheet whose examples load with one
  click. It takes whole crontab lines, six-field expressions with seconds and `@reboot`,
  and puts the edited expression back in the document.
- Epoch to ISO 8601 in local time, with the UTC offset, next to UTC: in the right-click
  menu, the Date and Time menu and the CSV toolbar.
- Updates: Forge checks once a day for a new version and installs it with one click
  (Install and Restart), after checking its SHA-256. On Windows the setup runs silently,
  on Linux the AppImage is replaced and on macOS the app. Help > Check for Updates checks
  right away; the daily check can be turned off in Preferences.

### Changed

- The title bar shows the document's state as an icon instead of an asterisk: an amber
  dot for unsaved changes, a green check when saved, and blue arrows for half a minute
  after the file was reloaded because another program changed it.
- The window buttons follow the system: traffic lights on the left on macOS (the green
  one for full screen), minimize, maximize and close on the right on Windows, and the
  desktop's own button layout on Linux (GNOME and other GTK desktops, KDE). Dialogs put
  their close button on the same side.
- Relative times are shorter and exact to the minute, such as "in 1 h 8 min".

### Removed

- The *Use Local Time* option, replaced by the separate local time commands.

## [0.1.0] - 2026-10-13

The first release, with downloads for macOS (Apple Silicon), Linux (AppImage, x86-64)
and Windows (installer, x86-64).

### Editor

- Tabs and sessions: open tabs and unsaved text come back after a restart.
- Open files are watched: unchanged tabs reload, tabs with unsaved changes ask first.
- Large files load in the background; above 20 MB the heavy features switch off.
- Encodings and line endings (LF, CRLF, CR) can be seen and converted per file.
- Syntax highlighting for 23 languages, rainbow brackets and rainbow indentation.
- Live syntax checks for Python, JSON, YAML, XML, TOML and CSV.
- Autocomplete from the words in the document and the language's keywords.
- Find and replace with regular expressions, Find in Files with file filters.
- Classic editor shortcuts, such as toggle comment (`Ctrl+Q`) and find next (`F3`).

### Language tools

- A toolbar per document with the tools for its language, and Text, Split and
  Preview views.
- JSON: format, minify, validate, and a tree view that selects the clicked item in
  the code.
- XML: pretty print, minify, well-formedness check, an XPath panel and auto-closing tags.
- YAML: validation while you type and on request.
- Markdown: a live preview with tables, task lists and footnotes, Mermaid diagrams
  in the rich preview, and buttons for bold, headings, lists, links, code and tables.
- CSV: a color per column, a table view, delimiter and header detection with a
  per-file override, sort, align, remove duplicates, Unix time to ISO 8601 and back,
  and export to JSON or a Markdown table.
- Compare a document with its saved version or another tab, side by side.

### Developer tools

- Hashes (MD5, SHA-1, SHA-256, SHA-512) of a selection or a file.
- Base64, URL, HTML and JSON string encoding and decoding, and JWT decoding.
- Letter case conversions (camelCase, snake_case, kebab-case and more), sorting and
  deduplicating lines.
- UUIDs (version 4 and 7, one or many), the current date and time, timestamp
  conversion and a cron expression explainer with the next run times.
- A language-aware right-click menu with the tools that fit the selection.

### Look and feel

- Forge's own window frame, menus and dialogs, in a dark and a light theme, the same
  on macOS, Linux and Windows.
- English and Dutch, following the system language by default.
- An About window with a one-click "Copy System Info" for bug reports.
