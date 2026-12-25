// Run from the checkout with node --test web/tests/anchor.cjs.
const test = require('node:test');
const assert = require('node:assert/strict');
const {compare} = require('../anchor.js');

const before = '## Linux\n### Setup\n\n## macOS\n### Setup';
const after = '## Windows\n### Setup\n\n' + before;
const link = '[macOS setup](guide.md#setup-1)';

test('a surviving ID lands in Linux, while macOS now has a different ID', () => {
  const report = compare(before, after, link);
  assert.deepEqual(report.results, [{
    line: 1, start: 0, text: link, destination: 'guide.md#setup-1',
    before: {line: 5, path: ['macOS', 'Setup'], id: 'setup-1', stem: 'setup'},
    after: {line: 5, path: ['Linux', 'Setup'], id: 'setup-1', stem: 'setup'},
    suggested: {line: 8, path: ['macOS', 'Setup'], id: 'setup-2', stem: 'setup'},
    replacement: '[macOS setup](guide.md#setup-2)', status: 'retargeted'
  }]);
  const patched = report.results[0].replacement;
  assert.equal(compare(after, after, patched).results[0].status, 'unchanged');
});

test('multiple uses, Unicode source offsets, queries, titles and bare fragments', () => {
  const first = '[Linux](  guide.md?x=1#setup "help" )';
  const second = '[macOS](<../user guide.md?rev=2#setup-1>)';
  const prefix = '→ 🖥 ' + first + ' and ';
  const {results} = compare(before, after, 'Use\r\n' + prefix + second + '\r  #setup-1');
  assert.deepEqual(results.map(r => [r.line, r.start, r.replacement]), [
    [2, 5, '[Linux](  guide.md?x=1#setup-1 "help" )'],
    [2, prefix.length, '[macOS](<../user guide.md?rev=2#setup-2>)'],
    [3, 2, '#setup-2']
  ]);
  assert.equal(compare(after, before, '#setup-1').results[0].replacement, '#setup');
});

test('ATX paths, closing hashes, punctuation, Unicode and slug collisions', () => {
  const md = '\ufeff# Café!\n   ### Guide ###\n## Guide-1\n## guide\n# _New_ [Call](url)\n# 产品';
  const {before: rows} = compare(md, '', '');
  assert.deepEqual(rows.map(h => h.id),
    ['café', 'guide', 'guide-1', 'guide-2', 'new-call', '产品']);
  assert.deepEqual(rows[1].path, ['Café!', 'Guide']);
  assert.deepEqual(rows[2].path, ['Café!', 'Guide-1']);
  const {results} = compare(before.replaceAll('Setup', 'Café'), after.replaceAll('Setup', 'Café'),
    'Caf%C3%A9.md#caf%C3%A9-1\n#CAFÉ-1\n#caf%25C3%25A9-1');
  assert.equal(results[0].replacement, 'Caf%C3%A9.md#caf%C3%A9-2');
  assert.deepEqual(results.map(r => r.status), ['retargeted', 'existing', 'existing']);
});

test('ordinary missing and fixed anchors, body edits and line shifts', () => {
  const {results} = compare('# Old\n## Safe\n# Same\nProse', 'Intro\n# New\n# Same\nEdit',
    '#safe\n#never\n#new\n#same');
  assert.deepEqual(results.map(r => r.status), ['missing', 'existing', 'fixed', 'unchanged']);
  assert.equal(results[0].after, null);
  assert.equal(results[2].before, null);
  assert.ok(results.every(r => r.suggested === null && r.replacement === null));
});

