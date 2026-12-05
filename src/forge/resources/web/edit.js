// Editing Markdown in the preview, as you type.
//
// Click a block and it turns into its own Markdown, in place: same spot, same
// font, the syntax marks dimmed. Leave it and Forge shows it formatted again.
// The document in Forge stays the only source: every change replaces just the
// lines of this block there, so nothing else in the file is ever rewritten.
//
// Forge talks back through the "forge" object of a QWebChannel:
//   edit(start, end, text, line, column)        typing: lines start..end become text
//   structural(start, end, text, line, column)  the same, then render and edit at line
//   leave(line, column)                          render again, then edit at line (or -1)
//   undo(redo, line, column)                     undo in the document, edit at line again

let bridge = null;
let lines = [];       // the document, kept current while typing
let active = null;    // {raw, start, end, kind}
let composing = false;

new QWebChannel(qt.webChannelTransport, channel => { bridge = channel.objects.forge; });

const MARKER = /^(\s*)(#{1,6}\s|(?:[-*+]|\d+[.)])\s(?:\[[ xX]\]\s)?|>\s?)/;
const ITEM = /^(\s*)([-*+]|\d+[.)])(\s)(\[[ xX]\]\s)?(.*)$/;
const QUOTE = /^(\s*>\s?)(.*)$/;

