// Single-document preview of Inkdiff's generated-anchor check. Input is text,
// never markup. No DOM, filesystem, network, or document-path resolution.
const InkAnchor = (() => {
  'use strict';

  // Plain, single-line labels and destinations, optionally with a quoted title.
  // Delimiters and whitespace have separate roles to keep failed matches cheap.
  const inline = /((!?)\[([^\[\]]*)\]\([ \t]*)(?:<([^<>]+)>|([^\s<>()]+))(?:[ \t]+(?:"[^"]*"|'[^']*'))?[ \t]*\)/g;
  const tag = /<\/?[A-Za-z][\w:-]*(?:[ \t][^<>\n]*)?\/?>/g;
  const literal = /<!--[\s\S]*?(?:-->|$)|<(pre|code|script|style)\b[^<>]*>[\s\S]*?(?:<\/\1\s*>|$)/gi;

  function slug(title) {
    return title.replace(inline, '$3').replace(tag, '')
      .replace(/(?<![\p{L}\p{N}_])_{1,3}(?=\S)|(?<=\S)_{1,3}(?![\p{L}\p{N}_])/gu, '')
      .trim().toLowerCase().replace(/ /g, '-').replace(/[^\p{L}\p{M}\p{N}_-]/gu, '');
  }

  // Preserve line and UTF-16 column positions for highlighting and copying.
  function blank(value) {
    return value.replace(/[^\n]/g, ' ');
  }

  function* prose(text) {
    const lines = text.replace(/\r\n?/g, '\n').split('\n');
    let fence = null;
    const clean = lines.map(line => {
      if (fence) {
        const close = /^ {0,3}(`+|~+)[ \t]*$/.exec(line);
        if (close && close[1].startsWith(fence)) fence = null;
        return '';
      }
      if (/^(?: {4}|\t)/.test(line)) return '';
      const open = /^ {0,3}(`{3,}|~{3,})(.*)/.exec(line);
      if (open && !(open[1][0] === '`' && open[2].includes('`'))) {
        fence = open[1];
        return '';
      }
      return line;
    }).join('\n').replace(literal, blank).split('\n');
    for (let i = 0; i < clean.length; i++) {
      if (clean[i]) yield {line: i + 1, clean: clean[i], raw: lines[i]};
    }
  }

  // Reuse a tree of slug paths across the drafts. A long parent heading only
  // needs one lookup, even when thousands of headings sit beneath it.
  function outline(text, root, side) {
    const stack = [];
    const headings = [];
    const suffix = new Map();
    const byId = new Map();
    for (const {line, clean} of prose(text.replace(/^\ufeff/, ''))) {
      const match = /^ {0,3}(#{1,6})(?:[ \t]+(.*)|$)/.exec(clean);
      if (!match) continue;
      if (headings.length >= 2500) throw new Error('Use up to 2,500 headings in each draft.');
      const level = match[1].length;
      const title = (match[2] || '').trim().replace(/(?:^|[ \t])#+$/, '').trimEnd();
      const custom = /(?:^|\s)\{:?\s*#([^\s{}]+)\s*\}$/.exec(title);
      const stem = slug(custom ? title.slice(0, custom.index) : title);
      while (stack.length && stack.at(-1).level >= level) stack.pop();
      const parent = stack.at(-1);
      const children = (parent?.node || root).children;
      if (!children.has(stem)) children.set(stem, {children: new Map()});
      const node = children.get(stem);

      // Explicit IDs don't advance the counter, but can shadow generated IDs.
      let id = custom ? custom[1] : stem;
      if (!custom) {
        while (suffix.has(id)) {
          const next = suffix.get(stem) + 1;
          suffix.set(stem, next);
          id = stem + '-' + next;
        }
        suffix.set(id, 0);
      }
      const heading = {line, path: [...(parent?.heading.path || []), title], id, stem};
      const empty = !stem || parent?.empty;
      const entry = {heading, node, level, empty, custom: !!custom};
      node[side] = side in node ? null : entry; // null means a repeated path
      byId.set(id, byId.has(id) ? null : entry);
      stack.push(entry);
      headings.push(heading);
    }
    return {headings, byId};
  }

  // Pair equal-length backtick runs without searching the same tail repeatedly.
  function hideCode(line) {
    if (!line.includes('`')) return line;
    const runs = [...line.matchAll(/`+/g)];
    const next = new Map();
    for (let i = runs.length - 1; i >= 0; i--) {
      const length = runs[i][0].length;
      runs[i].close = next.get(length);
      next.set(length, i);
    }
    const pieces = [];
    let start = 0;
    for (let i = 0; i < runs.length; i++) {
      const run = runs[i];
      if (run.close === undefined) continue;
      i = run.close;
      const end = runs[i].index + runs[i][0].length;
      pieces.push(line.slice(start, run.index), ' '.repeat(end - run.index));
      start = end;
    }
    return pieces.join('') + line.slice(start);
  }

  function* occurrences(links) {
    for (const {line, clean, raw} of prose(links)) {
      const bare = raw.trim();
      if (raw === clean && bare.includes('#') && /^[^\s<>\[\]()\\`]+$/.test(bare)) {
        yield {line, start: raw.indexOf(bare), text: bare, destination: bare, offset: 0};
        continue;
      }
      const masked = hideCode(clean).replace(tag, blank);
      for (const match of masked.matchAll(inline)) {
        const start = match.index;
        if (raw[start - 1] === '\\') continue;
        const text = raw.slice(start, start + match[0].length);
        const offset = match[1].length + Number(!!match[4]);
        const destination = match[4] || match[5];
        if (match[2] || !text.startsWith(destination, offset)) {
          yield null; // image or hidden markup
        } else {
          yield {line, start, text, destination, offset};
        }
      }
    }
  }

  function fragment(destination) {
    if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(destination.trimStart()) ||
        /[\p{Cc}\\]/u.test(destination)) return null;
    const hash = destination.indexOf('#');
    if (hash < 0) return null;
    try {
      const id = decodeURIComponent(destination.slice(hash + 1));
      return !id || /[\s#\p{Cc}]/u.test(id) ? null : id;
    } catch {
      return null; // malformed percent escape or UTF-8
    }
  }

  function assess(old, current, afterIds) {
    if (old === null || current === null) return 'ambiguous';
    if (!old) return current ? 'fixed' : 'existing';
    if (!current) return 'missing';
    if (old.node.before !== old || current.node.after !== current ||
        old.empty || current.empty) return 'ambiguous';
    const a = old.heading, b = current.heading;
    const samePath = h => a.path.length === h.path.length &&
      a.path.every((part, i) => part === h.path[i]);
    if (samePath(b)) return 'unchanged';

    // Match the original exact path once in each draft. Also require the
    // landing's exact leaf title: a literal "Setup-1" is not a second "Setup".
    const restored = old.node.after;
    if (old.custom || current.custom || !restored || restored.custom ||
        afterIds.get(restored.heading.id) !== restored ||
        a.stem !== b.stem || a.path.at(-1) !== b.path.at(-1) ||
        !samePath(restored.heading)) return 'ambiguous';
    return 'retargeted';
  }

  function compare(before, after, links) {
    // Bound work for live updates. Reject over-limit input, never truncate it.
    if (Math.max(before.length, after.length, links.length) > 100000) {
      throw new Error('Use up to 100,000 characters in each editor.');
    }
    const root = {children: new Map()};
    const left = outline(before, root, 'before');
    const right = outline(after, root, 'after');
    const results = [];
    let skipped = 0;
    for (const link of occurrences(links)) {
      if (results.length + skipped >= 500) throw new Error('Use up to 500 links per comparison.');
      const id = link && fragment(link.destination);
      if (!id) {
        skipped++;
        continue;
      }
      const {line, start, text, destination, offset} = link;
      const old = left.byId.get(id);
      const current = right.byId.get(id);
      const status = assess(old, current, right.byId);
      const suggested = status === 'retargeted' ? old.node.after.heading : null;
      const replacement = suggested
        ? text.slice(0, offset + destination.indexOf('#') + 1) +
          encodeURIComponent(suggested.id) + text.slice(offset + destination.length)
        : null;
      results.push({line, start, text, destination, before: old?.heading || null,
        after: current?.heading || null, suggested, replacement, status});
    }
    return {before: left.headings, after: right.headings, results, skipped};
  }

  return {compare};
})();

if (typeof module !== 'undefined') module.exports = InkAnchor;
