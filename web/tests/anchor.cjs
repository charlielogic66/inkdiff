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