function escapeHtml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// The Markdown of a line with its marks dimmed.
function marked(line, kind) {
  if (kind === 'mono') return escapeHtml(line);
  let lead = '';
  const head = MARKER.exec(line);
  if (head) {
    lead = escapeHtml(head[1]) + '<span class="md-mark">' + escapeHtml(head[2]) + '</span>';
    line = line.slice(head[0].length);
  }
  // One pass over the line: links, then emphasis and code marks.
  const mark = text => '<span class="md-mark">' + escapeHtml(text) + '</span>';
  const pattern = /(!?\[)([^\]\n]*)(\]\([^)\n]*\))|(\*\*|__|~~|`|\*)/g;
  let body = '', last = 0, match;
  while ((match = pattern.exec(line)) !== null) {
    body += escapeHtml(line.slice(last, match.index));
    body += match[1] !== undefined
      ? mark(match[1]) + escapeHtml(match[2]) + mark(match[3])
      : mark(match[4]);
    last = pattern.lastIndex;
  }
  return lead + body + escapeHtml(line.slice(last));
}

function rawText(raw) { return raw.textContent; }

function offsets(root) {
  const sel = window.getSelection();
  if (!sel.rangeCount || !root.contains(sel.anchorNode)) return null;
  const at = (node, offset) => {
    const range = document.createRange();
    range.selectNodeContents(root);
    range.setEnd(node, offset);
    return range.toString().length;
  };
  return [at(sel.anchorNode, sel.anchorOffset), at(sel.focusNode, sel.focusOffset)];
}

function place(root, anchor, focus) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const find = target => {
    let seen = 0, node, last = null;
    while ((node = walker.nextNode())) {
      last = node;
      if (seen + node.length >= target) return [node, target - seen];
      seen += node.length;
    }
    return last ? [last, last.length] : [root, 0];
  };
  const [a, ao] = find(anchor);
  walker.currentNode = root;
  const [f, fo] = find(focus === undefined ? anchor : focus);
  const sel = window.getSelection();
  sel.removeAllRanges();
  const range = document.createRange();
  range.setStart(a, ao);
  range.collapse(true);
  sel.addRange(range);
  sel.extend(f, fo);
}

function paint(raw, text, anchor, focus) {
  const html = text.split('\n').map(line => marked(line, active ? active.kind : 'p')).join('\n');
  raw.innerHTML = html + (text.endsWith('\n') || text === '' ? '<br>' : '');
  if (anchor !== undefined) place(raw, anchor, focus);
}

function position(text, offset) {
  const before = text.slice(0, offset).split('\n');
  return [before.length - 1, before[before.length - 1].length];
}

function offsetOf(text, line, column) {
  const all = text.split('\n');
  let offset = 0;
  for (let i = 0; i < Math.min(line, all.length - 1); i++) offset += all[i].length + 1;
  return offset + Math.min(column, (all[Math.min(line, all.length - 1)] || '').length);
}

function rangeOf(el, shift) {
  const [s, e] = el.dataset.line.split('-').map(n => Number(n) + (shift || 0));
  let end = e;
  // A list item ends where an item nested in it starts.
  for (const inner of el.querySelectorAll('[data-line]')) {
    end = Math.min(end, Number(inner.dataset.line.split('-')[0]) + (shift || 0));
  }
  while (end > s + 1 && (lines[end - 1] || '').trim() === '') end--;
  return [s, Math.max(end, s + 1)];
}

function blockFor(line) {
  let best = null;
  for (const el of document.querySelectorAll('#content [data-line]')) {
    const [s, e] = el.dataset.line.split('-').map(Number);
    if (s <= line && line < e) best = el;  // later in the page is deeper
  }
  return best;
}

function kindOf(el) {
  const tag = el.tagName;
  if (/^H[1-6]$/.test(tag)) return tag.toLowerCase();
  if (tag === 'LI') return 'li';
  if (tag === 'BLOCKQUOTE') return 'quote';
  if (tag === 'TABLE' || tag === 'PRE' || el.classList.contains('code-block')) return 'mono';
  return 'p';
}

function styleLike(raw, el, kind) {
  const source = kind === 'mono' ? (el.querySelector('pre') || el) : el;
  const css = getComputedStyle(source);
  for (const name of ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'color',
                      'marginTop', 'marginBottom', 'letterSpacing']) {
    raw.style[name] = css[name];
  }
  if (kind === 'mono') {
    const pre = getComputedStyle(document.querySelector('pre') || source);
    raw.style.fontFamily = pre.fontFamily;
    raw.style.fontSize = kind === 'mono' && el.tagName === 'TABLE' ? '0.88em' : css.fontSize;
  }
}

function activate(line, column) {
  if (!bridge) return;
  const el = blockFor(line);
  let start, end, text, kind;
  const raw = document.createElement('div');
  raw.className = 'forge-raw';
  if (el) {
    [start, end] = rangeOf(el);
    kind = kindOf(el);
    text = lines.slice(start, end).join('\n');
    styleLike(raw, el, kind);
    if (kind === 'li') {
      const holder = document.createElement('li');
      holder.className = 'forge-raw-item';
      holder.appendChild(raw);
      el.replaceWith(holder);
    } else {
      el.replaceWith(raw);
    }
  } else {
    // An empty line (or the end): a new paragraph starts there.
    start = Math.min(line, lines.length);
    end = start < lines.length ? start + 1 : start;
    text = '';
    kind = 'p';
    const before = Array.from(document.querySelectorAll('#content > [data-line]'))
      .filter(b => Number(b.dataset.line.split('-')[0]) < start).pop();
    if (before) before.after(raw); else document.getElementById('content').prepend(raw);
    const p = document.createElement('p');
    document.getElementById('content').appendChild(p);
    styleLike(raw, p, kind);
    p.remove();
  }
  raw.classList.add('forge-raw-' + kind);
  raw.contentEditable = 'plaintext-only';
  active = { raw, start, end, kind, shown: end };
  wire(raw);
  const local = Math.max(0, line - start);
  paint(raw, text, offsetOf(text, local, column));
  raw.focus();
  place(raw, offsetOf(text, local, column));
}

function here() {
  if (!active) return [-1, 0];
  const text = rawText(active.raw);
  const at = offsets(active.raw);
  const [line, column] = position(text, at ? at[1] : 0);
  return [active.start + line, column];
}

function send(text, anchor, focus) {
  const count = text.split('\n').length;
  lines.splice(active.start, active.end - active.start, ...text.split('\n'));
  const start = active.start, end = active.end;
  active.end = start + count;
  paint(active.raw, text, anchor, focus);
  const [line, column] = here();
  bridge.edit(start, end, text, line, column);
}

// A change that adds or removes blocks: Forge renders again and edits at line.
function restructure(start, end, text, line, column) {
  const from = start, to = end;
  active = null;
  bridge.structural(from, to, text, line, column);
}

function leave(line, column) {
  if (!active) return;
  active = null;
  bridge.leave(line === undefined ? -1 : line, column || 0);
}

function wire(raw) {
  raw.addEventListener('input', () => {
    if (composing || !active || active.raw !== raw) return;
    const at = offsets(raw) || [0, 0];
    send(rawText(raw), at[0], at[1]);
  });
  raw.addEventListener('compositionstart', () => { composing = true; });
  raw.addEventListener('compositionend', () => {
    composing = false;
    const at = offsets(raw) || [0, 0];
    send(rawText(raw), at[0], at[1]);
  });
  raw.addEventListener('keydown', onKey);
  raw.addEventListener('paste', event => {
    event.preventDefault();
    const text = (event.clipboardData.getData('text/plain') || '').replace(/\r\n/g, '\n');
    document.execCommand('insertText', false, text);
  });
}

function insert(text) { document.execCommand('insertText', false, text); }

function wrap(before, after) {
  const raw = active.raw, text = rawText(raw);
  let [a, f] = offsets(raw) || [0, 0];
  const lo = Math.min(a, f), hi = Math.max(a, f);
  if (text.slice(lo - before.length, lo) === before && text.slice(hi, hi + after.length) === after) {
    send(text.slice(0, lo - before.length) + text.slice(lo, hi) + text.slice(hi + after.length),
         lo - before.length, hi - before.length);
  } else {
    send(text.slice(0, lo) + before + text.slice(lo, hi) + after + text.slice(hi),
         lo + before.length, hi + before.length);
  }
}

function nextLine(from) {
  let line = from;
  while (line < lines.length && lines[line].trim() === '') line++;
  return line < lines.length ? line : -1;
}

function previousLine(from) {
  let line = from;
  while (line >= 0 && lines[line].trim() === '') line--;
  return line;
}

function onKey(event) {
  if (!active || composing || event.isComposing) return;
  const raw = active.raw, text = rawText(raw);
  const at = offsets(raw) || [0, 0];
  const caret = at[1];
  const collapsed = at[0] === at[1];
  const [row, column] = position(text, caret);
  const rows = text.split('\n');
  const command = event.metaKey || event.ctrlKey;
  const key = event.key;

  if (command && !event.altKey) {
    const lower = key.toLowerCase();
    if (lower === 'z') {
      event.preventDefault();
      const [line, col] = here();
      active = null;
      bridge.undo(event.shiftKey, line, col);
      return;
    }
    if (lower === 'y') { event.preventDefault(); const [l, c] = here(); active = null; bridge.undo(true, l, c); return; }
    const marks = { b: ['**', '**'], i: ['*', '*'], e: ['`', '`'] };
    if (marks[lower]) { event.preventDefault(); wrap(...marks[lower]); return; }
    if (lower === 'k') { event.preventDefault(); wrap('[', '](https://)'); return; }
  }
  if (key === 'Escape') { event.preventDefault(); leave(); return; }

  if (key === 'Enter' && event.shiftKey) { event.preventDefault(); insert('\n'); return; }
  if (key === 'Enter' && !command) {
    event.preventDefault();
    if (active.kind === 'mono') {
      const indent = /^\s*/.exec(rows[row])[0];
      insert('\n' + indent);
      return;
    }
    const before = text.slice(0, Math.min(at[0], at[1]));
    const after = text.slice(Math.max(at[0], at[1]));
    const current = rows[row];
    const item = ITEM.exec(current);
    if (item) {
      if (item[5].trim() === '' && collapsed) {
        // Enter on an empty item ends the list.
        rows[row] = '';
        restructure(active.start, active.end, rows.join('\n'), active.start + row, 0);
        return;
      }
      let bullet = item[2];
      if (/^\d+/.test(bullet)) bullet = (parseInt(bullet, 10) + 1) + bullet.replace(/^\d+/, '');
      const marker = item[1] + bullet + item[3] + (item[4] ? '[ ] ' : '');
      restructure(active.start, active.end, before + '\n' + marker + after,
                  active.start + row + 1, marker.length);
      return;
    }
    const quote = QUOTE.exec(current);
    if (active.kind === 'quote' && quote) {
      if (quote[2].trim() === '' && collapsed) {
        rows[row] = '';
        restructure(active.start, active.end, rows.join('\n'), active.start + row, 0);
        return;
      }
      restructure(active.start, active.end, before + '\n' + quote[1] + after,
                  active.start + row + 1, quote[1].length);
      return;
    }
    // A new paragraph after this one (or the rest of this one moves there).
    restructure(active.start, active.end, before.replace(/\s+$/, '') + '\n\n' + after.replace(/^\s+/, ''),
                active.start + position(before.replace(/\s+$/, ''), before.replace(/\s+$/, '').length)[0] + 2, 0);
    return;
  }
  if (key === 'Backspace' && collapsed && caret === 0) {
    const head = MARKER.exec(text);
    if (head && head[0].length) {
      event.preventDefault();
      send(text.slice(head[0].length), 0);
      return;
    }
    const previous = previousLine(active.start - 1);
    if (previous < 0) return;
    event.preventDefault();
    const el = blockFor(previous);
    const [ps] = el ? rangeOf(el) : [previous];
    const prevText = lines.slice(ps, previous + 1).join('\n');
    const joined = prevText + text;
    const last = prevText.split('\n');
    restructure(ps, active.end, joined, ps + last.length - 1, last[last.length - 1].length);
    return;
  }
  if (key === 'Tab' && active.kind === 'li') {
    event.preventDefault();
    if (event.shiftKey) {
      rows[row] = rows[row].replace(/^( {1,4}|\t)/, '');
    } else {
      rows[row] = '  ' + rows[row];
    }
    restructure(active.start, active.end, rows.join('\n'), active.start + row,
                Math.max(0, column + (event.shiftKey ? -2 : 2)));
    return;
  }
  if (key === 'Tab') { event.preventDefault(); insert(active.kind === 'mono' ? '    ' : '\t'); return; }

  const rect = caretRect();
  const box = raw.getBoundingClientRect();
  const lineHeight = parseFloat(getComputedStyle(raw).lineHeight) || 20;
  if (key === 'ArrowUp' && rect && rect.top - box.top < lineHeight * 0.8) {
    const line = previousLine(active.start - 1);
    if (line >= 0) { event.preventDefault(); leave(line, column); }
  } else if (key === 'ArrowDown' && rect && box.bottom - rect.bottom < lineHeight * 0.8) {
    const line = nextLine(active.end);
    if (line >= 0) { event.preventDefault(); leave(line, column); }
  } else if (key === 'ArrowLeft' && collapsed && caret === 0) {
    const line = previousLine(active.start - 1);
    if (line >= 0) { event.preventDefault(); leave(line, (lines[line] || '').length); }
  } else if (key === 'ArrowRight' && collapsed && caret === text.length) {
    const line = nextLine(active.end);
    if (line >= 0) { event.preventDefault(); leave(line, 0); }
  }
}

function caretRect() {
  const sel = window.getSelection();
  if (!sel.rangeCount) return null;
  const range = sel.getRangeAt(0).cloneRange();
  range.collapse(false);
  const rects = range.getClientRects();
  if (rects.length) return rects[rects.length - 1];
  const marker = document.createElement('span');
  marker.textContent = '​';
  range.insertNode(marker);
  const r = marker.getBoundingClientRect();
  marker.remove();
  return r;
}

// Where in the Markdown a click on the formatted block lands.
function sourceAt(el, x, y, shift) {
  const [start, end] = rangeOf(el, shift);
  const source = lines.slice(start, end).join('\n');
  const root = kindOf(el) === 'mono' ? (el.querySelector('code') || el) : el;
  const hit = document.caretRangeFromPoint(x, y);
  let shown = '';
  if (hit && root.contains(hit.startContainer)) {
    const range = document.createRange();
    range.selectNodeContents(root);
    range.setEnd(hit.startContainer, hit.startOffset);
    shown = range.toString();
  }
  let offset = 0;
  const head = MARKER.exec(source);
  if (!shown) {
    offset = head ? head[0].length : 0;
  } else {
    let j = 0;
    const same = (a, b) => a === b || (/\s/.test(a) && /\s/.test(b));
    for (let i = 0; i < source.length && j < shown.length; i++) {
      if (same(source[i], shown[j])) { j++; offset = i + 1; }
    }
  }
  const [line, column] = position(source, offset);
  return [start + line, column];
}

document.addEventListener('click', event => {
  if (!bridge || event.defaultPrevented) return;
  if (event.target.closest('a, input, .forge-raw')) return;
  const sel = window.getSelection();
  if (sel && !sel.isCollapsed && !active) return;  // the user selected text to copy
  const el = event.target.closest('#content [data-line]');
  if (el) {
    if (!active) {
      const [line, column] = sourceAt(el, event.clientX, event.clientY, 0);
      activate(line, column);
      return;
    }
    // Blocks after the one being edited moved by the lines it gained or lost,
    // until Forge renders again.
    const s = Number(el.dataset.line.split('-')[0]);
    const shift = s >= active.start ? active.end - active.shown : 0;
    const [line, column] = sourceAt(el, event.clientX, event.clientY, shift);
    leave(line, column);
    return;
  }
  // Below the last block: a new paragraph at the end.
  const content = document.getElementById('content');
  const last = content.lastElementChild;
  if (last && event.clientY < last.getBoundingClientRect().bottom) { leave(); return; }
  const n = lines.length;
  if (n === 0 || (n === 1 && lines[0] === '')) { if (active) leave(0, 0); else activate(0, 0); return; }
  if (lines[n - 1] !== '') {
    if (active) active = null;
    bridge.structural(n, n, '\n', n + 1, 0);
  } else if (n >= 2 && lines[n - 2].trim() !== '') {
    if (active) active = null;
    bridge.structural(n - 1, n, '\n', n, 0);
  } else if (active) {
    leave(n - 1, 0);
  } else {
    activate(n - 1, 0);
  }
});

// An image on the clipboard (a screenshot): Forge saves it next to the document
// and puts a link to it where the caret is (or at the end).
document.addEventListener('paste', event => {
  if (!bridge || !event.clipboardData) return;
  const types = Array.from(event.clipboardData.items || []).map(item => item.type);
  if (!types.some(type => type.startsWith('image/')) || types.includes('text/plain')) return;
  event.preventDefault();
  event.stopPropagation();
  const [line, column] = active ? here() : [-1, 0];
  active = null;
  bridge.pasteImage(line, column);
}, true);

window.forgeLines = function (newLines) { lines = newLines; };
window.forgeActivate = function (line, column) { if (line >= 0) activate(line, column); };
window.forgeEditing = function () { return active !== null; };