test('never guess when duplicate, custom or coincidental anchors obscure identity', () => {
  for (const [a, b] of [
    [before, after + '\n## **macOS**\n### Setup'], // duplicate restoration
    [before, after + '\n## Linux\n### Setup'],     // duplicate landing
    [before + '\n## macOS\n### Setup', after],    // duplicate origin
    [before, after.replace('macOS', 'Mac')],
    [before, after.replace('macOS', '**macOS**')],
    [before, after.replace('Linux\n### Setup', 'Linux\n### Setup!')],
    [before, '## Other\n### Setup-1\n' + before],
    [before, after + '\n# Custom {#setup-2}'],
    [before, after + '\n# Custom {: #setup-1 }'],
    [before, after + ' {#setup-2}']
  ]) {
    const [row] = compare(a, b, link).results;
    assert.equal(row.status, 'ambiguous', b);
    assert.equal(row.suggested, null);
    assert.equal(row.replacement, null);
  }
});

test('fences, inline code, escaped links, HTML and indentation are inert', () => {
  const block = '    # Example\n~~~ md\n# Demo\n~~~~\n<!--\n# Demo\n-->\n' +
    '<script>\n# Example\n</script>\n# Visible\n```\n# Hidden';
  const links = '`' + link + '`\n``a ` ' + link + '``\n\\' + link +
    '\n<pre>' + link + '</pre>\n<!-- ignore --> ' + link + '\n~~~\n' + link;
  const report = compare(block, block, links);
  assert.deepEqual(report.before.map(h => [h.line, h.id]), [[11, 'visible']]);
  assert.deepEqual(report.results.map(r => [r.line, r.start, r.text]), [[5, 16, link]]);
});

test('skip external links, images, invalid escapes and missing fragments', () => {
  const links = [
    '[a](https://example.org#setup)', '//cdn/site#setup', '[x](javascript:x#setup)',
    '![image](picture#setup)', '[file](guide.md)', 'guide.md#', '#%ED%A0%80', '#%ZZ',
    '[remote](< https://example.org#setup>)', 'ordinary prose', '#setup'
  ];
  const report = compare(before, after, links.join('\n'));
  assert.equal(report.skipped, 9);
  assert.deepEqual(report.results.map(r => r.line), [11]);
});

test('reject oversized inputs without partial results', () => {
  assert.throws(() => compare('a'.repeat(100001), '', ''), /100,000/);
  assert.throws(() => compare('', '# a\n'.repeat(2501), ''), /2,500/);
  assert.throws(() => compare('', '', '#a\n'.repeat(501)), /500/);
  const large = '# ' + 'a'.repeat(80000) + '\n' + '## Z\n'.repeat(2499);
  const bad = '[label](' + ' '.repeat(90000) + ')';
  assert.equal(compare(large, large, bad).results.length, 0);
});

const {LinksDraft} = require('../anchor.js');
function change(draft, index = 0) {
  const row = draft.compare(before, after).results[index];
  return draft.change(before, after, index, row);
}

test('verify using the original ID even when the replacement already existed', () => {
  const draft = new LinksDraft('[Linux](guide.md#setup)');
  const applied = change(draft);
  assert.equal(draft.text, '[Linux](guide.md#setup)');
  assert.equal(applied.text, '[Linux](guide.md#setup-1)');
  const row = applied.compare(before, after).results[0];
  assert.equal(row.status, 'verified');
  assert.deepEqual(row.after.path, ['Linux', 'Setup']);
  assert.deepEqual(row.before.path, row.after.path);
  assert.equal(row.replacement, null);
  assert.equal(change(applied).text, draft.text);
});

test('apply and undo only the selected occurrence, including identical links on one line', () => {
  const item = '[#setup](<guide.md?try=1#setup> "Try setup")';
  const updated = item.replace('?try=1#setup', '?try=1#setup-1');
  const draft = new LinksDraft('Use 🦇 ' + item + ' or ' + item + '\n' + link);
  let result = change(draft, 1);
  assert.equal(result.text, 'Use 🦇 ' + item + ' or ' + updated + '\n' + link);
  result = change(change(result, 2), 0);
  assert.deepEqual(result.compare(before, after).results.map(row => row.status),
    ['verified', 'verified', 'verified']);
  assert.equal(change(change(change(result, 1), 0), 2).text, draft.text);
});

