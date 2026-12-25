// With playwright-core on NODE_PATH, run node --test web/tests/browser.cjs.
// Optionally set CHROME_PATH to a local Chromium executable.
const test = require('node:test');
const assert = require('node:assert/strict');
const {resolve} = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright-core');

const url = pathToFileURL(resolve(__dirname, '..', 'index.html')).href;
const errors = [];
let browser;

test.before(async () => {
  browser = await chromium.launch({executablePath: process.env.CHROME_PATH});
});

test.after(async () => {
  await browser?.close();
  assert.deepEqual(errors, []);
});

async function open(t) {
  const page = await browser.newPage({offline: true});
  t.after(() => page.close());
  page.setDefaultTimeout(3500);
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(msg.text());
  });
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', req => {
    if (!req.url().startsWith('file:')) errors.push(req.url());
  });
  // Never overwrite the developer's clipboard.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: {writeText: async text => { window.copied = text; }}
    });
  });
  await page.goto(url);
  return page;
}

test('the example traces both destinations, jumps to the fix and copies Markdown', async t => {
  const page = await open(t);
  assert.equal(await page.textContent('#state'), 'Retargeted');
  assert.equal(await page.textContent('#destination'), 'guide.md#setup-1');
  assert.deepEqual(await page.locator('#original span').allTextContents(), ['macOS', 'Setup']);
  assert.deepEqual(await page.locator('#current span').allTextContents(), ['Linux', 'Setup']);
  assert.equal(await page.textContent('#diff'), 'guide.md#setup-2');
  assert.equal(await page.textContent('.old.row em'), '#setup-1');
  assert.equal(await page.textContent('.now.row em'), '#setup-1');
  assert.equal(await page.textContent('.new.row em'), '#setup-2');

  await page.click('#fix-line');
  assert.equal(await page.evaluate(() => document.activeElement.id), 'after');
  assert.equal(await page.evaluate(() => window.getSelection().toString()), '### Setup');
  await page.click('#copy-link');
  assert.equal(await page.evaluate(() => window.copied), '[macOS setup](guide.md#setup-2)');
  await page.click('#copy-review');
  assert.match(await page.evaluate(() => window.copied), /macOS > Setup.*\n.*Linux > Setup.*\n.*guide.md#setup-2/);
  await page.evaluate(() => { navigator.clipboard.writeText = () => Promise.reject(); });
  await page.click('#copy-link');
  await page.waitForSelector('#copy-text');
  assert.equal(await page.inputValue('#copy-text'), '[macOS setup](guide.md#setup-2)');
});

test('examples distinguish broken, ambiguous and stable links, and support link selection', async t => {
  const page = await open(t);
  for (const [name, label] of [['missing', 'Broken link'], ['ambiguous', 'Needs review'], ['stable', 'Same destination']]) {
    await page.selectOption('#example', name);
    assert.equal(await page.textContent('#state'), label);
    assert.equal(await page.isVisible('#copy-link'), false);
  }
  await page.selectOption('#example', 'mixed');
  assert.ok(await page.locator('#links').evaluate(element => element.scrollHeight <= element.clientHeight));
  assert.equal(await page.textContent('#counter'), '1 / 4');
  await page.click('#next');
  assert.equal(await page.textContent('#diff'), 'guide.md#setup-1');
  await page.selectOption('#pick', '2');
  assert.equal(await page.textContent('#state'), 'Same destination');
  await page.click('#next');
  assert.equal(await page.textContent('#state'), 'Already broken');
  await page.click('#next');
  assert.equal(await page.textContent('#counter'), '1 / 4');
  await page.click('#prev');
  assert.equal(await page.textContent('#counter'), '4 / 4');
});

test('moving among links reveals the active rows outside the initial editor view', async t => {
  const page = await open(t);
  const lines = Array.from({length: 50}, (_, n) => '## Row ' + n);
  await page.fill('#before', lines.join('\n'));
  await page.fill('#after', lines.join('\n'));
  await page.fill('#links', lines.map((_, n) => '#row-' + n).join('\n'));
  await page.selectOption('#pick', '49');
  await page.waitForSelector('.row.now em');
  assert.equal(await page.textContent('.row.now em'), '#row-49');
  assert.equal(await page.textContent('.row.focused strong'), '#row-49');
  await page.click('#next');
  assert.equal(await page.textContent('.row.old em'), '#row-0');
  assert.equal(await page.textContent('.row.focused strong'), '#row-0');
});

test('edits and UTF-8 file inputs run locally, including inert HTML and skipped destinations', async t => {
  const page = await open(t);
  async function upload(field, buffer) {
    const [chooser] = await Promise.all([
      page.waitForEvent('filechooser'), page.click('[data-input="' + field + '"]')
    ]);
    await chooser.setFiles({name: 'manual.md', mimeType: 'text/markdown', buffer});
  }
  await page.click('#custom');
  assert.equal(await page.inputValue('#before'), '');
  const original = '## 中国\n### Café\n## France\n### Café';
  await upload('before', Buffer.from(original));
  await upload('after', Buffer.from('## Canada\n### Café\n' + original));
  await upload('links', Buffer.from('[Paris](guide.md?x=1#caf%C3%A9-1)'));
  await page.waitForSelector('#diff');
  assert.equal(await page.textContent('#diff'), 'guide.md?x=1#caf%C3%A9-2');
  await upload('before', Buffer.from([0xff]));
  await page.waitForSelector('#file-error:has-text("UTF-8")');
  assert.equal(await page.inputValue('#before'), original);
  await page.fill('#after', original + '\n<img src="https://example.org/pixel">');
  assert.equal(await page.textContent('#state'), 'Same destination');
  await page.fill('#links', '[external](https://example.org/#test)');
  assert.equal(await page.isVisible('#finding'), false);
  assert.match(await page.textContent('#skipped'), /1 external/);
  await page.fill('#links', '#abc\n'.repeat(501));
  assert.match(await page.textContent('#empty h3'), /500 links/);
  await page.fill('#links', '#caf%C3%A9');
  assert.equal(await page.textContent('#state'), 'Same destination');
  await page.click('#reset');
  await page.selectOption('#example', 'custom');
  assert.equal(await page.inputValue('#links'), '#caf%C3%A9');
  assert.equal(await page.locator('img').count(), 0);
});

test('all editors stay visible and fit the viewport on mobile, tablet and desktop', async t => {
  const page = await open(t);
  for (const width of [320, 390, 670, 671, 768, 900, 901, 1024, 1440]) {
    await page.setViewportSize({width, height: 850});
    for (const example of ['insert', 'mixed', 'custom']) {
      await page.selectOption('#example', example);
      const layout = await page.evaluate(() => {
        const links = document.querySelector('#links').getBoundingClientRect();
        const bounds = document.querySelector('.editors').getBoundingClientRect();
        return {
          width: document.documentElement.scrollWidth,
          inputFits: links.height > 65 && links.bottom <= bounds.bottom + 1
        };
      });
      assert.deepEqual(layout, {width, inputFits: true}, width + ' ' + example);
    }
  }
});
