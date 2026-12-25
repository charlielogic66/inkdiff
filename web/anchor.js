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

  function compare(before, after, links, fixes = null) {
    // Bound work for live updates. Reject over-limit input, never truncate it.
    if (Math.max(before.length, after.length, links.length) > 100000) {
      throw new Error('Use up to 100,000 characters in each editor.');
    }
    const root = {children: new Map()};
    const left = outline(before, root, 'before');
    const right = outline(after, root, 'after');
    const results = [];
    const starts = [0];
    if (fixes) {
      for (let i = 0; i < links.length; i++) {
        if (links[i] === '\n') starts.push(i + 1);
      }
    }
    let skipped = 0;
    for (const link of occurrences(links)) {
      if (results.length + skipped >= 500) throw new Error('Use up to 500 links per comparison.');
      const id = link && fragment(link.destination);
      if (!id) {
        skipped++;
        continue;
      }
      const {line, start, text, destination, offset} = link;
      const position = fixes ? starts[line - 1] + start : null;
      const fix = fixes?.get(position);
      // Keep the old fragment on the left. Looking up the new ID in both
      // drafts can turn a successful correction into a second false warning.
      const old = left.byId.get(fix ? fix.originalId : id);
      const current = right.byId.get(id);
      let status = assess(old, current, right.byId);
      if (fix) {
        const verified = fix.updated === text && status === 'unchanged' &&
          !old.custom && !current.custom && old.heading.path.length === fix.path.length &&
          old.heading.path.every((part, i) => part === fix.path[i]);
        status = verified ? 'verified' : 'stale';
      }
      const suggested = status === 'retargeted' ? old.node.after.heading : null;
      const replacement = suggested
        ? text.slice(0, offset + destination.indexOf('#') + 1) +
          encodeURIComponent(suggested.id) + text.slice(offset + destination.length)
        : null;
      results.push({line, start, text, destination, before: old?.heading || null,
        after: current?.heading || null, suggested, replacement, status,
        ...(fixes ? {position, fix} : {})});
    }
    return {before: left.headings, after: right.headings, results, skipped};
  }

  function counts(items) {
    const tally = new Map();
    for (const item of items) tally.set(item, (tally.get(item) || 0) + 1);
    return tally;
  }

  // Optional earlier referring text. Only a literal plain inline link that
  // occurs once on each side can survive an edit to its surrounding prose.
  function sourceChecks(rows, earlier, incoming) {
    const compareSource = text => {
      const lines = text.split('\n');
      const uses = compare('', '', text).results;
      return {
        lines, uses, tokens: counts(uses.map(row => row.text)),
        occurrences: counts(uses.map(row => lines[row.line - 1]))
      };
    };
    const base = compareSource(earlier);
    const head = compareSource(incoming);
    for (const [i, row] of rows.entries()) {
      if (row.status !== 'retargeted' && row.status !== 'verified') continue;
      const line = head.lines[row.line - 1];
      const token = row.fix?.original || row.text;
      const aligned = head.uses[i]?.text === token && head.uses[i].line === row.line;
      if (aligned && base.occurrences.get(line) === head.occurrences.get(line)) continue;
      const plain = /^\[[^\[\]\\]*\]\([^\s<>()\\]+\)$/.test(token);
      if (row.fix) row.status = 'stale';
      else if (aligned && plain && base.tokens.get(token) === 1 && head.tokens.get(token) === 1) {
        row.status = 'review';
      } else {
        row.status = 'unmatched';
        row.suggested = null;
      }
      row.replacement = null;
    }
  }

  class LinksDraft {
    constructor(text) {
      this.text = text.replace(/\r\n?/g, '\n');
      this.fixes = new Map();
    }

    compare(before, after, earlier = null) {
      const report = compare(before, after, this.text, this.fixes);
      if (earlier !== null) {
        // Compare the incoming prose before our own substitutions. Otherwise
        // repairing one link could disqualify its neighbor on the same line.
        const pieces = [];
        let start = 0;
        for (const [position, fix] of [...this.fixes].sort(([a], [b]) => a - b)) {
          pieces.push(this.text.slice(start, position), fix.original);
          start = position + fix.updated.length;
        }
        pieces.push(this.text.slice(start));
        sourceChecks(report.results, earlier, pieces.join(''));
      }
      return report;
    }

    // Preserve precise offsets across edits outside a corrected occurrence.
    // If an edit touches it, retire its undo record instead of overwriting
    // the user's new text. Never relocate an undo by searching for a label.
    edit(text, start, end) {
      text = text.replace(/\r\n?/g, '\n');
      if (start === undefined) {
        if (text === this.text) return this;
        const limit = Math.min(text.length, this.text.length);
        let prefix = 0, suffix = 0;
        while (prefix < limit && text[prefix] === this.text[prefix]) prefix++;
        while (suffix < limit && text.at(-1 - suffix) === this.text.at(-1 - suffix)) suffix++;
        // A repeated run can belong to either side of a deletion. Keep only
        // the part guaranteed to be unchanged under both interpretations.
        start = Math.min(prefix, limit - suffix);
        end = this.text.length - Math.min(suffix, limit - prefix);
      }
      const next = new LinksDraft(text);
      const shift = next.text.length - this.text.length;
      for (const [position, fix] of this.fixes) {
        if (position + fix.updated.length <= start) next.fixes.set(position, fix);
        else if (position >= end) next.fixes.set(position + shift, fix);
      }
      return next;
    }

    // Both operations return a new draft. Failure leaves the editor untouched.
    change(before, after, index, selected, earlier = null) {
      const report = this.compare(before, after, earlier);
      const link = report.results[index];
      if (!link || link.text !== selected.text || link.position !== selected.position ||
          link.fix !== selected.fix || link.replacement !== selected.replacement ||
          (!link.fix && link.status !== 'retargeted')) {
        throw new Error('This link changed. Review it again before editing.');
      }
      const {position, text, fix} = link;
      const updated = fix ? fix.original : link.replacement;
      const end = position + text.length;
      if (this.text.slice(position, end) !== text || (fix && text !== fix.updated)) {
        throw new Error('The selected text changed. No edit was made.');
      }
      const next = this.edit(this.text.slice(0, position) + updated + this.text.slice(end), position, end);
      if (!fix) {
        next.fixes.set(position, {
          original: text, updated, originalId: link.before.id, path: link.before.path
        });
      }
      const checked = next.compare(before, after, earlier).results;
      if (checked.length !== report.results.length || checked[index]?.text !== updated ||
          checked[index]?.position !== position || (!fix && checked[index].status !== 'verified')) {
        throw new Error('The change could not be verified. No edit was made.');
      }
      return next;
    }
  }

  return {compare, LinksDraft};
})();

if (typeof module !== 'undefined') module.exports = InkAnchor;