test('edits outside the link survive undo, edits inside revoke it, and stale clicks are refused', () => {
  const draft = new LinksDraft('Intro\r\n' + link);
  const preview = draft.compare(before, after).results[0];
  const updated = change(draft);
  const prepended = updated.edit('Added\n' + updated.text);
  const appended = prepended.edit(prepended.text + ' in English.');
  assert.equal(change(appended).text, 'Added\nIntro\n' + link + ' in English.');
  const edited = appended.edit(appended.text.replace('#setup-2', '#macos'));
  assert.equal(edited.fixes.size, 0);
  assert.equal(edited.compare(before, after).results[0].status, 'unchanged');
  assert.throws(() => edited.change(before, after, 0, preview), /changed/);
  assert.throws(() => change(edited), /changed/);
});

test('never approve a lost or ambiguous heading after the target changes', () => {
  const applied = change(new LinksDraft(link));
  for (const changed of [before, after.replace('macOS', 'New'), after + '\n## macOS\n### Setup']) {
    const row = applied.compare(before, changed).results[0];
    assert.equal(row.status, 'stale');
    assert.equal(row.suggested, null);
    assert.equal(applied.change(before, changed, 0, row).text, link);
  }
  assert.equal(applied.compare(before, after + '\nBody text').results[0].status, 'verified');
  const ambiguous = new LinksDraft(link);
  const extra = after + '\n## macOS\n### Setup';
  assert.throws(() => ambiguous.change(before, extra, 0, ambiguous.compare(before, extra).results[0]));
});

test('a fix exceeding the input limit leaves the original draft intact', () => {
  const draft = new LinksDraft('a'.repeat(99993) + '\n#setup');
  assert.throws(() => change(draft), /100,000/);
  assert.equal(draft.fixes.size, 0);
  assert.ok(draft.text.endsWith('\n#setup'));
});

test('edited prose pairs a unique unchanged token only, never an applicable correction', () => {
  const changed = new LinksDraft('Read ' + link + ' before installing.');
  const row = changed.compare(before, after, link).results[0];
  assert.equal(row.status, 'review');
  assert.equal(row.suggested.id, 'setup-2');
  assert.equal(row.replacement, null);
  assert.throws(() => changed.change(before, after, 0, row, link));
  for (const prior of [link + '\n' + link, link.replace('macOS', 'Mac'), link.replace('md#', 'md?x#')]) {
    assert.equal(changed.compare(before, after, prior).results[0].status, 'unmatched');
  }
  const repeated = new LinksDraft('See ' + link + ' and ' + link);
  assert.deepEqual(repeated.compare(before, after, link).results.map(row => row.status), ['unmatched', 'unmatched']);
  const fromCode = new LinksDraft(link).compare(before, after, '~~~\n' + link + '\n~~~');
  assert.equal(fromCode.results[0].status, 'unmatched');
});

test('removing either of two indistinguishable link copies cannot transfer undo to the other one', () => {
  const updated = link.replace('#setup-1', '#setup-2');
  const draft = change(new LinksDraft(link + ' ' + updated));
  assert.equal(draft.fixes.size, 1);
  assert.equal(draft.edit(updated).fixes.size, 0);
});

test('one correction leaves its same-line neighbor eligible and earlier edits invalidate verification', () => {
  const earlier = link + ' and [Linux](guide.md#setup)';
  const draft = new LinksDraft('Intro\n' + earlier);
  const rows = draft.compare(before, after, earlier).results;
  const applied = draft.change(before, after, 0, rows[0], earlier);
  assert.deepEqual(applied.compare(before, after, earlier).results.map(row => row.status), ['verified', 'retargeted']);
  assert.deepEqual(applied.compare(before, after, 'See ' + earlier).results.map(row => row.status), ['stale', 'review']);
});
