'use strict';

(() => {
  const $ = selector => document.querySelector(selector);
  const fields = ['before', 'after', 'links'];
  const original = '## Linux\n### Setup\nRun install.sh.\n\n## macOS\n### Setup\nOpen Installer.pkg.';
  const revised = '## Windows\n### Setup\nRun setup.exe.\n\n' + original;
  const mac = '[macOS setup](guide.md#setup-1)';
  const examples = {
    insert: [original, revised, mac],
    prose: [original, revised, 'Before downloading, see ' + mac + ' for prerequisites.', mac],
    missing: [original, original.replace('### Setup\nOpen Installer.pkg.', '### First run\nOpen Installer.pkg.'), mac],
    mixed: [original, revised, [mac, '[Linux setup](guide.md#setup)', '[macOS](guide.md#macos)', '[Help](guide.md#help)'].join('\n')],
    ambiguous: [original, revised + '\n\n## macOS\n### Setup\nUse the package manager.', mac],
    stable: [original, original.replace('Open Installer.pkg.', 'Double-click Installer.pkg.'), mac],
    custom: ['', '', '']
  };

  const labels = {
    retargeted: ['Retargeted', 'turn', ''],
    review: ['Review only', 'warn', 'The surrounding text changed. Check whether the writer still intended the original section.'],
    unmatched: ['Needs review', 'warn', 'The earlier text has no unique, unchanged inline match. Check the intended destination manually.'],
    verified: ['Fix verified', 'check', 'The new link reaches the original heading path.'],
    stale: ['Recheck fix', 'warn', 'The drafts changed. Inkdiff can no longer verify this correction. Undo it or check the link manually.'],
    missing: ['Broken link', 'warn', 'This heading ID disappeared in the revised draft. Check whether the section was removed or renamed.'],
    existing: ['Already broken', 'warn', 'Neither draft has this heading ID. Check the spelling of the fragment and the target file.'],
    fixed: ['Now resolves', 'check', 'Only the revised draft has this heading ID. Check that this is the section you intended.'],
    unchanged: ['Same destination', 'check', 'The link still points to the same heading path. Body text may have changed.'],
    ambiguous: ['Needs review', 'warn', 'There is no unique, reliable match for the original section. Compare the heading paths before editing the link.']
  };

  let selected = 0;
  let comparison;
  let finding;
  let pending = '';
  // Examples and the user's drafts have independent, in-memory histories.
  const sessions = new Map();
  let session;
  const example = $('#example');
  const introduction = $('.intro p').textContent;
  const inputs = Object.fromEntries(fields.map(id => [id, $('#' + id)]));

  // Keep the native textarea responsible for input, selection and scrolling.
  // Only the visible rows are repeated in the non-interactive colored layer.
  class Editor {
    constructor(id) {
      this.id = id;
      this.input = inputs[id];
      this.frame = this.input.parentElement;
      this.mirror = this.frame.querySelector('.mirror');
      this.input.addEventListener('scroll', () => this.paint());
      new ResizeObserver(() => this.paint()).observe(this.frame);
    }

    update() {
      this.lines = this.input.value.split('\n');
      if (this.id === 'links') this.frame.parentElement.classList.toggle('multiple', this.lines.length > 2);
      this.headings = new Map(comparison?.[this.id]?.map(heading => [heading.line, heading]));
      this.marks = new Map();
      if (finding) {
        const verified = finding.status === 'verified';
        if (this.id === 'links') this.marks.set(finding.line, verified ? 'new' : 'focused');
        if (this.id === 'before' && finding.before) this.marks.set(finding.before.line, 'old');
        if (this.id === 'after') {
          if (finding.after) this.marks.set(finding.after.line, verified ? 'new' : 'now');
          if (finding.suggested) this.marks.set(finding.suggested.line, 'new');
        }
      }
      this.paint();
    }

    metrics() {
      const style = getComputedStyle(this.input);
      return {height: parseFloat(style.lineHeight), pad: parseFloat(style.paddingTop)};
    }

    reveal(line) {
      const {height, pad} = this.metrics();
      const top = pad + (line - 1) * height;
      const view = this.input;
      if (top < view.scrollTop || top + height > view.scrollTop + view.clientHeight) {
        view.scrollTop = top - view.clientHeight / 2;
        this.paint();
      }
    }

    paint() {
      if (!this.lines) return;
      const {height} = this.metrics();
      const wide = this.frame.clientWidth - 100;
      const first = Math.floor(this.input.scrollTop / height);
      const end = Math.min(this.lines.length, first + Math.ceil(this.input.clientHeight / height) + 1);
      this.mirror.style.transform = 'translateY(' + (first * height - this.input.scrollTop) + 'px)';
      const rows = document.createDocumentFragment();
      for (let i = first; i < end; i++) {
        const row = document.createElement('div');
        row.className = 'row ' + (this.marks.get(i + 1) || '');
        const number = document.createElement('b');
        number.textContent = i + 1;
        const clip = document.createElement('div');
        const text = document.createElement('span');
        text.style.transform = 'translateX(' + (-this.input.scrollLeft) + 'px)';
        const value = this.lines[i];
        const heading = this.headings.get(i + 1);
        if (heading) {
          row.classList.add('heading');
          const hashes = document.createElement('i');
          hashes.textContent = value.match(/^ *#+/)?.[0] || '';
          text.append(hashes, value.slice(hashes.textContent.length));
        } else if (this.id === 'links' && finding?.line === i + 1) {
          const highlight = document.createElement('strong');
          highlight.textContent = finding.destination;
          const offset = finding.text.startsWith('[') ? finding.text.indexOf('](') + 2 : 0;
          const start = value.indexOf(finding.destination, finding.start + offset);
          text.append(value.slice(0, start), highlight, value.slice(start + finding.destination.length));
        } else {
          text.textContent = value;
        }
        clip.append(text);
        row.append(number, clip);
        // Show generated IDs next to related headings where there's space.
        const stem = finding?.before?.stem || finding?.after?.stem;
        if (stem && heading?.stem === stem && this.input.scrollLeft === 0 &&
            (value.length + heading.id.length) * 10 < wide && !value.includes('\t')) {
          const id = document.createElement('em');
          id.textContent = '#' + heading.id;
          row.append(id);
        }
        rows.append(row);
      }
      this.mirror.replaceChildren(rows);
      this.frame.classList.add('ready');
    }
  }

  const editors = Object.fromEntries(fields.map(id => [id, new Editor(id)]));

  function showPath(selector, heading) {
    const path = $(selector);
    path.replaceChildren();
    if (!heading) {
      path.textContent = finding.status === 'ambiguous' ? 'Ambiguous target' : 'No matching heading';
      return;
    }
    for (const title of heading.path) {
      if (path.childElementCount) path.append($('.select svg').cloneNode(true));
      const piece = document.createElement('span');
      piece.textContent = title || '(untitled)';
      path.append(piece);
    }
  }

  function jump(selector, heading, field) {
    const button = $(selector);
    button.hidden = !heading;
    if (!heading) return;
    button.textContent = 'L' + heading.line;
    button.title = 'Show line ' + heading.line + ' in the ' + field + ' draft';
    button.setAttribute('aria-label', button.title);
    button.onclick = () => {
      const editor = editors[field];
      const offset = editor.lines.slice(0, heading.line - 1).reduce((n, text) => n + text.length + 1, 0);
      editor.input.focus({preventScroll: true});
      editor.input.setSelectionRange(offset, offset + editor.lines[heading.line - 1].length);
      editor.reveal(heading.line);
      editor.input.scrollIntoView({block: 'nearest'});
    };
  }

  function display() {
    const count = comparison?.results.length || 0;
    finding = comparison?.results[selected];
    for (const editor of Object.values(editors)) editor.update();
    $('#manual').hidden = true;
    $('#manual textarea').value = '';
    $('#change-error').textContent = '';
    const verifiedCount = comparison?.results.filter(row => row.status === 'verified').length || 0;
    const pendingCount = comparison?.results.filter(row =>
      !['unchanged', 'verified', 'fixed'].includes(row.status)).length || 0;
    $('#export').hidden = !session.links.text || (!session.editedLinks && !session.links.fixes.size);
    $('#progress').textContent = session.links.fixes.size
      ? verifiedCount + (verifiedCount === 1 ? ' fix verified' : ' fixes verified') +
        (pendingCount ? ' · ' + pendingCount + ' to review' : '')
      : 'Incoming links draft';
    $('#single').hidden = count > 1;
    $('#single').textContent = count === 1 ? '1 link' : '0 links';
    $('.pager').hidden = count <= 1;
    $('#pick').value = String(selected);
    $('#counter').textContent = (selected + 1) + ' / ' + count;
    $('#empty').hidden = !!finding;
    $('#finding').hidden = !finding;
    const skipped = comparison?.skipped || 0;
    $('#skipped').textContent = skipped ? 'Skipped ' + skipped + ' external or unsupported ' +
      (skipped === 1 ? 'destination.' : 'destinations.') : '';
    $('#jump').textContent = 'See link review ↑';
    if (!finding) {
      const title = pending || 'Add a local link';
      $('#empty h3').textContent = title;
      $('#empty p').textContent = pending
        ? 'Edit the drafts and incoming links to update this review.'
        : 'Paste a link like [Setup](guide.md#setup) or a fragment like #setup in Incoming links.';
      $('#live').textContent = title;
      return;
    }

    const {status, before, after, suggested, destination, fix} = finding;
    const [state, icon, message] = labels[status];
    $('#jump').textContent = state + ' · See link review ↑';
    $('#review').dataset.state = status;
    $('#state').textContent = state;
    $('#status-icon').setAttribute('href', '#' + icon);
    const hash = destination.indexOf('#');
    const fragment = document.createElement('span');
    fragment.textContent = destination.slice(hash);
    $('#destination').replaceChildren(destination.slice(0, hash), fragment);
    showPath('#original', before);
    showPath('#current', after);
    jump('#was', before, 'before');
    jump('#now', after, 'after');
    $('#was-id').textContent = fix ? '#' + fix.originalId : '';
    $('#now-id').textContent = fix ? destination.slice(hash) : '';
    jump('#fix-line', suggested, 'after');
    $('#apply').hidden = status !== 'retargeted';
    $('#undo').hidden = !fix;
    const verified = status === 'verified';
    $('#fix-label').hidden = $('#diff').hidden = !suggested && !verified;
    $('#copy-link').hidden = !finding.replacement && !verified;
    $('#change-label').textContent = verified ? 'Corrected link' : 'Suggested change';
    $('#message').textContent = message;
    $('#message').hidden = !!suggested || verified;
    $('#reason').hidden = !suggested && !verified;
    if (suggested) {
      const replacement = document.createElement('strong');
      replacement.textContent = '#' + encodeURIComponent(suggested.id);
      $('#diff').replaceChildren(destination.slice(0, hash), replacement);
      $('#reason').textContent = status === 'review' ? message : 'Try this change in Incoming links.';
    } else if (verified) {
      $('#diff').textContent = finding.text;
      $('#reason').textContent = message;
    }
    $('#live').textContent = state + ' · ' + destination +
      (suggested ? ' · Suggested change ' + $('#diff').textContent : '');
  }

  function compare() {
    pending = '';
    comparison = null;
    const missing = fields.find(field => !inputs[field].value.trim());
    if (missing) {
      pending = {before: 'Add the original draft', after: 'Add the revised draft', links: 'Add an incoming link'}[missing];
    } else {
      try {
        comparison = session.links.compare(inputs.before.value, inputs.after.value, session.earlier);
      } catch (error) {
        pending = error.message;
      }
    }
    const results = comparison?.results || [];
    if (selected >= results.length) selected = 0;
    $('#pick').replaceChildren(...results.map((link, i) =>
      new Option((i + 1) + '. ' + labels[link.status][0] + ' · ' + link.destination.slice(0, 100), i)));
    display();
  }

  function select(index) {
    selected = index;
    display();
    editors.links.reveal(finding.line);
    if (finding.before) editors.before.reveal(finding.before.line);
    if (finding.after) editors.after.reveal(finding.after.line);
  }

  function atCursor() {
    const results = comparison?.results;
    if (!results?.length) return;
    const preceding = inputs.links.value.slice(0, inputs.links.selectionStart).split('\n');
    const col = preceding.at(-1).length;
    const index = results.findIndex(link => link.line === preceding.length &&
      link.start <= col && col <= link.start + link.text.length);
    if (index >= 0 && index !== selected) select(index);
  }

  $('#pick').addEventListener('change', event => select(Number(event.target.value)));
  $('#prev').onclick = () => select((selected || comparison.results.length) - 1);
  $('#next').onclick = () => select((selected + 1) % comparison.results.length);
  inputs.links.addEventListener('click', atCursor);
  inputs.links.addEventListener('keyup', atCursor);
  $('#begin').onclick = () => (Object.values(inputs).find(input => !input.value.trim()) || inputs.links).focus();

  function showControls() {
    const custom = example.value === 'custom';
    $('.intro p').textContent = custom || session.edited
      ? 'Use # headings and links to one document. File paths are ignored.'
      : introduction;
    $('.select label').textContent = custom ? 'Input' : 'Example';
    $('#custom').hidden = custom;
    $('#reset').hidden = !custom;
  }

  function load(name) {
    if (session) session.selected = selected;
    if (!sessions.has(name)) {
      const [before, after, links, earlier = null] = examples[name];
      sessions.set(name, {before, after, links: new InkAnchor.LinksDraft(links), earlier, selected: 0});
    }
    session = sessions.get(name);
    $('#prior').hidden = session.earlier === null;
    $('#earlier').value = session.earlier || '';
    example.value = name;
    showControls();
    $('#file-error').textContent = '';
    fields.forEach(field => {
      inputs[field].value = field === 'links' ? session.links.text : session[field];
      inputs[field].scrollTop = inputs[field].scrollLeft = 0;
    });
    selected = session.selected;
    compare();
    if (finding) editors.links.reveal(finding.line);
  }

  function edited(field, fromFile = false) {
    $('#file-error').textContent = '';
    session.edited = true;
    if (field === 'links') {
      session.editedLinks = true;
      session.links = fromFile ? new InkAnchor.LinksDraft(inputs.links.value) : session.links.edit(inputs.links.value);
    } else {
      session[field] = inputs[field].value;
    }
    showControls();
    compare();
    if (field === 'links') atCursor();
  }

  for (const field of fields) inputs[field].addEventListener('input', () => edited(field));
  $('#earlier').oninput = event => {
    session.earlier = event.target.value;
    compare();
  };
  example.addEventListener('change', () => load(example.value));
  $('#custom').onclick = () => {
    load('custom');
    inputs.before.focus();
  };
  $('#reset').onclick = () => load('insert');

  function changeLink() {
    try {
      if (!finding || inputs.links.value !== session.links.text ||
          inputs.before.value !== session.before || inputs.after.value !== session.after ||
          (session.earlier !== null && $('#earlier').value !== session.earlier)) {
        throw new Error('The editor changed. Review the latest text first.');
      }
      const updated = session.links.change(session.before, session.after, selected, finding, session.earlier);
      const undoing = !!finding.fix;
      const source = inputs.links;
      const top = source.scrollTop;
      source.value = updated.text;
      source.scrollTop = top;
      session.links = updated;
      compare();
      editors.links.reveal(finding.line);
      if (finding.after) editors.after.reveal(finding.after.line);
      const followup = undoing ? $('#apply') : $('#undo');
      (followup.hidden ? $('#review') : followup).focus({preventScroll: true});
    } catch (error) {
      $('#change-error').textContent = error.message;
    }
  }

  $('#apply').onclick = $('#undo').onclick = changeLink;
  $('#save').onclick = () => {
    const download = document.createElement('a');
    download.href = URL.createObjectURL(new Blob([inputs.links.value], {type: 'text/markdown;charset=utf-8'}));
    download.download = 'inkdiff-links.md';
    download.click();
    setTimeout(() => URL.revokeObjectURL(download.href), 5000);
  };

  for (const button of document.querySelectorAll('.file')) {
    button.onclick = () => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = '.md,.markdown,.mdx,.txt,text/plain,text/markdown';
      input.onchange = async () => {
        const file = input.files[0];
        if (!file) return;
        const target = session;
        const field = button.dataset.input;
        const prior = inputs[field].value;
        try {
          const message = 'Choose a text file with up to 100,000 characters.';
          if (file.size > 400000) throw new Error(message);
          const contents = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
          if (contents.length > 100000) throw new Error(message);
          if (contents.includes('\0')) throw new Error('Choose a UTF-8 text file.');
          if (target !== session || inputs[field].value !== prior) {
            throw new Error('The draft changed while reading the file. Open it again to replace the current text.');
          }
          inputs[field].value = contents;
          inputs[field].scrollTop = inputs[field].scrollLeft = 0;
          inputs[field].setSelectionRange(0, 0);
          if (field === 'links') selected = 0;
          edited(field, true);
        } catch (error) {
          $('#file-error').textContent = error instanceof TypeError ? 'Choose a UTF-8 text file.' : error.message;
        }
      };
      input.click();
    };
  }

  function reviewText() {
    const {line, destination, before, after, replacement, status} = finding;
    const describe = heading => heading ? heading.path.join(' > ') + ' (line ' + heading.line + ')' : 'No unique heading';
    const lines = [
      labels[status][0] + ' on source line ' + line + ' — ' + destination,
      'Before — ' + describe(before),
      'After — ' + describe(after),
      replacement ? 'Suggested change — ' + replacement : labels[status][2]
    ];
    if (status === 'review') lines.push('Candidate — ' + $('#diff').textContent);
    // Indent as a literal Markdown block when pasted into a review.
    return lines.map(line => '    ' + line).join('\n');
  }

  async function copy(button, value) {
    try {
      await navigator.clipboard.writeText(value);
      $('#manual').hidden = true;
      const label = button.querySelector('span');
      label.textContent = 'Copied';
      $('#live').textContent = 'Copied to clipboard';
      clearTimeout(button.timer);
      button.timer = setTimeout(() => {
        label.textContent = button.id === 'copy-link' ? 'Copy link' : 'Copy review';
      }, 1400);
    } catch {
      $('#manual').hidden = false;
      $('#copy-text').value = value;
      $('#copy-text').focus();
      $('#copy-text').select();
    }
  }
  $('#copy-link').onclick = event => copy(event.currentTarget, finding.replacement || finding.text);
  $('#copy-review').onclick = event => copy(event.currentTarget, reviewText());
  load('insert');
})();
