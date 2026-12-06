# Forge manual

Everything Forge can do, per topic. New to Forge? Start with the [README](README.md).

Shortcuts are written for Linux and Windows. On macOS, `Ctrl` is the `Cmd` key unless a line says
otherwise; the menus always show the right keys for your system.

**Contents**

1. [Installing and starting](#1-installing-and-starting)
2. [The window](#2-the-window)
3. [Files](#3-files)
4. [Editing](#4-editing)
5. [Find and replace](#5-find-and-replace)
6. [Languages and syntax](#6-languages-and-syntax)
7. [The document toolbar and views](#7-the-document-toolbar-and-views)
8. [Markdown](#8-markdown)
9. [JSON](#9-json)
10. [CSV](#10-csv)
11. [XML](#11-xml)
12. [YAML](#12-yaml)
13. [Compare](#13-compare)
14. [Find in Files](#14-find-in-files)
15. [Developer tools](#15-developer-tools)
16. [Regex Tester, Code Shot and Snipping Tool](#16-regex-tester-code-shot-and-snipping-tool)
17. [Mind maps](#17-mind-maps)
18. [Preferences](#18-preferences)
19. [Large files](#19-large-files)
20. [Keyboard shortcuts](#20-keyboard-shortcuts)
21. [Where Forge keeps its files](#21-where-forge-keeps-its-files)
22. [About Forge](#22-about-forge)

---

## 1. Installing and starting

### Downloads

Every release on the [releases page](https://gitlab.com/bytefulminds/forge/-/releases) has a
download per system. They include everything, also the full Markdown preview with Mermaid
diagrams.

| System | Download | Install |
|---|---|---|
| macOS 11 or later, Apple Silicon | `Forge-<version>-macos-arm64.dmg` | Open the disk image and drag Forge to Applications. |
| Linux, x86-64 | `Forge-<version>-linux-x86_64.AppImage` | Make the file executable (`chmod +x`, or *Properties > Permissions* in your file manager) and run it. |
| Windows 10 or 11, x86-64 | `Forge-<version>-setup.exe` | Run the setup. It installs for your account only, unless you choose all users. |

Forge is not signed by Apple or Microsoft yet, so both warn the first time:

- **macOS** blocks the first start. Open *System Settings > Privacy & Security* and click
  *Open Anyway* next to the message about Forge. On macOS 14 and earlier you can also
  right-click Forge in Applications and choose *Open*. This is needed only once.
- **Windows** SmartScreen may say it protected your PC. Click *More info* and then
  *Run anyway*.

The Windows setup adds Forge to the Start menu, offers *Edit with Forge* in the right-click
menu of files (on Windows 11 under *Show more options*), and adds Forge to *Open with* for
common text formats without making it the default app. Uninstall it from *Settings > Apps*.

On Linux the AppImage runs from any folder. To get Forge in your application menu, use a
tool such as [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) or
AppImageLauncher. Where the system blocks the browser sandbox (Ubuntu 24.04 and later, or
when running as root), the AppImage switches the sandbox of the Markdown preview off; the
preview only shows local files.

### Updates

Forge keeps itself up to date. Once a day, a few seconds after it starts, it asks
gitlab.com for the latest version; your files and settings are never sent. When there is a
new version, a bar at the bottom of the window says so:

- **Install and Restart** downloads the new version for your system, checks that it arrived
  intact (against the SHA-256 published with the release) and installs it. Forge then
  closes and starts again; your open tabs and unsaved text come back, as after any restart.
- **What's New** shows the release notes first. There you can also choose **Skip This
  Version**, and Forge stays quiet until the next one.
- Close the bar with **×** to be reminded the next day.

**Help > Check for Updates** checks right away. Turn the daily check off in Preferences
(section 18).

How the new version is installed:

- **Windows:** the setup runs without questions and starts Forge again. If Forge is
  installed for all users, Windows asks for permission first.
- **Linux:** the AppImage file is replaced by the new one, so its folder must be writable.
- **macOS:** the new Forge.app is copied out of the disk image and takes the place of the
  old one when Forge has closed. macOS does not ask again, because Forge downloaded it
  itself.

When Forge runs from source, it only tells you about a new version; update with `git pull`.

### From source

Forge also runs from source with [uv](https://docs.astral.sh/uv/getting-started/installation/),
version `0.11.32` or newer. uv installs Python `3.12.13` and every dependency at the exact
version Forge was tested with.
The same commands work in Terminal (macOS), a Linux shell and PowerShell (Windows).

```sh
git clone https://gitlab.com/bytefulminds/forge.git
cd forge
uv sync                 # or: uv sync --extra web   (full Markdown preview, see section 8)
uv run forge            # start Forge
uv run forge a.md b.csv # start Forge and open files
```

## 2. The window

From top to bottom:

- **Title bar** with the full path of the document. Drag it to move the window,
  double-click it to maximize (on macOS it does what you chose under System Settings >
  Desktop & Dock > "Double-click a window's title bar to": zoom, minimize or nothing).
  On macOS, double-clicking an edge or corner of the window stretches that side to the
  edge of the screen, as in other Mac apps; on Windows a top or bottom edge stretches
  the window to the full height. An icon in front of the path shows the document's state
  (hover the title bar for a short explanation):
  - an amber dot: unsaved changes;
  - a green check: saved;
  - blue arrows: reloaded in the last half minute, because another program changed the
    file. Editing the document, or saving it, ends this right away;
  - a red circle with a cross: the file was deleted, moved or renamed by another program.
    Your text is kept; save to write it to disk again.

  The window buttons sit where your system puts them:
  - macOS: close, minimize and full screen as the familiar colored buttons on the left.
  - Windows: minimize, maximize and close on the right.
  - Linux: as set in your desktop. On GNOME, for example, that is only a close button on
    the right unless you changed it; KDE uses its own button layout.
- **Menu bar:** File, Edit, Search, View, Encoding, Language, Settings, Tools and Help.
- **Tabs**, one per document. A dot instead of the close button means unsaved changes.
  - Click `+`, or double-click the empty part of the tab bar, for a new document.
  - Drag tabs to reorder them.
  - Right-click a tab for Close, Close Others, Close All, Copy Full Path,
    Copy File Name and Show in Finder (macOS), Open Containing Folder (Linux) or Show in
    Explorer (Windows).
- **Document toolbar** with tools for the document's language (section 7).
- **Editor**, and next to it or instead of it a preview, if the language has one.
- **Status bar:**
  - Left: line and column (click to go to a line). For CSV, the column at the cursor.
    When the document has a syntax error, the error appears here; click it to jump there.
  - Right: language, line endings and encoding. Click any of them to change it. Markdown
    documents also show the color of inline code, CSV documents the delimiter.

Forge has three themes, under Settings > Theme:

- **Forge Dark:** near black with grey surfaces, for people who want a classic dark editor.
- **Forge Blue:** the deep night blue of the Forge brand.
- **Forge Light:** light surfaces with dark text.

*Follow System* switches between Forge Dark and Forge Light with your system setting.

## 3. Files

### Opening and saving

| Action | Shortcut |
|---|---|
| New | `Ctrl+N` |
| New Mind Map | `Ctrl+M` |
| Open | `Ctrl+O` |
| Save | `Ctrl+S` |
| Save As | `Ctrl+Alt+S` (macOS `Cmd+Shift+S`) |
| Save All | `Ctrl+Shift+S` (macOS `Cmd+Option+S`) |
| Close | `Ctrl+W` |
| Close All | `Ctrl+Shift+W` |

You can also drop files from your file manager onto the window.

**Save As follows the language.** A new document saved as JSON gets `.json` added if you
type a name without an extension. If you pick "All files", Forge keeps the name exactly as
typed.

The Open and Save dialogs have Forge's look. If you prefer your system's own dialogs
(Finder on macOS, GTK or KDE on Linux, Explorer on Windows), turn on *Use the system file
dialogs* in Preferences.

### Sessions

Forge remembers your open tabs when you quit, including text you never saved, the cursor
position, the language and the view (text, split or preview). Everything comes back the
next time you start Forge. Turn this off with *Remember open tabs and unsaved text* in
Preferences.

### Files that change on disk

Forge watches every open file.

- If another program changes a file and you have no unsaved changes, Forge reloads it.
- If you do have unsaved changes, a bar above the editor offers *Reload from Disk* or
  *Keep My Version*.
- If the file is deleted, moved or renamed, Forge keeps your text, shows a red circle
  with a cross in the title bar and offers *Save* (to write it again) or *Close Tab*.

### Encodings and line endings

Forge detects the encoding when it opens a file. The Encoding menu (or the encoding in the
status bar) has two kinds of choices:

- **Reload as** reads the file again in another encoding. Use this when characters look
  wrong.
- **Convert to** keeps the text and saves it in the new encoding from now on.

Supported: UTF-8, UTF-8 with BOM, UTF-16 LE and BE, Windows-1252 and ISO-8859-1.

Line endings (Edit > EOL Conversion, or the status bar) can be Windows (CR LF), Unix (LF) or
Macintosh (CR). Forge keeps the line endings a file already has. New documents use LF on
macOS and Linux and CR LF on Windows.

## 4. Editing

- Undo, redo, cut, copy, paste and select all work as everywhere.
- **Right-click** in the editor for the edit commands and the developer tools (section 15).
  The menu only shows what fits: the conversions for the selected text (Base64 Decode only
  when the selection is Base64, Cron Expression only for a cron expression, HTML escaping in
  HTML, XML and Markdown files) and, without a selection, inserting a UUID or the date and
  time.
- **Comments:** toggle with `Ctrl+Q` or `Ctrl+/` (on macOS `Ctrl+Q`, the Control key),
  comment with `Ctrl+K`, uncomment with `Ctrl+Shift+K`. Works on every selected line, in
  every language that has comments.
- **Autocomplete** suggests words from the document and keywords of the language after
  you type 3 characters (adjustable). Ask for suggestions any time with `Ctrl+Space` or
  `Ctrl+Enter`.
- **Brackets:** matching brackets light up next to the cursor. With *Rainbow Brackets*
  (View menu) every nesting level gets its own color; a bracket without a partner is red.
- **Closing brackets** in languages with braces (JSON, C#, C and C++, Java, JavaScript,
  CSS, Python and more): typing `{`, `[` or `(` adds the closing one, and typing the
  closing one yourself steps over it. With text selected, the brackets go around it.
  `Backspace` between an empty pair removes both. `Enter` after an opening bracket
  indents the new line one step and puts the closing bracket on its own line below.
  Turn it off in Preferences (*Close brackets while typing*).
- **Spaces at line ends** can be removed every time you save: turn on *Remove spaces at
  line ends when saving* in Preferences (off by default). Markdown is skipped, because two
  spaces at the end of a line make a line break there.
- **Rainbow indentation** (View menu) tints each indentation level, so deep nesting is
  easy to follow.
- **Word wrap**, whitespace and line endings, and line numbers are in the View menu.
- **Zoom** with `Ctrl++`, `Ctrl+-` and `Ctrl+0`.

## 5. Find and replace

`Ctrl+F` opens the find bar above the editor; `Ctrl+H` (macOS `Cmd+Option+F`) opens it with
replace.

- `Enter` finds the next match, `Shift+Enter` the previous one. `F3` and `Shift+F3` work
  too, also when the bar is closed.
- Options: match case, whole word only and regular expression.
- The bar shows "3 of 12" while you search, and every match in the document is highlighted.
- *Replace* replaces the current match; *Replace All* replaces every match as one undo step.
  With regular expressions you can use groups (`\1`) in the replacement.
- `Esc` closes the bar.

Go to a line with `Ctrl+G` (macOS `Cmd+L`) or by clicking the position in the status bar.

To search a whole folder, see [Find in Files](#14-find-in-files).

## 6. Languages and syntax

Forge highlights 23 languages: Python, JSON, YAML, XML, HTML, CSS, JavaScript, Shell,
Markdown, CSV, SQL, C / C++, Java, C#, Properties / INI, Makefile, CMake, Diff, Batch, Perl,
Ruby, Lua and TeX. Everything else opens as normal text.

The language follows the file extension. Change it with the Language menu or by clicking
the language in the status bar; type a few letters to filter the list.

**Live syntax checks.** For Python, JSON, YAML, XML, TOML and CSV, Forge checks the document
while you type. The first error is underlined in red; hover it for the message, or click the
error in the status bar to jump to it. Turn this off with *Underline syntax errors while
typing* in Preferences.

## 7. The document toolbar and views

Every document has a toolbar above the text.

- **Left:** the tools for the document's language, plus *Toggle Comment* when the language
  has comments. Hover a button for its name and shortcut. Language tools live only here
  (their keyboard shortcuts work everywhere in that document); the Tools menu holds the
  general tools. When a language has settings, such as *Auto-close Tags* for XML, the
  last button (the sliders icon) opens them.
- **Right:** word wrap, and for Markdown, CSV, JSON and mind maps the three views:
  - **Text:** only the editor.
  - **Split:** editor and preview side by side. They scroll together: scroll either one and
    the other follows.
  - **Preview:** only the preview.

`Ctrl+Shift+V` switches the preview on and off. Forge remembers the view per document.
Hide the toolbar with View > Document Toolbar.

## 8. Markdown

### Preview

The preview supports headings, emphasis, links, images (relative to the file), tables,
task lists, strikethrough, footnotes, code blocks and links within the document.

Forge has two previews:

- **Basic** (always available): fast and light, based on Qt's text engine.
- **Full** (with the browser engine): looks like a web page and draws
  [Mermaid](https://mermaid.js.org) diagrams. The downloads include it. From source, install
  it with `uv sync --extra web` (about 200 MB). Forge uses it automatically when it is there. To use the basic preview anyway,
  start Forge with `FORGE_BASIC_MARKDOWN=1`.

Mermaid diagrams go in a code block:

````markdown
```mermaid
flowchart LR
  A[Write] --> B[Preview] --> C[Publish]
```
````

Without the browser engine, Mermaid blocks show as code with a hint.

Every code block in the preview has a **Copy** button (top right, shown when you point at the
block) that copies the code without the fences.

For safety, HTML inside a Markdown file is shown as text and never runs. Links open in
your browser. Images from the internet are not loaded; images next to the file are.

### Typing in the preview

With the full preview you can write without going back to the text, as in Obsidian or
Apple Notes:

- **Click** a paragraph, heading, list item, quote, table or code block and type. The
  block shows its Markdown in place, with the marks (`#`, `**`, `-`, link addresses)
  dimmed; click elsewhere or press `Esc` and it is shown formatted again.
- **Enter** starts a new paragraph, or the next item in a list (with a fresh `[ ]` box in
  a checklist). Enter on an empty item ends the list. `Shift+Enter` is a line break
  inside the block. In code blocks Enter keeps the indentation.
- **Backspace** at the start of a block removes its mark (a heading's `#`, a list's `-`),
  or joins it to the block above.
- **Arrow keys** move on to the block above or below at its edges. `Tab` and
  `Shift+Tab` indent and outdent list items.
- `Ctrl+B` (`Cmd+B`), `Ctrl+I`, `Ctrl+E` and `Ctrl+K` make text bold, italic, code or a
  link; pressed again they remove it.
- Click below the last block to add a paragraph at the end.
- **Tick a task** box in the preview and Forge ticks it in the text.

Code blocks in the preview are colored like the editor colors them, for every language
Forge knows (` ```python `, ` ```json `, ` ```cs `, and short names like `py`, `js`,
`yml`).

`Inline code` has its own color, the theme's by default. Click **Code** in the status bar
of a Markdown document (the dot shows the current color), or use *Inline code color* in
Preferences, to pick blue, green, yellow, red, purple, orange or gray instead. The choice
holds for every Markdown document; code blocks keep their colors.

Only the lines of the block you change are written to the document, so the rest of the
file is never reformatted. Typing is one undo step per burst; `Ctrl+Z` works in the
preview as in the text. Links still open when you click them. The basic preview (without
the browser engine) shows the document but cannot be edited.

### Pasting images

Paste an image, such as a screenshot or the result of the Snipping Tool, into a Markdown
document and Forge saves it as a PNG in an `images` folder next to the document, named
after the document and the time (`notes-20261204-153012.png`), and puts
`![Screenshot](images/notes-20261204-153012.png)` at the cursor. This works in the text and
in the preview: while typing in a block of the preview the link goes where the caret is,
otherwise at the end of the document. A new document is saved
first, so Forge knows where the folder goes. The Snipping Tool has an *Insert in ...*
button that does this in one step.

### Editing tools

| Button | Does | Shortcut |
|---|---|---|
| Bold, Italic, Inline Code | Wraps the selection, or unwraps it when it is already wrapped | `Ctrl+B`, `Ctrl+I` |
| Link | Turns the selection into `[text](https://)` with the address selected | |
| Heading | Cycles the line through `#`, `##`, `###` and back to text | |
| Quote | Adds or removes `> ` on the selected lines | |
| Bulleted, Numbered, Task List | Turns lines into a list, switches list type, or removes it | |
| Code Block | Puts the selected lines between ```` ``` ```` fences, or removes them | |
| Strikethrough | Wraps the selection in `~~`, or unwraps it | |
| Image | Pick an image file; inserts `![name](path)` with the path relative to the document | |
| Footnote | Puts the next free `[^1]` at the cursor and its line at the end of the document, with the cursor there to type the note | |
| Table | Inserts a table with three columns | |
| Line Up Table | Pads the cells of the table at the cursor so the columns line up; keeps `:---:` alignment | |
| Table of Contents | Inserts a list of links to the headings at the cursor, between `<!-- toc -->` markers. Run it again to update the list in place | |
| Diagram | Opens the diagram editor (see below) | |
| Horizontal Rule | Inserts `---` | |

### Drawing diagrams

*Diagram* opens a window to draw a [Mermaid](https://mermaid.js.org) flowchart with the mouse.
With the cursor in a `mermaid` block, it opens that diagram; otherwise it starts with two
boxes and inserts a new block at the cursor.

- **Add a box:** double-click the canvas, or a shape button. With a box selected, a shape
  button adds the new box after it, already connected.
- **Connect:** point at a box and four round connectors appear around it. Drag one onto
  another box (anywhere on it; the box lights up) to connect them. Drop it on empty
  canvas instead to add a new box there, connected, ready to type its name.
- **Next step:** select a box and press `Tab` to add a connected box one step further
  along the flow; type its name, and `Tab` again for the step after that.
- **Edit text:** double-click a box or an arrow, or select it and press `Enter`, and type
  in place. `Enter` keeps the text, `Esc` cancels. The panel on the right also changes
  the text and the kind (box, decision, database; plain, dotted or thick arrow).
- **Move and resize:** drag boxes; they snap to the dotted grid. A selected box has
  handles to make it bigger or smaller. Arrow keys nudge the selection (`Shift` for one
  pixel). Drag on empty canvas to select several.
- **Delete** (or `Backspace`) removes the selection; **Tidy Up** lays everything out in
  layers along the flow; **Direction** sets top to bottom, left to right and so on.
- **Undo and redo:** `Ctrl+Z` and `Ctrl+Shift+Z` (or the undo button), for every change.
- The right side shows the Mermaid code as you draw. *Update Diagram* or *Insert Diagram*
  puts it in the document as one undo step.

Forge stores where you placed the boxes, and the size of boxes you resized, in a
`%% forge-layout` comment, which Mermaid ignores.
Flowcharts you wrote by hand open too. Other diagram types (sequence, class, Gantt) and
subgraphs are edited as text; the preview shows them.

## 9. JSON

| Tool | Does | Shortcut |
|---|---|---|
| Format | Pretty prints with your indentation setting | `Ctrl+Alt+Shift+M` |
| Minify | Puts everything on one line | |
| Validate | Checks the document and jumps to the first error | |
| Tree | Opens the split view with a tree of keys, values and types | |
| Path Query | Finds values by path and selects every match in the code (see below) | `Ctrl+Alt+Shift+J` |
| Sort Keys | Sorts the keys of every object, A to Z, at every level; numbers stay exactly as written | |
| Convert to CSV | Opens an array of objects as CSV in a new tab. Columns are all keys in order of appearance; nested objects become columns such as `address.city`; arrays stay JSON | |
| Convert to YAML | Opens the data as YAML in a new tab | |

The tools work on the selection, or on the whole document without one. Format, Minify and
Sort Keys are one undo step. The preview of a JSON document is the tree. Click a key or an
array item in the tree (or select it and press `Enter`) and Forge selects it in the code and
lights up its line for a moment, so you can find a value in a large document by browsing
the tree.

**Path Query** opens a small window next to the code. Type a path and Forge selects every
match while you type, lists them with their values, and jumps to one when you click it.

| Path | Finds |
|---|---|
| `$.name` or `name` | the key `name` at the top |
| `$.items[0]`, `$.items[-1]` | the first, the last item |
| `$.items[*].price` | `price` in every item |
| `$..id` | every `id` at any depth |
| `$['first name']` | a key with spaces or dots |

## 10. CSV

### Reading

- **Colored columns:** every column has its own color, so wide files stay readable.
- **Delimiter:** Forge detects comma, semicolon, tab or pipe. If it guesses wrong, click the
  delimiter in the status bar or the first toolbar button and pick one; *Detect
  Automatically* goes back to detection. The choice is per document.
- **Header row:** Forge detects whether the first row holds column names. Not every CSV
  file has one, so you can choose with the *Header Row* toolbar button:
  *Detect Automatically*, *First Row Is the Header* or *No Header Row*. The choice is per
  document and is remembered after a restart.
- **Status bar:** shows the column at the cursor, with its name when the file has a header
  row, for example *Column 4: created_at*.
- **Table view:** the preview shows the data as a table. With a header row its names are
  the column titles and the data rows are numbered from 1; without one, the columns are
  numbered and the first line is row 1.
- **Checks:** a row with a different number of columns than the first row, or a quote that
  is never closed, is underlined.

### Tools

| Tool | Does |
|---|---|
| Delimiter | Chooses how the file is read (see above) |
| Header Row | Whether the first row holds the column names (see above) |
| Convert Delimiter | Rewrites the file with another delimiter and adds quotes where cells need them |
| Align Columns | Pads cells with spaces so the columns line up |
| Shrink Columns | Removes the spaces around cells (undoes Align) |
| Sort Ascending, Sort Descending | Sorts rows by the column at the cursor: numbers as numbers (also with a decimal comma such as `3,5`), text without case; the header row stays on top |
| Remove Duplicate Rows | Removes rows that equal an earlier row |
| Epoch to ISO 8601 (UTC) | Turns Unix timestamps into dates in UTC, such as `2025-10-12T08:00:00Z` |
| Epoch to ISO 8601 (Local Time) | The same in your own time zone, with the offset, such as `2025-10-12T10:00:00+02:00` |
| ISO 8601 to Epoch | Turns dates back into Unix timestamps |
| Convert to JSON | Opens the data as JSON in a new tab: with a header row, objects named after the headers; without, one array per row. Numbers become numbers |
| Convert to Markdown Table | Opens the data as a Markdown table in a new tab |

**Timestamps in detail**

- Works on the selection, or without a selection on the whole column at the cursor.
  With a selection it also works in other files, such as logs.
- Seconds, milliseconds, microseconds and nanoseconds are recognized by their number of
  digits (10, 13, 16 or 19).
- Choose UTC (dates end in `Z`) or your local time (dates end in the offset from UTC, such
  as `+02:00`) with the two buttons on the toolbar.
- Dates without a time zone are read as UTC. Turn on *Epoch in Milliseconds* to get
  milliseconds instead of seconds.

**Good to know**

- Tools leave cells they do not change exactly as they were, including quotes and spaces.
- When Forge detects the header row, it counts the first row as a header if it holds no
  numbers or dates and its names do not appear again as values in their own column.
  Sorting, duplicates and conversions keep a header row in place.
- Every tool is one undo step.

## 11. XML

| Tool | Does | Shortcut |
|---|---|---|
| Pretty Print | Indents the document | `Ctrl+Alt+Shift+B` |
| Minify | Removes the whitespace between elements | |
| Check Well-formedness | Checks the document and jumps to the first error | `Ctrl+Alt+Shift+K` |
| Evaluate XPath | Opens a panel to run XPath expressions; click a result to jump to it | |
| Auto-close Tags | Typing `>` after an opening tag adds the closing tag (on by default; options button on the toolbar) | |

## 12. YAML

*Validate YAML* checks the document and jumps to the first error. YAML is also checked while
you type (see section 6).

*Convert to JSON* opens the data as JSON in a new tab. A file with several documents (`---`)
becomes an array; dates become text such as `"2026-11-15"`.

## 13. Compare

- **Compare with Saved Version:** your unsaved changes against the file on disk.
- **Compare with Tab** (`Ctrl+Alt+C`): the current document against another open tab.
- **Compare with Clipboard:** the text on the clipboard (left) against the selection, or
  the whole document (right).
- **Quick Diff** (`Ctrl+Alt+Shift+D`): paste two texts in a window, old on the left and new
  on the right, and click *Compare*. Handy for two snippets that are not in a file.

The comparison opens in its own tab with the older version on the left and the newer on
the right:

- green lines are added, orange lines changed, red lines removed;
- changes within a line are marked;
- the arrows jump to the previous and next difference;
- the ⇄ button swaps the sides;
- both sides scroll together.

## 14. Find in Files

Open it with `Ctrl+Shift+F` (Search menu).

1. Type what to find and choose a folder; Forge suggests the folder of the current file.
2. Optionally limit the files with filters, separated by spaces: `*.py *.json` searches only
   those, `!build` skips a folder or pattern.
3. Choose match case, whole word, regular expression and whether to include subfolders.
4. *Find All* lists the matches per file. Click a match to open the file at that line.

*Replace in Files* replaces in every matching file after asking for confirmation. Files are
changed on disk, so this cannot be undone with Undo. Files you have open with unsaved
changes are skipped (your tab wins); open files without changes reload automatically.

Forge skips binary files and folders such as `.git` and `node_modules`. Large searches run in
the background and can be cancelled.

## 15. Developer tools

The Tools menu holds the general tools: Compare (section 13), a set of everyday developer
tools grouped in submenus, and at the bottom the windows Cron Expression (below), Regex
Tester, Code Shot and Snipping Tool (section 16).
The ones that work on text are also in the editor's right-click menu, which only offers what
fits the document's language and the selected text.

### Hash

- **Hash Selection:** MD5, SHA-1, SHA-256 and SHA-512 of the selected text (or of the whole
  document without a selection), each with a copy button. Text is hashed as UTF-8.
- **Hash Files:** choose one or more files (up to 20) and get the same four hashes for each.

### Encode / Decode

Works on the selection and replaces it (one undo step), so `Ctrl+Z` brings back the original.

| Tool | Example |
|---|---|
| Base64 Encode, Decode | `hello` and `aGVsbG8=`; decoding also accepts the URL-safe alphabet and missing padding |
| URL Encode, Decode | `a b&c` and `a%20b%26c` |
| HTML Escape, Unescape | `<b>` and `&lt;b&gt;` |
| JSON String Escape, Unescape | a line break and `\n`, a quote and `\"` |
| Decode JWT | Opens the header and payload of a JSON Web Token as JSON in a new tab, with `iat`, `nbf` and `exp` as dates. The signature is not checked |

When the selection cannot be converted (for example invalid Base64), the text stays as it
is and the status bar says why.

### Text

- **Letter case:** UPPERCASE, lowercase, Title Case, camelCase, PascalCase, snake_case and
  kebab-case. The last four split words at spaces, underscores, hyphens and capitals, so
  `parseHttpResponse` becomes `parse_http_response`.
- **Lines:** Sort Lines Ascending or Descending (natural order without case: `file2` before
  `file10`), Remove Duplicate Lines, Reverse Lines and Trim Trailing Whitespace. They work on
  the selected lines, or on the whole document without a selection.

### Generate

- **Insert UUID:** a random UUID (version 4) at the cursor.
- **Insert UUIDs:** choose how many (up to 10,000), version 4 (random) or version 7 (time
  ordered, sorts by creation time, good for database keys), uppercase, with or without
  hyphens, in braces as a Windows GUID, one per line or comma separated.

### Date and Time

- **Insert Date and Time:** the current local time in ISO 8601, for example
  `2026-10-13T14:05:09+02:00`; **(UTC)** inserts `2026-10-13T12:05:09Z`.
- **Insert Date** (`2026-10-13`) and **Insert Unix Timestamp** (seconds).
- **Epoch to ISO 8601 (UTC)**, **Epoch to ISO 8601 (Local Time)** and **ISO 8601 to
  Epoch:** convert every timestamp in the selection, as the CSV tools do (section 10). Local
  time includes the offset from UTC, for example `2023-11-15T00:13:20+02:00`. All three are
  in the right-click menu when the selection holds a timestamp or a date.
- **Date and Time Converter:** type or paste a Unix timestamp (seconds, milliseconds,
  microseconds or nanoseconds), an ISO 8601 date, an RFC 2822 date (as in e-mail and HTTP
  headers) or `now`, and see it as Unix seconds and milliseconds, ISO 8601 in UTC and local
  time, RFC 2822, and how long ago or how far away it is. Each value has a copy button. The
  selection, when there is one, is filled in.

### Cron

**Cron Expression** (Tools menu, or right-click a selected expression) opens one window to write or check a schedule. Everything updates while
you type:

- At the top, the expression and what it means in words, for example
  *Every 15 minutes, between 09:00 and 17:59, Monday to Friday*.
- Below it, one card per field with its value and meaning. A card with a mistake turns red
  and says what is wrong.
- **Next runs:** the next ten times, in local time or UTC, with how far away each one is.
  *24-hour clock* switches between `17:00` and `5:00 PM`. Forge remembers both choices.
- **Cheat sheet:** the symbols and shortcuts. Click a row to load its example.
- **Copy** copies the expression. **Insert** puts it at the cursor; when you opened the window
  on a selected expression, **Replace Selection** puts your edited version back.

Select an expression, or a whole crontab line such as `0 2 * * * /opt/backup.sh`, before
you open the window to have it filled in. The command stays as it is.

- Five fields: minute, hour, day of the month, month, day of the week. Six fields put
  seconds first, as Quartz and Spring do.
- Values, ranges (`1-5`), steps (`*/15`, `10-50/10`), lists (`1,15`), names (`JAN`, `MON`),
  Sunday as `0` or `7`, `?` as "any" (Quartz), and the shortcuts `@yearly` (`@annually`),
  `@monthly`, `@weekly`, `@daily` (`@midnight`), `@hourly` and `@reboot`.
- As in standard cron, when both the day of the month and the day of the week are set, the
  job runs when either one matches.

Example: `30 7 * * MON-FRI` is *At 07:30, Monday to Friday*.

## 16. Regex Tester, Code Shot and Snipping Tool

These three are at the bottom of the Tools menu, below Cron Expression.

### Regex Tester

`Ctrl+Alt+R` opens a window to try a regular expression. It uses Python's regular
expressions, the same as Find in Files.

- **Pattern** at the top, with the flags *i* (ignore case), *m* (`^` and `$` at every
  line), *s* (`.` matches newlines too) and *x* (spaces and `#` comments in the pattern are
  ignored). A mistake turns the field red and says where it is.
- **Test text:** starts with the selection, or the document. Edit it freely; matches are
  outlined while you type and every group is underlined in its own color.
- **Matches and groups:** each match with its position, and below it the groups (named
  groups by name). Click one to select it in the test text.
- **Replace with:** shows the test text after replacing, with `\1` or `\g<name>` for
  groups.
- **Copy as Python** copies the pattern as `re.compile(r"...", re.IGNORECASE)`.

Select a pattern in your code (one line) before opening the window to test that pattern
against the document.

### Code Shot

Select some code (Code Shot works on a selection only) and choose Tools > Code Shot (`Ctrl+Alt+Shift+C`, also in the right-click
menu). Forge turns it into a tidy image in the colors of your theme, ready to paste in a
manual, a chat or an e-mail.

- The common indentation is removed, so a method from deep in a class starts at the left.
- **Title:** the file name, or your own caption, in the window frame.
- **Backdrop:** a colored background around the window (Forge blue, Fresh, Sunset,
  Graphite) or none, which gives a transparent PNG.
- **Line numbers** (they keep the numbers from the file) and the **window frame** with
  its three dots can be turned off.
- **Copy Image** puts it on the clipboard; **Save PNG** saves it. Images are made at twice
  the screen size, so they stay sharp in documents and on high resolution screens.

### Snipping Tool

Tools > Snipping Tool (`Ctrl+Alt+Shift+S`) takes a screenshot and lets you mark it up.

1. Choose **Area** or **Full screen**, an optional delay (3, 5 or 10 seconds, to open a
   menu first), and whether Forge hides itself while it takes the picture. Click
   *New Snip*.
2. For an area, drag a rectangle. On macOS this is the system's own crosshair, as with
   `Cmd+Shift+4`: `Space` picks a window instead, `Esc` cancels. On Windows and Linux the
   screen freezes and dims: drag a rectangle, `Enter` takes the whole screen, `Esc` or a
   right click cancels.
3. Annotate: rectangle, ellipse, arrow, line, pen, highlighter and text, in one of the
   colors or any color you pick (*+*), thin, medium or thick. `Shift` keeps lines
   straight and shapes square or round.
4. Change what you drew with **Select** (the pointer): click a shape to select it, drag it
   to move it, drag a handle to make it bigger or smaller, or drag the ends of a line or
   arrow. With a shape selected, a color or width changes that shape. Double-click text to
   edit it; `Delete` removes the selection.
5. **Crop:** the whole picture shows with a frame. Drag its handles or the frame itself,
   or drag a new frame, to choose the part to keep. *Apply Crop*, `Enter` or another tool
   crops; choose Crop again to change it. **Eraser:** click or drag over shapes to remove
   them. `Ctrl+Z` undoes every step, crops included.
6. Bottom left, next to the **i**, a tip explains the current tool; point at it to read
   all of it when it does not fit.
7. **Copy** puts the result on the clipboard at full resolution; **Save PNG** saves it.
   With a Markdown document or a mind map open, **Insert in ...** saves the picture in
   its `images` folder and puts it in the document (see Pasting images, section 8).

Per system:

- **macOS** asks once for permission: allow Forge under System Settings > Privacy &
  Security > Screen Recording (on newer versions "Screen & System Audio Recording"), then
  start Forge again. When you run Forge from source, allow the terminal or IDE that starts
  it instead. Without permission macOS only gives the desktop background.
- **Linux on Wayland:** programs may not read the screen themselves, so your desktop shows
  its own screenshot window; Forge then opens the annotation window with the result.
  On X11 Forge takes the picture itself.
- **Windows:** works as is.

The area and full screen modes take the screen under the mouse pointer.

**From anywhere.** The shortcut (`Ctrl+Alt+Shift+S`, `Cmd+Option+Shift+S` on macOS) also
works while Forge is in the background or minimized. It then skips the options window and
uses your last choice of area or full screen; after Copy or Cancel, a minimized Forge goes
back to the taskbar or Dock. Turn this off or pick another key in Preferences, under
Snipping Tool. When another program already uses the key, Forge says so.

On Linux with Wayland, programs may not listen to keys in the background. Add a keyboard
shortcut in your desktop's settings (GNOME: Settings > Keyboard > Custom Shortcuts; KDE:
System Settings > Shortcuts) that runs `forge --snip`. It asks the running Forge for a snip,
or starts Forge when it is not running. The same command works on every system.

## 17. Mind maps

A mind map is a free canvas of cards: drop ideas anywhere, connect what belongs together,
close the file and carry on later. Nothing is laid out for you, unlike a flowchart.
File > New Mind Map (`Ctrl+M`, `Cmd+M` on macOS) starts one; save it as a `.forgemap` file. Opening a `.forgemap` file
shows the map.

**Cards.** The first line of a card is its title, in bold; the lines below are its
description, under a thin line. Text is centered unless you align it: while typing, the
align buttons work on the lines you selected (or the line with the caret); on a selected
card they align its description, so the title keeps its own alignment. The text size
goes up or down in small steps for the whole card, and the same number of steps back
returns it to the normal size. Lines that start with `- [ ] ` are a
checklist: click a box to tick it, and the card shows how many are done. Inside a card,
`**bold**`, `*italic*`, `` `code` ``, `==highlight==` and `~~struck~~` are shown
formatted; while typing, `Ctrl+B`, `Ctrl+I`, `Ctrl+E` and `Ctrl+H` (`Cmd` on macOS) or
the toolbar put these marks around the selected text. A card links to a file, a picture (shown in the card) or a web page through
the line at its bottom; click that line to open it. A picture card can have text too: the
title goes above the picture and the description below it. A link to a file that is gone shows
in red.

**Icons.** Give a card an icon to see at a glance what it stands for: a database, a server,
a user, or a product such as PostgreSQL, Docker or Facebook. Select one or more cards and
press `Ctrl+I` (`Cmd+I`), click the shapes button in the toolbar, or choose *Icon...* in
the right-click menu. Without a search the picker shows the icons maps use most (and the
ones you picked recently); type to search all of them by name, tag or a short name such as
`pg` or `k8s`, and `Enter` takes the first. The icon sits before the title and follows its
alignment. Logos keep their brand color, unless that color would vanish on the card (a
black logo on a dark card), then they take the text color like the other icons. *No icon*
in the picker, or *Remove Icon* in the menu, takes it away. The icons come from
[Lucide](https://lucide.dev) and the logos from [Simple Icons](https://simpleicons.org);
both are in Forge, so they work offline. A few well-known logos are not in Simple Icons
(Microsoft, Amazon Web Services, Slack and LinkedIn among them); use a generic icon for
those.

**Capturing quickly.** A panel in the bottom left corner always shows the keys for what
you are doing (nothing selected, a card, a line, typing in a card). Click the minimize
button in its top right corner (or its title) and it folds into its `?`; click the `?` to
bring it back. Forge remembers which way you left it, also after a restart.

| Key | With a card selected | While typing in a card |
|---|---|---|
| typing a letter | adds to the card | |
| `Enter` or `F2` | edit the card | new line (in a checklist: the next row) |
| `Shift+Enter` | new card below it | keeps the text, starts the next card |
| `Tab` | new connected card | keeps the text, starts a connected card |
| `Ctrl+L` (`Cmd+L`) | add a checklist row | add a checklist row |
| `Ctrl+I` (`Cmd+I`) | choose an icon | italic |
| `Esc` | clear the selection | stop typing (the text is kept) |
| `0` to `7` | color: none, blue, green, yellow, red, purple, orange, gray | |
| arrow keys | select the nearest card that way | |
| `Alt` + arrow keys | move the cards (`Shift` too: one pixel) | |
| `Ctrl+D` | duplicate | |
| `Delete` | remove the selected cards and lines | |

In a checklist, Enter adds the next row, and Enter on an empty row ends it. Typing `[] `
at the start of a line also makes a checklist row. Shift+Enter on an empty card stops,
so Shift+Enter between ideas captures a list, and an extra Shift+Enter ends it. With
nothing selected, just start typing (or double-click the canvas) for a new card. A new
card takes the color of the card it comes from (Shift+Enter, Tab, or a line drawn to
empty canvas); other new cards take the color you used last.

**Connecting.** Point at the edge of a card: a dot follows the pointer along it. Press
and drag from there onto another card to connect them, or onto empty canvas for a new
connected card. The line leaves and arrives exactly where you put its ends, snapping to
the middle and quarter points of a side (hold `Alt` to place it freely), and stays there
when cards move. Select a line to see a dot at each end: drag one along its card, or onto
another card. A line that was never placed by hand (from an older map, or after *Reset
where the line meets the cards*) gets the middles of the facing sides once, and then
keeps them, so it does not jump while you move cards. *Reverse the direction* swaps its
ends, which turns arrows and a flowing line around. Lines have no direction unless you
give them an arrow.

**The toolbar** appears above the selection, and stays while you type in a card: colors
for cards and lines; for cards the alignment, the text size, a checklist row and an icon; while
typing also bold, italic, code, highlight and strikethrough; and for lines: dashed, an arrow at the start or the end, a flowing
line (dashes that run from the start to the end, to show a direction) and *Reset where
the line meets the cards*. The same choices are in the right-click menu. Without a color of its own, a line
takes the color of a colored card it connects.

**Boards.** Right-click empty canvas and choose *Add Board* for named columns behind your
cards, like lanes on a whiteboard ("Test fase 1", "Acceptance", "RC process"). A board
starts with two columns and the first name ready to type; `Tab` goes to the next name, and
past the last one it adds one. The `+` at the top right adds a column, the `+` below the
board adds a row (their names are on the left). *Add Board with Rows* starts with rows
only, and the board's right-click menu, under *Layout*, switches between columns, rows,
or both; switching between columns and rows keeps the names. To give a column or row a
color, click its name and press `0` to `7` (or use the toolbar or the right-click menu):
its name cell gets a tint and a colored bar, while the area for your cards stays
neutral. Double-click
a name to rename it, drag a divider to make a column wider or a row taller, drag the
bottom edge to make the board taller, and drag the header to move the board. A map can
have several boards. Boards stay in the background: cards are never part of one, a
selection box only picks cards and lines, and double-clicking inside a column adds a card
as anywhere else. Removing a board (select it by its header, then `Delete`, or the
right-click menu) leaves the cards where they are.

**More.**

- Drag a card to move it; drag on empty canvas to select several. `Alt`-drag copies
  the cards. The handle at the bottom right of a selected card sets its width;
  double-click the handle to let the card size itself again.
- Drop files from your file manager onto the canvas to make cards linked to them.
- Paste a screenshot (saved in an `images` folder next to the map, as in Markdown).
  A map that was never saved has no folder yet: the screenshot waits in Forge's own data
  folder, and moves to `images` next to the map when you save it. Close the map without
  saving and its waiting screenshots are removed. You can also paste files, or text: every line becomes a card, indented lines connected to the line above
  them, and `- [ ]` lines become checklist rows of the card above. Copy and paste cards
  within or between maps; their lines come along.
- Scroll (two fingers on a trackpad), or drag with the middle mouse button or with
  `Space` held down, to move around. Zoom with `Ctrl`+scroll, a pinch, or `+` and `-`;
  `Ctrl+0` shows the whole map.
- Undo and redo work for every change, as in any document.

The file is readable JSON with one line per card or line, so it works well in git and you
can fix it by hand in the Text view. Links to files next to or below the map are stored
relative to the map, so you can move the folder as a whole.

## 18. Preferences

Settings > Preferences (`Ctrl+,`). Changes show immediately; *Cancel* undoes them.

| Section | Setting |
|---|---|
| Editor | Font and font size (JetBrains Mono is included), tab width, indent with spaces or tabs |
| | Word wrap, whitespace and line endings, line numbers, highlight the current line |
| | Rainbow brackets, rainbow indentation, live syntax checks |
| | Autocomplete and after how many characters |
| | Close brackets while typing (on by default), remove spaces at line ends when saving (off by default) |
| Appearance | Theme (Forge Dark, Forge Blue, Forge Light or follow the system), the color of inline code in the Markdown preview, and interface language (English or Nederlands) |
| Session | Remember open tabs and unsaved text; use the system file dialogs |
| Updates | Check for updates automatically, once a day at startup (on by default) |
| Snipping Tool | Whether the shortcut also works while Forge is in the background (on by default), and which key |

The interface language changes after a restart.

## 19. Large files

Forge stays responsive with big files:

- Files load in the background with a progress indicator.
- From 20 MB, syntax highlighting, word wrap and folding are off for that file.
- Bracket colors and live checks stop above about 2 MB.
- Previews are not rendered for documents above 20 million characters.

## 20. Keyboard shortcuts

| Action | Linux and Windows | macOS |
|---|---|---|
| New, Open, Save | `Ctrl+N`, `Ctrl+O`, `Ctrl+S` | `Cmd+N`, `Cmd+O`, `Cmd+S` |
| New Mind Map | `Ctrl+M` | `Cmd+M` |
| Save As | `Ctrl+Alt+S` | `Cmd+Shift+S` |
| Save All | `Ctrl+Shift+S` | `Cmd+Option+S` |
| Close, Close All | `Ctrl+W`, `Ctrl+Shift+W` | `Cmd+W`, `Cmd+Shift+W` |
| Quit | `Alt+F4` | `Cmd+Q` |
| Find | `Ctrl+F` | `Cmd+F` |
| Find next, previous | `F3`, `Shift+F3` | `Cmd+G`, `Cmd+Shift+G` |
| Replace | `Ctrl+H` | `Cmd+Option+F` |
| Go to line | `Ctrl+G` | `Cmd+L` |
| Find in Files | `Ctrl+Shift+F` | `Cmd+Shift+F` |
| Toggle comment | `Ctrl+Q`, `Ctrl+/` | `Ctrl+Q`, `Cmd+/` |
| Comment, uncomment | `Ctrl+K`, `Ctrl+Shift+K` | `Cmd+K`, `Cmd+Shift+K` |
| Complete word | `Ctrl+Space`, `Ctrl+Enter` | `Cmd+Enter` |
| Toggle preview | `Ctrl+Shift+V` | `Cmd+Shift+V` |
| Zoom in, out, reset | `Ctrl++`, `Ctrl+-`, `Ctrl+0` | `Cmd++`, `Cmd+-`, `Cmd+0` |
| Format JSON | `Ctrl+Alt+Shift+M` | `Cmd+Option+Shift+M` |
| XML pretty print, check | `Ctrl+Alt+Shift+B`, `Ctrl+Alt+Shift+K` | `Cmd+Option+Shift+B`, `Cmd+Option+Shift+K` |
| Markdown bold, italic | `Ctrl+B`, `Ctrl+I` | `Cmd+B`, `Cmd+I` |
| JSON path query | `Ctrl+Alt+Shift+J` | `Cmd+Option+Shift+J` |
| Compare with tab | `Ctrl+Alt+C` | `Cmd+Option+C` |
| Quick diff | `Ctrl+Alt+Shift+D` | `Cmd+Option+Shift+D` |
| Regex tester | `Ctrl+Alt+R` | `Cmd+Option+R` |
| Code shot | `Ctrl+Alt+Shift+C` | `Cmd+Option+Shift+C` |
| Snipping tool (also from other programs) | `Ctrl+Alt+Shift+S` | `Cmd+Option+Shift+S` |
| Preferences | `Ctrl+,` | `Cmd+,` |

## 21. Where Forge keeps its files

| | macOS | Linux | Windows |
|---|---|---|---|
| Settings | `~/Library/Application Support/Forge/settings.toml` | `~/.config/forge/settings.toml` | `%LOCALAPPDATA%\Forge\settings.toml` |
| Session and unsaved text | `~/Library/Caches/Forge/` | `~/.cache/forge/` | `%LOCALAPPDATA%\Forge\Cache\` |
| Logs | `~/Library/Logs/Forge/` | `~/.local/state/forge/log/` | `%LOCALAPPDATA%\Forge\Logs\` |

Set `FORGE_HOME=/some/folder` to keep everything in one folder instead.

If something goes wrong, the log usually says why; please attach it when you report a
problem.

## 22. About Forge

Help > Check for Updates looks for a new version right away (see section 1).

Help > About Forge shows the version, links to this manual, the source code and the issue
tracker, and the software Forge is built with. **Copy System Info** puts the Forge, Python,
Qt and operating system versions and Forge's folders on the clipboard; paste it into a bug
report.
